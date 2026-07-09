from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from ..config.config_kb_query_cli import KBQueryCLIConfig, load_kb_query_cli_config
from ..utils.logger import set_logger
from .qdrant_retriever import QdrantKnowledgeBase
from .schemas import Candidate


LOGGER = set_logger("product_taxonomy.kb_query_agent", "logs/kb_query_agent.log")


class KBQueryAgent:
    def __init__(self, config: KBQueryCLIConfig, kb: Optional[QdrantKnowledgeBase] = None) -> None:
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

    @staticmethod
    def _candidate_to_record(candidate: Candidate) -> Dict[str, Any]:
        metadata = dict(candidate.metadata or {})
        record: Dict[str, Any] = {
            **metadata,
            "characteristic": candidate.characteristic,
            "value": candidate.value,
            "description": candidate.description,
            "score": candidate.score,
        }
        return record

    def _shape_records(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if self.config.output_structure is None:
            return records
        return self.config.output_structure.apply_many(records)

    def _write_output(self, records: List[Dict[str, Any]]) -> Optional[str]:
        output = self.config.io.output_parquet
        if not output:
            return None
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(records).to_parquet(path, index=False)
        return str(path)

    def run(self) -> Dict[str, Any]:
        io = self.config.io
        candidates = self.kb.retrieve(
            query_text=io.query_text,
            characteristic=io.characteristic,
            top_k=io.top_k,
        )
        raw_matches = [self._candidate_to_record(c) for c in candidates]
        matches = self._shape_records(raw_matches)
        output_parquet = self._write_output(matches)
        result = {
            "query_text": io.query_text,
            "characteristic": io.characteristic,
            "top_k": io.top_k,
            "collection": self.config.qdrant.collection,
            "matches": matches,
            "output_parquet": output_parquet,
        }
        LOGGER.info(
            "kb_query complete collection=%s characteristic=%s top_k=%d matches=%d",
            result["collection"],
            result["characteristic"],
            result["top_k"],
            len(matches),
        )
        return result


def run_from_yaml(path: Path | str | None = None) -> Dict[str, Any]:
    config = load_kb_query_cli_config(path)
    return KBQueryAgent(config).run()


__all__ = ["KBQueryAgent", "run_from_yaml"]
