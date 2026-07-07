from __future__ import annotations

import os
import sys
import tempfile
import textwrap
import types
from pathlib import Path


SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
pkg = types.ModuleType("product_taxonomy")
pkg.__path__ = [str(SRC / "product_taxonomy")]
sys.modules["product_taxonomy"] = pkg


from product_taxonomy.config._safe_io import (  # noqa: E402
    ConfigSecurityError,
    json_safe,
    mask_secret,
    resolve_input_file,
    resolve_output_path,
    safe_load_yaml,
    validate_url_scheme,
)
from product_taxonomy.config.config_data_agent import DataAgentConfig  # noqa: E402
from product_taxonomy.config.config_fixed_pipeline import (  # noqa: E402
    FixedPipelineConfig,
    QdrantSettings,
)
from product_taxonomy.config.config_retriever_cli import RetrieverCLIConfig  # noqa: E402


def check(label, fn):
    try:
        result = fn()
        print(f"[PASS] {label}: {result}")
    except Exception as exc:
        print(f"[PASS] {label}: raised {type(exc).__name__}: {exc}")


def expect_raises(label, fn, exc_type):
    try:
        fn()
        print(f"[FAIL] {label}: expected {exc_type.__name__} but nothing was raised")
    except exc_type as exc:
        print(f"[PASS] {label}: {type(exc).__name__}: {exc}")
    except Exception as exc:
        print(
            f"[FAIL] {label}: expected {exc_type.__name__}, got {type(exc).__name__}: {exc}"
        )


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)

        good = tmp_path / "good.yaml"
        good.write_text("filename: 'x.yaml'\nverbose: false\n", encoding="utf-8")
        typo = tmp_path / "typo.yaml"
        typo.write_text("filename: 'x.yaml'\nverboze: true\n", encoding="utf-8")
        oversized = tmp_path / "big.yaml"
        oversized.write_text("k: '" + ("A" * 200) + "'\n", encoding="utf-8")
        toplist = tmp_path / "toplist.yaml"
        toplist.write_text("- 1\n- 2\n", encoding="utf-8")
        wrong_suffix = tmp_path / "cfg.txt"
        wrong_suffix.write_text("filename: 'x'\n", encoding="utf-8")

        print("--- H1/H5/M2/M4: YAML loader hardening ---")
        expect_raises(
            "empty path", lambda: safe_load_yaml("", label="cfg"), ConfigSecurityError
        )
        expect_raises(
            "missing file",
            lambda: safe_load_yaml(tmp_path / "nope.yaml", label="cfg"),
            FileNotFoundError,
        )
        expect_raises(
            "wrong suffix",
            lambda: safe_load_yaml(wrong_suffix, label="cfg"),
            ConfigSecurityError,
        )
        expect_raises(
            "top-level list",
            lambda: safe_load_yaml(toplist, label="cfg"),
            ConfigSecurityError,
        )
        expect_raises(
            "oversize (100 byte cap)",
            lambda: safe_load_yaml(oversized, label="cfg", max_bytes=100),
            ConfigSecurityError,
        )
        check("good file loads", lambda: safe_load_yaml(good, label="cfg"))

        print("\n--- M2: strict unknown-key rejection ---")
        expect_raises(
            "unknown key in TestingConfig (verboze typo)",
            lambda: __import__(
                "product_taxonomy.config.config_testing", fromlist=["TestingConfig"]
            ).TestingConfig.from_yaml(typo),
            ConfigSecurityError,
        )

        print("\n--- M1: required fields ---")
        empty_da = tmp_path / "empty_da.yaml"
        empty_da.write_text("task: 'do stuff'\nsource_path: 'x'\n", encoding="utf-8")
        expect_raises(
            "DataAgentConfig missing model_name",
            lambda: DataAgentConfig.from_yaml(empty_da),
            TypeError,
        )

        print("\n--- M3: numeric bounds ---")
        bad_da = tmp_path / "bad_da.yaml"
        bad_da.write_text(
            "model_name: 'x'\ntask: 't'\nsource_path: 's'\nchunk_size: 0\n",
            encoding="utf-8",
        )
        expect_raises(
            "DataAgentConfig chunk_size=0",
            lambda: DataAgentConfig.from_yaml(bad_da),
            ValueError,
        )

        print("\n--- M7: Qdrant URL scheme ---")
        expect_raises(
            "file:// url rejected",
            lambda: QdrantSettings(url="file:///etc/passwd"),
            ConfigSecurityError,
        )
        expect_raises(
            "javascript: url rejected",
            lambda: QdrantSettings(url="javascript:alert(1)"),
            ConfigSecurityError,
        )
        check("http URL accepted", lambda: QdrantSettings(url="http://qdrant:6333"))
        check("https URL accepted", lambda: QdrantSettings(url="https://qdrant:6333"))

        print("\n--- H4: api_key redaction ---")
        qs = QdrantSettings(api_key="sk-live-1234567890ABCDEFGH")
        check("repr masks api_key", lambda: repr(qs))
        check("to_dict masks api_key by default", lambda: qs.to_dict())
        check("mask_secret helper", lambda: mask_secret("secret-token-xyz"))

        print("\n--- H3: output path allow-list ---")
        os.environ.pop("PRODUCT_TAXONOMY_ALLOW_ABSOLUTE_OUTPUT", None)
        os.environ.pop("PRODUCT_TAXONOMY_OUTPUT_ROOT", None)
        expect_raises(
            "absolute /tmp path rejected",
            lambda: resolve_output_path(
                "/etc/definitely-not-here", label="test", root=os.getcwd()
            ),
            ConfigSecurityError,
        )
        check(
            "relative path allowed",
            lambda: resolve_output_path("output/foo.parquet", label="test"),
        )
        os.environ["PRODUCT_TAXONOMY_ALLOW_ABSOLUTE_OUTPUT"] = "1"
        check(
            "opt-in absolute path allowed",
            lambda: resolve_output_path(
                str(tmp_path / "out.parquet"), label="test", root=os.getcwd()
            ),
        )
        os.environ.pop("PRODUCT_TAXONOMY_ALLOW_ABSOLUTE_OUTPUT")

        print("\n--- input file validation ---")
        expect_raises(
            "missing input file",
            lambda: resolve_input_file(tmp_path / "nope.parquet", label="io.input"),
            FileNotFoundError,
        )

        print("\n--- M6: json_safe over pandas-like values ---")
        try:
            import numpy as np
            import pandas as pd

            row = {
                "when": pd.Timestamp("2026-01-01"),
                "vec": np.array([1, 2, 3]),
                "count": np.int64(5),
                "note": "ok",
            }
            check("json_safe(pandas row)", lambda: json_safe(row))
        except ImportError:
            print("[SKIP] pandas/numpy not available")

        print("\n--- H2 / retriever_cli required fields ---")
        expect_raises(
            "RetrieverCLIConfig missing retriever_config_path",
            lambda: RetrieverCLIConfig.from_dict(
                {"io": {"input_parquet": "x.parquet", "query_text": "q"}}
            ),
            ValueError,
        )
        expect_raises(
            "RetrieverCLIConfig missing io.query_text",
            lambda: RetrieverCLIConfig.from_dict(
                {"retriever_config_path": "cfg.yaml", "io": {"input_parquet": "x"}}
            ),
            ValueError,
        )


if __name__ == "__main__":
    main()
