"""MCP server exposing read-only SAP tools: code search, file read, and
Clean ABAP / Clean Core guideline lookup, plus an optional read-only live
SAP OData query. No write or deploy tool exists in this server.

Run directly for local testing: `python -m mcp_server.server`
Normally it is spawned as a subprocess by backend/mcp_client.py over stdio.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import anyio.to_thread
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv()

from mcp_server import audit_log, guidelines, repo_index, sap_connector, web_search  # noqa: E402

mcp = FastMCP("sap-connector")


@mcp.tool()
def search_sap_code(query: str, top_k: int = 5) -> dict:
    """Search the indexed local SAP repo (ABAP/CDS/UI5/CAP) for code relevant
    to a natural-language query. Uses semantic search when Together AI
    embeddings are available, otherwise falls back to keyword search.
    Read-only - never modifies any file."""
    results, method = repo_index.semantic_search(query, top_k)
    payload = {"method": method, "results": results}
    audit_log.record("search_sap_code", {"query": query, "top_k": top_k}, f"{len(results)} results via {method}")
    return payload


@mcp.tool()
def read_source_file(path: str) -> dict:
    """Read the full contents of one file from the indexed SAP repo, given
    a path relative to the repo root (see list_repo_files). Read-only."""
    try:
        content = repo_index.read_source_file(path)
        audit_log.record("read_source_file", {"path": path}, f"{len(content)} chars read")
        return {"path": path, "content": content}
    except (FileNotFoundError, ValueError) as exc:
        audit_log.record("read_source_file", {"path": path}, f"error: {exc}")
        return {"path": path, "error": str(exc)}


@mcp.tool()
def list_repo_files(pattern: str = "*") -> dict:
    """List files in the indexed SAP repo, optionally filtered by a glob
    pattern (e.g. '*.abap', '*SalesOrder*'). Read-only."""
    files = repo_index.list_repo_files(pattern)
    audit_log.record("list_repo_files", {"pattern": pattern}, f"{len(files)} files")
    return {"pattern": pattern, "files": files}


@mcp.tool()
def lookup_clean_abap_rule(topic: str) -> dict:
    """Look up Clean ABAP coding-style guidance or Clean Core extensibility
    guidance for a topic (e.g. 'naming', 'error_handling', 'internal_tables',
    'clean_core'). Call list_repo_files or search_sap_code first if unsure
    which topic applies, or pass any free-text term to fuzzy-match."""
    result = guidelines.lookup(topic)
    audit_log.record("lookup_clean_abap_rule", {"topic": topic}, f"found={result.get('found')}")
    return result


@mcp.tool()
async def sap_read_only_query(entity_set: str, filter_expr: str = "") -> dict:
    """Run a READ-ONLY OData GET query against a live SAP system (ECC or
    S/4HANA), if one has been configured via SAP_ODATA_BASE_URL. This tool
    has no write, update, or delete capability - it only ever issues HTTP
    GET requests. Returns a 'not configured' message if no system is set up."""
    result = await anyio.to_thread.run_sync(sap_connector.read_only_query, entity_set, filter_expr or None)
    audit_log.record(
        "sap_read_only_query",
        {"entity_set": entity_set, "filter_expr": filter_expr},
        "configured" if result.get("configured") else "not configured",
    )
    return result


@mcp.tool()
async def search_web(query: str) -> dict:
    """Search the live internet and fetch pages - the default tool for general
    SAP questions (modules, transactions, product behavior, best practices,
    news, official docs). Bias the query toward SAP's own domains (e.g. add
    'site:help.sap.com' or 'site:community.sap.com' or just include 'SAP')
    when the question is about official docs or terminology. Only available
    if GROQ_API_KEY is configured; returns a 'not configured' message
    otherwise. This tool reaches the open internet, unlike the repo/guideline
    tools - always say so when you cite it, and prefer official SAP domains
    over third-party sources when both are available. Read-only."""
    result = await anyio.to_thread.run_sync(web_search.search_web, query)
    audit_log.record(
        "search_web",
        {"query": query},
        "configured" if result.get("configured") else "not configured",
    )
    return result


if __name__ == "__main__":
    mcp.run(transport="stdio")
