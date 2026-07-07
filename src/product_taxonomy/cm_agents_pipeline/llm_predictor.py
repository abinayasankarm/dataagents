from __future__ import annotations

import json
from typing import Callable, List, Optional

from ..utils.logger import set_logger
from .schemas import Candidate, Prediction


LOGGER = set_logger("product_taxonomy.llm_predictor", "logs/llm_predictor.log")

LLMCall = Callable[[str], str]
LLMFactory = Callable[[str], LLMCall]


def _default_llm_factory(model_name: str) -> LLMCall:
    try:
        from langchain.chat_models import init_chat_model
    except ImportError as exc: 
        raise RuntimeError(
            "langchain is required for the default LLM factory. Install it or "
            "pass a custom llm_factory to LLMCharacteristicPredictor."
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

PREDICTOR_PROMPT = """You are a product characteristic classifier.

Given ONE product description and a shortlist of candidate values that were
retrieved from a curated knowledge base for the characteristic
"{characteristic}", pick the single best value.

Rules:
- Prefer the candidate that is BEST supported by the product description.
- If NONE of the candidates are a reasonable fit, return predicted_value="" and
  explain why in the rationale.
- confidence must be a number in [0.0, 1.0].
- Return STRICT JSON only. No markdown, no prose outside the JSON object.

JSON schema:
{{
  "predicted_value": "<one of the candidate values, or empty>",
  "confidence": <float>,
  "rationale": "<one-sentence justification>"
}}

Product description:
\"\"\"{product_description}\"\"\"

Characteristic: {characteristic}

Candidates (ranked by retrieval score):
{candidate_block}
"""


def _format_candidate_block(candidates: List[Candidate]) -> str:
    if not candidates:
        return "(no candidates were retrieved)"
    lines = []
    for i, cand in enumerate(candidates, start=1):
        score = f"{cand.score:.3f}" if cand.score is not None else "n/a"
        desc = f" - {cand.description}" if cand.description else ""
        lines.append(f"{i}. [{score}] {cand.value}{desc}")
    return "\n".join(lines)


class LLMCharacteristicPredictor:
    """Predict one characteristic per call given retrieved+scrutinized candidates."""

    def __init__(
        self,
        *,
        model_name: str,
        llm_factory: Optional[LLMFactory] = None,
    ) -> None:
        self.model_name = model_name
        factory = llm_factory or _default_llm_factory
        self._llm: LLMCall = factory(model_name)

    def predict(
        self,
        product_description: str,
        characteristic: str,
        candidates: List[Candidate],
    ) -> Prediction:
        prompt = PREDICTOR_PROMPT.format(
            product_description=product_description,
            characteristic=characteristic,
            candidate_block=_format_candidate_block(candidates),
        )
        raw = self._llm(prompt)
        parsed = self._parse_json(raw)
        prediction = Prediction(
            characteristic=characteristic,
            predicted_value=str(parsed.get("predicted_value", "")).strip(),
            confidence=self._safe_float(parsed.get("confidence")),
            rationale=str(parsed.get("rationale", "")).strip(),
            considered_candidates=[c.value for c in candidates],
        )
        LOGGER.info(
            "predicted characteristic=%s value=%r confidence=%s",
            characteristic,
            prediction.predicted_value,
            prediction.confidence,
        )
        return prediction

    @staticmethod
    def _safe_float(value) -> Optional[float]:
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _parse_json(raw: str) -> dict:
        text = raw.strip()
        if "```" in text:
            for block in text.split("```"):
                block = block.strip()
                if block.startswith("json"):
                    block = block[4:].strip()
                if block.startswith("{"):
                    text = block
                    break
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            start, end = text.find("{"), text.rfind("}")
            if start == -1 or end == -1:
                LOGGER.warning("LLM did not return JSON; raw=%s", raw[:200])
                return {}
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                LOGGER.warning("LLM JSON unparseable; raw=%s", raw[:200])
                return {}


__all__ = [
    "LLMCall",
    "LLMCharacteristicPredictor",
    "LLMFactory",
    "PREDICTOR_PROMPT",
]
