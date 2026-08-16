"""Append-only JSONL audit log for every MCP tool invocation.

Lightweight analogue of C16's tamper-evident audit trail: not cryptographically
sealed, but every tool call this server executes is recorded with its
arguments and timestamp so a session can be reconstructed after the fact.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

_LOG_PATH = Path(__file__).resolve().parent.parent / "logs" / "audit_log.jsonl"
_lock = threading.Lock()


def record(tool_name: str, arguments: dict, result_summary: str) -> None:
    _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tool": tool_name,
        "arguments": arguments,
        "result_summary": result_summary[:500],
    }
    with _lock:
        with _LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
