
import json

from dotenv import load_dotenv
from mcp.types import ToolAnnotations

from app.config import KNOWLEDGE_DATABASE_PATH
from app.rag.embedding_service import EmbeddingService
from app.rag.vector_store import VectorStore
from mcp_server.security.dependencies import authorization_store
from mcp_server.security.identity_mapping import get_trusted_identity
from mcp_server.services.knowledge_retrieval_service import (
    KnowledgeAccessDeniedError,
    KnowledgeRetrievalError,
    KnowledgeRetrievalService,
)


DATABASE_PATH = KNOWLEDGE_DATABASE_PATH


def register_knowledge_tools(mcp):

    retrieval_service = None

    def get_retrieval_service():
        nonlocal retrieval_service

        if retrieval_service is None:
            # Load configuration before initializing the Gemini client.
            load_dotenv()

            vector_store = VectorStore(DATABASE_PATH)
            vector_store.initialize()

            retrieval_service = KnowledgeRetrievalService(
                embedding_service=EmbeddingService(),
                vector_store=vector_store,
                authorization_store=authorization_store,
            )

        return retrieval_service

    @mcp.tool(
        annotations=ToolAnnotations(
            read_only_hint=True,
            open_world_hint=False,
        )
    )
    def search_knowledge(
            query: str,
            top_k: int = 5,
            network_area_id: str | None = None,
    ) -> str:
        """
        Search authorized, current telecom knowledge documents.

        Args:
            query: Natural language knowledge search query.
            top_k: Maximum number of relevant knowledge chunks to return.
            network_area_id: Optional exact network area scope.
        """

        # Step 1: Resolve trusted identity from MCP authentication context.
        try:
            identity = get_trusted_identity()
        except PermissionError:
            return json.dumps({
                "error": "ACCESS_DENIED",
                "message": "Authentication or authorization failed.",
            }, indent=2)

        # Step 2: Validate request.
        if not query or not query.strip():
            return json.dumps({
                "error": "INVALID_REQUEST",
                "message": "Knowledge query cannot be empty.",
            }, indent=2)

        if top_k <= 0 or top_k > 10:
            return json.dumps({
                "error": "INVALID_REQUEST",
                "message": "top_k must be between 1 and 10.",
            }, indent=2)

        if network_area_id is not None and (
                not isinstance(network_area_id, str)
                or not network_area_id.strip()
        ):
            return json.dumps({
                "error": "INVALID_REQUEST",
                "message": "Network area ID cannot be empty.",
            }, indent=2)

        # Step 3: Retrieve authorized knowledge.
        try:
            retrieval_arguments = {
                "identity": identity,
                "query": query,
                "top_k": top_k,
            }
            if network_area_id is not None:
                retrieval_arguments["network_area_id"] = network_area_id
            results = get_retrieval_service().retrieve(
                **retrieval_arguments,
            )

        except KnowledgeAccessDeniedError:
            return json.dumps({
                "error": "ACCESS_DENIED",
                "message": "Knowledge access is not authorized.",
            }, indent=2)

        except KnowledgeRetrievalError:
            return json.dumps({
                "error": "KNOWLEDGE_RETRIEVAL_FAILED",
                "message": (
                    "Knowledge retrieval could not be completed."
                ),
            }, indent=2)

        except ValueError:
            return json.dumps({
                "error": "INVALID_REQUEST",
                "message": "The knowledge query is invalid.",
            }, indent=2)

        except Exception:
            return json.dumps({
                "error": "INTERNAL_ERROR",
                "message": "An internal error occurred.",
            }, indent=2)

        # Step 4: Return evidence with source metadata.
        evidence = []

        for result in results:
            chunk = result.chunk

            evidence.append({
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.document_id,
                "version": chunk.version,
                "network_area_id": chunk.network_area_id,
                "section_title": chunk.section_title,
                "content": chunk.content,
                "similarity": round(result.similarity, 4),
                "effective_from": (
                    chunk.effective_from.isoformat()
                ),
                "effective_until": (
                    chunk.effective_until.isoformat()
                    if chunk.effective_until
                    else None
                ),
            })

        return json.dumps({
            "status": "SUCCESS",
            "result_count": len(evidence),
            "results": evidence,
        }, indent=2)
