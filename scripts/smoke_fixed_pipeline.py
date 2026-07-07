"""Local smoke test for FixedPipeline components.

Bypasses the ``product_taxonomy.__init__`` chain so we can exercise the new
retriever + scrutinizer without depending on the pre-existing root_validator
bug in the unrelated retriever config module.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path


SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

# Stub the parent package to skip its __init__ (which pulls in the buggy retriever).
pkg = types.ModuleType("product_taxonomy")
pkg.__path__ = [str(SRC / "product_taxonomy")]
sys.modules["product_taxonomy"] = pkg


from product_taxonomy.cm_agents_pipeline import qdrant_retriever as QR  # noqa: E402
from product_taxonomy.cm_agents_pipeline import schemas as S  # noqa: E402
from product_taxonomy.cm_agents_pipeline import scrutinizer as SC  # noqa: E402


def stub_embedder(_name: str):
    """Deterministic 4-dim bag-of-chars embedder for offline smoke tests."""

    def _embed(texts):
        vecs = []
        for text in texts:
            counts = [0.0, 0.0, 0.0, 0.0]
            for ch in text.lower():
                counts[ord(ch) % 4] += 1.0
            vecs.append(counts)
        return vecs

    return _embed


def main() -> None:
    kb = QR.QdrantKnowledgeBase(
        collection="smoke_ci",
        embedding_model="stub",
        vector_size=4,
        path=":memory:",
        embedder_factory=stub_embedder,
    )
    kb.ensure_collection()

    candidates = [
        S.Candidate(characteristic="brand", value="Dove", description="mild personal care brand"),
        S.Candidate(characteristic="brand", value="Pantene", description="hair repair and volume brand"),
        S.Candidate(characteristic="brand", value="Suave", description="budget hair care brand"),
        S.Candidate(characteristic="fragrance", value="rose", description="sweet floral scent"),
        S.Candidate(characteristic="fragrance", value="tea tree", description="herbal cooling scent"),
    ]
    written = kb.index_candidates(candidates)
    print(f"indexed rows: {written}")

    scrutinizer = SC.CandidateScrutinizer(
        SC.ScrutinizerConfig(max_candidates=3, dedupe=True, query_boost=0.1)
    )

    for query, characteristic in [
        ("gentle dove shampoo for daily use", "brand"),
        ("rose scented perfume", "fragrance"),
    ]:
        raw = kb.retrieve(query, characteristic=characteristic, top_k=5)
        shortlist = scrutinizer.scrutinize(raw, query)
        print()
        print(f"query = {query!r}   characteristic = {characteristic}")
        print("  raw hits    :", [(h.value, round(h.score, 3)) for h in raw])
        print("  scrutinized :", [(h.value, round(h.score, 3)) for h in shortlist])


if __name__ == "__main__":
    main()
