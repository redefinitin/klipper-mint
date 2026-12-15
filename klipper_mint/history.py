"""Clipboard history storage and management."""

from dataclasses import asdict, dataclass, field
from datetime import datetime
import hashlib
import json
from pathlib import Path
from typing import List, Optional
from urllib.parse import unquote, urlparse


def uri_to_display_path(uri: str) -> str:
    """Convert a file:// URI to a human-readable local path when possible."""
    parsed = urlparse(uri)
    if parsed.scheme == "file":
        return unquote(parsed.path)
    return uri


@dataclass
class ClipItem:
    text: str = ""
    timestamp: str = ""
    pinned: bool = False
    kind: str = "text"  # "text" | "image" | "files"
    uris: List[str] = field(default_factory=list)
    image_path: str = ""
    image_hash: str = ""
    image_width: int = 0
    image_height: int = 0

    @classmethod
    def create(cls, text: str, pinned: bool = False) -> "ClipItem":
        return cls(
            text=text,
            timestamp=datetime.now().isoformat(timespec="seconds"),
            pinned=pinned,
            kind="text",
        )

    @classmethod
    def create_image(
        cls,
        image_path: str,
        image_hash: str,
        width: int,
        height: int,
        pinned: bool = False,
    ) -> "ClipItem":
        return cls(
            text=f"Image ({width}×{height})",
            timestamp=datetime.now().isoformat(timespec="seconds"),
            pinned=pinned,
            kind="image",
            image_path=image_path,
            image_hash=image_hash,
            image_width=width,
            image_height=height,
        )

    @classmethod
    def create_files(cls, uris: List[str], pinned: bool = False) -> "ClipItem":
        paths = [uri_to_display_path(u) for u in uris]
        return cls(
            text="\n".join(paths),
            timestamp=datetime.now().isoformat(timespec="seconds"),
            pinned=pinned,
            kind="files",
            uris=list(uris),
        )

    def key(self) -> str:
        """Stable deduplication and lookup key for this item."""
        if self.kind == "image":
            return f"image:{self.image_hash}"
        if self.kind == "files":
            return "files:" + "\n".join(self.uris)
        return f"text:{self.text}"

    def searchable_text(self) -> str:
        if self.kind == "files":
            return " ".join(self.uris) + " " + self.text
        return self.text


