"""Shared pytest fixtures for StudyMap Studio unit, integration, and GUI tests."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest

os.environ.setdefault("STUDYMAP_TESTING", "1")

from study_map_studio.app import build_context
from study_map_studio.core.paths import DataPaths
from study_map_studio.ui.context import AppContext


@pytest.fixture
def app_ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AppContext:
    monkeypatch.setenv("STUDYMAP_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDYMAP_INSTANCE_KEY", f"StudyMapTest.{uuid.uuid4().hex}")
    monkeypatch.setenv("STUDYMAP_TESTING", "1")

    ctx = build_context(DataPaths.resolve(tmp_path))
    yield ctx
    ctx.db.dispose()
