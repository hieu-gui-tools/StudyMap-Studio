"""Application-wide Qt EventBus for decoupled UI synchronization."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class EventBus(QObject):
    """Typed Qt signals connecting services/pages without tight coupling."""

    workspace_changed = Signal(str)
    subjects_changed = Signal()
    outlines_changed = Signal()
    questions_changed = Signal(str)  # outline_set_id or ""
    mindmap_changed = Signal(str)  # mindmap_id or ""

    # Cross-page navigation requests
    open_subject_requested = Signal(str)  # subject_id
    open_outline_requested = Signal(str, str)  # outline_set_id, question_id
    open_mindmap_requested = Signal(str)  # mindmap_id
    navigate_page_requested = Signal(str)  # page key