class ClipboardHistory:
    """Manages clipboard history with deduplication, pinning, and JSON persistence."""

    def __init__(self, storage_path: Optional[Path] = None, max_items: int = 50):
        self.max_items = max_items
        if storage_path is None:
            data_dir = Path.home() / ".local" / "share" / "klipper-mint"
            data_dir.mkdir(parents=True, exist_ok=True)
            storage_path = data_dir / "history.json"
        self.storage_path = storage_path
        self.images_dir = self.storage_path.parent / "images"
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self.items: List[ClipItem] = []
        self.load()

    def load(self) -> None:
        if not self.storage_path.exists():
            self.items = []
            return
        try:
            raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
            loaded: List[ClipItem] = []
            for entry in raw:
                if not isinstance(entry, dict):
                    continue
                kind = entry.get("kind", "text")
                if kind not in ("text", "image", "files"):
                    kind = "text"
                if kind == "text" and not isinstance(entry.get("text"), str):
                    continue
                if kind == "image" and not entry.get("image_path"):
                    continue
                if kind == "files" and not isinstance(entry.get("uris"), list):
                    continue
                loaded.append(
                    ClipItem(
                        text=str(entry.get("text", "")),
                        timestamp=str(entry.get("timestamp", "")),
                        pinned=bool(entry.get("pinned", False)),
                        kind=kind,
                        uris=[str(u) for u in entry.get("uris", [])],
                        image_path=str(entry.get("image_path", "")),
                        image_hash=str(entry.get("image_hash", "")),
                        image_width=int(entry.get("image_width", 0)),
                        image_height=int(entry.get("image_height", 0)),
                    )
                )
            self.items = loaded
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
            self.items = []

    def save(self) -> None:
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [asdict(item) for item in self.items]
        self.storage_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _add_item(self, new_item: ClipItem) -> bool:
        new_key = new_item.key()
        existing_pinned = False
        for idx, item in enumerate(self.items):
            if item.key() == new_key:
                if idx == 0:
                    return False
                existing_pinned = item.pinned
                self.items.pop(idx)
                break

        new_item.pinned = existing_pinned
        self.items.insert(0, new_item)
        self._enforce_limit()
        self._cleanup_orphaned_images()
        self.save()
        return True

    def add(self, text: str) -> bool:
        """Add text to history. Returns True if history changed."""
        if not text or not text.strip():
            return False
        return self._add_item(ClipItem.create(text=text))

    def add_image(self, png_bytes: bytes, width: int, height: int) -> bool:
        """Persist PNG bytes and add an image entry to history."""
        if not png_bytes:
            return False
        digest = hashlib.sha256(png_bytes).hexdigest()
        self.images_dir.mkdir(parents=True, exist_ok=True)
        img_file = self.images_dir / f"{digest}.png"
        if not img_file.exists():
            img_file.write_bytes(png_bytes)
        item = ClipItem.create_image(
            image_path=str(img_file),
            image_hash=digest,
            width=width,
            height=height,
        )
        return self._add_item(item)

    def add_files(self, uris: List[str]) -> bool:
        """Add copied file/document URIs to history."""
        cleaned = [u.strip() for u in uris if u and u.strip()]
        if not cleaned:
            return False
        return self._add_item(ClipItem.create_files(cleaned))

    def promote(self, target: ClipItem) -> None:
        """Move an existing item to the top of history."""
        target_key = target.key()
        for idx, item in enumerate(self.items):
            if item.key() == target_key:
                if idx == 0:
                    return
                moved = self.items.pop(idx)
                moved.timestamp = datetime.now().isoformat(timespec="seconds")
                self.items.insert(0, moved)
                self.save()
                return

    def _enforce_limit(self) -> None:
        if len(self.items) <= self.max_items:
            return
        pinned = [item for item in self.items if item.pinned]
        unpinned = [item for item in self.items if not item.pinned]
        allowed_unpinned = max(0, self.max_items - len(pinned))
        kept_unpinned = set(id(item) for item in unpinned[:allowed_unpinned])
        self.items = [
            item for item in self.items if item.pinned or id(item) in kept_unpinned
        ]

    def _cleanup_orphaned_images(self) -> None:
        if not self.images_dir.exists():
            return
        active_paths = {
            Path(item.image_path).resolve()
            for item in self.items
            if item.kind == "image" and item.image_path
        }
        for path in self.images_dir.glob("*.png"):
            if path.resolve() not in active_paths:
                try:
                    path.unlink()
                except OSError:
                    pass

    def toggle_pin(self, item_key: str) -> None:
        for item in self.items:
            if item.key() == item_key:
                item.pinned = not item.pinned
                self.save()
                return

    def remove(self, item_key: str) -> None:
        self.items = [item for item in self.items if item.key() != item_key]
        self._cleanup_orphaned_images()
        self.save()

    def clear_unpinned(self) -> None:
        self.items = [item for item in self.items if item.pinned]
        self._cleanup_orphaned_images()
        self.save()

    def clear_all(self) -> None:
        self.items = []
        self._cleanup_orphaned_images()
        self.save()

    def search(self, query: str) -> List[ClipItem]:
        """Return items matching query, with pinned items first."""
        q = query.strip().lower()
        if not q:
            filtered = list(self.items)
        else:
            filtered = [
                item for item in self.items if q in item.searchable_text().lower()
            ]
        pinned = [item for item in filtered if item.pinned]
        unpinned = [item for item in filtered if not item.pinned]
        return pinned + unpinned
