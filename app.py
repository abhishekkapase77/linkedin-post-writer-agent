"""Streamlit GUI for the LinkedIn Post Generator."""

from __future__ import annotations

import streamlit as st

from crew_runner import check_environment, run_crew, validate_inputs

st.set_page_config(
    page_title="LinkedIn Post Generator",
    page_icon="✍️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom styling — clean, modern layout
st.markdown(
    """
    <style>
    .main-header {
        font-size: 2rem;
        font-weight: 700;
        margin-bottom: 0.25rem;
    }
    .sub-header {
        color: #64748b;
        font-size: 1rem;
        margin-bottom: 1.5rem;
    }
    .status-ok { color: #16a34a; font-weight: 600; }
    .status-bad { color: #dc2626; font-weight: 600; }
    div[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #f8fafc 0%, #f1f5f9 100%);
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown('<p class="main-header">LinkedIn Post Generator</p>', unsafe_allow_html=True)
st.markdown(
    '<p class="sub-header">Research a topic, analyze a YouTube video, and generate a ready-to-publish LinkedIn post.</p>',
    unsafe_allow_html=True,
)

# --- Sidebar: setup status ---
with st.sidebar:
    st.header("Setup")
    env = check_environment()

    def status_line(label: str, ok: bool) -> None:
        icon = "✅" if ok else "❌"
        st.markdown(f"{icon} **{label}**")

    status_line("Serper (web search)", env.serper)
    status_line("OpenRouter / OpenAI (LLM)", env.openrouter or env.openai)

    if env.ok:
        st.success("Ready to generate posts.")
    else:
        st.error("Fix your `.env` file before generating.")
        for msg in env.messages:
            if "configured" not in msg.lower():
                st.caption(f"• {msg}")

    st.divider()
    st.markdown("**How it works**")
    st.markdown(
        "1. Enter your topic and a YouTube URL\n"
        "2. Click **Generate Post**\n"
        "3. Preview and download your post"
    )
    st.divider()
    st.caption("API keys stay in your local `.env` file — never entered in the browser.")

# --- Main form ---
col1, col2 = st.columns([1, 1])

with col1:
    topic = st.text_input(
        "Topic",
        placeholder="e.g. AI agents, productivity, leadership",
        help="What should the LinkedIn post be about?",
    )

with col2:
    youtube_url = st.text_input(
        "YouTube video URL",
        placeholder="https://www.youtube.com/watch?v=...",
        help="The crew will research insights from this video.",
    )

with st.expander("Optional: writing instructions"):
    extra_instructions = st.text_area(
        "Extra instructions for the writer",
        placeholder="e.g. Make it more casual, focus on beginners, mention our workshop...",
        height=100,
        label_visibility="collapsed",
    )

generate = st.button("Generate Post", type="primary", disabled=not env.ok, use_container_width=False)

if generate:
    valid, err = validate_inputs(topic, youtube_url)
    if not valid:
        st.error(err)
    else:
        with st.status("Running research crew…", expanded=True) as status:
            st.write("Analyzing YouTube video…")
            st.write("Searching the web…")
            st.write("Writing your LinkedIn post…")
            result = run_crew(
                topic,
                youtube_url,
                human_input=False,
                extra_writing_instructions=extra_instructions,
            )
            if result.success:
                status.update(label="Done!", state="complete", expanded=False)
                st.session_state["last_post"] = result.post_text
                st.session_state["last_topic"] = topic.strip()
            else:
                status.update(label="Failed", state="error", expanded=True)
                st.error(result.error or "Something went wrong.")

# --- Output ---
if "last_post" in st.session_state and st.session_state["last_post"]:
    st.divider()
    st.subheader("Your LinkedIn post")
    st.markdown(st.session_state["last_post"])

    safe_name = st.session_state.get("last_topic", "linkedin_post").replace(" ", "_")[:40]
    st.download_button(
        label="Download as .md file",
        data=st.session_state["last_post"],
        file_name=f"{safe_name}_linkedin_post.md",
        mime="text/markdown",
        type="secondary",
    )

    if extra_instructions.strip():
        st.info("Tip: adjust **Optional writing instructions** and click Generate again to revise.")

elif not generate:
    st.info("Enter a topic and YouTube URL above, then click **Generate Post**.")
