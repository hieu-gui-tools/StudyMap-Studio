"""Reusable cascading Subject / Topic / Outline Set filter bar widget."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from study_map_studio.services.outline_service import OutlineListItem
from study_map_studio.services.subject_service import SubjectOverview, TopicFilterItem
from study_map_studio.ui.context import AppContext


class ScopeFilterBar(QFrame):
    """Cascading filter bar: Môn học -> Chủ đề -> Bộ đề cương."""

    filters_changed = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._updating = False
        self._subjects: list[SubjectOverview] = []
        self._topics: list[TopicFilterItem] = []
        self._outlines: list[OutlineListItem] = []

        self.setObjectName("SubCard")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(8)

        lay.addWidget(QLabel("🔎 Lọc:"))

        lay.addWidget(QLabel("Môn:"))
        self.subject_combo = QComboBox()
        self.subject_combo.setMinimumWidth(140)
        self.subject_combo.setToolTip("Lọc theo Môn học")
        self.subject_combo.currentIndexChanged.connect(self._on_subject_changed)
        lay.addWidget(self.subject_combo, 1)

        lay.addWidget(QLabel("Chủ đề:"))
        self.topic_combo = QComboBox()
        self.topic_combo.setMinimumWidth(150)
        self.topic_combo.setToolTip("Lọc theo Chủ đề (thuộc Môn học đang chọn)")
        self.topic_combo.currentIndexChanged.connect(self._on_topic_changed)
        lay.addWidget(self.topic_combo, 1)

        lay.addWidget(QLabel("Đề cương:"))
        self.outline_combo = QComboBox()
        self.outline_combo.setMinimumWidth(160)
        self.outline_combo.setToolTip("Lọc theo Bộ đề cương")
        self.outline_combo.currentIndexChanged.connect(self._on_outline_changed)
        lay.addWidget(self.outline_combo, 1)

        self.starred_only_btn = QPushButton("★ Quan trọng")
        self.starred_only_btn.setCheckable(True)
        self.starred_only_btn.setChecked(False)
        self.starred_only_btn.setToolTip(
            "Chỉ hiển thị các câu hỏi / Mindmap đã đánh dấu sao (★ Quan trọng / Khó)"
        )
        self.starred_only_btn.toggled.connect(self._on_starred_toggled)
        lay.addWidget(self.starred_only_btn)

        self.count_lbl = QLabel("")
        self.count_lbl.setObjectName("badgePill")
        self.count_lbl.setVisible(False)
        lay.addWidget(self.count_lbl)

        self.reset_btn = QPushButton("↺ Xóa lọc")
        self.reset_btn.setToolTip("Xóa toàn bộ bộ lọc Môn học, Chủ đề và Bộ đề cương")
        self.reset_btn.setEnabled(False)
        self.reset_btn.clicked.connect(self.reset_filters)
        lay.addWidget(self.reset_btn)

    @property
    def subject_id(self) -> str | None:
        val = self.subject_combo.currentData()
        return str(val) if val else None

    @property
    def topic_id(self) -> str | None:
        val = self.topic_combo.currentData()
        return str(val) if val else None

    @property
    def outline_set_id(self) -> str | None:
        val = self.outline_combo.currentData()
        return str(val) if val else None

    @property
    def starred_only(self) -> bool:
        return self.starred_only_btn.isChecked()

    @property
    def has_active_filter(self) -> bool:
        return bool(self.subject_id or self.topic_id or self.outline_set_id or self.starred_only)

    @property
    def scope_label(self) -> str:
        parts: list[str] = []
        if self.subject_id:
            parts.append(self.subject_combo.currentText())
        if self.outline_set_id:
            parts.append(self.outline_combo.currentText())
        elif self.topic_id:
            parts.append(self.topic_combo.currentText())
        if self.starred_only:
            parts.append("★ Quan trọng")
        return " • ".join(parts)

    def set_count_text(self, text: str) -> None:
        cleaned = text.strip()
        self.count_lbl.setText(cleaned)
        self.count_lbl.setVisible(bool(cleaned))

    def reload_options(self, workspace_id: str) -> None:
        """Reload subjects, topics, and outlines from DB while keeping valid selections."""
        prev_subj = self.subject_id
        prev_topic = self.topic_id
        prev_outline = self.outline_set_id

        self._subjects = self._ctx.subject_service.list_subject_overviews(workspace_id)
        self._topics = self._ctx.subject_service.list_workspace_topics(workspace_id)
        self._outlines = self._ctx.outline_service.list_outlines(workspace_id)

        self._updating = True
        try:
            self._populate_subjects(prev_subj)
            self._populate_topics(prev_topic)
            self._populate_outlines(prev_outline)
            self._sync_reset_state()
        finally:
            self._updating = False

    def set_filters(
        self,
        *,
        subject_id: str | None = None,
        topic_id: str | None = None,
        outline_set_id: str | None = None,
        starred_only: bool | None = None,
        emit_signal: bool = True,
    ) -> None:
        self._updating = True
        try:
            self._select_data(self.subject_combo, subject_id)
            self._populate_topics(topic_id)
            self._populate_outlines(outline_set_id)
            if starred_only is not None:
                self.starred_only_btn.setChecked(bool(starred_only))
            self._sync_reset_state()
        finally:
            self._updating = False
        if emit_signal:
            self.filters_changed.emit()

    def reset_filters(self) -> None:
        if not self.has_active_filter:
            return
        self.set_filters(
            subject_id=None,
            topic_id=None,
            outline_set_id=None,
            starred_only=False,
            emit_signal=True,
        )

    def _populate_subjects(self, preferred_id: str | None) -> None:
        self.subject_combo.blockSignals(True)
        try:
            self.subject_combo.clear()
            self.subject_combo.addItem("Tất cả môn học", None)
            for s in self._subjects:
                prefix = f"{s.icon} " if s.icon else ""
                self.subject_combo.addItem(f"{prefix}{s.name}".strip(), s.id)
            self._select_data(self.subject_combo, preferred_id)
        finally:
            self.subject_combo.blockSignals(False)

    def _populate_topics(self, preferred_id: str | None) -> None:
        subj_id = self.subject_id
        self.topic_combo.blockSignals(True)
        try:
            self.topic_combo.clear()
            self.topic_combo.addItem("Tất cả chủ đề", None)
            for t in self._topics:
                if subj_id and t.subject_id != subj_id:
                    continue
                label = t.name if subj_id else f"{t.name} ({t.subject_name})"
                self.topic_combo.addItem(label, t.id)
            self._select_data(self.topic_combo, preferred_id)
        finally:
            self.topic_combo.blockSignals(False)

    def _populate_outlines(self, preferred_id: str | None) -> None:
        subj_id = self.subject_id
        top_id = self.topic_id
        self.outline_combo.blockSignals(True)
        try:
            self.outline_combo.clear()
            self.outline_combo.addItem("Tất cả bộ đề cương", None)
            for o in self._outlines:
                if subj_id and o.subject_id != subj_id:
                    continue
                if top_id and o.topic_id != top_id:
                    continue
                label = o.title if subj_id else f"{o.title} ({o.subject_name})"
                self.outline_combo.addItem(label, o.id)
            self._select_data(self.outline_combo, preferred_id)
        finally:
            self.outline_combo.blockSignals(False)

    @staticmethod
    def _select_data(combo: QComboBox, target_id: str | None) -> None:
        if target_id:
            idx = combo.findData(target_id)
            if idx >= 0:
                combo.setCurrentIndex(idx)
                return
        combo.setCurrentIndex(0)

    def _sync_reset_state(self) -> None:
        self.reset_btn.setEnabled(self.has_active_filter)

    def _on_subject_changed(self, _idx: int) -> None:
        if self._updating:
            return
        self._updating = True
        try:
            prev_topic = self.topic_id
            prev_outline = self.outline_set_id
            self._populate_topics(prev_topic)
            self._populate_outlines(prev_outline)
            self._sync_reset_state()
        finally:
            self._updating = False
        self.filters_changed.emit()

    def _on_topic_changed(self, _idx: int) -> None:
        if self._updating:
            return
        self._updating = True
        try:
            prev_outline = self.outline_set_id
            self._populate_outlines(prev_outline)
            self._sync_reset_state()
        finally:
            self._updating = False
        self.filters_changed.emit()

    def _on_outline_changed(self, _idx: int) -> None:
        if self._updating:
            return
        self._sync_reset_state()
        self.filters_changed.emit()

    def _on_starred_toggled(self, _checked: bool) -> None:
        if self._updating:
            return
        self._sync_reset_state()
        self.filters_changed.emit()
