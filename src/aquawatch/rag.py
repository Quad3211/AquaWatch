"""Local TF-IDF retrieval over allowlisted project docs (no cloud vector DB).

Chunks are built once per process and reused. Answers must still be grounded:
the LLM only sees retrieved text plus on-screen context — never invent metrics.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from aquawatch import config

# Docs the chat may quote. Skip research_notes/, reports/, secrets, pitch.
ALLOWLIST: tuple[str, ...] = (
    "docs/INDEX.md",
    "docs/AI_IN_AQUAWATCH.md",
    "docs/MODEL_CARD.md",
    "docs/ARCHITECTURE.md",
    "docs/DATASETS.md",
    "docs/EVALUATION.md",
    "docs/THRESHOLDS.md",
    "docs/FORECAST.md",
    "docs/APP_UI.md",
    "docs/INDUSTRY.md",
    "docs/AquaWatch_Research_and_Sources.md",
    "docs/BATTLEDIM.md",
    "docs/LEAKDB.md",
    "docs/HALIFAX.md",
    "docs/DMA_SIZING.md",
    "docs/DATA_PLATFORM.md",
    "docs/API.md",
    "docs/REAL_DATA.md",
    "docs/PILOT_RUNBOOK.md",
    "docs/DEMO_SCRIPT.md",
    "README.md",
    "data/simulated/DATASHEET.md",
    "data/AquaWatch_Data_Notes.md",
)

MAX_CHUNK_CHARS = 800
DEFAULT_TOP_K = 5


@dataclass(frozen=True)
class Chunk:
    source: str
    text: str


def _split_markdown(text: str) -> list[str]:
    """Split on headings; then hard-wrap long pieces to MAX_CHUNK_CHARS."""
    parts: list[str] = []
    buf: list[str] = []
    for line in text.splitlines():
        if line.startswith("#") and buf:
            parts.append("\n".join(buf).strip())
            buf = [line]
        else:
            buf.append(line)
    if buf:
        parts.append("\n".join(buf).strip())
    out: list[str] = []
    for part in parts:
        if not part:
            continue
        if len(part) <= MAX_CHUNK_CHARS:
            out.append(part)
            continue
        start = 0
        while start < len(part):
            out.append(part[start : start + MAX_CHUNK_CHARS].strip())
            start += MAX_CHUNK_CHARS
    return [p for p in out if p]


def load_chunks(root: Path | None = None) -> list[Chunk]:
    """Read allowlisted files from the project root into chunks."""
    root = root or Path(config.PROJECT_ROOT)
    chunks: list[Chunk] = []
    for rel in ALLOWLIST:
        path = root / rel
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for piece in _split_markdown(raw):
            chunks.append(Chunk(source=rel, text=piece))
    return chunks


@dataclass
class DocIndex:
    chunks: list[Chunk]
    vectorizer: TfidfVectorizer
    matrix: object  # scipy sparse

    def retrieve(self, query: str, top_k: int = DEFAULT_TOP_K) -> list[Chunk]:
        if not self.chunks or not query.strip():
            return []
        q = self.vectorizer.transform([query.strip()])
        scores = cosine_similarity(q, self.matrix).ravel()
        order = scores.argsort()[::-1]
        picked: list[Chunk] = []
        for i in order:
            if scores[i] <= 0:
                break
            picked.append(self.chunks[int(i)])
            if len(picked) >= top_k:
                break
        return picked


def build_index(chunks: list[Chunk] | None = None) -> DocIndex | None:
    chunks = chunks if chunks is not None else load_chunks()
    if not chunks:
        return None
    texts = [c.text for c in chunks]
    vectorizer = TfidfVectorizer(stop_words="english", max_df=0.95, min_df=1)
    matrix = vectorizer.fit_transform(texts)
    return DocIndex(chunks=chunks, vectorizer=vectorizer, matrix=matrix)


@lru_cache(maxsize=1)
def default_index() -> DocIndex | None:
    """Process-wide index of allowlisted docs."""
    return build_index()


def format_chunks_for_prompt(chunks: list[Chunk]) -> str:
    """Numbered sources for the LLM system/user context."""
    if not chunks:
        return "(No project documents retrieved for this question.)"
    blocks: list[str] = []
    for i, chunk in enumerate(chunks, start=1):
        blocks.append(f"[{i}] Source: {chunk.source}\n{chunk.text}")
    return "\n\n".join(blocks)


def retrieve_for_query(query: str, top_k: int = DEFAULT_TOP_K) -> list[Chunk]:
    """Retrieve top chunks for a query using the cached index."""
    index = default_index()
    if index is None:
        return []
    return index.retrieve(query, top_k=top_k)


__all__ = [
    "ALLOWLIST",
    "Chunk",
    "DocIndex",
    "build_index",
    "default_index",
    "format_chunks_for_prompt",
    "load_chunks",
    "retrieve_for_query",
]
