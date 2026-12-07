
import json
import math
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Iterator

from app.rag.chunker import KnowledgeChunk
from app.rag.models import KnowledgeDocumentStatus


EMBEDDING_DIMENSIONS = 768


CREATE_KNOWLEDGE_CHUNKS_TABLE = """
    CREATE TABLE IF NOT EXISTS knowledge_chunks (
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
        sequence INTEGER NOT NULL,
        title TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL DEFAULT ''
    ); 
"""


CREATE_INDEXES = (
    """
    CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_document_id
        ON knowledge_chunks(document_id);
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_network_area
        ON knowledge_chunks(network_area_id);
    """,
)


@dataclass(frozen=True)
class ScoredKnowledgeChunk:
    chunk: KnowledgeChunk
    similarity: float


class VectorStore:
    """SQLite-backed storage for knowledge chunks and embeddings."""

    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create the database schema if it does not exist."""

        self.database_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with self._connection() as connection:
            connection.execute(CREATE_KNOWLEDGE_CHUNKS_TABLE)

            columns = {
                row[1]
                for row in connection.execute(
                    "PRAGMA table_info(knowledge_chunks)"
                ).fetchall()
            }
            if "title" not in columns:
                connection.execute(
                    "ALTER TABLE knowledge_chunks "
                    "ADD COLUMN title TEXT NOT NULL DEFAULT ''"
                )
            if "source" not in columns:
                connection.execute(
                    "ALTER TABLE knowledge_chunks "
                    "ADD COLUMN source TEXT NOT NULL DEFAULT ''"
                )

            for statement in CREATE_INDEXES:
                connection.execute(statement)

    @staticmethod
    def _validate_embedding(embedding: list[float]) -> None:
        if len(embedding) != EMBEDDING_DIMENSIONS:
            raise ValueError(
                f"Embedding must contain exactly "
                f"{EMBEDDING_DIMENSIONS} dimensions."
            )

        try:
            valid_embedding = all(
                math.isfinite(value)
                for value in embedding
            )
        except (TypeError, ValueError):
            valid_embedding = False

        if not valid_embedding:
            raise ValueError(
                "Embedding must contain only finite numeric values."
            )

        if not any(embedding):
            raise ValueError("Embedding cannot be a zero vector.")

    @staticmethod
    def _version_sort_key(version: str) -> tuple:
        parts = re.findall(r"\d+|\D+", version.casefold())
        return tuple(
            (0, int(part)) if part.isdigit() else (1, part)
            for part in parts
        )

    def add(
            self,
            chunk: KnowledgeChunk,
            embedding: list[float],
    ) -> None:
        """Persist a knowledge chunk and its embedding."""

        self._validate_embedding(embedding)

        embedding_json = json.dumps(embedding)

        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO knowledge_chunks (
                    chunk_id,
                    document_id,
                    version,
                    network_area_id,
                    status,
                    effective_from,
                    effective_until,
                    section_title,
                    content,
                    embedding,
                    sequence,
                    title,
                    source
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    chunk.chunk_id,
                    chunk.document_id,
                    chunk.version,
                    chunk.network_area_id,
                    chunk.status.value,
                    chunk.effective_from.isoformat(),
                    (
                        chunk.effective_until.isoformat()
                        if chunk.effective_until
                        else None
                    ),
                    chunk.section_title,
                    chunk.content,
                    embedding_json,
                    chunk.sequence,
                    chunk.title,
                    chunk.source,
                ),
            )

    def add_document(
            self,
            chunks: list[KnowledgeChunk],
            embeddings: list[list[float]],
    ) -> int:
        """
        Persist one complete document version atomically.

        Re-ingesting an unchanged version is a no-op. A changed chunk set
        must be published under a new version, preserving history.
        """

        if len(chunks) != len(embeddings):
            raise ValueError(
                "Each knowledge chunk must have one embedding."
            )
        if not chunks:
            return 0

        document_id = chunks[0].document_id
        version = chunks[0].version
        if any(
                chunk.document_id != document_id
                or chunk.version != version
                for chunk in chunks
        ):
            raise ValueError(
                "A batch must contain exactly one document version."
            )
        if len({chunk.chunk_id for chunk in chunks}) != len(chunks):
            raise ValueError("A document batch contains duplicate chunk IDs.")

        for embedding in embeddings:
            self._validate_embedding(embedding)

        incoming = {
            chunk.chunk_id: (
                chunk.sequence,
                chunk.section_title,
                chunk.content,
            )
            for chunk in chunks
        }

        with self._connection() as connection:
            existing_rows = connection.execute(
                """
                SELECT chunk_id, sequence, section_title, content
                FROM knowledge_chunks
                WHERE document_id = ? AND version = ?
                """,
                (document_id, version),
            ).fetchall()
            existing = {
                row[0]: (row[1], row[2], row[3])
                for row in existing_rows
            }

            if existing and existing != incoming:
                raise ValueError(
                    "Document content changed without a version update."
                )

            if existing:
                for chunk in chunks:
                    connection.execute(
                        """
                        UPDATE knowledge_chunks
                        SET network_area_id = ?,
                            status = ?,
                            effective_from = ?,
                            effective_until = ?,
                            title = ?,
                            source = ?
                        WHERE chunk_id = ?
                        """,
                        (
                            chunk.network_area_id,
                            chunk.status.value,
                            chunk.effective_from.isoformat(),
                            (
                                chunk.effective_until.isoformat()
                                if chunk.effective_until
                                else None
                            ),
                            chunk.title,
                            chunk.source,
                            chunk.chunk_id,
                        ),
                    )
                return 0

            connection.executemany(
                """
                INSERT INTO knowledge_chunks (
                    chunk_id,
                    document_id,
                    version,
                    network_area_id,
                    status,
                    effective_from,
                    effective_until,
                    section_title,
                    content,
                    embedding,
                    sequence,
                    title,
                    source
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        chunk.chunk_id,
                        chunk.document_id,
                        chunk.version,
                        chunk.network_area_id,
                        chunk.status.value,
                        chunk.effective_from.isoformat(),
                        (
                            chunk.effective_until.isoformat()
                            if chunk.effective_until
                            else None
                        ),
                        chunk.section_title,
                        chunk.content,
                        json.dumps(embedding),
                        chunk.sequence,
                        chunk.title,
                        chunk.source,
                    )
                    for chunk, embedding in zip(chunks, embeddings)
                ],
            )

        return len(chunks)

    @staticmethod
    def _cosine_similarity(
            vector_a: list[float],
            vector_b: list[float],
    ) -> float:
        """Calculate cosine similarity between two vectors."""

        dot_product = sum(
            a * b
            for a, b in zip(vector_a, vector_b)
        )

        magnitude_a = math.sqrt(
            sum(value * value for value in vector_a)
        )

        magnitude_b = math.sqrt(
            sum(value * value for value in vector_b)
        )

        if magnitude_a == 0 or magnitude_b == 0:
            raise ValueError(
                "Cannot calculate similarity for a zero vector."
            )

        return dot_product / (magnitude_a * magnitude_b)

    def search(
            self,
            query_embedding: list[float],
            allowed_network_area_ids: set[str],
            top_k: int = 5,
            as_of: date | None = None,
    ) -> list[ScoredKnowledgeChunk]:
        """
        Return current chunks from authorized areas.

        For each document, the latest effective non-draft version controls
        whether knowledge is available. Retired and superseded versions are
        retained, but are never used as fallbacks.
        """

        if len(query_embedding) != EMBEDDING_DIMENSIONS:
            raise ValueError(
                f"Query embedding must contain exactly "
                f"{EMBEDDING_DIMENSIONS} dimensions."
            )

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero.")

        if as_of is None:
            as_of = date.today()

        if not allowed_network_area_ids:
            return []

        try:
            valid_embedding = all(
                math.isfinite(value)
                for value in query_embedding
            )
        except (TypeError, ValueError):
            valid_embedding = False

        if not valid_embedding:
            raise ValueError(
                "Query embedding must contain only finite numeric values."
            )

        if not any(query_embedding):
            raise ValueError("Query embedding cannot be a zero vector.")

        sql = """
            SELECT
                chunk_id,
                document_id,
                version,
                network_area_id,
                status,
                effective_from,
                effective_until,
                section_title,
                content,
                embedding,
                sequence,
                title,
                source
            FROM knowledge_chunks
            WHERE status != ?
              AND effective_from <= ?
        """

        query_parameters = (
            KnowledgeDocumentStatus.DRAFT.value,
            as_of.isoformat(),
        )

        with self._connection() as connection:
            rows = connection.execute(
                sql,
                query_parameters,
            ).fetchall()

        latest_version_by_document: dict[
            str, tuple[date, tuple, str]
        ] = {}
        for row in rows:
            candidate = (
                date.fromisoformat(row[5]),
                self._version_sort_key(row[2]),
                row[2],
            )
            current = latest_version_by_document.get(row[1])
            if current is None or candidate[:2] > current[:2]:
                latest_version_by_document[row[1]] = candidate

        results = []

        for row in rows:
            latest = latest_version_by_document[row[1]]
            if (
                    row[2] != latest[2]
                    or row[4] != KnowledgeDocumentStatus.ACTIVE.value
                    or row[3] not in allowed_network_area_ids
                    or (
                        row[6] is not None
                        and date.fromisoformat(row[6]) < as_of
                    )
            ):
                continue

            stored_embedding = json.loads(row[9])

            if len(stored_embedding) != EMBEDDING_DIMENSIONS:
                raise ValueError(
                    f"Stored embedding for {row[0]} has invalid dimensions."
                )

            chunk = KnowledgeChunk(
                chunk_id=row[0],
                document_id=row[1],
                version=row[2],
                network_area_id=row[3],
                status=KnowledgeDocumentStatus(row[4]),
                effective_from=date.fromisoformat(row[5]),
                effective_until=(
                    date.fromisoformat(row[6])
                    if row[6]
                    else None
                ),
                section_title=row[7],
                content=row[8],
                sequence=row[10],
                title=row[11],
                source=row[12],
            )

            similarity = self._cosine_similarity(
                query_embedding,
                stored_embedding,
            )

            results.append(
                ScoredKnowledgeChunk(
                    chunk=chunk,
                    similarity=similarity,
                )
            )

        results.sort(
            key=lambda result: result.similarity,
            reverse=True,
        )

        return results[:top_k]
