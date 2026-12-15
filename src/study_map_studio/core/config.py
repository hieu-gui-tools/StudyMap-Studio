"""Thread-safe atomic JSON configuration manager."""

from __future__ import annotations

import copy
import json
import os
import threading
import uuid
from pathlib import Path
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    "theme": "light",
    "default_mindmap_theme": "ocean_blue",
    "default_connector_style": "bezier",
    "autosave_interval_ms": 2500,
    "minimize_to_tray_on_close": False,
    "window_width": 1380,
    "window_height": 860,
    "window_x": None,
    "window_y": None,
    "window_maximized": False,
    "answer_overlay_width": 480,
    "active_workspace_id": None,
    "last_opened_mindmap_id": None,
    "language": "vi",
    "default_pdf_export_dir": "",
    "ai_provider": "none",
    "ai_api_key": "",
    "ai_base_url": "",
    "ai_model": "",
    "study_center_state": {},
}


class ConfigManager:
    """Thread-safe persistent JSON configuration with atomic os.replace writes."""

    def __init__(self, config_path: Path) -> None:
        self._path = Path(config_path)
        self._lock = threading.RLock()
        self._data: dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> dict[str, Any]:
        with self._lock:
            merged = copy.deepcopy(DEFAULT_CONFIG)
            if self._path.is_file():
                try:
                    raw = json.loads(self._path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        merged.update(raw)
                except Exception:
                    pass
            # Safety guard: enforce boolean defaults properly
            merged["minimize_to_tray_on_close"] = bool(
                merged.get("minimize_to_tray_on_close", False)
            )
            if merged.get("theme") not in ("light", "dark"):
                merged["theme"] = "light"
            self._data = merged
            return copy.deepcopy(self._data)

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return copy.deepcopy(self._data.get(key, default))

    def set(self, key: str, value: Any, persist: bool = True) -> None:
        with self._lock:
            self._data[key] = value
            if persist:
                self.save()

    def update(self, values: dict[str, Any], persist: bool = True) -> None:
        with self._lock:
            self._data.update(values)
            if persist:
                self.save()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data)

    def save(self) -> None:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self._path.with_name(f".{self._path.name}.{uuid.uuid4().hex}.tmp")
            payload = json.dumps(self._data, ensure_ascii=False, indent=2)
            with open(tmp_path, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, self._path)
