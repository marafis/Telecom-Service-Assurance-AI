
import json
import math
import sqlite3

import pytest

from datetime import date

from app.rag.chunker import KnowledgeChunk
from app.rag.models import KnowledgeDocumentStatus
from app.rag.vector_store import (
    EMBEDDING_DIMENSIONS,
    VectorStore,
)


@pytest.fixture
def vector_store(tmp_path):
    store = VectorStore(tmp_path / "test_vectors.db")
    store.initialize()
    return store


@pytest.fixture
def sample_chunk():
    return KnowledgeChunk(
        chunk_id="PROC-NET-001:2.0:0001",
        document_id="PROC-NET-001",
        version="2.0",
        network_area_id="AREA-001",
        status=KnowledgeDocumentStatus.ACTIVE,
        effective_from=date(2026, 11, 1),
        effective_until=date(2026, 12, 31),
        section_title="Connectivity Troubleshooting",
        content="Check current network health.",
        sequence=1,
    )


@pytest.fixture
def sample_embedding():
    return [0.1] * EMBEDDING_DIMENSIONS


def test_initialize_creates_table(vector_store):
    with sqlite3.connect(vector_store.database_path) as connection:
        result = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'knowledge_chunks'
            """
        ).fetchone()

    assert result is not None


def test_add_persists_chunk_and_embedding(
        vector_store,
        sample_chunk,
        sample_embedding,
):
    vector_store.add(sample_chunk, sample_embedding)

    with sqlite3.connect(vector_store.database_path) as connection:
        row = connection.execute(
            """
            SELECT chunk_id, document_id, version,
                   network_area_id, status, effective_from,
                   effective_until, content, embedding
            FROM knowledge_chunks
            WHERE chunk_id = ?
            """,
            (sample_chunk.chunk_id,),
        ).fetchone()

    assert row is not None
    assert row[0] == sample_chunk.chunk_id
    assert row[1] == sample_chunk.document_id
    assert row[2] == sample_chunk.version
    assert row[3] == sample_chunk.network_area_id
    assert row[4] == "ACTIVE"
    assert row[5] == "2026-11-01"
    assert row[6] == "2026-12-31"
    assert row[7] == sample_chunk.content
    assert json.loads(row[8]) == sample_embedding


def test_add_rejects_wrong_embedding_dimensions(
        vector_store,
        sample_chunk,
):
    with pytest.raises(ValueError, match="768 dimensions"):
        vector_store.add(sample_chunk, [0.1, 0.2])


@pytest.mark.parametrize(
    "invalid_value",
    [float("nan"), float("inf"), float("-inf")],
)
def test_add_rejects_non_finite_values(
        vector_store,
        sample_chunk,
        invalid_value,
):
    embedding = [0.1] * EMBEDDING_DIMENSIONS
    embedding[0] = invalid_value

    with pytest.raises(ValueError, match="finite numeric"):
        vector_store.add(sample_chunk, embedding)


def test_add_rejects_non_numeric_values(
        vector_store,
        sample_chunk,
):
    embedding = [0.1] * EMBEDDING_DIMENSIONS
    embedding[0] = "invalid"

    with pytest.raises(ValueError, match="finite numeric"):
        vector_store.add(sample_chunk, embedding)


def test_add_rejects_duplicate_chunk_id(
        vector_store,
        sample_chunk,
        sample_embedding,
):
    vector_store.add(sample_chunk, sample_embedding)

    with pytest.raises(sqlite3.IntegrityError):
        vector_store.add(sample_chunk, sample_embedding)


def test_initialize_is_idempotent(vector_store):
    vector_store.initialize()
    vector_store.initialize()

    with sqlite3.connect(vector_store.database_path) as connection:
        result = connection.execute(
            "SELECT COUNT(*) FROM knowledge_chunks"
        ).fetchone()

    assert result[0] == 0


def test_initialize_migrates_existing_chunk_table(tmp_path):
    database_path = tmp_path / "existing_vectors.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE knowledge_chunks (
                chunk_id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                version TEXT NOT NULL,
                network_area_id TEXT NOT NULL,
                status TEXT NOT NULL,
                effective_from TEXT NOT NULL,
                effective_until TEXT,
                section_title TEXT NOT NULL,
                content TEXT NOT NULL,
                embedding TEXT NOT NULL,
                sequence INTEGER NOT NULL
            )
            """
        )

    VectorStore(database_path).initialize()

    with sqlite3.connect(database_path) as connection:
        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(knowledge_chunks)"
            )
        }

    assert {"title", "source"} <= columns


def test_add_rejects_zero_embedding(
        vector_store,
        sample_chunk,
):
    embedding = [0.0] * EMBEDDING_DIMENSIONS

    with pytest.raises(ValueError, match="zero vector"):
        vector_store.add(sample_chunk, embedding)

def test_search_rejects_corrupted_stored_embedding(
        vector_store,
        sample_chunk,
        sample_embedding,
):
    vector_store.add(sample_chunk, sample_embedding)

    corrupted_embedding = json.dumps([0.1, 0.2])

    with sqlite3.connect(vector_store.database_path) as connection:
        connection.execute(
            """
                UPDATE knowledge_chunks
                SET embedding = ?
                WHERE chunk_id = ?
            """,
            (corrupted_embedding, sample_chunk.chunk_id),
        )

    query_embedding = [0.1] * EMBEDDING_DIMENSIONS

    with pytest.raises(
            ValueError,
            match="Stored embedding.*invalid dimensions",
    ):
        vector_store.search(
            query_embedding=query_embedding,
            allowed_network_area_ids={"AREA-001"},
        )
