import json
from dataclasses import asdict, is_dataclass
from enum import Enum
from pathlib import Path
from uuid import UUID


class DevCleanJSONEncoder(json.JSONEncoder):
    """Encodes DevClean domain entities to JSON securely."""
    def default(self, obj):
        if is_dataclass(obj):
            return asdict(obj)
        if isinstance(obj, Enum):
            return obj.value
        if isinstance(obj, UUID):
            return str(obj)
        if isinstance(obj, Path):
            return str(obj)
        return super().default(obj)
