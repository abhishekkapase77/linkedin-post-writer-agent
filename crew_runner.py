"""LinkedIn crew builder and runner — shared by CLI (main.py) and chat board (chat_server.py)."""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from crewai import Agent, Crew, LLM, Process, Task
from crewai.agents.crew_agent_executor import CrewAgentExecutor
from crewai.crews.crew_output import CrewOutput
from crewai.knowledge.source.text_file_knowledge_source import TextFileKnowledgeSource
from crewai_tools import SerperDevTool, YoutubeVideoSearchTool
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
SKILLS_ROOT = PROJECT_ROOT / "skills"
KNOWLEDGE_DIR = PROJECT_ROOT / "knowledge"
OUTPUT_FILE = PROJECT_ROOT / "linkedin_post.md"

YOUTUBE_URL_PATTERN = re.compile(
    r"^https?://(www\.)?(youtube\.com/watch\?v=|youtu\.be/)[\w-]+",
    re.IGNORECASE,
)


@dataclass
class EnvStatus:
    ok: bool
    openrouter: bool
    openai: bool
    serper: bool
    messages: list[str]


@dataclass
class RunResult:
    success: bool
    post_text: str
    error: str | None = None
    output_path: Path | None = None


def configure_console_encoding() -> None:
    if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # pyright: ignore[reportAttributeAccessIssue]
        sys.stderr.reconfigure(encoding="utf-8")  # pyright: ignore[reportAttributeAccessIssue]
    os.environ["PYTHONIOENCODING"] = "utf-8"


def load_environment() -> None:
    os.chdir(PROJECT_ROOT)
    load_dotenv(PROJECT_ROOT / ".env", override=True)


def check_environment() -> EnvStatus:
    load_environment()
    messages: list[str] = []
    openrouter = bool((os.getenv("OPENROUTER_API_KEY") or "").strip()) and not (
        os.getenv("OPENROUTER_API_KEY") or ""
    ).startswith("your-")
    openai = bool((os.getenv("OPENAI_API_KEY") or os.getenv("openai_api_key") or "").strip())
    serper = bool((os.getenv("SERPER_API_KEY") or os.getenv("serper_api_key") or "").strip())

    if not serper:
        messages.append("Missing SERPER_API_KEY — get a free key at https://serper.dev")
    if not openrouter and not openai:
        messages.append(
            "Missing OPENROUTER_API_KEY or OPENAI_API_KEY — need one LLM provider"
        )
    if openrouter and (os.getenv("OPENROUTER_API_KEY") or "").startswith("your-"):
        messages.append("OPENROUTER_API_KEY is still a placeholder — paste your real key in .env")

    ok = serper and (openrouter or openai) and not any("placeholder" in m for m in messages)
    if ok:
        messages.append("All required API keys are configured.")

    return EnvStatus(ok=ok, openrouter=openrouter, openai=openai, serper=serper, messages=messages)


def validate_inputs(topic: str, youtube_video_url: str) -> tuple[bool, str]:
    topic = topic.strip()
    youtube_video_url = youtube_video_url.strip()
    if not topic:
        return False, "Please enter a topic for your LinkedIn post."
    if len(topic) < 2:
        return False, "Topic is too short — enter at least 2 characters."
    if not youtube_video_url:
        return False, "Please enter a YouTube video URL."
    if not YOUTUBE_URL_PATTERN.match(youtube_video_url):
        return False, "Enter a valid YouTube URL (youtube.com/watch?v=... or youtu.be/...)."
    if not KNOWLEDGE_DIR.is_dir():
        return False, f"Knowledge folder not found: {KNOWLEDGE_DIR}"
    return True, ""


