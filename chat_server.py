"""FastAPI chat server — Figma-style chat board for LinkedIn post generation."""

from __future__ import annotations

import asyncio
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from crew_runner import check_environment, revise_linkedin_post, run_crew, validate_inputs

PROJECT_ROOT = Path(__file__).resolve().parent
STATIC_DIR = PROJECT_ROOT / "static"

app = FastAPI(title="LinkedIn Post Writer Chat")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

_executor = ThreadPoolExecutor(max_workers=2)

APPROVE_KEYWORDS = {
    "approve",
    "approved",
    "done",
    "looks good",
    "look good",
    "lgtm",
    "perfect",
    "publish",
    "accept",
    "yes",
    "ok",
    "okay",
    "good",
}


@dataclass
class ChatSession:
    state: str = "awaiting_topic"
    topic: str = ""
    youtube_url: str = ""
    last_post: str = ""
    history: list[dict[str, str]] = field(default_factory=list)


_sessions: dict[str, ChatSession] = {}

WELCOME = (
    "Hi! I'm your LinkedIn Post Writer.\n\n"
    "I'll research a YouTube video and the web, then craft a ready-to-publish post for you.\n\n"
    "**What topic should your LinkedIn post be about?**"
)

HUMAN_INPUT_PROMPT = (
    "Review the post above.\n\n"
    "**Send feedback** to revise it (e.g. _make it shorter_, _more casual_, _stronger hook_).\n\n"
    "Type **approve** when you're happy with the final version.\n\n"
    "Type **new** to start a completely fresh post."
)


class ChatRequest(BaseModel):
    session_id: str | None = None
    message: str


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    state: str
    post: str | None = None
    env_ok: bool
    env_messages: list[str]
    input_hint: str = ""


class StatusResponse(BaseModel):
    env_ok: bool
    env_messages: list[str]


def _input_hint(state: str) -> str:
    hints = {
        "awaiting_topic": "Enter your LinkedIn post topic…",
        "awaiting_url": "Paste a YouTube video URL…",
        "generating": "Please wait…",
        "awaiting_human_input": "Send feedback to revise, or type approve…",
        "approved": "Type new to write another post…",
    }
    return hints.get(state, "Type a message…")


def _get_or_create_session(session_id: str | None) -> tuple[str, ChatSession]:
    if session_id and session_id in _sessions:
        return session_id, _sessions[session_id]
    new_id = str(uuid.uuid4())
    session = ChatSession()
    session.history.append({"role": "assistant", "content": WELCOME})
    _sessions[new_id] = session
    return new_id, session


def _restart_session(session: ChatSession) -> str:
    session.state = "awaiting_topic"
    session.topic = ""
    session.youtube_url = ""
    session.last_post = ""
    reply = "Starting fresh.\n\n**What topic should your LinkedIn post be about?**"
    session.history.append({"role": "assistant", "content": reply})
    return reply


def _post_reply(post_text: str, *, revised: bool = False) -> str:
    header = "Here's your **revised** LinkedIn post:" if revised else "Here's your LinkedIn post:"
    return (
        f"{header}\n\n"
        "---\n\n"
        f"{post_text}\n\n"
        "---\n\n"
        f"{HUMAN_INPUT_PROMPT}"
    )


def _response(
    session_id: str,
    session: ChatSession,
    reply: str,
    env,
    *,
    post: str | None = None,
) -> ChatResponse:
    return ChatResponse(
        session_id=session_id,
        reply=reply,
        state=session.state,
        post=post,
        env_ok=env.ok,
        env_messages=env.messages,
        input_hint=_input_hint(session.state),
    )


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status", response_model=StatusResponse)
async def status() -> StatusResponse:
    env = check_environment()
    return StatusResponse(env_ok=env.ok, env_messages=env.messages)


