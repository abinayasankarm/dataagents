"""Shared Pydantic schemas for the fixed characteristic-prediction pipeline.

Two datatypes flow through the pipeline:

* :class:`Candidate` - a knowledge-base entry surfaced by the Qdrant retriever
  (and later filtered/reranked by the scrutinizer).
* :class:`Prediction` - the final LLM output for one (product, characteristic)
  pair. Multiple predictions are aggregated per product into ``PredictionSet``.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class Candidate(BaseModel):
    """A single knowledge-base row proposed as a possible characteristic value."""

    characteristic: str = Field(..., description="Name of the target characteristic, e.g. 'brand'.")
    value: str = Field(..., description="Canonical candidate value, e.g. 'Dove'.")
    description: str = Field(
        "",
        description="Free-text description or examples that were embedded for retrieval.",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Provenance / auxiliary fields (source row id, category path, ...).",
    )
    score: Optional[float] = Field(
        None,
        description="Similarity score returned by the vector store (populated by the retriever).",
    )

    @property
    def embed_text(self) -> str:
        """Text sent to the embedding model when indexing this candidate."""

        parts = [self.characteristic, self.value]
        if self.description:
            parts.append(self.description)
        return " | ".join(p for p in parts if p)


class Prediction(BaseModel):
    """LLM verdict for one characteristic on one product."""

    characteristic: str
    predicted_value: str = Field("", description="Empty when no candidate fits.")
    confidence: Optional[float] = Field(
        None, description="0.0-1.0 confidence reported by the LLM."
    )
    rationale: str = Field("", description="Short justification produced by the LLM.")
    considered_candidates: List[str] = Field(
        default_factory=list,
        description="Values that were shown to the LLM (post-scrutinize).",
    )


class PredictionSet(BaseModel):
    """All characteristic predictions for a single product row."""

    product_description: str
    predictions: List[Prediction] = Field(default_factory=list)

    def as_row(self, prefix: str = "predicted_") -> Dict[str, Any]:
        """Flatten to a single dict suitable for a DataFrame row."""

        out: Dict[str, Any] = {"product_description": self.product_description}
        for pred in self.predictions:
            out[f"{prefix}{pred.characteristic}"] = pred.predicted_value
            out[f"{prefix}{pred.characteristic}_confidence"] = pred.confidence
            out[f"{prefix}{pred.characteristic}_rationale"] = pred.rationale
        return out


__all__ = ["Candidate", "Prediction", "PrdictionSet"]
