from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from pydantic import ValidationError

from app.config import KNOWLEDGE_DIRECTORY
from app.rag.chunker import KnowledgeChunk, chunk_document
from app.rag.document_loader import (
    DocumentLoadError,
    load_markdown_document,
)
from app.rag.embedding_service import EmbeddingService
from app.rag.vector_store import VectorStore


DEFAULT_KNOWLEDGE_DIRECTORY = KNOWLEDGE_DIRECTORY


@dataclass(frozen=True)
class IngestionProcessingError:
    document_path: str
    stage: str
    error_type: str
    message: str


@dataclass
class IngestionStats:
    documents_discovered: int = 0
    documents_successfully_processed: int = 0
    documents_rejected: int = 0
    chunks_generated: int = 0
    embeddings_generated: int = 0
    chunks_persisted: int = 0
    failed_documents: list[str] = field(default_factory=list)
    processing_errors: list[IngestionProcessingError] = field(
        default_factory=list
    )


class KnowledgeIngestionService:
    """Load, embed, and persist versioned Markdown knowledge documents."""

    def __init__(
            self,
            vector_store: VectorStore,
            embedding_service: EmbeddingService,
            knowledge_directory: str | Path = DEFAULT_KNOWLEDGE_DIRECTORY,
            max_chars: int = 1200,
            document_loader: Callable = load_markdown_document,
            chunker: Callable = chunk_document,
    ):
        self.vector_store = vector_store
        self.embedding_service = embedding_service
        self.knowledge_directory = Path(knowledge_directory)
        self.max_chars = max_chars
        self.document_loader = document_loader
        self.chunker = chunker

    def discover_documents(self) -> list[Path]:
        """Return Markdown files under the configured directory recursively."""

        if not self.knowledge_directory.is_dir():
            return []

        root = self.knowledge_directory.resolve()
        documents = []

        for path in self.knowledge_directory.rglob("*"):
            if not path.is_file() or path.suffix.lower() != ".md":
                continue

            if path.resolve().is_relative_to(root):
                documents.append(path)

        return sorted(documents, key=lambda path: str(path).casefold())

    def _relative_path(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.knowledge_directory))
        except ValueError:
            return path.name

    @staticmethod
    def _record_error(
            stats: IngestionStats,
            document_path: str,
            stage: str,
            error: Exception,
            message: str,
    ) -> None:
        stats.failed_documents.append(document_path)
        stats.processing_errors.append(
            IngestionProcessingError(
                document_path=document_path,
                stage=stage,
                error_type=type(error).__name__,
                message=message,
            )
        )

    def ingest(self) -> IngestionStats:
        stats = IngestionStats()
        documents = self.discover_documents()
        stats.documents_discovered = len(documents)

        try:
            self.vector_store.initialize()
        except Exception as exc:
            paths = documents or [self.knowledge_directory]
            for path in paths:
                self._record_error(
                    stats,
                    self._relative_path(path),
                    "persistence",
                    exc,
                    "Vector storage could not be initialized.",
                )
            return stats

        for path in documents:
            relative_path = self._relative_path(path)

            try:
                document = self.document_loader(path)
            except (DocumentLoadError, ValidationError, ValueError) as exc:
                stats.documents_rejected += 1
                self._record_error(
                    stats,
                    relative_path,
                    "validation",
                    exc,
                    "Document failed validation.",
                )
                continue
            except Exception as exc:
                self._record_error(
                    stats,
                    relative_path,
                    "loading",
                    exc,
                    "Document could not be loaded.",
                )
                continue

            try:
                chunks: list[KnowledgeChunk] = self.chunker(
                    document,
                    max_chars=self.max_chars,
                )
                if not chunks:
                    raise ValueError("Document produced no knowledge chunks.")
            except Exception as exc:
                stats.documents_rejected += 1
                self._record_error(
                    stats,
                    relative_path,
                    "chunking",
                    exc,
                    "Document could not be converted into valid chunks.",
                )
                continue

            stats.chunks_generated += len(chunks)
            embeddings = []
            try:
                for chunk in chunks:
                    embeddings.append(
                        self.embedding_service.embed_document(chunk.content)
                    )
                    stats.embeddings_generated += 1
            except Exception as exc:
                self._record_error(
                    stats,
                    relative_path,
                    "embedding",
                    exc,
                    "Document embeddings could not be generated.",
                )
                continue

            try:
                stats.chunks_persisted += self.vector_store.add_document(
                    chunks,
                    embeddings,
                )
            except Exception as exc:
                self._record_error(
                    stats,
                    relative_path,
                    "persistence",
                    exc,
                    "Document chunks could not be persisted.",
                )
                continue

            stats.documents_successfully_processed += 1

        return stats
