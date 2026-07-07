"""Fixed product-characteristic prediction pipeline.

Two independent components, glued together by :class:`FixedPipeline`:

::

    ┌──────────────────────────────────────────────────────────────┐
    │                         FixedPipeline                        │
    │                                                              │
    │  product_description ─┐                                      │
    │                        │  for each characteristic in cfg:    │
    │                        ▼                                      │
    │       ╔═══════════════════════════╗                          │
    │       ║ 1. QdrantKnowledgeBase     ║  ← Component A          │
    │       ║    (embeddings + search)   ║    (Qdrant-backed)      │
    │       ╚═══════════════════════════╝                          │
    │                        ▼ top-K candidates                    │
    │       ┌───────────────────────────┐                          │
    │       │  CandidateScrutinizer      │  ← dedupe / filter /    │
    │       │  (pure Python)             │    rerank               │
    │       └───────────────────────────┘                          │
    │                        ▼ shortlist                           │
    │       ╔═══════════════════════════╗                          │
    │       ║ 2. LLMCharacteristicPred.  ║  ← Component B          │
    │       ║    (context + JSON out)    ║    (no Qdrant)          │
    │       ╚═══════════════════════════╝                          │
    │                        ▼                                      │
    │                   Prediction                                 │
    │                                                              │
    └──────────────────────────────────────────────────────────────┘

The two components are decoupled so each can be swapped independently — e.g.
substitute the Qdrant store with any other vector DB, or replace the LLM
predictor with a rules engine — without touching the other half.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd

from ..utils.logger import set_logger
from .llm_predictor import LLMCharacteristicPredictor
from .qdrant_retriever import QdrantKnowledgeBase
from .schemas import Candidate, Prediction, PredictionSet
from .scrutinizer import CandidateScrutinizer, ScrutinizerConfig


LOGGER = set_logger("product_taxonomy.fixed_pipeline", "logs/fixed_pipeline.log")


class FixedPipeline:
    """Orchestrates: Qdrant retrieve -> scrutinize -> LLM predict.

    Parameters
    ----------
    knowledge_base:
        Configured :class:`QdrantKnowledgeBase`. Its collection must already be
        populated (call :meth:`index_knowledge_base` first) before predicting.
    predictor:
        Configured :class:`LLMCharacteristicPredictor` (Component B).
    characteristics:
        Ordered list of characteristics to predict for every product row.
    top_k:
        How many candidates the retriever should fetch before scrutinizing.
    scrutinizer:
        Optional pre-built scrutinizer. If ``None`` a default one is built
        from ``scrutinizer_config``.
    scrutinizer_config:
        Convenience: build the scrutinizer inline instead of injecting one.
    """

    def __init__(
        self,
        *,
        knowledge_base: QdrantKnowledgeBase,
        predictor: LLMCharacteristicPredictor,
        characteristics: List[str],
        top_k: int = 5,
        scrutinizer: Optional[CandidateScrutinizer] = None,
        scrutinizer_config: Optional[ScrutinizerConfig] = None,
    ) -> None:
        if not characteristics:
            raise ValueError("FixedPipeline requires at least one characteristic to predict.")

        self.knowledge_base = knowledge_base
        self.predictor = predictor
        self.characteristics = list(characteristics)
        self.top_k = top_k
        self.scrutinizer = scrutinizer or CandidateScrutinizer(scrutinizer_config)


    # One-shot indexing helper
    def index_knowledge_base(
        self,
        parquet_path: str | Path,
        characteristic_col: str,
        value_col: str,
        description_col: Optional[str] = None,
    ) -> int:
        """Populate the underlying Qdrant collection from a curated parquet file."""

        return self.knowledge_base.index_from_parquet(
            parquet_path,
            characteristic_col=characteristic_col,
            value_col=value_col,
            description_col=description_col,
        )

    # Per-row prediction
    def predict_row(self, product_description: str) -> PredictionSet:
        """Retrieve, scrutinize, and predict every characteristic for one product."""

        predictions: List[Prediction] = []
        for characteristic in self.characteristics:
            raw: List[Candidate] = self.knowledge_base.retrieve(
                query_text=product_description,
                characteristic=characteristic,
                top_k=self.top_k,
            )
            shortlist = self.scrutinizer.scrutinize(raw, product_description)
            prediction = self.predictor.predict(
                product_description=product_description,
                characteristic=characteristic,
                candidates=shortlist,
            )
            predictions.append(prediction)

        return PredictionSet(
            product_description=product_description,
            predictions=predictions,
        )

    # Batch entry points
    def predict_iter(
        self, product_descriptions: Iterable[str]
    ) -> Iterable[PredictionSet]:
        """Lazily yield a :class:`PredictionSet` per product description."""

        for description in product_descriptions:
            yield self.predict_row(str(description))

    def predict_dataframe(
        self,
        df: pd.DataFrame,
        description_col: str,
        prefix: str = "predicted_",
    ) -> pd.DataFrame:
        """Return a copy of ``df`` with predicted characteristic columns appended."""

        if description_col not in df.columns:
            raise KeyError(f"Column '{description_col}' not found in dataframe.")

        rows: List[Dict[str, Any]] = []
        for _, row in df.iterrows():
            description = str(row[description_col])
            pred_set = self.predict_row(description)
            merged: Dict[str, Any] = dict(row)
            merged.update(pred_set.as_row(prefix=prefix))
            rows.append(merged)

        result = pd.DataFrame(rows)
        LOGGER.info(
            "predicted %d rows across %d characteristics",
            len(result),
            len(self.characteristics),
        )
        return result

    def predict_from_parquet(
        self,
        input_parquet: str | Path,
        description_col: str,
        output_parquet: str | Path | None = None,
        prefix: str = "predicted_",
    ) -> pd.DataFrame:
        """Read a parquet file, predict every row, optionally write the output."""

        df = pd.read_parquet(input_parquet)
        result = self.predict_dataframe(df, description_col=description_col, prefix=prefix)

        if output_parquet is not None:
            out = Path(output_parquet)
            out.parent.mkdir(parents=True, exist_ok=True)
            result.to_parquet(out, index=False)
            LOGGER.info("wrote predictions rows=%d path=%s", len(result), out)

        return result


__all__ = ["FixedPipeline"]
