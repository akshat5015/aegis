"""Short-term workflow-scoped working memory."""

from __future__ import annotations

from typing import Any


class ShortTermMemory:
    """Maintains structured working context for a single active workflow execution."""

    def __init__(self, initial: dict[str, Any] | None = None) -> None:
        self._store: dict[str, Any] = dict(initial or {})

    def set(self, key: str, value: Any) -> None:
        self._store[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        return self._store.get(key, default)

    def append_note(self, category: str, text: str) -> None:
        notes = self._store.setdefault("notes", [])
        notes.append({"category": category, "text": text})
        # Bound short-term note buffer
        if len(notes) > 100:
            self._store["notes"] = notes[-100:]

    def snapshot(self) -> dict[str, Any]:
        return dict(self._store)
