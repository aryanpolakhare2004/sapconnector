"""Lookup over the curated Clean ABAP / Clean Core guideline data."""
from __future__ import annotations

import json
from pathlib import Path

_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "clean_abap_guidelines.json"

_cache: dict | None = None


def _load() -> dict:
    global _cache
    if _cache is None:
        with _DATA_PATH.open("r", encoding="utf-8") as f:
            _cache = json.load(f)
    return _cache


def list_topics() -> list[str]:
    data = _load()
    return ["clean_core"] + sorted(data["topics"].keys())


def lookup(topic: str) -> dict:
    data = _load()
    key = topic.strip().lower().replace(" ", "_").replace("-", "_")

    if key in ("clean_core", "cleancore", "clean core"):
        entry = data["clean_core"]
        return {
            "found": True,
            "topic": "clean_core",
            "title": entry["title"],
            "source": entry["source"],
            "rules": entry["rules"],
        }

    if key in data["topics"]:
        entry = data["topics"][key]
        return {
            "found": True,
            "topic": key,
            "title": entry["title"],
            "source": data["source_note"],
            "rules": entry["rules"],
        }

    # fuzzy fallback: substring match against topic keys/titles
    matches = [
        k for k, v in data["topics"].items()
        if key in k or key in v["title"].lower()
    ]
    if matches:
        entry = data["topics"][matches[0]]
        return {
            "found": True,
            "topic": matches[0],
            "title": entry["title"],
            "source": data["source_note"],
            "rules": entry["rules"],
            "note": f"No exact match for '{topic}'; showing closest topic '{matches[0]}'.",
        }

    return {
        "found": False,
        "topic": topic,
        "available_topics": list_topics(),
    }
