import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from devclean.domain.entities.cleanup_decision import CleanupDecision
from devclean.domain.enums.risk_level import RiskLevel


@dataclass(frozen=True)
class CleanupAction:
    """A specific operation to be executed during cleanup."""

    id: uuid.UUID
    decision: CleanupDecision
    requires_confirmation: bool


@dataclass(frozen=True)
class CleanupPlan:
    """A transactional blueprint for a cleanup execution."""

    id: uuid.UUID
    actions: tuple[CleanupAction, ...]
    estimated_reclaimable_bytes: int
    risk_summary: dict[RiskLevel, int]
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
