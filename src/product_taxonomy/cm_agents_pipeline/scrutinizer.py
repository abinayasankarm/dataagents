"""Scrutinize retrieved candidates before sending them to the LLM.

The scrutinizer sits between the Qdrant retriever and the LLM predictor. It
tightens the candidate list to keep the LLM's context focused and cheap:

1. **Dedupe** on case-folded value (keeps the highest-scoring copy).
2. **Score filter** - drop entries below ``min_score`` (when the retriever
   populated a score).
3. **Rerank + trim** - stable-sort by score descending, then cap at
   ``max_candidates``.
4. **Optional query-term reinforcement** - lightly boost candidates whose
   value or description share tokens with the product description. This is a
   cheap way to compensate for lossy embeddings without another network call.

The class is pure Python and has no external dependencies, which makes the
pipeline easy to unit test.
"""

from __future__ import annotations

import re
from typing import List

from pydantic import BaseModel, Field

from .schemas import Candidate


_TOKEN_RE = re.compile(r"\w+")


def _tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall((text or "").lower()))


class ScrutinizerConfig(BaseModel):
    """Tunable knobs for the scrutinizer step."""

    min_score: float = Field(
        0.0,
        description="Drop candidates with score below this threshold (0 disables the filter).",
    )
    max_candidates: int = Field(
        5, ge=1, description="Maximum number of candidates surfaced to the LLM."
    )
    dedupe: bool = Field(True, description="Fold duplicate values (case-insensitive).")
    query_boost: float = Field(
        0.05,
        ge=0.0,
        description="Per-shared-token bonus added to the effective ranking score.",
    )


class CandidateScrutinizer:
    """Trim, dedupe, and lightly rerank a raw candidate list."""

    def __init__(self, config: ScrutinizerConfig | None = None) -> None:
        self.config = config or ScrutinizerConfig()

    def scrutinize(self, candidates: List[Candidate], query_text: str) -> List[Candidate]:
        if not candidates:
            return []

        cfg = self.config
        query_tokens = _tokens(query_text)

        working: List[Candidate] = []
        for cand in candidates:
            base = cand.score if cand.score is not None else 0.0
            if cfg.min_score and base < cfg.min_score:
                continue

            if cfg.query_boost:
                overlap = len(query_tokens & _tokens(f"{cand.value} {cand.description}"))
                effective = base + cfg.query_boost * overlap
            else:
                effective = base

            working.append(cand.model_copy(update={"score": effective}))

        if cfg.dedupe:
            best: dict[str, Candidate] = {}
            for cand in working:
                key = cand.value.strip().lower()
                if key not in best or (cand.score or 0.0) > (best[key].score or 0.0):
                    best[key] = cand
            working = list(best.values())

        working.sort(key=lambda c: c.score if c.score is not None else 0.0, reverse=True)
        return working[: cfg.max_candidates]


__all__ = ["CandidateScrutinizer", "ScrutinizerConfig"]
