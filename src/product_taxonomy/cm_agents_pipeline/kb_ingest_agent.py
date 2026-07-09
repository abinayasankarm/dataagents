from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from ..config.config import KBIngestConfig, load_kb_ingest_config
from ..utils.logger import set_logger
from .monitoring import AgentMonitor
from .qdrant_retriever import QdrantKnowledgeBase
from .run_context import RunContext


LOGGER = set_logger("product_taxonomy.kb_ingest_agent", "logs/kb_ingest_agent.log")

_KB_INGEST_LOGGERS = (
    "product_taxonomy.kb_ingest_agent",
    "product_taxonomy.monitor",
)


class KBIngestAgent:
    def __init__(
        self,
        config: KBIngestConfig,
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
            run_name="kb_ingest",
            save_intermediates=False,
        )
        self.monitor = monitor or AgentMonitor(
            agent_name="kb_ingest_agent",
            metadata={
                "collection": config.qdrant.collection,
                "embedding_model": config.qdrant.embedding_model,
                "input_parquet": config.io.input_parquet,
                "output_dir": config.output_dir,
            },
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

    def _attach_run_logs(self) -> None:
        import logging

        loggers = [logging.getLogger(name) for name in _KB_INGEST_LOGGERS]
        self.run_context.attach_loggers(loggers)

    def run(self) -> Dict[str, Any]:
        io = self.config.io
        self.run_context.start()
        self._attach_run_logs()
        self.monitor.start_run(
            task="kb_ingest",
            metadata={
                "collection": self.config.qdrant.collection,
                "batch_size": io.batch_size,
                "output_dir": self.config.output_dir,
            },
            input={
                "input_parquet": io.input_parquet,
                "characteristic_col": io.characteristic_col,
                "value_col": io.value_col,
            },
        )
        try:
            with self.monitor.node_span(
                "load_records", input={"input_parquet": io.input_parquet}
            ) as load_span:
                records = self._load_records()
                try:
                    load_span.update(output={"rows": len(records)})
                except Exception:
                    pass

            with self.monitor.tool_span(
                "qdrant.index_from_parquet",
                args={
                    "parquet_path": io.input_parquet,
                    "characteristic_col": io.characteristic_col,
                    "value_col": io.value_col,
                    "description_col": io.description_col,
                    "batch_size": io.batch_size,
                },
            ) as tool_span:
                rows_written = self.kb.index_from_parquet(
                    parquet_path=io.input_parquet,
                    characteristic_col=io.characteristic_col,
                    value_col=io.value_col,
                    description_col=io.description_col,
                    batch_size=io.batch_size,
                )
                try:
                    tool_span.update(
                        output={"rows_written": int(rows_written), "ok": True}
                    )
                except Exception:
                    pass

            preview = self._build_preview(records)
            preview_path = str(self.run_context.write_json("preview.json", preview))

            result = {
                "rows_written": int(rows_written),
                "collection": self.config.qdrant.collection,
                "input_parquet": io.input_parquet,
                "output_dir": self.config.output_dir,
                "preview_path": preview_path,
                "preview": preview,
            }
            LOGGER.info(
                "kb_ingest complete collection=%s rows_written=%d preview=%d output_dir=%s",
                result["collection"],
                result["rows_written"],
                len(preview),
                self.config.output_dir,
            )
            self.run_context.write_summary(
                {
                    "collection": result["collection"],
                    "rows_written": result["rows_written"],
                    "input_parquet": io.input_parquet,
                    "batch_size": io.batch_size,
                    "preview_path": preview_path,
                    "preview_rows": len(preview),
                }
            )
            self.monitor.end_run(
                output={
                    "rows_written": result["rows_written"],
                    "collection": result["collection"],
                    "output_dir": self.config.output_dir,
                }
            )
            return result
        except Exception as exc:
            try:
                self.run_context.write_summary(
                    {
                        "collection": self.config.qdrant.collection,
                        "input_parquet": io.input_parquet,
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
    config = load_kb_ingest_config(path)
    return KBIngestAgent(config).run()


__all__ = ["KBIngestAgent", "run_from_yaml"]
