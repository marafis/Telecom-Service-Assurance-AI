
from datetime import date
from typing import Callable

from app.rag.embedding_service import EmbeddingService
from app.rag.vector_store import (
    ScoredKnowledgeChunk,
    VectorStore,
)
from mcp_server.data_access.network_repository import (
    get_all_network_areas,
)
from mcp_server.security.authorization import (
    AuthorizationStore,
    authorize,
)
from mcp_server.security.identity import TrustedIdentity
from mcp_server.security.policies import (
    Operation,
    ResourceType,
)


class KnowledgeRetrievalError(RuntimeError):
    """Raised when secure knowledge retrieval cannot be completed."""


class KnowledgeAccessDeniedError(PermissionError):
    """Raised when an identity has no authorized knowledge areas."""


class KnowledgeRetrievalService:
    """
    Retrieve knowledge chunks after enforcing network-area authorization.
    """

    def __init__(
            self,
            embedding_service: EmbeddingService,
            vector_store: VectorStore,
            authorization_store: AuthorizationStore,
            network_area_provider: Callable = get_all_network_areas,
    ):
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.authorization_store = authorization_store
        self.network_area_provider = network_area_provider

    def retrieve(
            self,
            identity: TrustedIdentity,
            query: str,
            top_k: int = 5,
            as_of: date | None = None,
            network_area_id: str | None = None,
    ) -> list[ScoredKnowledgeChunk]:

        if not query or not query.strip():
            raise ValueError("Knowledge query cannot be empty.")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero.")
        if (
                network_area_id is not None
                and (
                    not isinstance(network_area_id, str)
                    or not network_area_id.strip()
                )
        ):
            raise ValueError("Network area ID cannot be empty.")

        # Step 1: Discover available network areas.
        try:
            network_areas = self.network_area_provider()
        except Exception as exc:
            raise KnowledgeRetrievalError(
                "Unable to establish knowledge access scope."
            ) from exc

        known_area_ids = set()
        for area in network_areas:
            area_id = (
                area.get("network_area_id")
                if isinstance(area, dict)
                else None
            )
            if not isinstance(area_id, str) or not area_id.strip():
                raise KnowledgeRetrievalError(
                    "Invalid network-area repository response."
                )
            known_area_ids.add(area_id)

        if network_area_id is not None:
            if network_area_id not in known_area_ids:
                raise KnowledgeAccessDeniedError(
                    "Requested network area is unavailable."
                )
            network_areas = [
                area for area in network_areas
                if area.get("network_area_id") == network_area_id
            ]

        # Step 2: Independently authorize every network area.
        allowed_area_ids: set[str] = set()

        for area in network_areas:
            area_id = area.get("network_area_id")

            decision = authorize(
                identity=identity,
                operation=Operation.READ_KNOWLEDGE,
                resource_type=ResourceType.NETWORK_AREA,
                resource_id=area_id,
                store=self.authorization_store,
            )

            if decision.reason == "AUTHORIZATION_SERVICE_UNAVAILABLE":
                raise KnowledgeRetrievalError(
                    "Knowledge authorization is unavailable."
                )

            if decision.allowed:
                allowed_area_ids.add(area_id)

        # Step 3: Do not generate embeddings when access is denied.
        if not allowed_area_ids:
            raise KnowledgeAccessDeniedError(
                "No authorized network areas are available."
            )

        # Step 4: Generate the query embedding.
        try:
            query_embedding = self.embedding_service.embed_query(
                query.strip()
            )
        except Exception as exc:
            raise KnowledgeRetrievalError(
                "Knowledge query embedding failed."
            ) from exc

        # Step 5: Retrieve only authorized, current knowledge.
        try:
            return self.vector_store.search(
                query_embedding=query_embedding,
                allowed_network_area_ids=allowed_area_ids,
                top_k=top_k,
                as_of=as_of,
            )
        except Exception as exc:
            raise KnowledgeRetrievalError(
                "Knowledge retrieval failed."
            ) from exc
