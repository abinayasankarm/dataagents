from __future__ import annotations

from jsonargparse import CLI

from .cm_agents_pipeline import DataAgent, KBIngestAgent, KBQueryAgent
from .cm_agents_product_retriever.cm_retriever import CMProductRetriever
from .config._safe_io import (
    ConfigSecurityError,
    resolve_input_file,
    resolve_output_path,
    safe_load_yaml,
)
from .config.config_data_agent import DataAgentConfig
from .config.config_fixed_pipeline import FixedPipelineConfig
from .config.config_kb_ingest_cli import KBIngestCLIConfig
from .config.config_kb_query_cli import KBQueryCLIConfig
from .config.config_retriever_cli import RetrieverCLIConfig
from .config.config_testing import TestingConfig
from .config.results import (
    DataAgentRunResult,
    FixedPipelineIndexResult,
    FixedPipelinePredictionResult,
    KBIngestRunResult,
    KBQueryRunResult,
    RetrieverRunResult,
    TestingResult,
)


class CLICommands:
    """CLI entry points. Every command takes exactly one YAML config path."""

    def main_process_testing(self, config_path: str) -> None:
        """Load a testing YAML config and echo its resolved settings."""
        config = TestingConfig.from_yaml(config_path)
        print(TestingResult.from_config(config).render())

    def run_retriever_pipeline(self, config_path: str) -> None:
        """Run the semantic product retriever using an all-in-one YAML config."""
        config = RetrieverCLIConfig.from_yaml(config_path)
        safe_load_yaml(config.retriever_config_path, label="retriever_config_path")
        input_parquet = resolve_input_file(
            config.io.input_parquet, label="io.input_parquet"
        )
        output_parquet = resolve_output_path(
            config.io.output_parquet, label="io.output_parquet"
        )

        retriever = CMProductRetriever(config_path=config.retriever_config_path)
        matches = retriever.retrieve_and_save_from_parquet(
            str(input_parquet),
            config.io.query_text,
            output_parquet_path=str(output_parquet) if output_parquet else None,
        )
        result = RetrieverRunResult.from_run(
            input_parquet=str(input_parquet),
            query_text=config.io.query_text,
            output_parquet=str(output_parquet) if output_parquet else None,
            matches=list(matches),
        )
        print(result.render())

    def build_multichar_pipeline(self, config_path: str) -> None:
        """Run the DataAgent pipeline (alias for run_data_agent, non-streaming)."""
        config = DataAgentConfig.from_yaml(config_path)
        resolve_input_file(config.source_path, label="source_path")
        resolve_output_path(config.sink_path, label="sink_path")

        agent = DataAgent(**config.to_agent_kwargs())
        state = agent.run()
        print(DataAgentRunResult.from_state(state).render())

    def run_data_agent(self, config_path: str) -> None:
        """Run the ReAct DataAgent. Set stream=true in the YAML for live output."""
        config = DataAgentConfig.from_yaml(config_path)
        resolve_input_file(config.source_path, label="source_path")
        resolve_output_path(config.sink_path, label="sink_path")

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

        print(DataAgentRunResult.from_state(state).render())

    def index_fixed_pipeline(self, config_path: str) -> None:
        """Populate the Qdrant knowledge base described in the YAML config."""
        config = FixedPipelineConfig.from_yaml(config_path)

        if not config.io.candidates_parquet:
            raise ConfigSecurityError("io.candidates_parquet is required for indexing")
        candidates = resolve_input_file(
            config.io.candidates_parquet, label="io.candidates_parquet"
        )
        if config.qdrant.path:
            resolve_output_path(config.qdrant.path, label="qdrant.path")

        pipeline = config.build_pipeline()
        written = pipeline.index_knowledge_base(
            parquet_path=str(candidates),
            characteristic_col=config.io.candidate_columns.characteristic,
            value_col=config.io.candidate_columns.value,
            description_col=config.io.candidate_columns.description,
        )
        print(
            FixedPipelineIndexResult.from_run(
                collection=config.qdrant.collection,
                embedding_model=config.qdrant.embedding_model,
                rows_written=written,
                source_parquet=str(candidates),
            ).render()
        )

    def run_kb_ingest(self, config_path: str) -> None:
        config = KBIngestCLIConfig.from_yaml(config_path)
        input_parquet = resolve_input_file(
            config.io.input_parquet, label="io.input_parquet"
        )
        if config.qdrant.path:
            resolve_output_path(config.qdrant.path, label="qdrant.path")

        result = KBIngestAgent(config).run()
        print(
            KBIngestRunResult.from_run(
                collection=result["collection"],
                rows_written=result["rows_written"],
                input_parquet=str(input_parquet),
                preview=result.get("preview"),
            ).render()
        )

    def run_kb_query(self, config_path: str) -> None:
        config = KBQueryCLIConfig.from_yaml(config_path)
        output_parquet = resolve_output_path(
            config.io.output_parquet, label="io.output_parquet"
        )
        if config.qdrant.path:
            resolve_output_path(config.qdrant.path, label="qdrant.path")

        result = KBQueryAgent(config).run()
        print(
            KBQueryRunResult.from_run(
                collection=result["collection"],
                query_text=result["query_text"],
                characteristic=result["characteristic"],
                top_k=result["top_k"],
                output_parquet=str(output_parquet) if output_parquet else None,
                matches=result["matches"],
            ).render()
        )

    def run_fixed_pipeline(self, config_path: str) -> None:
        """Predict characteristics using the two-component fixed pipeline."""
        config = FixedPipelineConfig.from_yaml(config_path)

        if not config.io.input_parquet:
            raise ConfigSecurityError("io.input_parquet is required for prediction")
        input_parquet = resolve_input_file(
            config.io.input_parquet, label="io.input_parquet"
        )
        output_parquet = resolve_output_path(
            config.io.output_parquet, label="io.output_parquet"
        )
        if config.qdrant.path:
            resolve_output_path(config.qdrant.path, label="qdrant.path")

        pipeline = config.build_pipeline()
        df = pipeline.predict_from_parquet(
            input_parquet=str(input_parquet),
            description_col=config.io.description_col,
            output_parquet=str(output_parquet) if output_parquet else None,
            prefix=config.io.prefix,
        )
        sample = df.iloc[0].to_dict() if len(df) else {}
        print(
            FixedPipelinePredictionResult.from_run(
                rows_processed=len(df),
                characteristics=config.pipeline.characteristics,
                top_k=config.pipeline.top_k,
                model_name=config.llm.model_name,
                output_parquet=str(output_parquet) if output_parquet else None,
                sample_row=sample,
            ).render()
        )


def main() -> None:
    CLI(CLICommands)


if __name__ == "__main__":
    main()


__all__ = ["CLICommands", "main"]
