
from datetime import date
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class KnowledgeDocumentStatus(str, Enum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    SUPERSEDED = "SUPERSEDED"
    RETIRED = "RETIRED"


class KnowledgeDocument(BaseModel):
    """
    Represents a versioned knowledge document used by the RAG system.
    """

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    document_id: str = Field(
        min_length=1,
        description="Unique identifier of the knowledge document.",
    )

    version: str = Field(
        min_length=1,
        description="Document version.",
    )

    title: str = Field(
        min_length=1,
        description="Human-readable document title.",
    )

    network_area_id: str = Field(
        min_length=1,
        description="Network area to which the document applies.",
    )

    status: KnowledgeDocumentStatus

    effective_from: date

    effective_until: date | None = None

    source: str = Field(
        min_length=1,
        description="Original document source or filename.",
    )

    content: str = Field(
        min_length=1,
        description="Full extracted document content.",
    )

    @model_validator(mode="after")
    def validate_effective_dates(self):
        if (
                self.effective_until is not None
                and self.effective_until < self.effective_from
        ):
            raise ValueError(
                "effective_until cannot be earlier than effective_from."
            )

        return self