def _setup_llm_and_keys() -> tuple[LLM, dict | None, dict]:
    openrouter_api_key = os.getenv("OPENROUTER_API_KEY")
    openai_api_key = os.getenv("OPENAI_API_KEY") or os.getenv("openai_api_key")
    serper_api_key = os.getenv("SERPER_API_KEY") or os.getenv("serper_api_key")

    if not serper_api_key:
        raise ValueError("Set SERPER_API_KEY in your .env file (https://serper.dev).")
    os.environ["SERPER_API_KEY"] = serper_api_key

    youtube_tool_config: dict | None = None
    embedding_model = "openai/text-embedding-3-small"

    if openrouter_api_key and not openrouter_api_key.startswith("your-"):
        os.environ["OPENROUTER_API_KEY"] = openrouter_api_key
        os.environ["OPENAI_API_KEY"] = openrouter_api_key
        os.environ["OPENAI_API_BASE"] = "https://openrouter.ai/api/v1"
        model_name = (
            os.getenv("MODEL")
            or os.getenv("OPENROUTER_MODEL")
            or "openrouter/openai/gpt-4o-mini"
        ).strip()
        if not model_name.startswith("openrouter/"):
            model_name = f"openrouter/{model_name}"
        llm = LLM(model=model_name)
        embedding_model = os.getenv("OPENROUTER_EMBEDDING_MODEL", "openai/text-embedding-3-small")
        youtube_tool_config = {
            "embedding_model": {
                "provider": "openai",
                "config": {
                    "api_key": openrouter_api_key,
                    "api_base": "https://openrouter.ai/api/v1",
                    "model_name": embedding_model,
                },
            },
        }
        knowledge_embedder = {
            "provider": "openai",
            "config": {
                "api_key": openrouter_api_key,
                "api_base": "https://openrouter.ai/api/v1",
                "model_name": embedding_model,
            },
        }
    elif openai_api_key and openai_api_key.strip():
        os.environ["OPENAI_API_KEY"] = openai_api_key
        model_name = (
            os.getenv("OPENAI_MODEL_NAME") or os.getenv("model") or "gpt-4o-mini"
        ).strip()
        llm = LLM(model=model_name)
        knowledge_embedder = {
            "provider": "openai",
            "config": {"model_name": "text-embedding-3-small"},
        }
    else:
        raise ValueError(
            "Set OPENROUTER_API_KEY or OPENAI_API_KEY in .env, then save the file (Ctrl+S)."
        )

    return llm, youtube_tool_config, knowledge_embedder


def build_crew(*, human_input: bool, extra_writing_instructions: str = "") -> Crew:
    llm, youtube_tool_config, knowledge_embedder = _setup_llm_and_keys()

    text_knowledge_sources = [
        TextFileKnowledgeSource(file_paths=["ai_agents_overview.txt"]),
        TextFileKnowledgeSource(file_paths=["linkedin_research_tips.txt"]),
        TextFileKnowledgeSource(file_paths=["be10x_brand_guidelines.txt"]),
    ]

    youtube_research_tool = (
        YoutubeVideoSearchTool(config=youtube_tool_config)
        if youtube_tool_config
        else YoutubeVideoSearchTool()
    )
    web_research_tool = SerperDevTool()

    youtube_researcher_agent = Agent(
        role="Youtube Researcher",
        goal="Extract the most valuable insights from a YouTube video about {topic}",
        backstory="""You are an expert at analyzing video content and extracting the key takeaways
        that audiences find most valuable. You focus on unique perspectives, memorable
        quotes, frameworks, and actionable advice shared in the video.""",
        llm=llm,
        verbose=True,
        knowledge_sources=text_knowledge_sources,
    )

    web_researcher_agent = Agent(
        role="Web Researcher",
        goal="Find the latest and most insightful information about {topic} from the web",
        backstory="""You are a senior research analyst who excels at finding high-quality, recent
        information from the internet for LinkedIn content.""",
        llm=llm,
        verbose=True,
        knowledge_sources=text_knowledge_sources,
    )

    writer_kwargs: dict = {
        "role": "Linkedin Writer",
        "goal": "Write a LinkedIn post about {topic}",
        "backstory": """You are a senior writer who excels at writing LinkedIn posts about {topic}.
        You focus on posts that are engaging, informative, and shareable.""",
        "llm": llm,
        "skills": [str(SKILLS_ROOT / "linkedin-writting")],
        "verbose": True,
        "knowledge_sources": text_knowledge_sources,
    }
    if human_input:
        writer_kwargs["executor_class"] = CrewAgentExecutor
    linkedin_writer_agent = Agent(**writer_kwargs)

    writing_extra = f"\n\nAdditional instructions from user:\n{extra_writing_instructions.strip()}" if extra_writing_instructions.strip() else ""

    youtube_research_task = Task(
        description="""Analyze the YouTube video at {youtube_video_url} about {topic}.
        Extract the main argument, top insights, quotes, and actionable advice.""",
        expected_output="A detailed report of the most valuable insights from the YouTube video",
        agent=youtube_researcher_agent,
        tools=[youtube_research_tool],
    )

    web_research_task = Task(
        description="Research the latest and most insightful information about {topic} from the web",
        expected_output="A detailed report of the most valuable insights from the web",
        agent=web_researcher_agent,
        tools=[web_research_tool],
    )

    linkedin_writing_task = Task(
        description=f"""Write a LinkedIn post about {{topic}} using the research provided.

        Follow the linkedin-writting skill exactly:
        - First-person, conversational, opinionated voice
        - Hook on line 1, blank line, then short body paragraphs (1-2 sentences each)
        - 150-250 words total, max 2 emojis, no bullet points
        - Closer: specific question or CTA (not generic "Thoughts?")
        - Hashtags at end only: #Be10x #Be10xAI plus 2-3 topic hashtags{writing_extra}""",
        expected_output="""A ready-to-publish LinkedIn post (150-250 words) with hook, body,
        CTA question, and hashtags ending with #Be10x #Be10xAI plus topic tags""",
        agent=linkedin_writer_agent,
        human_input=human_input,
        output_file=str(OUTPUT_FILE),
        context=[youtube_research_task, web_research_task],
    )

    return Crew(
        agents=[youtube_researcher_agent, web_researcher_agent, linkedin_writer_agent],
        tasks=[youtube_research_task, web_research_task, linkedin_writing_task],
        process=Process.sequential,
        verbose=True,
        knowledge_sources=text_knowledge_sources,
        embedder=knowledge_embedder,
    )


