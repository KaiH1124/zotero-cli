"""Session state management — undo/redo stack persisted to disk."""

import json
from pathlib import Path

SESSION_FILE = Path.home() / ".cli-anything-pyzotero" / "session.json"
MAX_UNDO = 50


class Session:
    """Tracks reversible operations for undo/redo support."""

    def __init__(self):
        self.undo_stack: list[dict] = []
        self.redo_stack: list[dict] = []
        self._load()

    def _load(self) -> None:
        if SESSION_FILE.exists():
            try:
                with open(SESSION_FILE) as f:
                    data = json.load(f)
                self.undo_stack = data.get("undo_stack", [])
                self.redo_stack = data.get("redo_stack", [])
            except Exception:
                self.undo_stack = []
                self.redo_stack = []

    def _save(self) -> None:
        SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(SESSION_FILE, "w") as f:
            json.dump(
                {
                    "undo_stack": self.undo_stack[-MAX_UNDO:],
                    "redo_stack": self.redo_stack[-MAX_UNDO:],
                },
                f,
                indent=2,
            )

    def record(self, operation: dict) -> None:
        """Record an operation for potential undo."""
        self.undo_stack.append(operation)
        if len(self.undo_stack) > MAX_UNDO:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self._save()

    def pop_undo(self) -> dict | None:
        """Pop the most recent operation for undo."""
        if not self.undo_stack:
            return None
        op = self.undo_stack.pop()
        self.redo_stack.append(op)
        self._save()
        return op

    def pop_redo(self) -> dict | None:
        """Pop the most recently undone operation for redo."""
        if not self.redo_stack:
            return None
        op = self.redo_stack.pop()
        self.undo_stack.append(op)
        self._save()
        return op

    def history(self) -> list[dict]:
        """Return a copy of the undo stack (oldest first)."""
        return list(self.undo_stack)

    def clear(self) -> None:
        """Clear both stacks."""
        self.undo_stack.clear()
        self.redo_stack.clear()
        self._save()

    @property
    def can_undo(self) -> bool:
        return len(self.undo_stack) > 0

    @property
    def can_redo(self) -> bool:
        return len(self.redo_stack) > 0
