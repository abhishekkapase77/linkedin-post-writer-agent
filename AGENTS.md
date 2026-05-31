# AGENTS.md — LinkedIn Research & Writing Crew

> Project guide for AI coding assistants (Cursor, Copilot, etc.) working on this
> CrewAI crew. Entry point: `main.py`.

---

## Overview

This project runs a **sequential 3-agent crew** that:

1. Researches a YouTube video about a topic
2. Researches the web for the same topic
3. Writes a LinkedIn post using both research outputs

**Output:** `linkedin_post.md` (with optional human review before finalizing)

---

## Run

```powershell
# Activate venv (Windows)
.\venv\Scripts\Activate.ps1

# Run the crew
python main.py
```

**Required `.env` keys:**

| Variable | Purpose |
|----------|---------|
| `OPENROUTER_API_KEY` | LLM + embeddings (primary) |
| `MODEL` | e.g. `openrouter/openai/gpt-4o-mini` |
| `SERPER_API_KEY` | Web search (`SerperDevTool`) |

OpenAI can be used instead by setting `OPENAI_API_KEY` and leaving `OPENROUTER_API_KEY` unset.

---

## Agents

### 1. Youtube Researcher

| Field | Value |
|-------|-------|
| **Role** | Youtube Researcher |
| **Goal** | Extract valuable insights from a YouTube video about `{topic}` |
| **Tools** | `YoutubeVideoSearchTool` (RAG over video transcript) |
| **Task** | `youtube_research_task` |
| **Verbose** | `True` |

**Inputs used:** `{topic}`, `{youtube_video_url}`

---

### 2. Web Researcher

| Field | Value |
|-------|-------|
| **Role** | Web Researcher |
| **Goal** | Find latest insights about `{topic}` from the web |
| **Tools** | `SerperDevTool` |
| **Task** | `web_research_task` |
| **Verbose** | `True` |

---

### 3. LinkedIn Writer

| Field | Value |
|-------|-------|
| **Role** | Linkedin Writer |
| **Goal** | Write a LinkedIn post about `{topic}` |
| **Skills** | `skills/linkedin-writting/SKILL.md` |
| **Task** | `linkedin_writing_task` |
| **Human input** | `True` (review & feedback in terminal) |
| **Executor** | `CrewAgentExecutor` (required for `human_input`) |
| **Verbose** | `True` |
| **Output file** | `linkedin_post.md` |

**Context:** Receives output from `youtube_research_task` and `web_research_task`.

**Writing rules:** Defined in `skills/linkedin-writting/SKILL.md` — hook, 150–250 words, `#Be10x` / `#Be10xAI` hashtags, first-person voice.

---

## Tasks (execution order)

```
youtube_research_task → web_research_task → linkedin_writing_task
```

| Task | Agent | Tools | Special |
|------|-------|-------|---------|
| `youtube_research_task` | Youtube Researcher | YoutubeVideoSearchTool | Uses `{youtube_video_url}` |
| `web_research_task` | Web Researcher | SerperDevTool | — |
| `linkedin_writing_task` | LinkedIn Writer | — | `human_input=True`, writes `linkedin_post.md` |

---

## Crew configuration

```python
crew = Crew(
    agents=[youtube_researcher_agent, web_researcher_agent, linkedin_writer_agent],
    tasks=[youtube_research_task, web_research_task, linkedin_writing_task],
    process=Process.sequential,
    verbose=True,
)
```

**Kickoff inputs:**

```python
{
    "topic": "AI",
    "youtube_video_url": "https://www.youtube.com/watch?v=baoTpwmIBbU",
}
```

---

## Skills

| Path | Used by | Purpose |
|------|---------|---------|
| `skills/linkedin-writting/SKILL.md` | LinkedIn Writer | Post structure, voice, hashtags |
| `.cursor/skills/linkedin-writting/SKILL.md` | Cursor agent | Same content for IDE |

When editing LinkedIn style rules, update **both** files or keep them in sync.

---

## Knowledge (RAG)

Text files in `knowledge/` are loaded via `TextFileKnowledgeSource` and embedded for retrieval during agent runs.

| File | Content |
|------|---------|
| `knowledge/ai_agents_overview.txt` | AI agents, CrewAI concepts, best practices |
| `knowledge/linkedin_research_tips.txt` | LinkedIn research & content tips |
| `knowledge/be10x_brand_guidelines.txt` | Be10x voice, hashtags, hook patterns |

Configured in `main.py`:

```python
from crewai.knowledge.source.text_file_knowledge_source import TextFileKnowledgeSource

text_knowledge_sources = [
    TextFileKnowledgeSource(file_paths=[".../knowledge/ai_agents_overview.txt"]),
    ...
]

crew = Crew(..., knowledge_sources=text_knowledge_sources, embedder=knowledge_embedder)
```

All three agents also receive `knowledge_sources=text_knowledge_sources`. Add new `.txt` files under `knowledge/` and register them in `main.py`.

---

## Human-in-the-loop

`linkedin_writing_task` has `human_input=True`. After the draft:

1. Terminal shows **Human Feedback Required**
2. Press **Enter** → accept the post
3. Type feedback → agent revises (e.g. "shorter, 2 paragraphs only")
4. Press **Enter** again when satisfied

**Important:** Use `executor_class=CrewAgentExecutor` on the LinkedIn writer. The default experimental `AgentExecutor` breaks human feedback (`ask_for_human_input` error).

---

## Project layout

```
.
├── main.py                 # Crew definition & entry point
├── .env                    # API keys (never commit)
├── linkedin_post.md        # Generated post output
├── knowledge/              # RAG text knowledge sources
│   ├── ai_agents_overview.txt
│   ├── linkedin_research_tips.txt
│   └── be10x_brand_guidelines.txt
├── skills/
│   └── linkedin-writting/
│       └── SKILL.md        # LinkedIn writing skill for CrewAI
├── .cursor/skills/         # Cursor project skills (mirror)
├── venv/                   # Python virtual environment
└── writer_agent/           # Separate CrewAI scaffold (reference)
```

---

## Conventions for AI assistants

- **LLM:** Use `crewai.LLM` with OpenRouter model prefix (`openrouter/openai/...`) or OpenAI directly
- **Tools:** Import from `crewai_tools` (`SerperDevTool`, `YoutubeVideoSearchTool`)
- **OpenRouter + YouTube RAG:** Set `OPENAI_API_KEY` and `OPENAI_API_BASE` to OpenRouter for embeddings
- **Verbose:** Set on **Crew** and each **Agent** (`verbose=True`)
- **Do not** remove `CrewAgentExecutor` from LinkedIn writer while `human_input=True`
- **Do not** commit `.env` or API keys

For full CrewAI API reference, see `writer_agent/AGENTS.md`.

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| `OPENAI_API_KEY` not set (YouTube tool) | Ensure OpenRouter key is loaded and mapped in `main.py` |
| `insufficient_quota` (OpenAI) | Switch to `OPENROUTER_API_KEY` in `.env` |
| Human feedback crash | Keep `executor_class=CrewAgentExecutor` on LinkedIn writer |
| `.env` not loading | Save file (Ctrl+S); use `load_dotenv(..., override=True)` |
| Red squiggles on imports | Select interpreter: `venv/Scripts/python.exe` |