def run_crew(
    topic: str,
    youtube_video_url: str,
    *,
    human_input: bool = False,
    extra_writing_instructions: str = "",
) -> RunResult:
    configure_console_encoding()
    load_environment()

    valid, err = validate_inputs(topic, youtube_video_url)
    if not valid:
        return RunResult(success=False, post_text="", error=err)

    env = check_environment()
    if not env.ok:
        return RunResult(success=False, post_text="", error=" | ".join(env.messages))

    try:
        crew = build_crew(
            human_input=human_input,
            extra_writing_instructions=extra_writing_instructions,
        )
        result = crew.kickoff(
            inputs={"topic": topic.strip(), "youtube_video_url": youtube_video_url.strip()}
        )
        crew_output = result if isinstance(result, CrewOutput) else result.result
        post_text = crew_output.raw

        if OUTPUT_FILE.is_file():
            post_text = OUTPUT_FILE.read_text(encoding="utf-8")

        return RunResult(
            success=True,
            post_text=post_text,
            output_path=OUTPUT_FILE if OUTPUT_FILE.is_file() else None,
        )
    except Exception as exc:
        return RunResult(success=False, post_text="", error=str(exc))


def revise_linkedin_post(
    topic: str,
    previous_post: str,
    human_feedback: str,
) -> RunResult:
    """Revise an existing LinkedIn post using human feedback (human_input loop for chat)."""
    configure_console_encoding()
    load_environment()

    if not topic.strip():
        return RunResult(success=False, post_text="", error="Topic is missing.")
    if not previous_post.strip():
        return RunResult(success=False, post_text="", error="No previous post to revise.")
    if not human_feedback.strip():
        return RunResult(success=False, post_text="", error="Please provide feedback to revise the post.")

    env = check_environment()
    if not env.ok:
        return RunResult(success=False, post_text="", error=" | ".join(env.messages))

    try:
        llm, _, knowledge_embedder = _setup_llm_and_keys()
        text_knowledge_sources = [
            TextFileKnowledgeSource(file_paths=["ai_agents_overview.txt"]),
            TextFileKnowledgeSource(file_paths=["linkedin_research_tips.txt"]),
            TextFileKnowledgeSource(file_paths=["be10x_brand_guidelines.txt"]),
        ]

        linkedin_writer_agent = Agent(
            role="Linkedin Writer",
            goal="Revise a LinkedIn post about {topic} based on human feedback",
            backstory="""You are a senior LinkedIn writer who revises posts based on human feedback
            while keeping the brand voice and skill guidelines intact.""",
            llm=llm,
            skills=[str(SKILLS_ROOT / "linkedin-writting")],
            verbose=True,
            knowledge_sources=text_knowledge_sources,
        )

        revision_task = Task(
            description=f"""Revise the LinkedIn post below about {{topic}} using the human feedback.

            PREVIOUS DRAFT:
            {previous_post.strip()}

            HUMAN FEEDBACK (apply every point):
            {human_feedback.strip()}

            Follow the linkedin-writting skill exactly:
            - First-person, conversational, opinionated voice
            - Hook on line 1, blank line, then short body paragraphs (1-2 sentences each)
            - 150-250 words total, max 2 emojis, no bullet points
            - Closer: specific question or CTA (not generic "Thoughts?")
            - Hashtags at end only: #Be10x #Be10xAI plus 2-3 topic hashtags

            Output only the revised post — no commentary.""",
            expected_output="""A revised ready-to-publish LinkedIn post (150-250 words)""",
            agent=linkedin_writer_agent,
            human_input=False,
            output_file=str(OUTPUT_FILE),
        )

        crew = Crew(
            agents=[linkedin_writer_agent],
            tasks=[revision_task],
            process=Process.sequential,
            verbose=True,
            knowledge_sources=text_knowledge_sources,
            embedder=knowledge_embedder,
        )
        result = crew.kickoff(inputs={"topic": topic.strip()})
        crew_output = result if isinstance(result, CrewOutput) else result.result
        post_text = crew_output.raw

        if OUTPUT_FILE.is_file():
            post_text = OUTPUT_FILE.read_text(encoding="utf-8")

        return RunResult(
            success=True,
            post_text=post_text,
            output_path=OUTPUT_FILE if OUTPUT_FILE.is_file() else None,
        )
    except Exception as exc:
        return RunResult(success=False, post_text="", error=str(exc))
