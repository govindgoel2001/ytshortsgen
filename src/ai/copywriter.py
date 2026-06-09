"""
ai/copywriter.py — OPTIONAL. Auto-write the hook, title, description, and
hashtags for a Short from a one-line description of the moment.

This is the ONLY part of the pipeline that uses an LLM, and it's entirely
optional — everything else runs with zero API keys. Enable it with the `--ai`
flag on `edit` / `post`.

Setup:
  pip install anthropic
  set ANTHROPIC_API_KEY in your .env  (https://console.anthropic.com/)
"""
from __future__ import annotations

import json
import os
import re

# Opus is the default per Anthropic's current guidance. For a cheap/fast
# copywriting task you can switch to "claude-haiku-4-5" if you prefer.
MODEL = os.getenv("ANTHROPIC_MODEL", "claude-opus-4-6")

SYSTEM = (
    "You are a short-form sports content strategist who writes scroll-stopping "
    "copy for YouTube Shorts / Reels / TikTok about football (soccer) moments. "
    "You write punchy, high-energy, curiosity-driven copy. No clickbait lies, "
    "no slurs, no fake claims. Output ONLY valid JSON, nothing else."
)

PROMPT = """Write Short metadata for this football moment:

MOMENT: {moment}

Return JSON with exactly these keys:
- "hook": on-screen text for the first 3 seconds. <= 7 words. Punchy, creates curiosity.
- "title": YouTube title. <= 90 chars. 1-2 relevant emoji. Do NOT add #shorts (added automatically).
- "description": 1-2 sentence description, then a blank line, then 3-5 hashtags.
- "tags": array of 6-10 short lowercase search tags (no # symbol).

JSON only."""


def _extract_json(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            return json.loads(m.group(0))
        raise


def generate_copy(moment: str) -> dict:
    """Return {hook, title, description, tags} for a moment description."""
    try:
        from anthropic import Anthropic
    except ImportError as e:
        raise RuntimeError(
            "anthropic not installed. `pip install anthropic` and set "
            "ANTHROPIC_API_KEY in .env to use --ai."
        ) from e

    if not os.getenv("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY not set in environment/.env")

    client = Anthropic()
    msg = client.messages.create(
        model=MODEL,
        max_tokens=800,
        system=SYSTEM,
        messages=[{"role": "user", "content": PROMPT.format(moment=moment)}],
    )
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    data = _extract_json(text)

    # normalize / guard
    data.setdefault("hook", "")
    data.setdefault("title", moment[:90])
    data.setdefault("description", "")
    tags = data.get("tags") or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",") if t.strip()]
    data["tags"] = tags
    return data
