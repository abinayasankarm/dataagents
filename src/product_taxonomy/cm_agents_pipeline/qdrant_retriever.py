"""Qdrant-backed knowledge base for candidate retrieval.

This is **Component 1** of the fixed pipeline: given a product description and
a target characteristic (e.g. ``"brand"``, ``"fragrance"``), it returns the
top-K most-similar candidates from a curated knowledge base.

Design choices
--------------

* **One collection, payload-filtered.** Every characteristic shares a single
  collection and is filtered via a ``characteristic`` payload key. This keeps
  index management simple and lets a single embedding model serve every
  characteristic.
* **Lazy imports.** ``qdrant-client`` and any embedding provider are imported
  inside methods so the rest of the codebase stays importable without them.
* **Pluggable embedder.** Pass any ``Callable[[list[str]], list[list[float]]]``
  via ``embedder_factory``; the default uses ``langchain.embeddings.init_embeddings``.
* **Deterministic ids.** Candidate ids are a stable ``uuid5(characteristic || value)``
  so re-indexing is idempotent (upsert-safe).
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ..utils.logger import set_logger
from .schemas import Candidate


LOGGER = set_logger("product_taxonomy.qdrant_kb", "logs/qdrant_kb.log")

Embedder = Callable[[List[str]], List[List[float]]]
EmbedderFactory = Callable[[str], Embedder]



def _default_embedder_factory(embedding_model: str) -> Embedder:
    """Return a batch-embedding callable backed by langchain's ``init_embeddings``."""

    try:
        from langchain.embeddings import init_embeddings
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "langchain is required for the default embedder. Install it or pass "
            "a custom embedder_factory to QdrantKnowledgeBase."
        ) from exc

    embedder = init_embeddings(embedding_model)

    def _embed(texts: List[str]) -> List[List[float]]:
        return list(embedder.embed_documents(list(texts)))

    return _embed




