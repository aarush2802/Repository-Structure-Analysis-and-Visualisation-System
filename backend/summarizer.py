"""
summarizer.py
-------------
Calls an LLM to produce a short, plain-English explanation of what a
source file does. Defaults to the Anthropic API since this project is
being scaffolded in a Claude-centric environment, but the provider is
isolated to a single function (`_call_llm`) — swapping to OpenAI or
Gemini later only means rewriting that one function.

Requires an ANTHROPIC_API_KEY environment variable to be set. If it's
missing, summarize_file() raises a clear error rather than failing
silently or returning fake data.
"""

from __future__ import annotations

import os
from pathlib import Path

import anthropic

from cache import get_cached_summary, hash_content, store_summary

MODEL = "claude-sonnet-4-6"
MAX_FILE_CHARS = 12_000  # guard against sending enormous files to the API

SYSTEM_PROMPT = (
    "You explain source code files to developers who are unfamiliar with "
    "the codebase. Be concise and concrete."
)

PROMPT_TEMPLATE = (
    "Explain what this file does in exactly 3 simple sentences. "
    "Focus on its purpose and role in the codebase, not line-by-line detail.\n\n"
    "Filename: {filename}\n\n"
    "```\n{content}\n```"
)


class SummarizerError(Exception):
    """Raised when summary generation fails for a reason the caller should see."""


def _get_client() -> anthropic.Anthropic:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise SummarizerError(
            "ANTHROPIC_API_KEY environment variable is not set. "
            "Set it before requesting AI summaries."
        )
    return anthropic.Anthropic(api_key=api_key)


def _call_llm(filename: str, content: str) -> str:
    """The only function that talks to a specific LLM provider's API."""
    client = _get_client()
    prompt = PROMPT_TEMPLATE.format(filename=filename, content=content)

    response = client.messages.create(
        model=MODEL,
        max_tokens=300,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    )

    text_blocks = [block.text for block in response.content if block.type == "text"]
    if not text_blocks:
        raise SummarizerError("LLM response contained no text content.")
    return "".join(text_blocks).strip()


def summarize_file(absolute_path: Path) -> dict:
    """
    Returns {"summary": str, "cached": bool} for the given file.

    Reads the file fresh each call (so edits are always detected), hashes
    its content, and only calls the LLM if that exact content hasn't been
    summarized before.
    """
    try:
        content = absolute_path.read_text(encoding="utf-8", errors="ignore")
    except OSError as exc:
        raise SummarizerError(f"Could not read file: {exc}") from exc

    if not content.strip():
        return {"summary": "This file is empty.", "cached": False}

    content_hash = hash_content(content)

    cached = get_cached_summary(content_hash)
    if cached is not None:
        return {"summary": cached, "cached": True}

    truncated = content[:MAX_FILE_CHARS]
    summary = _call_llm(absolute_path.name, truncated)

    store_summary(content_hash, str(absolute_path), summary)
    return {"summary": summary, "cached": False}
