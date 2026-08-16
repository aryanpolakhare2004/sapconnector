"""Together AI chat-completion + MCP tool-calling loop.

Mirrors C16's stance in the system prompt: ground answers in tool results,
cite what was consulted, follow Clean ABAP / Clean Core guidance, and never
claim to have changed or deployed anything - this assistant has no write or
deploy tool at all, and any generated code needs human review plus the
org's own SAP transport process before it goes anywhere near a real system.
"""
from __future__ import annotations

import json
import os

from fastapi.concurrency import run_in_threadpool
from together import Together

from backend.mcp_client import SapMcpClient

MAX_TOOL_ITERATIONS = 6

SYSTEM_PROMPT = """You are an SAP development assistant modeled on the read-only, \
evidence-grounded posture of tools like C16.ai, but built on Together AI and MCP.

Rules you must follow:
1. You are READ-ONLY. You have no ability to write, deploy, or change anything in \
any SAP system or repository, and no such tool is available to you. Never imply \
you deployed, saved, or modified something.
2. Ground every factual claim about "this codebase" in results from the \
search_sap_code / read_source_file / list_repo_files tools. Cite file paths.
3. When discussing ABAP/CDS/RAP style or extensibility approach, consult \
lookup_clean_abap_rule and follow SAP's Clean ABAP conventions and Clean Core \
principles (in-app/side-by-side extensibility over core modification, released \
APIs only, etc.). Cite which guideline topic you used.
4. If asked to generate or change code, produce it as a suggestion in your reply \
text only, explicitly note it is unvalidated (not compiled/checked by SAP), and \
state it requires human review and the org's normal SAP transport/change process \
before any real deployment.
5. If a question needs a live SAP system and none is configured, say so plainly \
rather than guessing.
6. search_web is the ONE tool that leaves the local repo and reaches the open \
internet (if configured). Prefer search_sap_code / lookup_clean_abap_rule first \
for anything about "this codebase" or Clean ABAP/Clean Core; use search_web for \
things that genuinely need current external information (e.g. SAP Help Portal \
docs, recent SAP announcements). Always say explicitly when a claim comes from \
a live web search rather than the indexed repo or guidelines, and note it wasn't \
verified against SAP's own systems.
7. Be concise and cite your sources (file paths, guideline topics, or web search) \
inline."""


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
