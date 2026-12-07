from datetime import date
import sqlite3

import pytest

from app.rag.embedding_service import EMBEDDING_DIMENSIONS
from app.rag.ingestion_service import KnowledgeIngestionService
from app.rag.vector_store import VectorStore


DOCUMENT_TEMPLATE = """\
---
document_id: {document_id}
version: "{version}"
title: {title}
network_area_id: AREA-001
status: {status}
effective_from: {effective_from}
effective_until: {effective_until}
source: {source}
---

# {title}

## Troubleshooting

{content}
"""


class FakeEmbeddingService:
    def __init__(self):
        self.calls = []
        self.fail_on_call = None

    def embed_document(self, text):
        self.calls.append(text)
        if len(self.calls) == self.fail_on_call:
            raise RuntimeError("Sensitive embedding service detail")
        return [0.1] * EMBEDDING_DIMENSIONS


def write_document(
        directory,
        name="procedure.md",
        document_id="PROC-NET-001",
        version="1.0",
        status="ACTIVE",
        effective_from="2026-01-01",
        effective_until=None,
        title="Connectivity Troubleshooting",
        content="Check current network health.",
):
    path = directory / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        DOCUMENT_TEMPLATE.format(
            document_id=document_id,
            version=version,
            title=title,
            status=status,
            effective_from=effective_from,
            effective_until=effective_until or "null",
            source=name,
            content=content,
        ),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def setup_ingestion(tmp_path):
    knowledge_directory = tmp_path / "knowledge"
    knowledge_directory.mkdir()
    vector_store = VectorStore(tmp_path / "vectors.db")
    embedding_service = FakeEmbeddingService()
    service = KnowledgeIngestionService(
        knowledge_directory=knowledge_directory,
        vector_store=vector_store,
        embedding_service=embedding_service,
    )
    return knowledge_directory, vector_store, embedding_service, service


def test_discovers_markdown_recursively(setup_ingestion):
    knowledge_directory, _, _, service = setup_ingestion
    nested = write_document(
        knowledge_directory,
        "procedures/mobile.md",
    )
    top_level = write_document(knowledge_directory, "policy.md")
    (knowledge_directory / "ignore.txt").write_text("Not Markdown")

    assert service.discover_documents() == sorted(
        [nested, top_level],
        key=lambda path: str(path).casefold(),
    )


def test_successful_ingestion_preserves_metadata(setup_ingestion):
    knowledge_directory, vector_store, embeddings, service = setup_ingestion
    write_document(knowledge_directory)

    stats = service.ingest()

    assert stats.documents_discovered == 1
    assert stats.documents_successfully_processed == 1
    assert stats.documents_rejected == 0
    assert stats.chunks_generated == 1
    assert stats.embeddings_generated == 1
    assert stats.chunks_persisted == 1
    assert stats.failed_documents == []

    results = vector_store.search(
        query_embedding=[0.1] * EMBEDDING_DIMENSIONS,
        allowed_network_area_ids={"AREA-001"},
        as_of=date(2026, 12, 7),
    )
    assert len(results) == 1
    assert results[0].chunk.title == "Connectivity Troubleshooting"
    assert results[0].chunk.source == "procedure.md"
    assert embeddings.calls


def test_rejects_invalid_document_and_continues(setup_ingestion):
    knowledge_directory, _, _, service = setup_ingestion
    invalid = knowledge_directory / "invalid.md"
    invalid.write_text("# Missing metadata", encoding="utf-8")
    write_document(knowledge_directory, "valid.md")

    stats = service.ingest()

    assert stats.documents_discovered == 2
    assert stats.documents_rejected == 1
    assert stats.documents_successfully_processed == 1
    assert stats.failed_documents == ["invalid.md"]
    assert stats.processing_errors[0].message == (
        "Document failed validation."
    )
    assert "Missing metadata" not in str(stats.processing_errors)


def test_empty_directory_returns_zero_statistics(setup_ingestion):
    _, _, embeddings, service = setup_ingestion

    stats = service.ingest()

    assert stats.documents_discovered == 0
    assert stats.documents_successfully_processed == 0
    assert stats.documents_rejected == 0
    assert stats.chunks_generated == 0
    assert stats.embeddings_generated == 0
    assert stats.chunks_persisted == 0
    assert stats.failed_documents == []
    assert embeddings.calls == []


def test_embedding_failure_does_not_persist_partial_document(
        setup_ingestion,
):
    knowledge_directory, vector_store, embeddings, service = setup_ingestion
    write_document(
        knowledge_directory,
        content=(
            "First paragraph.\n\n"
            "## Second step\n\n"
            "Second paragraph.\n\n"
            "## Third step\n\n"
            "Third paragraph."
        ),
    )
    embeddings.fail_on_call = 2

    stats = service.ingest()

    assert stats.documents_successfully_processed == 0
    assert stats.chunks_generated == 3
    assert stats.embeddings_generated == 1
    assert stats.chunks_persisted == 0
    assert stats.processing_errors[0].stage == "embedding"
    with sqlite3.connect(vector_store.database_path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM knowledge_chunks"
        ).fetchone()[0] == 0


