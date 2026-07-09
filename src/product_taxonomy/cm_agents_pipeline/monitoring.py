from __future__ import annotations

import os
import time
import uuid
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, Optional

from ..utils.logger import set_logger


LOGGER = set_logger("product_taxonomy.monitor", "logs/agent_monitor.log")

_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}


def _env_flag(name: str, default: bool = True) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    if raw in _TRUTHY:
        return True
    if raw in _FALSY:
        return False
    return default


class _NullSpan:
    def update(self, **kwargs: Any) -> "_NullSpan":
        return self

    def end(self, **kwargs: Any) -> "_NullSpan":
        return self

    def event(self, *args: Any, **kwargs: Any) -> "_NullSpan":
        return self


class AgentMonitor:
    def __init__(
        self,
        agent_name: str = "data_agent",
        *,
        enabled: Optional[bool] = None,
        public_key: Optional[str] = None,
        secret_key: Optional[str] = None,
        host: Optional[str] = None,
        tags: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        session_id: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> None:
        self.agent_name = agent_name
        self.tags = list(tags or [])
        self.metadata = dict(metadata or {})
        self.session_id = session_id
        self.user_id = user_id
        self.run_id: Optional[str] = None
        self._client: Any = None
        self._trace: Any = None
        env_on = _env_flag("LANGFUSE_ENABLED", default=True)
        self.enabled = env_on if enabled is None else bool(enabled)
        if self.enabled:
            self._init_client(public_key, secret_key, host)

    def _init_client(
        self, public_key: Optional[str], secret_key: Optional[str], host: Optional[str]
    ) -> None:
        try:
            from langfuse import Langfuse  # type: ignore
        except ImportError:
            LOGGER.warning(
                "AgentMonitor: langfuse not installed; monitoring will no-op. "
                "Install with `pip install langfuse` to enable dashboards."
            )
            self.enabled = False
            return
        try:
            self._client = Langfuse(
                public_key=public_key or os.environ.get("LANGFUSE_PUBLIC_KEY"),
                secret_key=secret_key or os.environ.get("LANGFUSE_SECRET_KEY"),
                host=host or os.environ.get("LANGFUSE_HOST"),
            )
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("AgentMonitor: Langfuse client init failed: %s", exc)
            self.enabled = False
            self._client = None

    @property
    def active(self) -> bool:
        return bool(self.enabled and self._client is not None)

    def start_run(
        self,
        task: str = "",
        metadata: Optional[Dict[str, Any]] = None,
        input: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        self.run_id = str(uuid.uuid4())
        if not self.active:
            return self.run_id
        merged_meta = {**self.metadata, **(metadata or {}), "run_id": self.run_id}
        try:
            self._trace = self._client.trace(
                name=self.agent_name,
                input=input or {"task": task},
                metadata=merged_meta,
                tags=self.tags,
                session_id=self.session_id,
                user_id=self.user_id,
            )
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("AgentMonitor.start_run failed: %s", exc)
            self._trace = None
        LOGGER.info("run.start agent=%s run_id=%s", self.agent_name, self.run_id)
        return self.run_id

    def end_run(
        self,
        output: Optional[Dict[str, Any]] = None,
        level: str = "DEFAULT",
        status_message: str = "",
    ) -> None:
        LOGGER.info(
            "run.end agent=%s run_id=%s level=%s", self.agent_name, self.run_id, level
        )
        if self._trace is not None:
            try:
                self._trace.update(
                    output=output or {}, level=level, status_message=status_message
                )
            except Exception as exc:  # noqa: BLE001
                LOGGER.warning("AgentMonitor.end_run update failed: %s", exc)
        if self._client is not None:
            try:
                self._client.flush()
            except Exception as exc:  # noqa: BLE001
                LOGGER.warning("AgentMonitor.end_run flush failed: %s", exc)
        self._trace = None
        self.run_id = None

    @contextmanager
    def node_span(
        self,
        name: str,
        input: Any = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Iterator[Any]:
        yield from self._span("node", name, input=input, metadata=metadata)

    @contextmanager
    def tool_span(
        self,
        tool_name: str,
        args: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Iterator[Any]:
        yield from self._span("tool", tool_name, input=args or {}, metadata=metadata)

    def _span(
        self,
        kind: str,
        name: str,
        input: Any = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Iterator[Any]:
        label = f"{kind}:{name}"
        t0 = time.time()
        if not self.active or self._trace is None:
            span: Any = _NullSpan()
        else:
            try:
                span = self._trace.span(
                    name=label, input=input, metadata=metadata or {}
                )
            except Exception as exc:  # noqa: BLE001
                LOGGER.warning("AgentMonitor.span create failed: %s", exc)
                span = _NullSpan()
        try:
            yield span
        except Exception as exc:
            LOGGER.exception("%s raised %s", label, exc)
            try:
                span.update(level="ERROR", status_message=str(exc))
            except Exception:  # noqa: BLE001
                pass
            raise
        finally:
            duration_ms = int((time.time() - t0) * 1000)
            try:
                span.end(metadata={"duration_ms": duration_ms})
            except Exception:  # noqa: BLE001
                pass
            LOGGER.debug("%s finished in %dms", label, duration_ms)

    def wrap_tool(self, tool_name: str, fn: Callable[..., Any]) -> Callable[..., Any]:
        def _wrapped(*args: Any, **kwargs: Any) -> Any:
            with self.tool_span(tool_name, args=dict(kwargs)) as span:
                payload = fn(*args, **kwargs)
                try:
                    span.update(
                        output={"kind": type(payload).__name__, "ok": True}
                    )
                except Exception:  # noqa: BLE001
                    pass
                return payload

        return _wrapped

    def log_event(
        self,
        name: str,
        payload: Optional[Dict[str, Any]] = None,
        level: str = "DEFAULT",
    ) -> None:
        if not self.active or self._trace is None:
            return
        try:
            self._trace.event(name=name, input=payload or {}, level=level)
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("AgentMonitor.log_event failed: %s", exc)


__all__ = ["AgentMonitor"]
