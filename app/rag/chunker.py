
import re
from dataclasses import dataclass
from datetime import date

from app.rag.models import KnowledgeDocument, KnowledgeDocumentStatus


@dataclass(frozen=True)
class KnowledgeChunk:
    chunk_id: str
    document_id: str
    version: str
    network_area_id: str
    status: KnowledgeDocumentStatus
    effective_from: date
    effective_until: date | None
    section_title: str
    content: str
    sequence: int
    title: str = ""
    source: str = ""


HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def _split_long_paragraph(
        paragraph: str,
        max_chars: int,
) -> list[str]:
    """Split an oversized paragraph without cutting words."""

    words = paragraph.split()
    parts: list[str] = []
    current: list[str] = []
    current_length = 0

    for word in words:
        additional_length = len(word) + (1 if current else 0)

        if current and current_length + additional_length > max_chars:
            parts.append(" ".join(current))
            current = [word]
            current_length = len(word)
        else:
            current.append(word)
            current_length += additional_length

    if current:
        parts.append(" ".join(current))

    return parts


def _split_paragraphs(
        content: str,
        max_chars: int,
) -> list[str]:
    """Split section content into chunks using paragraph boundaries."""

    paragraphs = [
        paragraph.strip()
        for paragraph in re.split(r"\n\s*\n", content)
        if paragraph.strip()
    ]

    parts: list[str] = []

    for paragraph in paragraphs:
        if len(paragraph) <= max_chars:
            parts.append(paragraph)
        else:
            parts.extend(
                _split_long_paragraph(paragraph, max_chars)
            )

    return parts


def chunk_document(
        document: KnowledgeDocument,
        max_chars: int = 1200,
) -> list[KnowledgeChunk]:
    """
    Split a Markdown knowledge document into section-aware chunks.

    Each chunk retains its source document metadata.
    """

    if max_chars <= 0:
        raise ValueError("max_chars must be greater than zero.")

    sections: list[tuple[str, list[str]]] = []

    heading_stack: list[str] = []
    current_title = "Introduction"
    current_lines: list[str] = []

    for line in document.content.splitlines():
        match = HEADING_PATTERN.match(line)

        if match:
            if current_lines:
                sections.append(
                    (current_title, current_lines)
                )

            heading_level = len(match.group(1))
            heading_text = match.group(2).strip()

            heading_stack = heading_stack[:heading_level - 1]
            heading_stack.append(heading_text)

            current_title = " > ".join(heading_stack)
            current_lines = []
        else:
            current_lines.append(line)

    if current_lines:
        sections.append((current_title, current_lines))

    chunks: list[KnowledgeChunk] = []

    for section_title, section_lines in sections:
        section_content = "\n".join(section_lines).strip()

        if not section_content:
            continue

        heading_prefix = f"{section_title}\n\n"

        available_chars = max_chars - len(heading_prefix)

        if available_chars <= 0:
            raise ValueError(
                "max_chars is too small for the section heading."
            )

        paragraphs = _split_paragraphs(
            section_content,
            available_chars,
        )

        current_content = ""

        for paragraph in paragraphs:
            candidate = (
                f"{current_content}\n\n{paragraph}"
                if current_content
                else paragraph
            )

            if len(candidate) <= available_chars:
                current_content = candidate
                continue

            if current_content:
                sequence = len(chunks) + 1

                chunks.append(
                    KnowledgeChunk(
                        chunk_id=(
                            f"{document.document_id}:"
                            f"{document.version}:{sequence:04d}"
                        ),
                        document_id=document.document_id,
                        version=document.version,
                        network_area_id=document.network_area_id,
                        status=document.status,
                        effective_from=document.effective_from,
                        effective_until=document.effective_until,
                        section_title=section_title,
                        content=heading_prefix + current_content,
                        sequence=sequence,
                        title=document.title,
                        source=document.source,
                    )
                )

            current_content = paragraph

        if current_content:
            sequence = len(chunks) + 1

            chunks.append(
                KnowledgeChunk(
                    chunk_id=(
                        f"{document.document_id}:"
                        f"{document.version}:{sequence:04d}"
                    ),
                    document_id=document.document_id,
                    version=document.version,
                    network_area_id=document.network_area_id,
                    status=document.status,
                    effective_from=document.effective_from,
                    effective_until=document.effective_until,
                    section_title=section_title,
                    content=heading_prefix + current_content,
                    sequence=sequence,
                    title=document.title,
                    source=document.source,
                )
            )

    return chunks
