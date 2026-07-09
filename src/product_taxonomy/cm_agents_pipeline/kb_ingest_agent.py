from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from ..config.config_kb_ingest_cli import KBIngestCLIConfig, load_kb_ingest_cli_config
from ..utils.logger import set_logger
from .qdrant_retriever import QdrantKnowledgeBase


LOGGER = set_logger("product_taxonomy.kb_ingest_agent", "logs/kb_ingest_agent.log")


class KBIngestAgent:
    def __init__(self, config: KBIngestCLIConfig, kb: Optional[QdrantKnowledgeBase] = None) -> None:
        self.config = config
        self.kb = kb or QdrantKnowledgeBase(
            collection=config.qdrant.collection,
            embedding_model=config.qdrant.embedding_model,
            vector_size=config.qdrant.vector_size,
            url=config.qdrant.url,
            api_key=config.qdrant.api_key,
            path=config.qdrant.path,
            distance=config.qdrant.distance,
        )

    def _load_records(self) -> List[Dict[str, Any]]:
        path = Path(self.config.io.input_parquet)
        if not path.exists():
            raise FileNotFoundError(f"kb_ingest input parquet not found: {path.resolve()}")
        df = pd.read_parquet(path)
        return df.to_dict(orient="records")

    def _stable_id(self, characteristic: str, value: str) -> str:
        namespace = uuid.UUID("00000000-0000-0000-0000-000000000001")
        return str(uuid.uuid5(namespace, f"{characteristic}::{value}"))

    def _build_preview(self, records: List[Dict[str, Any]], limit: int = 5) -> List[Dict[str, Any]]:
        io = self.config.io
        preview: List[Dict[str, Any]] = []
        for record in records[:limit]:
            characteristic = str(record.get(io.characteristic_col, ""))
            value = str(record.get(io.value_col, ""))
            description = (
                str(record.get(io.description_col, "")) if io.description_col else ""
            )
            enriched = {
                **record,
                "id": self._stable_id(characteristic, value),
                "characteristic": characteristic,
                "value": value,
                "description": description,
            }
            if self.config.output_structure is not None:
                preview.append(self.config.output_structure.apply(enriched))
            else:
                preview.append(enriched)
        return preview

    def run(self) -> Dict[str, Any]:
        io = self.config.io
        records = self._load_records()
        rows_written = self.kb.index_from_parquet(
            parquet_path=io.input_parquet,
            characteristic_col=io.characteristic_col,
            value_col=io.value_col,
            description_col=io.description_col,
        )
        preview = self._build_preview(records)
        result = {
            "rows_written": int(rows_written),
            "collection": self.config.qdrant.collection,
            "input_parquet": io.input_parquet,
            "preview": preview,
        }
        LOGGER.info(
            "kb_ingest complete collection=%s rows_written=%d preview=%d",
            result["collection"],
            result["rows_written"],
            len(preview),
        )
        return result


def run_from_yaml(path: Path | str | None = None) -> Dict[str, Any]:
    config = load_kb_ingest_cli_config(path)
    return KBIngestAgent(config).run()


__all__ = ["KBIngestAgent", "run_from_yaml"]