@app.post("/api/chat", response_model=ChatResponse)
async def chat(body: ChatRequest) -> ChatResponse:
    session_id, session = _get_or_create_session(body.session_id)
    message = body.message.strip()
    env = check_environment()

    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    session.history.append({"role": "user", "content": message})

    if message.lower() in {"new", "restart", "start over", "reset"}:
        reply = _restart_session(session)
        return _response(session_id, session, reply, env)

    if not env.ok:
        reply = "API keys are not configured. Add keys to your `.env` file:\n\n" + "\n".join(
            f"• {m}" for m in env.messages if "configured" not in m.lower()
        )
        session.history.append({"role": "assistant", "content": reply})
        return _response(session_id, session, reply, env)

    if session.state == "awaiting_topic":
        if len(message) < 2:
            reply = "Please enter a topic with at least 2 characters."
        else:
            session.topic = message
            session.state = "awaiting_url"
            reply = (
                f"Great — topic set to **{session.topic}**.\n\n"
                "**Paste the YouTube video URL** you want me to research."
            )
        session.history.append({"role": "assistant", "content": reply})
        return _response(session_id, session, reply, env)

    if session.state == "awaiting_url":
        valid, err = validate_inputs(session.topic, message)
        if not valid:
            reply = f"{err}\n\nPlease send a valid YouTube URL."
            session.history.append({"role": "assistant", "content": reply})
            return _response(session_id, session, reply, env)

        session.youtube_url = message.strip()
        session.state = "generating"
        ack = (
            f"Researching **{session.topic}** from your video and the web…\n\n"
            "This usually takes 2–5 minutes. Hang tight."
        )
        session.history.append({"role": "assistant", "content": ack})

        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            _executor,
            lambda: run_crew(session.topic, session.youtube_url, human_input=False),
        )

        if not result.success:
            session.state = "awaiting_url"
            reply = (
                f"Something went wrong:\n\n{result.error}\n\n"
                "Try a different YouTube URL or type **new** to start over."
            )
            session.history.append({"role": "assistant", "content": reply})
            return _response(session_id, session, reply, env)

        session.last_post = result.post_text
        session.state = "awaiting_human_input"
        reply = _post_reply(result.post_text)
        session.history.append({"role": "assistant", "content": reply})
        return _response(session_id, session, reply, env, post=result.post_text)

    if session.state == "awaiting_human_input":
        if message.lower() in APPROVE_KEYWORDS:
            session.state = "approved"
            reply = (
                "Post **approved** — ready to publish on LinkedIn.\n\n"
                "Use the **Download** button to save it.\n\n"
                "Type **new** when you want to write another post."
            )
            session.history.append({"role": "assistant", "content": reply})
            return _response(session_id, session, reply, env, post=session.last_post)

        session.state = "generating"
        ack = "Applying your feedback and revising the post…"
        session.history.append({"role": "assistant", "content": ack})

        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            _executor,
            lambda: revise_linkedin_post(session.topic, session.last_post, message),
        )

        if not result.success:
            session.state = "awaiting_human_input"
            reply = (
                f"Revision failed:\n\n{result.error}\n\n"
                "Please try different feedback or type **approve** to keep the current version."
            )
            session.history.append({"role": "assistant", "content": reply})
            return _response(session_id, session, reply, env, post=session.last_post)

        session.last_post = result.post_text
        session.state = "awaiting_human_input"
        reply = _post_reply(result.post_text, revised=True)
        session.history.append({"role": "assistant", "content": reply})
        return _response(session_id, session, reply, env, post=result.post_text)

    if session.state == "approved":
        reply = (
            "Your approved post is ready above.\n\n"
            "Type **new** to start a fresh post."
        )
        session.history.append({"role": "assistant", "content": reply})
        return _response(session_id, session, reply, env, post=session.last_post)

    reply = "Still working… please wait."
    return _response(session_id, session, reply, env)


@app.post("/api/reset")
async def reset(body: ChatRequest) -> ChatResponse:
    session_id, session = _get_or_create_session(body.session_id)
    env = check_environment()
    reply = _restart_session(session)
    return _response(session_id, session, reply, env)
