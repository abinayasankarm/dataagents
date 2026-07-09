from __future__ import annotations

from jsonargparse import CLI

from .cm_agents_pipeline import DataAgent, KBIngestAgent, KBQueryAgent
from .config._safe_io import resolve_input_file, resolve_output_path
from .config.config import (
    DataAgentConfig,
    KBIngestConfig,
    KBQueryConfig,
)
from .config.results import (
    DataAgentRunResult,
    KBIngestRunResult,
    KBQueryRunResult,
)


class CLICommands:
    def run_data_agent(self, config_path: str) -> None:
        config = DataAgentConfig.from_yaml(config_path)
        resolve_input_file(config.source_path, label="source_path")
        resolve_output_path(config.output_dir, label="output_dir")

        agent = DataAgent(**config.to_agent_kwargs())

        if config.stream:
            last_delta: dict = {}
            for node, delta in agent.stream():
                print(f"[{node}] {delta}")
                if isinstance(delta, dict):
                    last_delta = {**last_delta, **delta}
            state = last_delta
        else:
            state = agent.run()

        print(
            DataAgentRunResult.from_state(
                state, output_dir=config.output_dir
            ).render()
        )

    def run_kb_ingest(self, config_path: str) -> None:
        config = KBIngestConfig.from_yaml(config_path)
        input_parquet = resolve_input_file(
            config.io.input_parquet, label="io.input_parquet"
        )
        resolve_output_path(config.output_dir, label="output_dir")
        if config.qdrant.path:
            resolve_output_path(config.qdrant.path, label="qdrant.path")

        result = KBIngestAgent(config).run()
        print(
            KBIngestRunResult.from_run(
                collection=result["collection"],
                rows_written=result["rows_written"],
                input_parquet=str(input_parquet),
                output_dir=result["output_dir"],
                preview_path=result.get("preview_path"),
                preview=result.get("preview"),
            ).render()
        )

    def run_kb_query(self, config_path: str) -> None:
        config = KBQueryConfig.from_yaml(config_path)
        resolve_output_path(config.output_dir, label="output_dir")
        if config.qdrant.path:
            resolve_output_path(config.qdrant.path, label="qdrant.path")

        result = KBQueryAgent(config).run()
        print(
            KBQueryRunResult.from_run(
                collection=result["collection"],
                query_text=result["query_text"],
                characteristic=result["characteristic"],
                top_k=result["top_k"],
                output_dir=result["output_dir"],
                matches_parquet=result.get("matches_parquet"),
                matches=result["matches"],
            ).render()
        )


def main() -> None:
    CLI(CLICommands)


if __name__ == "__main__":
    main()


__all__ = ["CLICommands", "main"]
