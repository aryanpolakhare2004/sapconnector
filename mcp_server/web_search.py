"""Optional live web search, via Groq's tool-using "compound" model.

This is the one tool in this server that reaches the open internet rather
than the local indexed repo - kept separate and clearly labeled so the
assistant (and the audit log) can distinguish "grounded in your code" from
"grounded in a live web search". Inactive unless GROQ_API_KEY is set.

The `groq` SDK is imported eagerly at module load time, not lazily inside
a function: doing a heavy third-party import for the first time from
inside FastMCP's async tool-call handling can deadlock on Python's import
lock (see repo_index.py for the same lesson learned with `together`).
"""
from __future__ import annotations

import os

from groq import Groq

_TIMEOUT_SECONDS = 30


def is_configured() -> bool:
    return bool(os.environ.get("GROQ_API_KEY"))


def search_web(query: str) -> dict:
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        return {
            "configured": False,
            "message": (
                "Web search is not configured. Set GROQ_API_KEY to enable "
                "live internet search via Groq's compound model."
            ),
        }

    model = os.environ.get("GROQ_MODEL", "groq/compound-mini")
    client = Groq(api_key=api_key, timeout=_TIMEOUT_SECONDS)

    try:
        completion = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": query}],
            temperature=0.3,
            max_completion_tokens=1024,
            stream=False,
            compound_custom={"tools": {"enabled_tools": ["web_search", "visit_website"]}},
        )
    except Exception as exc:
        return {"configured": True, "error": str(exc)}

    message = completion.choices[0].message
    result = {"configured": True, "answer": message.content or ""}

    executed_tools = getattr(message, "executed_tools", None)
    if executed_tools:
        sources = []
        for t in executed_tools:
            output = getattr(t, "output", None) or ""
            sources.append({
                "tool": getattr(t, "type", None),
                "arguments": getattr(t, "arguments", None),
                "output_excerpt": output[:1000],
            })
        result["sources"] = sources

    return result
