from __future__ import annotations

from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel, Field

from .config_cm_retriever_pipeline import RetrieverConfig


DEFAULT_PIPELINE_CONFIG = Path(__file__).resolve().parent / "retriever_pipeline.yaml"


class CMAgentsPipelineConfig(BaseModel):
    retriever: RetrieverConfig
    output_parquet_path: Optional[Path] = Field(
        None,
        description="Optional parquet path to write the output results.",
    )
    top_k: int = Field(
        3,
        description="Number of top label characteristics to return per product.",
    )
    label_prefix: str = Field(
        "predicted_",
        description="Prefix for label columns in the output data.",
    )
    query_prefix: str = Field(
        "query_",
        description="Prefix for query columns in the output data.",
    )
    max_results: int = Field(
        1,
        description="Maximum number of rows to include in the output.",
    )


def load_pipeline_config(path: Path | str | None = None) -> CMAgentsPipelineConfig:
    """Load the pipeline configuration from the retriever YAML file."""
    config_path = Path(path or DEFAULT_PIPELINE_CONFIG)
    if not config_path.exists():
        raise FileNotFoundError(f"Pipeline config not found: {config_path.resolve()}")

    with config_path.open("r", encoding="utf-8") as handle:
        raw_config = yaml.safe_load(handle) or {}

    retriever_config = RetrieverConfig(**raw_config)

    return CMAgentsPipelineConfig(
        retriever=retriever_config,
        output_parquet_path=Path(raw_config["output_parquet_path"]) if raw_config.get("output_parquet_path") else None,
        top_k=retriever_config.top_k,
        label_prefix=retriever_config.label_prefix,
        query_prefix=retriever_config.query_prefix,
        max_results=retriever_config.max_results,
    )
