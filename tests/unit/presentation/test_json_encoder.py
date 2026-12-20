import json
from datetime import datetime, timezone
from pathlib import Path

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel
from devclean.presentation.formatters.json_encoder import DevCleanJSONEncoder


def test_encoder_serializes_datetime_and_domain_entities():
    item = AuditItem(
        path=Path("cache") / "pip",
        size_bytes=123,
        category=Category.PYTHON_CACHE,
        risk_level=RiskLevel.SAFE,
        description="Pip cache",
        confidence=ConfidenceLevel.VERIFIED,
        last_modified=datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc),
    )

    payload = json.loads(json.dumps({"item": item}, cls=DevCleanJSONEncoder))

    assert payload["item"]["last_modified"] == "2026-01-02T03:04:05+00:00"
    assert payload["item"]["path"] == str(Path("cache") / "pip")
    assert payload["item"]["category"] == "python_cache"
    assert payload["item"]["risk_level"] == "safe"
