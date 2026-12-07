
from datetime import date

import pytest

from app.rag.chunker import chunk_document
from app.rag.models import (
    KnowledgeDocument,
    KnowledgeDocumentStatus,
)


@pytest.fixture
def sample_document():
    return KnowledgeDocument(
        document_id="PROC-NET-001",
        version="2.0",
        title="Mobile Connectivity Troubleshooting",
        network_area_id="AREA-001",
        status=KnowledgeDocumentStatus.ACTIVE,
        effective_from=date(2026, 11, 1),
        effective_until=date(2026, 12, 31),
        source="sample.md",
        content="""\
# Mobile Connectivity Troubleshooting

## Purpose

This procedure explains connectivity investigation.

## Troubleshooting steps

1. Check current network health.
2. Review active incidents.

## Escalation

Contact the network operations team.
""",
    )


def test_chunk_document_creates_sections(sample_document):
    chunks = chunk_document(sample_document)

    assert len(chunks) == 3

    assert chunks[0].section_title == (
        "Mobile Connectivity Troubleshooting > Purpose"
    )

    assert chunks[1].section_title == (
        "Mobile Connectivity Troubleshooting > Troubleshooting steps"
    )

    assert chunks[2].section_title == (
        "Mobile Connectivity Troubleshooting > Escalation"
    )


def test_chunks_preserve_document_metadata(sample_document):
    chunks = chunk_document(sample_document)

    for chunk in chunks:
        assert chunk.document_id == "PROC-NET-001"
        assert chunk.version == "2.0"
        assert chunk.network_area_id == "AREA-001"
        assert chunk.status == KnowledgeDocumentStatus.ACTIVE
        assert chunk.effective_from == date(2026, 11, 1)
        assert chunk.effective_until == date(2026, 12, 31)


def test_chunk_ids_are_unique_and_sequential(sample_document):
    chunks = chunk_document(sample_document)

    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)

    assert [chunk.sequence for chunk in chunks] == [1, 2, 3]


def test_long_section_is_split(sample_document):
    document = sample_document.model_copy(
        update={
            "content": (
                "# Troubleshooting\n\n"
                " ".join(["network"] * 100)
            )
        }
    )

    chunks = chunk_document(document, max_chars=100)

    assert len(chunks) > 1

    assert all(len(chunk.content) <= 100 for chunk in chunks)


def test_chunk_content_retains_section_heading(sample_document):
    chunks = chunk_document(sample_document)

    for chunk in chunks:
        assert chunk.section_title in chunk.content


def test_reject_non_positive_max_chars(sample_document):
    with pytest.raises(ValueError):
        chunk_document(sample_document, max_chars=0)
