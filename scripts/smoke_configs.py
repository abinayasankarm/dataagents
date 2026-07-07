from __future__ import annotations

import sys
import types
from pathlib import Path


SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

pkg = types.ModuleType("product_taxonomy")
pkg.__path__ = [str(SRC / "product_taxonomy")]
sys.modules["product_taxonomy"] = pkg


from product_taxonomy.config.config_data_agent import DataAgentConfig  # noqa: E402
from product_taxonomy.config.config_fixed_pipeline import FixedPipelineConfig  # noqa: E402
from product_taxonomy.config.config_retriever_cli import RetrieverCLIConfig  # noqa: E402
from product_taxonomy.config.config_testing import TestingConfig  # noqa: E402
from product_taxonomy.config.results import (  # noqa: E402
    DataAgentRunResult,
    FixedPipelineIndexResult,
    FixedPipelinePredictionResult,
    RetrieverRunResult,
    TestingResult,
)


CONFIG_DIR = SRC / "product_taxonomy" / "config"


def check(label: str, obj) -> None:
    print(f"\n### {label}")
    print(obj)


def main() -> None:
    testing_cfg = TestingConfig.from_yaml(CONFIG_DIR / "testing.yaml")
    check("TestingConfig.from_yaml", testing_cfg)
    check("TestingResult.render", TestingResult.from_config(testing_cfg).render())

    da_cfg = DataAgentConfig.from_yaml(CONFIG_DIR / "data_agent.yaml")
    check("DataAgentConfig.from_yaml", da_cfg)
    check("DataAgentConfig.to_agent_kwargs", da_cfg.to_agent_kwargs())

    fake_state = {
        "iteration": 12,
        "cursor": 1500,
        "total_rows": 1500,
        "stop_reason": "completed",
        "partial_results": [{"id": 1}, {"id": 2}],
        "sink_path": "data/out.parquet",
    }
    check("DataAgentRunResult.render", DataAgentRunResult.from_state(fake_state).render())

    fp_cfg = FixedPipelineConfig.from_yaml(CONFIG_DIR / "fixed_pipeline.yaml")
    check("FixedPipelineConfig.from_yaml", fp_cfg)
    check(
        "FixedPipelineIndexResult.render",
        FixedPipelineIndexResult.from_run(
            collection=fp_cfg.qdrant.collection,
            embedding_model=fp_cfg.qdrant.embedding_model,
            rows_written=42,
            source_parquet=fp_cfg.io.candidates_parquet or "",
        ).render(),
    )
    check(
        "FixedPipelinePredictionResult.render",
        FixedPipelinePredictionResult.from_run(
            rows_processed=200,
            characteristics=fp_cfg.pipeline.characteristics,
            top_k=fp_cfg.pipeline.top_k,
            model_name=fp_cfg.llm.model_name,
            output_parquet=fp_cfg.io.output_parquet,
            sample_row={"product_title": "Dove shampoo", "predicted_brand": "Dove"},
        ).render(),
    )

    ret_cfg = RetrieverCLIConfig.from_yaml(CONFIG_DIR / "retriever_cli.yaml")
    check("RetrieverCLIConfig.from_yaml", ret_cfg)
    check(
        "RetrieverRunResult.render",
        RetrieverRunResult.from_run(
            input_parquet=ret_cfg.io.input_parquet,
            query_text=ret_cfg.io.query_text,
            output_parquet=ret_cfg.io.output_parquet,
            matches=[{"query_text": "organic shampoo", "score": 0.9}],
        ).render(),
    )


if __name__ == "__main__":
    main()
