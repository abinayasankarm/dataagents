from __future__ import annotations

import os
from dataclasses import fields
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Tuple
from urllib.parse import urlparse

import yaml


class ConfigSecurityError(ValueError):
    """Raised when a config path or value fails security validation."""


DEFAULT_MAX_YAML_BYTES = 1 * 1024 * 1024
_YAML_SUFFIXES = (".yaml", ".yml")
_ALLOWED_URL_SCHEMES = {"http", "https", "grpc", "grpcs"}
_TRUTHY = {"1", "true", "yes", "on"}


def safe_load_yaml(
    path: Path | str | None,
    *,
    label: str = "config",
    max_bytes: int = DEFAULT_MAX_YAML_BYTES,
    allowed_suffixes: Iterable[str] = _YAML_SUFFIXES,
    allow_symlink: bool = False,
    root: Path | str | None = None,
) -> Dict[str, Any]:
    if path is None or str(path).strip() == "":
        raise ConfigSecurityError(f"{label} path is empty")

    candidate = Path(str(path))
    if root is not None:
        base = Path(root).resolve(strict=False)
        resolved = candidate.resolve(strict=False)
        try:
            resolved.relative_to(base)
        except ValueError as exc:
            raise ConfigSecurityError(
                f"{label} {candidate} escapes allowed root {base}"
            ) from exc
    else:
        resolved = candidate.resolve(strict=False)

    if not allow_symlink and candidate.is_symlink():
        raise ConfigSecurityError(
            f"{label} is a symlink; refusing to follow: {candidate}"
        )

    if not resolved.exists():
        raise FileNotFoundError(f"{label} not found: {candidate}")
    if not resolved.is_file():
        raise ConfigSecurityError(f"{label} is not a regular file: {candidate}")

    suffix = resolved.suffix.lower()
    allowed = {s.lower() for s in allowed_suffixes}
    if suffix not in allowed:
        raise ConfigSecurityError(
            f"{label} must have one of {tuple(sorted(allowed))} suffixes, got {suffix or '(none)'}"
        )

    size = resolved.stat().st_size
    if size > max_bytes:
        raise ConfigSecurityError(
            f"{label} is {size} bytes; refusing to load files larger than {max_bytes}"
        )

    with resolved.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle)

    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        raise ConfigSecurityError(
            f"{label} must be a YAML mapping at the top level, got {type(raw).__name__}"
        )
    return dict(raw)


def split_known_unknown(
    cls: type, data: Mapping[str, Any]
) -> Tuple[Dict[str, Any], List[str]]:
    valid = {f.name for f in fields(cls)}
    known: Dict[str, Any] = {}
    unknown: List[str] = []
    for key, value in dict(data).items():
        if key in valid:
            known[key] = value
        else:
            unknown.append(str(key))
    return known, unknown


def enforce_strict(cls: type, unknown: Iterable[str], *, label: str) -> None:
    extra = sorted(set(unknown))
    if extra:
        raise ConfigSecurityError(
            f"unknown keys in {label} for {cls.__name__}: {extra}"
        )


def resolve_output_path(
    path: str | Path | None,
    *,
    label: str = "output_path",
    allow_env: str = "PRODUCT_TAXONOMY_ALLOW_ABSOLUTE_OUTPUT",
    root_env: str = "PRODUCT_TAXONOMY_OUTPUT_ROOT",
    root: Path | str | None = None,
) -> Path | None:
    if path is None or str(path).strip() == "":
        return None

    candidate = Path(str(path))
    resolved = candidate.resolve(strict=False)
    base_str = os.environ.get(root_env) or (str(root) if root else None) or str(Path.cwd())
    base = Path(base_str).resolve(strict=False)

    try:
        resolved.relative_to(base)
        return resolved
    except ValueError:
        pass

    if os.environ.get(allow_env, "").lower() in _TRUTHY:
        return resolved

    raise ConfigSecurityError(
        f"{label} {resolved} is outside allowed root {base}; "
        f"set {allow_env}=1 to opt in, or {root_env} to change the root"
    )


def resolve_input_file(
    path: str | Path | None,
    *,
    label: str = "input_path",
    must_exist: bool = True,
    allow_symlink: bool = False,
) -> Path | None:
    if path is None or str(path).strip() == "":
        return None
    candidate = Path(str(path))
    if not allow_symlink and candidate.is_symlink():
        raise ConfigSecurityError(f"{label} is a symlink; refusing to follow: {candidate}")
    resolved = candidate.resolve(strict=False)
    if must_exist and not resolved.exists():
        raise FileNotFoundError(f"{label} not found: {candidate}")
    if must_exist and not resolved.is_file():
        raise ConfigSecurityError(f"{label} is not a regular file: {candidate}")
    return resolved


def validate_url_scheme(
    url: str | None,
    *,
    label: str = "url",
    allowed: Iterable[str] = _ALLOWED_URL_SCHEMES,
) -> None:
    if url is None or url == "":
        return
    parsed = urlparse(str(url))
    scheme = (parsed.scheme or "").lower()
    if scheme not in {s.lower() for s in allowed}:
        raise ConfigSecurityError(
            f"{label} has disallowed scheme {scheme!r}; allowed: {sorted(set(allowed))}"
        )


def mask_secret(value: str | None, *, keep: int = 4) -> str:
    if value is None:
        return ""
    text = str(value)
    if len(text) <= keep:
        return "*" * len(text)
    return text[:keep] + "***"


def json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Mapping):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(v) for v in value]
    for attr in ("isoformat", "to_pydatetime"):
        fn = getattr(value, attr, None)
        if callable(fn):
            try:
                return str(fn())
            except Exception:
                pass
    tolist = getattr(value, "tolist", None)
    if callable(tolist):
        try:
            return json_safe(tolist())
        except Exception:
            pass
    return str(value)


__all__ = [
    "ConfigSecurityError",
    "DEFAULT_MAX_YAML_BYTES",
    "enforce_strict",
    "json_safe",
    "mask_secret",
    "resolve_input_file",
    "resolve_output_path",
    "safe_load_yaml",
    "split_known_unknown",
    "validate_url_scheme",
]
