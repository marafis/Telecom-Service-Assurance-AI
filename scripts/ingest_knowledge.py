import json
from dataclasses import asdict

from dotenv import load_dotenv

from app.config import KNOWLEDGE_DATABASE_PATH, KNOWLEDGE_DIRECTORY
from app.rag.embedding_service import EmbeddingService
from app.rag.ingestion_service import KnowledgeIngestionService
from app.rag.vector_store import VectorStore


def main() -> int:
    load_dotenv()
    service = KnowledgeIngestionService(
        knowledge_directory=KNOWLEDGE_DIRECTORY,
        vector_store=VectorStore(KNOWLEDGE_DATABASE_PATH),
        embedding_service=EmbeddingService(),
    )
    stats = service.ingest()
    print(json.dumps(asdict(stats), indent=2))
    return 1 if stats.failed_documents else 0


if __name__ == "__main__":
    raise SystemExit(main())
