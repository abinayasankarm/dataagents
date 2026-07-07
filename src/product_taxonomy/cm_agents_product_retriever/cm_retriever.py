from pathlib import Path
from typing import Any, Dict, List

from ..config.config_cm_retriever_pipeline import (
    RetrieverConfig,
    load_retriever_config,
    retrieve_from_parquet,
    run_retriever_parquet_pipeline,
    retrieve_product_descriptions,
)


class CMProductRetriever:
    """Simple retriever for product descriptions using a YAML config."""

    def __init__(self, config_path: Path | str | None = None):
        self.config: RetrieverConfig = load_retriever_config(config_path)

    def retrieve(self, query_text: str, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Search an in-memory record list using the configured query and label columns."""
        return retrieve_product_descriptions(records, query_text, config=self.config)

    def retrieve_from_parquet(self, parquet_path: Path | str, query_text: str) -> List[Dict[str, Any]]:
        """Search data stored in a parquet file."""
        return retrieve_from_parquet(parquet_path, query_text, config=self.config)

    def retrieve_and_save_from_parquet(
        self,
        parquet_path: Path | str,
        query_text: str,
        output_parquet_path: Path | str | None = None,
    ) -> List[Dict[str, Any]]:
        """Search a parquet file and save the matched rows to an output parquet file."""
        return run_retriever_parquet_pipeline(
            parquet_path,
            query_text,
            output_parquet_path=output_parquet_path,
            config=self.config,
        )
