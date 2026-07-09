from __future__ import annotations

import sys
import types
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
sys.path.insert(0, str(SRC))

pkg = types.ModuleType("product_taxonomy")
pkg.__path__ = [str(SRC / "product_taxonomy")]
sys.modules["product_taxonomy"] = pkg


from product_taxonomy.config.config import (  # noqa: E402
    DEFAULT_CONFIG_DIR,
    DataAgentConfig,
    KBIngestConfig,
    KBQueryConfig,
)
from product_taxonomy.config.results import (  # noqa: E402
    DataAgentRunResult,
    KBIngestRunResult,
    KBQueryRunResult,
)


def _show(label: str, obj) -> None:
    print(f"\n### {label}")
    print(obj)


def main() -> None:
    da_cfg = DataAgentConfig.from_yaml(DEFAULT_CONFIG_DIR / "data_agent.yaml")
    _show("DataAgentConfig.from_yaml", da_cfg)
    _show("DataAgentConfig.output_root", da_cfg.output_root)
    _show("DataAgentConfig.to_agent_kwargs", da_cfg.to_agent_kwargs())

    fake_state = {
        "iteration": 12,
        "cursor": 1500,
        "total_rows": 1500,
        "stop_reason": "completed",
        "partial_results": [{"id": 1}, {"id": 2}],
        "sink_path": str(da_cfg.final_parquet),
    }
    _show(
        "DataAgentRunResult.render",
        DataAgentRunResult.from_state(fake_state, output_dir=da_cfg.output_dir).render(),
    )

    ki_cfg = KBIngestConfig.from_yaml(DEFAULT_CONFIG_DIR / "kb_ingest.yaml")
    _show("KBIngestConfig.from_yaml", ki_cfg)
    _show("KBIngestConfig.output_root", ki_cfg.output_root)
    _show(
        "KBIngestRunResult.render",
        KBIngestRunResult.from_run(
            collection=ki_cfg.qdrant.collection,
            rows_written=7,
            input_parquet=ki_cfg.io.input_parquet,
            output_dir=ki_cfg.output_dir,
            preview_path=str(ki_cfg.preview_json),
            preview=[{"id": "abc", "characteristic": "brand", "value": "Dove"}],
        ).render(),
    )

    kq_cfg = KBQueryConfig.from_yaml(DEFAULT_CONFIG_DIR / "kb_query.yaml")
    _show("KBQueryConfig.from_yaml", kq_cfg)
    _show("KBQueryConfig.output_root", kq_cfg.output_root)
    _show(
        "KBQueryRunResult.render",
        KBQueryRunResult.from_run(
            collection=kq_cfg.qdrant.collection,
            query_text=kq_cfg.io.query_text,
            characteristic=kq_cfg.io.characteristic,
            top_k=kq_cfg.io.top_k,
            output_dir=kq_cfg.output_dir,
            matches_parquet=str(kq_cfg.matches_parquet),
            matches=[
                {
                    "characteristic": "brand",
                    "value": "Dove",
                    "score": 0.87,
                    "description": "organic shampoo",
                }
            ],
        ).render(),
    )


if __name__ == "__main__":
    main()
