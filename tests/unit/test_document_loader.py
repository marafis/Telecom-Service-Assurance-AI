
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.rag.document_loader import (
    DocumentLoadError,
    load_markdown_document,
)


SAMPLE_DOCUMENT = """\
---
document_id: PROC-NET-001
version: "2.0"
title: Mobile Connectivity Troubleshooting
network_area_id: AREA-001
status: ACTIVE
effective_from: 2026-11-01
effective_until: 2026-12-31
source: sample.md
---

# Mobile Connectivity Troubleshooting

Check current network health.
"""


def test_load_valid_markdown_document(tmp_path: Path):
    file_path = tmp_path / "valid.md"
    file_path.write_text(SAMPLE_DOCUMENT, encoding="utf-8")

    document = load_markdown_document(file_path)

    assert document.document_id == "PROC-NET-001"
    assert document.version == "2.0"
    assert document.network_area_id == "AREA-001"
    assert document.content.startswith("# Mobile Connectivity")


def test_reject_document_without_front_matter(tmp_path: Path):
    file_path = tmp_path / "invalid.md"
    file_path.write_text("# Missing metadata", encoding="utf-8")

    with pytest.raises(DocumentLoadError):
        load_markdown_document(file_path)


def test_reject_document_with_invalid_yaml(tmp_path: Path):
    file_path = tmp_path / "invalid_yaml.md"
    file_path.write_text(
        "---\ndocument_id: [invalid\n---\nContent",
        encoding="utf-8",
    )

    with pytest.raises(DocumentLoadError):
        load_markdown_document(file_path)


def test_reject_document_with_missing_required_field(tmp_path: Path):
    file_path = tmp_path / "missing_field.md"
    file_path.write_text(
        """\
---
version: "2.0"
title: Missing document ID
network_area_id: AREA-001
status: ACTIVE
effective_from: 2026-11-01
source: missing.md
---

Content
""",
        encoding="utf-8",
    )

    with pytest.raises(ValidationError):
        load_markdown_document(file_path)


def test_reject_document_with_invalid_effective_dates(tmp_path: Path):
    file_path = tmp_path / "invalid_dates.md"
    file_path.write_text(
        SAMPLE_DOCUMENT.replace(
            "effective_from: 2026-11-01",
            "effective_from: 2027-01-01",
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError):
        load_markdown_document(file_path)


def test_reject_document_with_empty_content(tmp_path: Path):
    file_path = tmp_path / "empty_content.md"
    file_path.write_text(
        SAMPLE_DOCUMENT.replace(
            "# Mobile Connectivity Troubleshooting\n\n"
            "Check current network health.\n",
            "",
        ),
        encoding="utf-8",
    )

    with pytest.raises(DocumentLoadError):
        load_markdown_document(file_path)


def test_reject_missing_file(tmp_path: Path):
    file_path = tmp_path / "nonexistent.md"

    with pytest.raises(DocumentLoadError):
        load_markdown_document(file_path)
