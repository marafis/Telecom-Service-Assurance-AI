
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, model_validator


class ExecutionStatus(str, Enum):
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class OutcomeStatus(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class FailureCode(str, Enum):
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    ACCESS_DENIED = "ACCESS_DENIED"
    NOT_FOUND = "NOT_FOUND"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    UNKNOWN_ERROR = "UNKNOWN_ERROR"


# -----------------------------
# Operational data models
# -----------------------------

class CustomerFinding(BaseModel):
    customer_id: str
    name: str
    region: str
    contact_preference: str


class SubscriptionFinding(BaseModel):
    subscription_id: str
    customer_id: str
    service_type: str
    plan: str
    status: str
    network_area_id: str


class NetworkHealthFinding(BaseModel):
    network_area_id: str
    region: str
    technology: str
    health_status: str

    utilization_percent: float = Field(ge=0, le=100)
    latency_ms: float = Field(ge=0)
    packet_loss_percent: float = Field(ge=0, le=100)

    last_updated: datetime


class IncidentFinding(BaseModel):
    incident_id: str
    network_area_id: str
    title: str
    severity: str
    status: str
    description: str
    created_at: datetime
    resolved_at: datetime | None = None


# -----------------------------
# Investigation report models
# -----------------------------

class SourceFailure(BaseModel):
    source: str
    error_code: FailureCode
    message: str


class SourceSummary(BaseModel):
    attempted: int = Field(ge=0)
    successful: int = Field(ge=0)
    failed: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_counts(self):
        if self.successful + self.failed != self.attempted:
            raise ValueError(
                "Successful and failed counts must equal attempted count."
            )
        return self


class InvestigationFindings(BaseModel):
    customer: CustomerFinding | None = None

    # None means retrieval failed or was not performed.
    # [] means retrieval succeeded but found no subscriptions.
    subscriptions: list[SubscriptionFinding] | None = None

    # Multiple subscriptions may belong to different network areas.
    network_health: list[NetworkHealthFinding] | None = None

    incidents: list[IncidentFinding] | None = None


class InvestigationReport(BaseModel):
    investigation_id: str
    execution_status: ExecutionStatus
    outcome_status: OutcomeStatus
    summary: str
    sources: SourceSummary
    findings: InvestigationFindings
    failures: list[SourceFailure] = Field(default_factory=list)
    orchestration_failure: SourceFailure | None = None
    recommendations: list[str] = Field(default_factory=list)
