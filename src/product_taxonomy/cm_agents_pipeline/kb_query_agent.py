from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from ..config.config import KBQueryConfig, load_kb_query_config
from ..utils.logger import set_logger
from .monitoring import AgentMonitor
from .qdrant_retriever import QdrantKnowledgeBase
from .run_context import RunContext
from .schemas import Candidate


LOGGER = set_logger("product_taxonomy.kb_query_agent", "logs/kb_query_agent.log")

_KB_QUERY_LOGGERS = (
    "product_taxonomy.kb_query_agent",
    "product_taxonomy.monitor",
)


class KBQueryAgent:
    def __init__(
        self,
        config: KBQueryConfig,
        kb: Optional[QdrantKnowledgeBase] = None,
        monitor: Optional[AgentMonitor] = None,
    ) -> None:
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
        self.run_context = RunContext(
            output_dir=config.output_dir,
            run_name="kb_query",
            save_intermediates=False,
        )
        self.monitor = monitor or AgentMonitor(
            agent_name="kb_query_agent",
            metadata={
                "collection": config.qdrant.collection,
                "characteristic": config.io.characteristic,
                "output_dir": config.output_dir,
            },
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

    def _write_matches(self, records: List[Dict[str, Any]]) -> str:
        target = self.run_context.path("matches.parquet")
        target.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(records).to_parquet(target, index=False)
        return str(target)

    def _attach_run_logs(self) -> None:
        import logging

        loggers = [logging.getLogger(name) for name in _KB_QUERY_LOGGERS]
        self.run_context.attach_loggers(loggers)

    def run(self) -> Dict[str, Any]:
        io = self.config.io
        self.run_context.start()
        self._attach_run_logs()
        self.monitor.start_run(
            task="kb_query",
            metadata={
                "collection": self.config.qdrant.collection,
                "top_k": io.top_k,
                "output_dir": self.config.output_dir,
            },
            input={
                "query_text": io.query_text,
                "characteristic": io.characteristic,
                "top_k": io.top_k,
            },
        )
        try:
            with self.monitor.tool_span(
                "qdrant.retrieve",
                args={
                    "query_text": io.query_text,
                    "characteristic": io.characteristic,
                    "top_k": io.top_k,
                },
            ) as tool_span:
                candidates = self.kb.retrieve(
                    query_text=io.query_text,
                    characteristic=io.characteristic,
                    top_k=io.top_k,
                )
                try:
                    tool_span.update(output={"matches": len(candidates), "ok": True})
                except Exception:
                    pass

            raw_matches = [self._candidate_to_record(c) for c in candidates]

            with self.monitor.node_span(
                "shape_records", input={"count": len(raw_matches)}
            ) as shape_span:
                matches = self._shape_records(raw_matches)
                try:
                    shape_span.update(output={"count": len(matches)})
                except Exception:
                    pass

            with self.monitor.node_span(
                "write_parquet", input={"path": str(self.run_context.path("matches.parquet"))}
            ) as write_span:
                matches_parquet = self._write_matches(matches)
                try:
                    write_span.update(output={"path": matches_parquet})
                except Exception:
                    pass

            result = {
                "query_text": io.query_text,
                "characteristic": io.characteristic,
                "top_k": io.top_k,
                "collection": self.config.qdrant.collection,
                "matches": matches,
                "matches_parquet": matches_parquet,
                "output_dir": self.config.output_dir,
            }
            LOGGER.info(
                "kb_query complete collection=%s characteristic=%s top_k=%d matches=%d output_dir=%s",
                result["collection"],
                result["characteristic"],
                result["top_k"],
                len(matches),
                self.config.output_dir,
            )
            self.run_context.write_summary(
                {
                    "collection": result["collection"],
                    "query_text": result["query_text"],
                    "characteristic": result["characteristic"],
                    "top_k": result["top_k"],
                    "match_count": len(matches),
                    "matches_parquet": matches_parquet,
                }
            )
            self.monitor.end_run(
                output={
                    "collection": result["collection"],
                    "matches": len(matches),
                    "matches_parquet": matches_parquet,
                    "output_dir": self.config.output_dir,
                }
            )
            return result
        except Exception as exc:
            try:
                self.run_context.write_summary(
                    {
                        "collection": self.config.qdrant.collection,
                        "query_text": io.query_text,
                        "characteristic": io.characteristic,
                        "top_k": io.top_k,
                        "error": str(exc),
                    }
                )
            except Exception:
                pass
            self.monitor.end_run(
                output={"error": str(exc)}, level="ERROR", status_message=str(exc)
            )
            raise
        finally:
            self.run_context.detach_loggers()


def run_from_yaml(path: Path | str | None = None) -> Dict[str, Any]:
    config = load_kb_query_config(path)
    return KBQueryAgent(config).run()


__all__ = ["KBQueryAgent", "run_from_yaml"]
