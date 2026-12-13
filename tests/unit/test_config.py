"""Unit tests for ConfigManager atomic persistence, thread safety, and defaults."""

from __future__ import annotations

import threading
from pathlib import Path

from study_map_studio.core.config import ConfigManager


def test_config_defaults_and_atomic_persistence(tmp_path: Path) -> None:
    cfg_path = tmp_path / "settings" / "config.json"
    cfg = ConfigManager(cfg_path)

    assert cfg.get("theme") == "light"
    assert cfg.get("minimize_to_tray_on_close") is False
    assert cfg.get("window_x") is None
    assert cfg.get("window_y") is None

    cfg.update({"theme": "dark", "window_x": 120, "window_y": 80}, persist=True)

    reloaded = ConfigManager(cfg_path)
    assert reloaded.get("theme") == "dark"
    assert reloaded.get("window_x") == 120
    assert reloaded.get("window_y") == 80
    assert reloaded.get("minimize_to_tray_on_close") is False


def test_config_thread_safety(tmp_path: Path) -> None:
    cfg = ConfigManager(tmp_path / "config.json")
    errors: list[Exception] = []

    def worker(idx: int) -> None:
        try:
            for step in range(10):
                cfg.set(f"k_{idx}_{step}", step, persist=True)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
