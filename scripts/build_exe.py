"""PyInstaller packaging script for StudyMap Studio Windows 64-bit executable."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    main_py = project_root / "main.py"
    icon_ico = project_root / "assets" / "app_icon.ico"
    migrations_dir = project_root / "src" / "study_map_studio" / "database" / "migrations"
    alembic_ini = project_root / "alembic.ini"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--windowed",
        "--name",
        "StudyMapStudio",
        "--icon",
        str(icon_ico),
        "--add-data",
        f"{icon_ico.parent};assets",
        "--add-data",
        f"{migrations_dir};study_map_studio/database/migrations",
        "--add-data",
        f"{alembic_ini};.",
        "--hidden-import",
        "study_map_studio.database.migrations.versions.0001_phase1_core_schema",
        "--hidden-import",
        "study_map_studio.database.migrations.versions.0002_phase2_documents",
        "--hidden-import",
        "study_map_studio.database.migrations.versions.0003_phase3_exports_and_templates",
        "--hidden-import",
        "study_map_studio.database.migrations.versions.0004_phase4_learning_center",
        str(main_py),
    ]
    print("PyInstaller command ready:")
    print(" ".join(cmd))
    if "--run" in sys.argv:
        return subprocess.call(cmd, cwd=str(project_root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
