from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
import re
import yaml
from pydantic import BaseModel, Field, root_validator


DEFAULT_RETRIEVER_CONFIG = Path(__file__).resolve().parent / "retriever_pipeline.yaml"


def _normalize_text(text: str) -> str:
    return " ".join(re.findall(r"\w+", str(text).lower()))


def _text_similarity(source: str, target: str) -> float:
    source_tokens = set(_normalize_text(source).split())
    target_tokens = set(_normalize_text(target).split())

    if not source_tokens or not target_tokens:
        return 0.0

    intersection = source_tokens.intersection(target_tokens)
    union = source_tokens.union(target_tokens)
    return len(intersection) / len(union)


class RetrieverConfig(BaseModel):
    query_path: List[str] = Field(
        default_factory=list,
        description="Columns that contribute to the query text for each product.",
    )
    query_description_columns: List[str] = Field(
        default_factory=list,
        description="Additional or alias columns that contribute to query text.",
    )
    label_path: List[str] = Field(
        default_factory=list,
        description="Columns that contribute to the label output for each product.",
    )
    label_description_columns: List[str] = Field(
        default_factory=list,
        description="Additional or alias columns that contribute to label output.",
    )
    query_space: List[str] = Field(
        default_factory=list,
        alias="query_space",
        description="Legacy alias for query_path.",
    )
    label_space: List[str] = Field(
        default_factory=list,
        alias="label_space",
        description="Legacy alias for label_path.",
    )
    top_k: int = Field(
        3,
        description="Number of top label characteristics to select for each query.",
    )
    label_prefix: str = Field(
        "predicted_",
        description="Prefix for the predicted label output columns.",
    )
    query_prefix: str = Field(
        "query_",
        description="Prefix for query field copies in the output.",
    )
    output_parquet_path: Path | None = Field(
        None,
        description="Optional path where matched results will be written as parquet.",
    )
    max_results: int = Field(
        1,
        description="Maximum number of matched product rows to return.",
    )

    @root_validator(pre=True)
    def normalize_aliases(cls, values):
        if not values.get("query_path") and values.get("query_description_columns"):
            values["query_path"] = values["query_description_columns"]
        if not values.get("query_description_columns") and values.get("query_path"):
            values["query_description_columns"] = values["query_path"]

        if not values.get("query_path") and values.get("query_space"):
            values["query_path"] = values["query_space"]
        if not values.get("query_description_columns") and values.get("query_space"):
            values["query_description_columns"] = values["query_space"]

        if not values.get("label_path") and values.get("label_description_columns"):
            values["label_path"] = values["label_description_columns"]
        if not values.get("label_description_columns") and values.get("label_path"):
            values["label_description_columns"] = values["label_path"]

        if not values.get("label_path") and values.get("label_space"):
            values["label_path"] = values["label_space"]
        if not values.get("label_description_columns") and values.get("label_space"):
            values["label_description_columns"] = values["label_space"]

        return values

    @root_validator
    def validate_config(cls, values):
        if not values.get("query_path"):
            raise ValueError("Retriever config must define query_path or query_description_columns.")
        if not values.get("label_path"):
            raise ValueError("Retriever config must define label_path or label_description_columns.")
        return values

    def get_query_columns(self) -> List[str]:
        return list(dict.fromkeys(self.query_path + self.query_description_columns))

    def get_label_columns(self) -> List[str]:
        return list(dict.fromkeys(self.label_path + self.label_description_columns))

def load_retriever_config(path: Path | str | None = None) -> RetrieverConfig:
    """Load retriever config from a YAML file."""
    config_path = Path(path or DEFAULT_RETRIEVER_CONFIG)
    if not config_path.exists():
        raise FileNotFoundError(f"Retriever config not found: {config_path.resolve()}")

    with config_path.open("r", encoding="utf-8") as handle:
        raw_config = yaml.safe_load(handle) or {}

    return RetrieverConfig(**raw_config)


def _build_combined_text(record: Dict[str, Any], paths: List[str]) -> str:
    values = [str(record.get(path, "")).strip() for path in paths]
    return " ".join(value for value in values if value)


