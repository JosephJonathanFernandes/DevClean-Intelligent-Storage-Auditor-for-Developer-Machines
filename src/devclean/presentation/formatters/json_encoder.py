import json
from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from enum import Enum
from pathlib import Path
from typing import Any, cast
from uuid import UUID


class DevCleanJSONEncoder(json.JSONEncoder):
    """Encodes DevClean domain entities to JSON securely."""

    def default(self, obj: object) -> object:
        if is_dataclass(obj) and not isinstance(obj, type):
            return asdict(cast(Any, obj))
        if isinstance(obj, (datetime, date)):
            return obj.isoformat()
        if isinstance(obj, Enum):
            return obj.value
        if isinstance(obj, UUID):
            return str(obj)
        if isinstance(obj, Path):
            return str(obj)
        return super().default(obj)
