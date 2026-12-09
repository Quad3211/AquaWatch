"""Local TF-IDF RAG over allowlisted docs."""

from __future__ import annotations

from pathlib import Path

from aquawatch import rag


def test_allowlist_skips_research_and_pitch():
    joined = " ".join(rag.ALLOWLIST).lower()
    assert "research_notes" not in joined
    assert "pitch" not in joined
    assert "reports/" not in joined
    assert "docs/AI_IN_AQUAWATCH.md" in rag.ALLOWLIST
    assert "docs/INDEX.md" in rag.ALLOWLIST
    assert "docs/DATASETS.md" in rag.ALLOWLIST
    assert "docs/EVALUATION.md" in rag.ALLOWLIST
    assert "docs/INDUSTRY.md" in rag.ALLOWLIST
    assert "docs/BATTLEDIM.md" in rag.ALLOWLIST
    assert "docs/LEAKDB.md" in rag.ALLOWLIST
    assert "docs/HALIFAX.md" in rag.ALLOWLIST


def test_split_markdown_breaks_on_headings_and_length():
    text = "# One\n" + ("a" * 50) + "\n## Two\n" + ("b" * (rag.MAX_CHUNK_CHARS + 20))
    parts = rag._split_markdown(text)
    assert any(p.startswith("# One") for p in parts)
    assert any(p.startswith("## Two") or "b" in p for p in parts)
    assert all(len(p) <= rag.MAX_CHUNK_CHARS for p in parts)


def test_retrieve_hits_ai_writeup_for_known_query(tmp_path: Path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "AI_IN_AQUAWATCH.md").write_text(
        "# AI\nAsk AquaWatch uses Grok and local RAG over project docs.\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text("# Readme\nSimulator only.\n", encoding="utf-8")
    for rel in rag.ALLOWLIST:
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(f"# {rel}\nplaceholder\n", encoding="utf-8")

    chunks = rag.load_chunks(tmp_path)
    index = rag.build_index(chunks)
    assert index is not None
    hits = index.retrieve("How does Ask AquaWatch Grok RAG work?", top_k=3)
    assert hits
    assert any("AI_IN_AQUAWATCH" in h.source for h in hits)
    formatted = rag.format_chunks_for_prompt(hits)
    assert "Source:" in formatted and "Grok" in formatted


def test_format_chunks_empty():
    assert "No project documents" in rag.format_chunks_for_prompt([])
