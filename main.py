"""CLI entry point — prompts for topic and YouTube URL (no hardcoded inputs)."""

from __future__ import annotations

import argparse

from crew_runner import check_environment, run_crew, validate_inputs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a LinkedIn post using YouTube + web research."
    )
    parser.add_argument("--topic", "-t", help="Topic for the LinkedIn post")
    parser.add_argument("--youtube-url", "-y", help="YouTube video URL to research")
    parser.add_argument(
        "--human-input",
        action="store_true",
        help="Enable terminal review loop for the writer (CLI only)",
    )
    parser.add_argument(
        "--instructions",
        "-i",
        default="",
        help="Extra writing instructions passed to the LinkedIn writer",
    )
    return parser.parse_args()


def prompt_if_missing(topic: str | None, youtube_url: str | None) -> tuple[str, str]:
    if not topic:
        topic = input("Topic for LinkedIn post: ").strip()
    if not youtube_url:
        youtube_url = input("YouTube video URL: ").strip()
    return topic, youtube_url


def main() -> None:
    args = parse_args()
    env = check_environment()
    if not env.ok:
        print("Environment check failed:")
        for msg in env.messages:
            print(f"  - {msg}")
        raise SystemExit(1)

    topic, youtube_url = prompt_if_missing(args.topic, args.youtube_url)
    valid, err = validate_inputs(topic, youtube_url)
    if not valid:
        print(f"Error: {err}")
        raise SystemExit(1)

    print(f"\nGenerating LinkedIn post on: {topic}")
    print(f"YouTube source: {youtube_url}\n")

    result = run_crew(
        topic,
        youtube_url,
        human_input=args.human_input,
        extra_writing_instructions=args.instructions,
    )

    if not result.success:
        print(f"Error: {result.error}")
        raise SystemExit(1)

    print(result.post_text)
    if result.output_path:
        print(f"\nSaved to: {result.output_path}")


if __name__ == "__main__":
    main()
