"""Clipboard history storage and management."""

from dataclasses import dataclass, asdict
from datetime import datetime
import json
from pathlib import Path
from typing import List, Optional


@dataclass
class ClipItem:
    text: str
    timestamp: str
    pinned: bool = False

    @classmethod
    def create(cls, text: str, pinned: bool = False) -> "ClipItem":
        return cls(
            text=text,
            timestamp=datetime.now().isoformat(timespec="seconds"),
            pinned=pinned,
        )


class ClipboardHistory:
    """Manages clipboard history with deduplication, pinning, and JSON persistence."""

    def __init__(self, storage_path: Optional[Path] = None, max_items: int = 50):
        self.max_items = max_items
        if storage_path is None:
            data_dir = Path.home() / ".local" / "share" / "klipper-mint"
            data_dir.mkdir(parents=True, exist_ok=True)
            storage_path = data_dir / "history.json"
        self.storage_path = storage_path
        self.items: List[ClipItem] = []
        self.load()

    def load(self) -> None:
        if not self.storage_path.exists():
            self.items = []
            return
        try:
            raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
            self.items = [
                ClipItem(
                    text=entry["text"],
                    timestamp=entry.get("timestamp", ""),
                    pinned=bool(entry.get("pinned", False)),
                )
                for entry in raw
                if isinstance(entry, dict) and isinstance(entry.get("text"), str)
            ]
        except (OSError, json.JSONDecodeError, KeyError):
            self.items = []

    def save(self) -> None:
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [asdict(item) for item in self.items]
        self.storage_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def add(self, text: str) -> bool:
        """Add text to history. Returns True if history changed."""
        if not text or not text.strip():
            return False

        existing_pinned = False
        for idx, item in enumerate(self.items):
            if item.text == text:
                if idx == 0:
                    return False
                existing_pinned = item.pinned
                self.items.pop(idx)
                break

        new_item = ClipItem.create(text=text, pinned=existing_pinned)
        self.items.insert(0, new_item)
        self._enforce_limit()
        self.save()
        return True

    def _enforce_limit(self) -> None:
        if len(self.items) <= self.max_items:
            return
        pinned = [item for item in self.items if item.pinned]
        unpinned = [item for item in self.items if not item.pinned]
        allowed_unpinned = max(0, self.max_items - len(pinned))
        # Preserve original relative order while trimming oldest unpinned items
        kept_unpinned = set(id(item) for item in unpinned[:allowed_unpinned])
        self.items = [
            item for item in self.items if item.pinned or id(item) in kept_unpinned
        ]

    def toggle_pin(self, text: str) -> None:
        for item in self.items:
            if item.text == text:
                item.pinned = not item.pinned
                self.save()
                return

    def remove(self, text: str) -> None:
        self.items = [item for item in self.items if item.text != text]
        self.save()

    def clear_unpinned(self) -> None:
        self.items = [item for item in self.items if item.pinned]
        self.save()

    def clear_all(self) -> None:
        self.items = []
        self.save()

    def search(self, query: str) -> List[ClipItem]:
        """Return items matching query, with pinned items first."""
        q = query.strip().lower()
        if not q:
            filtered = list(self.items)
        else:
            filtered = [item for item in self.items if q in item.text.lower()]
        pinned = [item for item in filtered if item.pinned]
        unpinned = [item for item in filtered if not item.pinned]
        return pinned + unpinned