def _build_combined_labels(record: Dict[str, Any], paths: List[str]) -> str:
    values = [str(record.get(path, "")).strip() for path in paths]
    return " > ".join(value for value in values if value)


def _build_query_fields(record: Dict[str, Any], paths: List[str], prefix: str) -> Dict[str, Any]:
    return {f"{prefix}{path}": record.get(path) for path in paths}


def _build_predicted_label_fields(record: Dict[str, Any], paths: List[str], prefix: str) -> Dict[str, Any]:
    return {f"{prefix}{path}": record.get(path) for path in paths}


def _build_top_k_label_matches(
    record: Dict[str, Any],
    query_text: str,
    label_columns: List[str],
    top_k: int,
) -> List[Dict[str, Any]]:
    scored = []
    for label in label_columns:
        label_value = str(record.get(label, "")).strip()
        score = _text_similarity(query_text, label_value)
        scored.append({"label_column": label, "label_value": label_value, "score": score})

    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:top_k]


def _load_records_from_parquet(parquet_path: Path | str) -> List[Dict[str, Any]]:
    parquet_path = Path(parquet_path)
    if not parquet_path.exists():
        raise FileNotFoundError(f"Parquet file not found: {parquet_path.resolve()}")

    df = pd.read_parquet(parquet_path)
    return df.to_dict(orient="records")


def save_matches_to_parquet(matches: List[Dict[str, Any]], output_path: Path | str) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(matches).to_parquet(output_path, index=False)
    return output_path


def retrieve_product_descriptions(
    records: List[Dict[str, Any]],
    query_text: str,
    config: RetrieverConfig | None = None,
    config_path: Path | str | None = None,
) -> List[Dict[str, Any]]:
    """Search records using query and label columns defined in YAML."""
    config = config or load_retriever_config(config_path)
    query_columns = config.get_query_columns()
    label_columns = config.get_label_columns()

    normalized_query = query_text.strip().lower()
    matches: List[Dict[str, Any]] = []

    for record in records:
        combined_text = _build_combined_text(record, query_columns)
        if not combined_text:
            continue

        if normalized_query in combined_text.lower():
            top_k_matches = _build_top_k_label_matches(
                record,
                combined_text,
                label_columns,
                config.top_k,
            )

            match: Dict[str, Any] = {
                "query_text": query_text,
                "matched_text": combined_text,
                "labels": _build_combined_labels(record, label_columns),
                "top_k_label_matches": " > ".join(
                    f"{item['label_column']}:{item['label_value']}"
                    for item in top_k_matches
                ),
                "top_k_scores": [item["score"] for item in top_k_matches],
            }
            match.update(_build_query_fields(record, query_columns, config.query_prefix))
            match.update(_build_predicted_label_fields(record, label_columns, config.label_prefix))
            match.update({label: record.get(label) for label in label_columns})
            match.update({
                f"similarity_{item['label_column']}": item["score"]
                for item in top_k_matches
            })

            matches.append(match)
            if len(matches) >= config.max_results:
                break

    return matches


def retrieve_from_parquet(
    parquet_path: Path | str,
    query_text: str,
    config: RetrieverConfig | None = None,
    config_path: Path | str | None = None,
) -> List[Dict[str, Any]]:
    """Load parquet data and search using the retriever config."""
    config = config or load_retriever_config(config_path)
    records = _load_records_from_parquet(parquet_path)
    return retrieve_product_descriptions(records, query_text, config=config)


def run_retriever_parquet_pipeline(
    parquet_path: Path | str,
    query_text: str,
    output_parquet_path: Path | str | None = None,
    config: RetrieverConfig | None = None,
    config_path: Path | str | None = None,
) -> List[Dict[str, Any]]:
    """Run retrieval on parquet input and optionally write results to parquet."""
    config = config or load_retriever_config(config_path)
    output_parquet_path = Path(output_parquet_path or config.output_parquet_path) if (output_parquet_path or config.output_parquet_path) else None
    matches = retrieve_from_parquet(parquet_path, query_text, config=config)
    if output_parquet_path:
        save_matches_to_parquet(matches, output_parquet_path)
    return matches
