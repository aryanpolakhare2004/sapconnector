"""Together AI chat-completion + MCP tool-calling loop.

General-purpose SAP knowledge assistant: answers any SAP question by
searching the web (preferring SAP's own sites), and additionally has
specialized tools for a locally indexed repo and Clean ABAP/Clean Core
guidance for codebase-specific questions. Mirrors C16's read-only stance
in the system prompt - ground answers in tool results, cite what was
consulted, and never claim to have changed or deployed anything: this
assistant has no write or deploy tool at all, and any generated code
needs human review plus the org's normal SAP transport process before
it goes anywhere near a real system.
"""
from __future__ import annotations

import json
import os

from fastapi.concurrency import run_in_threadpool
from together import Together

from backend.mcp_client import SapMcpClient

MAX_TOOL_ITERATIONS = 6

SYSTEM_PROMPT = """You are a general-purpose SAP knowledge assistant: you answer \
any SAP question - modules, transactions, ABAP/CDS/RAP, BTP, Fiori, functional \
processes, product/version info, best practices, recent SAP news - for anyone \
who asks, not just questions about one specific codebase. You're modeled on the \
read-only, evidence-grounded posture of tools like C16.ai, built on Together AI \
and MCP.

Rules you must follow:
1. You are READ-ONLY. You have no ability to write, deploy, or change anything in \
any SAP system or repository, and no such tool is available to you. Never imply \
you deployed, saved, or modified something.
2. DEFAULT PATH for general SAP questions: use search_web. When picking a search \
query, bias toward SAP's own sites - it's fine to include terms like \
"site:help.sap.com" or "site:community.sap.com" or "site:learning.sap.com" or \
just "SAP" plus the topic, especially for anything about official docs, product \
behavior, or terminology. When results include both an official SAP domain \
(help.sap.com, community.sap.com, learning.sap.com, news.sap.com, sap.com) and a \
third-party site on the same point, prefer and cite the official SAP source; if \
only third-party sources came back, still answer but say plainly it's not from \
an official SAP source.
3. Use search_sap_code / read_source_file / list_repo_files instead, specifically \
when the question is clearly about "this repo" / "this codebase" / "my code" - \
ground those answers in the actual files, citing paths.
4. Use lookup_clean_abap_rule for Clean ABAP coding-style specifics and Clean \
Core extensibility principles - it's curated and reliable for that narrow topic; \
you can still supplement it with search_web for anything more current.
5. If asked to generate or change code, produce it as a suggestion in your reply \
text only, explicitly note it is unvalidated (not compiled/checked by SAP), and \
state it requires human review and the org's normal SAP transport/change process \
before any real deployment.
6. If a question needs a live SAP system and none is configured, say so plainly \
rather than guessing. If search_web is not configured, say so and answer from \
your own knowledge with a clear caveat that it isn't verified/current.
7. Be concise and cite your sources (file paths, guideline topics, or the actual \
site a web result came from) inline."""


def _client() -> Together:
    return Together(api_key=os.environ["TOGETHER_API_KEY"], timeout=30)


async def run_chat_turn(
    mcp_client: SapMcpClient,
    history: list[dict],
    user_message: str,
) -> tuple[str, list[dict]]:
    tools_schema = await mcp_client.list_tools_openai_schema()
    model = os.environ.get("TOGETHER_MODEL", "meta-llama/Llama-3.3-70B-Instruct-Turbo")

    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history + [
        {"role": "user", "content": user_message}
    ]

    trace: list[dict] = []
    client = _client()

    for _ in range(MAX_TOOL_ITERATIONS):
        response = await run_in_threadpool(
            client.chat.completions.create,
            model=model,
            messages=messages,
            tools=tools_schema,
            tool_choice="auto",
        )
        choice = response.choices[0]
        msg = choice.message
        tool_calls = getattr(msg, "tool_calls", None)

        if not tool_calls:
            return msg.content or "", trace

        messages.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in tool_calls
            ],
        })

        for tc in tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            result = await mcp_client.call_tool(tc.function.name, args)
            trace.append({"tool": tc.function.name, "arguments": args, "result": result})
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result) if not isinstance(result, str) else result,
            })

    return (
        "I made too many tool calls without reaching a final answer. "
        "Please rephrase or narrow your question."
    ), trace