class QdrantKnowledgeBase:
    """Curated characteristic candidates stored in Qdrant.

    Parameters
    ----------
    collection:
        Qdrant collection name.
    embedding_model:
        Identifier passed to the embedder factory (default: OpenAI
        ``text-embedding-3-small``).
    vector_size:
        Dimensionality of the embeddings; must match the model.
    url / api_key:
        Qdrant server. Leave both ``None`` and set ``path=":memory:"`` for a
        local in-process store, or ``path="./qdrant_local"`` for a file-backed
        one.
    path:
        Local storage path (mutually exclusive with ``url``).
    distance:
        Any Qdrant distance metric string; ``"Cosine"`` is standard for text.
    embedder_factory:
        ``(embedding_model) -> Embedder``. Override for tests or non-langchain
        providers.
    """

    def __init__(
        self,
        *,
        collection: str = "product_characteristics",
        embedding_model: str = "text-embedding-3-small",
        vector_size: int = 1536,
        url: Optional[str] = None,
        api_key: Optional[str] = None,
        path: Optional[str] = None,
        distance: str = "Cosine",
        embedder_factory: Optional[EmbedderFactory] = None,
    ) -> None:
        self.collection = collection
        self.embedding_model = embedding_model
        self.vector_size = vector_size
        self.url = url
        self.api_key = api_key
        self.path = path
        self.distance = distance

        factory = embedder_factory or _default_embedder_factory
        self._embed: Embedder = factory(embedding_model)
        self._client: Optional[Any] = None


    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            from qdrant_client import QdrantClient
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "qdrant-client is required for QdrantKnowledgeBase. Install with "
                "`pdm add qdrant-client`."
            ) from exc

        if self.url:
            self._client = QdrantClient(url=self.url, api_key=self.api_key)
        elif self.path:
            self._client = QdrantClient(path=self.path)
        else:
            self._client = QdrantClient(":memory:")
        return self._client

    def ensure_collection(self) -> None:
        """Create the collection if it doesn't already exist. Idempotent."""

        from qdrant_client.http import models as qm  # type: ignore

        client = self._get_client()
        existing = {c.name for c in client.get_collections().collections}
        if self.collection in existing:
            return

        client.create_collection(
            collection_name=self.collection,
            vectors_config=qm.VectorParams(
                size=self.vector_size,
                distance=getattr(qm.Distance, self.distance.upper()),
            ),
        )
        # Payload indexes are a no-op in local (in-memory / file-backed) Qdrant
        # and produce a noisy UserWarning there. Only bother when we're
        # actually talking to a server.
        if self.url:
            client.create_payload_index(
                collection_name=self.collection,
                field_name="characteristic",
                field_schema=qm.PayloadSchemaType.KEYWORD,
            )
        LOGGER.info("created collection=%s vector_size=%d", self.collection, self.vector_size)

    # ------------------------------------------------------------------
    # Indexing
    # ------------------------------------------------------------------

    @staticmethod
    def _candidate_id(cand: Candidate) -> str:
        namespace = uuid.UUID("00000000-0000-0000-0000-000000000001")
        return str(uuid.uuid5(namespace, f"{cand.characteristic}::{cand.value}"))

    def index_candidates(self, candidates: List[Candidate], batch_size: int = 64) -> int:
        """Embed and upsert a batch of candidates. Returns rows written."""

        if not candidates:
            return 0

        from qdrant_client.http import models as qm  # type: ignore

        self.ensure_collection()
        client = self._get_client()
        written = 0

        for start in range(0, len(candidates), batch_size):
            batch = candidates[start : start + batch_size]
            vectors = self._embed([c.embed_text for c in batch])
            points = [
                qm.PointStruct(
                    id=self._candidate_id(c),
                    vector=vec,
                    payload={
                        "characteristic": c.characteristic,
                        "value": c.value,
                        "description": c.description,
                        **c.metadata,
                    },
                )
                for c, vec in zip(batch, vectors)
            ]
            client.upsert(collection_name=self.collection, points=points)
            written += len(points)

        LOGGER.info("indexed %d candidates into %s", written, self.collection)
        return written

    def index_from_parquet(
        self,
        parquet_path: str | Path,
        characteristic_col: str,
        value_col: str,
        description_col: Optional[str] = None,
    ) -> int:
        """Convenience: build a knowledge base from a parquet of curated candidates."""

        import pandas as pd  # local import keeps startup light

        df = pd.read_parquet(parquet_path)
        candidates = [
            Candidate(
                characteristic=str(row[characteristic_col]),
                value=str(row[value_col]),
                description=str(row[description_col]) if description_col else "",
                metadata={
                    k: row[k]
                    for k in df.columns
                    if k not in {characteristic_col, value_col, description_col}
                },
            )
            for _, row in df.iterrows()
        ]
        return self.index_candidates(candidates)

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------

    def retrieve(
        self,
        query_text: str,
        characteristic: str,
        top_k: int = 5,
    ) -> List[Candidate]:
        """Return the top-K candidates for a given characteristic.

        Uses the unified ``query_points`` endpoint introduced in qdrant-client 1.10+.
        """

        from qdrant_client.http import models as qm  # type: ignore

        client = self._get_client()
        vector = self._embed([query_text])[0]

        response = client.query_points(
            collection_name=self.collection,
            query=vector,
            limit=top_k,
            with_payload=True,
            query_filter=qm.Filter(
                must=[
                    qm.FieldCondition(
                        key="characteristic",
                        match=qm.MatchValue(value=characteristic),
                    )
                ]
            ),
        )

        candidates: List[Candidate] = []
        for hit in response.points:
            payload: Dict[str, Any] = dict(hit.payload or {})
            candidates.append(
                Candidate(
                    characteristic=payload.pop("characteristic", characteristic),
                    value=str(payload.pop("value", "")),
                    description=str(payload.pop("description", "")),
                    metadata=payload,
                    score=float(hit.score) if hit.score is not None else None,
                )
            )
        return candidates

    def retrieve_many(
        self,
        query_text: str,
        characteristics: List[str],
        top_k: int = 5,
    ) -> Dict[str, List[Candidate]]:
        """Batch retrieval - one call per characteristic, aggregated by name."""

        return {c: self.retrieve(query_text, c, top_k=top_k) for c in characteristics}


__all__ = ["Embedder", "EmbedderFactory", "QdrantKnowledgeBase"]
