"""Programmatic Alembic migration runner."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config


def run_migrations(db_url: str) -> None:
    """Apply all pending Alembic migrations up to head."""
    migrations_dir = Path(__file__).resolve().parent
    project_root = Path(__file__).resolve().parents[4]
    alembic_ini = project_root / "alembic.ini"

    cfg = Config(str(alembic_ini)) if alembic_ini.is_file() else Config()
    cfg.set_main_option("script_location", str(migrations_dir))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")
