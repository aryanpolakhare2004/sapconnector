"""Indexing and search over a local SAP source repo (ABAP / CDS / UI5 / CAP).

Semantic search uses Together AI embeddings when TOGETHER_API_KEY is set and
the embedding call succeeds; otherwise it transparently falls back to a
keyword-overlap search so the tool still works with no API key configured.
"""
from __future__ import annotations

import fnmatch
import math
import os
import re
from dataclasses import dataclass
from pathlib import Path

# Imported eagerly at module load time (before any event loop/threads are
# running) rather than lazily inside semantic_search(). together's heavy
# C-extension dependencies (pyarrow/numpy) can deadlock on Python's import
# lock if their first import happens concurrently with FastMCP's async
# machinery later on.
from together import Together

_SOURCE_EXTENSIONS = {
    ".abap", ".asddls", ".xml", ".js", ".ts", ".json", ".cds", ".hdbcds",
}
_MAX_FILE_BYTES = 200_000


def _repo_root() -> Path:
    raw = os.environ.get("SAP_REPO_PATH", "data/sample_repo")
    path = Path(raw)
    if not path.is_absolute():
        path = Path(__file__).resolve().parent.parent / path
    return path.resolve()


def _resolve_within_repo(rel_path: str) -> Path:
    root = _repo_root()
    candidate = (root / rel_path).resolve()
    if root not in candidate.parents and candidate != root:
        raise ValueError(f"Path '{rel_path}' escapes the indexed repo root.")
    return candidate


@dataclass
class Chunk:
    path: str
    text: str


def _iter_source_files() -> list[Path]:
    root = _repo_root()
    if not root.exists():
        return []
    files = []
    for p in root.rglob("*"):
        if p.is_file() and p.suffix.lower() in _SOURCE_EXTENSIONS:
            try:
                if p.stat().st_size <= _MAX_FILE_BYTES:
                    files.append(p)
            except OSError:
                continue
    return files


def list_repo_files(pattern: str = "*") -> list[str]:
    root = _repo_root()
    files = _iter_source_files()
    rel = [str(p.relative_to(root)).replace("\\", "/") for p in files]
    if pattern and pattern != "*":
        rel = [r for r in rel if fnmatch.fnmatch(r, pattern) or fnmatch.fnmatch(Path(r).name, pattern)]
    return sorted(rel)


def read_source_file(rel_path: str) -> str:
    full_path = _resolve_within_repo(rel_path)
    if not full_path.exists() or not full_path.is_file():
        raise FileNotFoundError(f"'{rel_path}' was not found under the indexed repo.")
    return full_path.read_text(encoding="utf-8", errors="replace")


def _build_chunks() -> list[Chunk]:
    root = _repo_root()
    chunks: list[Chunk] = []
    for p in _iter_source_files():
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = str(p.relative_to(root)).replace("\\", "/")
        chunks.append(Chunk(path=rel, text=text))
    return chunks


_WORD_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{2,}")


def _keyword_score(query: str, text: str) -> float:
    q_words = set(w.lower() for w in _WORD_RE.findall(query))
    if not q_words:
        return 0.0
    t_words = _WORD_RE.findall(text)
    t_lower = [w.lower() for w in t_words]
    hits = sum(t_lower.count(w) for w in q_words)
    return hits / math.sqrt(len(t_words) + 1)


def keyword_search(query: str, top_k: int = 5) -> list[dict]:
    chunks = _build_chunks()
    scored = [(c, _keyword_score(query, c.text)) for c in chunks]
    scored = [(c, s) for c, s in scored if s > 0]
    scored.sort(key=lambda x: x[1], reverse=True)
    return [
        {"path": c.path, "score": round(s, 4), "snippet": c.text[:800]}
        for c, s in scored[:top_k]
    ]


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def semantic_search(query: str, top_k: int = 5) -> tuple[list[dict], str]:
    """Returns (results, method) where method is 'semantic' or 'keyword'."""
    api_key = os.environ.get("TOGETHER_API_KEY")
    if not api_key:
        return keyword_search(query, top_k), "keyword"

    try:
        client = Together(api_key=api_key, timeout=20)
        embed_model = os.environ.get("TOGETHER_EMBED_MODEL", "intfloat/multilingual-e5-large-instruct")

        chunks = _build_chunks()
        if not chunks:
            return [], "semantic"

        texts = [c.text[:4000] for c in chunks]
        doc_response = client.embeddings.create(model=embed_model, input=texts)
        doc_vectors = [d.embedding for d in doc_response.data]

        query_response = client.embeddings.create(model=embed_model, input=[query])
        query_vector = query_response.data[0].embedding

        scored = [
            (chunks[i], _cosine(query_vector, doc_vectors[i]))
            for i in range(len(chunks))
        ]
        scored.sort(key=lambda x: x[1], reverse=True)
        results = [
            {"path": c.path, "score": round(s, 4), "snippet": c.text[:800]}
            for c, s in scored[:top_k]
        ]
        return results, "semantic"
    except Exception:
        return keyword_search(query, top_k), "keyword (semantic search failed)"
