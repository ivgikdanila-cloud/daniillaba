from typing import Any, Dict


class IdempotencyStore:
    def __init__(self):
        self._data: Dict[str, Any] = {}

    def get(self, key: str):
        return self._data.get(key)

    def put(self, key: str, value: Any):
        self._data[key] = value


idempotency_store = IdempotencyStore()