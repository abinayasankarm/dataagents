"""Agents pipeline package.

Two shipped pipelines:

* :class:`DataAgent` - ReAct-style Read/Plan/Execute agent for long tabular data.
* :class:`FixedPipeline` - two-component (Qdrant KB + LLM predictor)
  characteristic classifier.

Public surface additionally exposes the underlying components so users can
compose them independently:

* :class:`QdrantKnowledgeBase` - Component A (embeddings + vector search).
* :class:`CandidateScrutinizer` - dedupe/filter/rerank between components.
* :class:`LLMCharacteristicPredictor` - Component B (context + JSON output).
* :class:`Candidate`, :class:`Prediction`, :class:`PredictionSet` - schemas.
"""

from .cm_pipeline import FixedPipeline
from .data_agent import DataAgent
from .kb_ingest_agent import KBIngestAgent
from .kb_query_agent import KBQueryAgent
from .llm_predictor import LLMCharacteristicPredictor
from .qdrant_retriever import QdrantKnowledgeBase
from .schemas import Candidate, Prediction, PredictionSet
from .scrutinizer import CandidateScrutinizer, ScrutinizerConfig
from .state import AgentPlan, DataAgentState, ToolCall, ToolResult
from .tools import Tool, ToolRegistry, build_default_registry


__all__ = [
    "AgentPlan",
    "Candidate",
    "CandidateScrutinizer",
    "DataAgent",
    "DataAgentState",
    "FixedPipeline",
    "KBIngestAgent",
    "KBQueryAgent",
    "LLMCharacteristicPredictor",
    "Prediction",
    "PredictionSet",
    "QdrantKnowledgeBase",
    "ScrutinizerConfig",
    "Tool",
    "ToolCall",
    "ToolRegistry",
    "ToolResult",
    "build_default_registry",
]
