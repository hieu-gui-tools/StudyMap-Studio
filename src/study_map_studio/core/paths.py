"""Filesystem paths for user data, settings, backups, logs, and bundled assets."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


def get_project_root() -> Path:
    """Return repository/package root directory, supporting PyInstaller _MEIPASS."""
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[3]


def resolve_app_icon_path() -> Path | None:
    """Locate the multi-resolution application icon across dev and frozen builds."""
    root = get_project_root()
    candidates = [
        root / "assets" / "app_icon.ico",
        root / "resources" / "icons" / "app_icon.ico",
        root / "assets" / "app_icon.png",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


@dataclass(slots=True)
class DataPaths:
    """Manages `%LOCALAPPDATA%/StudyMapStudio/` subdirectories."""

    root: Path
    database_dir: Path
    documents_dir: Path
    exports_dir: Path
    backups_dir: Path
    cache_dir: Path
    logs_dir: Path
    settings_dir: Path

    @classmethod
    def resolve(cls, override_root: Path | str | None = None) -> DataPaths:
        if override_root is not None:
            root = Path(override_root)
        elif env_root := os.environ.get("STUDYMAP_DATA_DIR"):
            root = Path(env_root)
        else:
            local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
            root = Path(local_app_data) / "StudyMapStudio"

        paths = cls(
            root=root,
            database_dir=root / "database",
            documents_dir=root / "documents",
            exports_dir=root / "exports",
            backups_dir=root / "backups",
            cache_dir=root / "cache",
            logs_dir=root / "logs",
            settings_dir=root / "settings",
        )
        paths.ensure_dirs()
        return paths

    def ensure_dirs(self) -> None:
        for directory in (
            self.root,
            self.database_dir,
            self.documents_dir,
            self.exports_dir,
            self.backups_dir,
            self.cache_dir,
            self.logs_dir,
            self.settings_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

    @property
    def db_path(self) -> Path:
        return self.database_dir / "studymap.db"

    @property
    def config_path(self) -> Path:
        return self.settings_dir / "config.json"

    @property
    def log_path(self) -> Path:
        return self.logs_dir / "studymap.log"
