
from pathlib import Path
from typing import Any

import yaml

from app.rag.models import KnowledgeDocument


class DocumentLoadError(ValueError):
    """Raised when a Markdown knowledge document cannot be loaded."""


def load_markdown_document(
        file_path: str | Path,
) -> KnowledgeDocument:
    """
    Load a Markdown document containing YAML front matter.

    Expected format:
        ---
        document_id: PROC-NET-001
        ...
        ---

        Markdown content
    """

    path = Path(file_path)

    try:
        raw_content = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise DocumentLoadError(
            f"Unable to read knowledge document: {path.name}"
        ) from exc

    lines = raw_content.splitlines()

    if not lines or lines[0].strip() != "---":
        raise DocumentLoadError(
            "Markdown document must start with YAML front matter (---)."
        )

    closing_index = next(
        (
            index
            for index, line in enumerate(lines[1:], start=1)
            if line.strip() == "---"
        ),
        None,
    )

    if closing_index is None:
        raise DocumentLoadError(
            "YAML front matter closing delimiter (---) is missing."
        )

    metadata_content = "\n".join(lines[1:closing_index])
    document_content = "\n".join(lines[closing_index + 1:]).strip()

    if not document_content:
        raise DocumentLoadError(
            "Knowledge document content cannot be empty."
        )

    try:
        metadata: Any = yaml.safe_load(metadata_content)
    except yaml.YAMLError as exc:
        raise DocumentLoadError(
            "Invalid YAML metadata in knowledge document."
        ) from exc

    if not isinstance(metadata, dict):
        raise DocumentLoadError(
            "YAML front matter must contain a metadata mapping."
        )

    document_data = {
        **metadata,
        "content": document_content,
    }

    return KnowledgeDocument.model_validate(document_data)
