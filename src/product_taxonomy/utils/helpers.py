"""Helper utilities for product taxonomy processing and data operations."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List

import pandas as pd


# ---------------------------------------------------------------------------
# Data Loading & Processing Helpers
# ---------------------------------------------------------------------------


def load_chunk(source_path: str, cursor: int, chunk_size: int) -> List[Dict[str, Any]]:
    """Load a bounded slice of records starting at cursor.

    Supports parquet, csv, and jsonl transparently. For very large parquet files
    consider swapping this out for a streaming ``pyarrow.ParquetFile`` reader.

    Parameters
    ----------
    source_path : str
        Path to the source file (parquet/csv/jsonl)
    cursor : int
        Starting row index
    chunk_size : int
        Number of rows to load

    Returns
    -------
    List[Dict[str, Any]]
        List of records (dictionaries)

    Raises
    ------
    FileNotFoundError
        If source file doesn't exist
    ValueError
        If file format is not supported
    """
    path = Path(source_path)
    if not path.exists():
        raise FileNotFoundError(f"Source not found: {path.resolve()}")

    suffix = path.suffix.lower()
    if suffix == ".parquet":
        df = pd.read_parquet(path)
    elif suffix == ".csv":
        df = pd.read_csv(path)
    elif suffix in {".jsonl", ".ndjson"}:
        df = pd.read_json(path, lines=True)
    else:
        raise ValueError(f"Unsupported source format: {suffix}")

    slice_df = df.iloc[cursor : cursor + chunk_size]
    return slice_df.to_dict(orient="records")


def count_rows(source_path: str) -> int:
    """Count total rows in a source file.

    Parameters
    ----------
    source_path : str
        Path to the source file (parquet/csv/jsonl)

    Returns
    -------
    int
        Total number of rows in the file

    Raises
    ------
    ValueError
        If file format is not supported
    """
    path = Path(source_path)
    suffix = path.suffix.lower()

    if suffix == ".parquet":
        return int(len(pd.read_parquet(path)))
    if suffix == ".csv":
        return int(sum(1 for _ in path.open("r", encoding="utf-8")) - 1)
    if suffix in {".jsonl", ".ndjson"}:
        return int(sum(1 for _ in path.open("r", encoding="utf-8")))

    raise ValueError(f"Unsupported source format: {suffix}")


# ---------------------------------------------------------------------------
# LLM Factory & Model Helpers
# ---------------------------------------------------------------------------


def create_default_llm_factory(model_name: str) -> Callable[[str], str]:
    """Create a default LLM factory using langchain.

    Returns a callable ``(prompt) -> raw_json_string`` backed by the project LLM.
    Uses ``langchain.chat_models.init_chat_model`` when available so that the
    template works across providers (OpenAI, Anthropic, Bedrock, ...).

    Parameters
    ----------
    model_name : str
        LangChain-compatible model identifier
        (e.g. "gpt-4o-mini", "anthropic:claude-3-5-sonnet-latest")

    Returns
    -------
    Callable[[str], str]
        Function that takes a prompt and returns the LLM response as string

    Raises
    ------
    RuntimeError
        If langchain is not installed
    """
    try:
        from langchain.chat_models import init_chat_model
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "langchain is required for the default LLM factory. Install it or "
            "pass a custom llm_factory to DataAgent."
        ) from exc

    model = init_chat_model(model_name)

    def _call(prompt: str) -> str:
        response = model.invoke(prompt)
        content = getattr(response, "content", response)
        if isinstance(content, list):
            content = "".join(
                part.get("text", "") if isinstance(part, dict) else str(part)
                for part in content
            )
        return str(content)

    return _call


# ---------------------------------------------------------------------------
# Data Preprocessing Helpers
# ---------------------------------------------------------------------------


class Preprocess:
    """Helper class for data preprocessing operations."""

    def __init__(self):
        pass

    @staticmethod
    def normalize_text(text: str, lowercase: bool = True, trim: bool = True) -> str:
        """Normalize text by optionally converting to lowercase and trimming whitespace.

        Parameters
        ----------
        text : str
            Text to normalize
        lowercase : bool, optional
            Whether to convert to lowercase, by default True
        trim : bool, optional
            Whether to trim whitespace, by default True

        Returns
        -------
        str
            Normalized text
        """
        if not isinstance(text, str):
            return str(text) if text is not None else ""

        result = text
        if trim:
            result = result.strip()
        if lowercase:
            result = result.lower()
        return result

    @staticmethod
    def handle_null_values(
        value: Any, default: Any = None, placeholder: str = "N/A"
    ) -> Any:
        """Handle null or empty values in data.

        Parameters
        ----------
        value : Any
            The value to check
        default : Any, optional
            Default value if null, by default None
        placeholder : str, optional
            Placeholder string for null values, by default "N/A"

        Returns
        -------
        Any
            Either the original value, default, or placeholder
        """
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return default if default is not None else placeholder
        return value

    @staticmethod
    def sanitize_dataframe(df: pd.DataFrame, columns: List[str] = None) -> pd.DataFrame:
        """Sanitize a dataframe by handling missing values and type conversions.

        Parameters
        ----------
        df : pd.DataFrame
            Input dataframe
        columns : List[str], optional
            Specific columns to sanitize, by default None (all columns)

        Returns
        -------
        pd.DataFrame
            Sanitized dataframe
        """
        result_df = df.copy()
        cols_to_process = columns if columns else result_df.columns

        for col in cols_to_process:
            if col not in result_df.columns:
                continue
            # Handle null values
            result_df[col] = result_df[col].fillna("")
            # Convert to string and trim
            if result_df[col].dtype == "object":
                result_df[col] = result_df[col].apply(
                    lambda x: Preprocess.normalize_text(str(x)) if x else ""
                )

        return result_df


__all__ = [
    "load_chunk",
    "count_rows",
    "create_default_llm_factory",
    "Preprocess",
]