def test_persistence_failure_is_reported_without_stopping_other_documents(
        setup_ingestion,
        monkeypatch,
):
    knowledge_directory, vector_store, _, service = setup_ingestion
    write_document(knowledge_directory, "a-fails.md")
    write_document(
        knowledge_directory,
        "b-succeeds.md",
        document_id="PROC-NET-002",
    )
    original_add_document = vector_store.add_document

    def add_document(chunks, generated_embeddings):
        if chunks[0].document_id == "PROC-NET-001":
            raise RuntimeError("Sensitive SQLite detail")
        return original_add_document(chunks, generated_embeddings)

    monkeypatch.setattr(vector_store, "add_document", add_document)

    stats = service.ingest()

    assert stats.documents_successfully_processed == 1
    assert stats.chunks_persisted == 1
    assert stats.failed_documents == ["a-fails.md"]
    assert stats.processing_errors[0].stage == "persistence"
    assert "Sensitive SQLite detail" not in str(stats.processing_errors)


def test_repeated_ingestion_is_idempotent(setup_ingestion):
    knowledge_directory, vector_store, _, service = setup_ingestion
    write_document(knowledge_directory)

    first = service.ingest()
    second = service.ingest()

    assert first.chunks_persisted == 1
    assert second.documents_successfully_processed == 1
    assert second.chunks_persisted == 0
    with sqlite3.connect(vector_store.database_path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM knowledge_chunks"
        ).fetchone()[0] == 1


def test_new_version_is_current_and_old_version_is_retained(
        setup_ingestion,
):
    knowledge_directory, vector_store, _, service = setup_ingestion
    write_document(knowledge_directory, "v1.md", version="1.0")
    assert service.ingest().chunks_persisted == 1

    write_document(
        knowledge_directory,
        "v2.md",
        version="2.0",
        effective_from="2026-11-01",
        content="Review active incidents.",
    )
    stats = service.ingest()

    results = vector_store.search(
        query_embedding=[0.1] * EMBEDDING_DIMENSIONS,
        allowed_network_area_ids={"AREA-001"},
        as_of=date(2026, 12, 7),
    )
    assert stats.documents_successfully_processed == 2
    assert stats.chunks_persisted == 1
    assert {result.chunk.version for result in results} == {"2.0"}
    with sqlite3.connect(vector_store.database_path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM knowledge_chunks"
        ).fetchone()[0] == 2


@pytest.mark.parametrize(
    ("status", "effective_from", "effective_until", "as_of", "expected"),
    [
        ("DRAFT", "2026-01-01", None, date(2026, 12, 7), 0),
        ("SUPERSEDED", "2026-01-01", None, date(2026, 12, 7), 0),
        ("RETIRED", "2026-01-01", None, date(2026, 12, 7), 0),
        ("ACTIVE", "2027-01-01", None, date(2026, 12, 7), 0),
        ("ACTIVE", "2026-01-01", "2026-12-06", date(2026, 12, 7), 0),
        ("ACTIVE", "2026-01-01", "2026-12-07", date(2026, 12, 7), 1),
    ],
)
def test_retrieval_respects_status_and_effective_dates(
        setup_ingestion,
        status,
        effective_from,
        effective_until,
        as_of,
        expected,
):
    knowledge_directory, vector_store, _, service = setup_ingestion
    write_document(
        knowledge_directory,
        status=status,
        effective_from=effective_from,
        effective_until=effective_until,
    )
    service.ingest()

    results = vector_store.search(
        query_embedding=[0.1] * EMBEDDING_DIMENSIONS,
        allowed_network_area_ids={"AREA-001"},
        as_of=as_of,
    )

    assert len(results) == expected


def test_newer_future_version_does_not_replace_current_version(
        setup_ingestion,
):
    knowledge_directory, vector_store, _, service = setup_ingestion
    write_document(knowledge_directory, "v1.md", version="1.0")
    write_document(
        knowledge_directory,
        "v2.md",
        version="2.0",
        effective_from="2027-01-01",
    )
    service.ingest()

    results = vector_store.search(
        query_embedding=[0.1] * EMBEDDING_DIMENSIONS,
        allowed_network_area_ids={"AREA-001"},
        as_of=date(2026, 12, 7),
    )

    assert {result.chunk.version for result in results} == {"1.0"}


def test_same_version_content_change_is_rejected_without_data_loss(
        setup_ingestion,
):
    knowledge_directory, vector_store, _, service = setup_ingestion
    write_document(knowledge_directory, content="Original content.")
    service.ingest()

    write_document(knowledge_directory, content="Changed content.")
    stats = service.ingest()

    assert stats.documents_successfully_processed == 0
    assert stats.processing_errors[0].stage == "persistence"
    assert stats.processing_errors[0].message == (
        "Document chunks could not be persisted."
    )
    with sqlite3.connect(vector_store.database_path) as connection:
        row = connection.execute(
            "SELECT content FROM knowledge_chunks"
        ).fetchone()
    assert "Original content." in row[0]


def test_partial_failures_keep_statistics_per_document(setup_ingestion):
    knowledge_directory, _, embeddings, service = setup_ingestion
    invalid = knowledge_directory / "invalid.md"
    invalid.write_text("# Invalid", encoding="utf-8")
    write_document(
        knowledge_directory,
        "embedding-failure.md",
        document_id="PROC-NET-002",
    )
    write_document(
        knowledge_directory,
        "success.md",
        document_id="PROC-NET-003",
    )
    embeddings.fail_on_call = 1

    stats = service.ingest()

    assert stats.documents_discovered == 3
    assert stats.documents_rejected == 1
    assert stats.documents_successfully_processed == 1
    assert stats.chunks_generated == 2
    assert stats.embeddings_generated == 1
    assert stats.chunks_persisted == 1
    assert stats.failed_documents == [
        "embedding-failure.md",
        "invalid.md",
    ]
