"""My Subjects Page: Subject CRUD/archive/reorder + Courses, Topics & direct Mindmaps."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.services.subject_service import SubjectOverview
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.dialogs.course_topic_dialog import CourseOrTopicDialog
from study_map_studio.ui.dialogs.mindmap_dialogs import CreateMindmapDialog
from study_map_studio.ui.dialogs.outline_dialog import OutlineDialog
from study_map_studio.ui.dialogs.subject_dialog import SubjectDialog
from study_map_studio.ui.widgets.page_header import PageHeaderBar


class SubjectsPage(QWidget):
    open_search_requested = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setObjectName("subjectsPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self._overviews: list[SubjectOverview] = []
        self._selected_subject_id: str | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(12)

        self.header = PageHeaderBar(
            title="Quản lý Môn học, Học phần & Chủ đề",
            subtitle="Tổ chức cây kiến thức linh hoạt theo từng môn học và liên kết đề cương.",
            breadcrumb="StudyMap Studio  ›  Môn học của tôi",
        )
        self.header.search_requested.connect(self.open_search_requested.emit)
        self.header.quick_create_subject.connect(self.create_subject_dialog)
        outer.addWidget(self.header)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        outer.addWidget(splitter, 1)

        # Left column: Subjects list
        left_card = QFrame()
        left_card.setObjectName("SectionCard")
        left_lay = QVBoxLayout(left_card)
        left_lay.setContentsMargins(14, 12, 14, 12)
        left_lay.setSpacing(8)

        top_left = QHBoxLayout()
        lbl = QLabel("📘 Danh sách môn học")
        lbl.setObjectName("sectionTitle")
        top_left.addWidget(lbl, 1)
        new_btn = QPushButton("➕ Môn mới")
        new_btn.setObjectName("primaryBtn")
        new_btn.clicked.connect(self.create_subject_dialog)
        top_left.addWidget(new_btn)
        left_lay.addLayout(top_left)

        self.show_archived_chk = QCheckBox("Hiển thị môn đã lưu trữ")
        self.show_archived_chk.toggled.connect(lambda _c: self.refresh_data())
        left_lay.addWidget(self.show_archived_chk)

        self.subject_list = QListWidget()
        self.subject_list.currentRowChanged.connect(self._on_subject_row_changed)
        left_lay.addWidget(self.subject_list, 1)

        ord_row = QHBoxLayout()
        self.up_btn = QPushButton("⬆ Lên")
        self.up_btn.clicked.connect(lambda: self._move_subject(-1))
        self.down_btn = QPushButton("⬇ Xuống")
        self.down_btn.clicked.connect(lambda: self._move_subject(1))
        self.edit_subj_btn = QPushButton("✏ Sửa")
        self.edit_subj_btn.clicked.connect(self._edit_selected_subject)
        self.arch_subj_btn = QPushButton("📦 Lưu trữ")
        self.arch_subj_btn.clicked.connect(self._toggle_archive_selected)
        self.del_subj_btn = QPushButton("🗑 Xóa")
        self.del_subj_btn.setObjectName("dangerBtn")
        self.del_subj_btn.clicked.connect(self._delete_selected_subject)
        for b in (self.up_btn, self.down_btn, self.edit_subj_btn, self.arch_subj_btn, self.del_subj_btn):
            ord_row.addWidget(b)
        left_lay.addLayout(ord_row)
        splitter.addWidget(left_card)

        # Right column: Subject details (Courses, Topics, Outlines)
        right_card = QFrame()
        right_card.setObjectName("SectionCard")
        right_lay = QVBoxLayout(right_card)
        right_lay.setContentsMargins(16, 14, 16, 14)
        right_lay.setSpacing(10)

        self.detail_title = QLabel("Chọn một môn học để xem chi tiết")
        self.detail_title.setObjectName("sectionTitle")
        right_lay.addWidget(self.detail_title)

        self.detail_stats = QLabel("")
        self.detail_stats.setObjectName("mutedLabel")
        self.detail_stats.setWordWrap(True)
        right_lay.addWidget(self.detail_stats)

        # Courses section
        c_hdr = QHBoxLayout()
        c_lbl = QLabel("📂 Học phần (Courses / Modules)")
        c_lbl.setStyleSheet("font-weight: 700;")
        c_hdr.addWidget(c_lbl, 1)
        add_c_btn = QPushButton("+ Học phần")
        add_c_btn.clicked.connect(self._add_course)
        edit_c_btn = QPushButton("Sửa")
        edit_c_btn.clicked.connect(self._edit_course)
        del_c_btn = QPushButton("Xóa")
        del_c_btn.clicked.connect(self._delete_course)
        c_hdr.addWidget(add_c_btn)
        c_hdr.addWidget(edit_c_btn)
        c_hdr.addWidget(del_c_btn)
        right_lay.addLayout(c_hdr)

        self.course_list = QListWidget()
        self.course_list.setMaximumHeight(150)
        right_lay.addWidget(self.course_list)

        # Topics section
        t_hdr = QHBoxLayout()
        t_lbl = QLabel("🧩 Chủ đề (Topics)")
        t_lbl.setStyleSheet("font-weight: 700;")
        t_hdr.addWidget(t_lbl, 1)
        add_t_btn = QPushButton("+ Chủ đề")
        add_t_btn.clicked.connect(self._add_topic)
        mm_t_btn = QPushButton("🗺 Tạo Mindmap chủ đề")
        mm_t_btn.setObjectName("primaryBtn")
        mm_t_btn.clicked.connect(self._create_topic_mindmap)
        del_t_btn = QPushButton("Xóa")
        del_t_btn.clicked.connect(self._delete_topic)
        t_hdr.addWidget(add_t_btn)
        t_hdr.addWidget(mm_t_btn)
        t_hdr.addWidget(del_t_btn)
        right_lay.addLayout(t_hdr)

        self.topic_list = QListWidget()
        self.topic_list.setMaximumHeight(165)
        right_lay.addWidget(self.topic_list)

        # Outlines linked to subject
        o_hdr = QHBoxLayout()
        o_lbl = QLabel("📑 Bộ đề cương thuộc môn học")
        o_lbl.setStyleSheet("font-weight: 700;")
        o_hdr.addWidget(o_lbl, 1)
        add_o_btn = QPushButton("+ Bộ đề cương")
        add_o_btn.setObjectName("primaryBtn")
        add_o_btn.clicked.connect(self._create_outline_for_subject)
        open_o_btn = QPushButton("Mở đề cương")
        open_o_btn.clicked.connect(self._open_selected_outline)
        o_hdr.addWidget(add_o_btn)
        o_hdr.addWidget(open_o_btn)
        right_lay.addLayout(o_hdr)

        self.outline_list = QListWidget()
        self.outline_list.itemDoubleClicked.connect(lambda _i: self._open_selected_outline())
        right_lay.addWidget(self.outline_list, 1)

        splitter.addWidget(right_card)
        splitter.setSizes([380, 620])

    def select_subject(self, subject_id: str) -> None:
        self._selected_subject_id = subject_id
        self.refresh_data()

    def refresh_data(self) -> None:
        self._overviews = self._ctx.subject_service.list_subject_overviews(
            self._ctx.workspace_id,
            include_archived=self.show_archived_chk.isChecked(),
        )
        self.subject_list.blockSignals(True)
        self.subject_list.setUpdatesEnabled(False)
        try:
            self.subject_list.clear()
            target_row = 0 if self._overviews else -1
            for idx, ov in enumerate(self._overviews):
                arch_tag = " [Lưu trữ]" if ov.is_archived else ""
                item = QListWidgetItem(
                    f"{ov.icon} {ov.name}{arch_tag}\n"
                    f"   {ov.course_count} học phần • {ov.outline_count} đề cương • {ov.question_count} câu hỏi"
                )
                item.setData(Qt.ItemDataRole.UserRole, ov.id)
                self.subject_list.addItem(item)
                if ov.id == self._selected_subject_id:
                    target_row = idx
            if target_row >= 0:
                self.subject_list.setCurrentRow(target_row)
                self._selected_subject_id = self._overviews[target_row].id
            else:
                self._selected_subject_id = None
        finally:
            self.subject_list.setUpdatesEnabled(True)
            self.subject_list.blockSignals(False)

        self._refresh_subject_details()

    def _on_subject_row_changed(self, row: int) -> None:
        if 0 <= row < len(self._overviews):
            self._selected_subject_id = self._overviews[row].id
        else:
            self._selected_subject_id = None
        self._refresh_subject_details()

    def _current_overview(self) -> SubjectOverview | None:
        for ov in self._overviews:
            if ov.id == self._selected_subject_id:
                return ov
        return None

    def _refresh_subject_details(self) -> None:
        self.course_list.clear()
        self.topic_list.clear()
        self.outline_list.clear()

        ov = self._current_overview()
        if ov is None:
            self.detail_title.setText("Chưa chọn môn học")
            self.detail_stats.setText("Hãy tạo hoặc chọn một môn học ở danh sách bên trái.")
            return

        self.detail_title.setText(f"{ov.icon}  {ov.name} ({ov.code})" if ov.code else f"{ov.icon}  {ov.name}")
        self.detail_stats.setText(
            f"{ov.description or 'Chưa có mô tả.'}\n"
            f"Thống kê: {ov.course_count} học phần • {ov.topic_count} chủ đề • "
            f"{ov.outline_count} bộ đề cương • {ov.question_count} câu hỏi • "
            f"{ov.mindmap_count} Mindmap"
        )
        self.arch_subj_btn.setText("📤 Bỏ lưu trữ" if ov.is_archived else "📦 Lưu trữ")

        courses = self._ctx.subject_service.list_courses(ov.id)
        course_names = {c.id: c.name for c in courses}
        for c in courses:
            item = QListWidgetItem(f"📂 {c.name}" + (f" — {c.description}" if c.description else ""))
            item.setData(Qt.ItemDataRole.UserRole, c.id)
            self.course_list.addItem(item)

        topics = self._ctx.subject_service.list_topics(ov.id)
        for t in topics:
            scope = course_names.get(t.course_id or "", "Trực thuộc môn")
            item = QListWidgetItem(f"🧩 {t.name}  [{scope}]")
            item.setData(Qt.ItemDataRole.UserRole, t.id)
            self.topic_list.addItem(item)

        outlines = self._ctx.outline_service.list_outlines(self._ctx.workspace_id, subject_id=ov.id)
        for o in outlines:
            item = QListWidgetItem(
                f"📑 {o.title}  ({o.question_count} câu hỏi • {o.mindmap_count} Mindmap)"
            )
            item.setData(Qt.ItemDataRole.UserRole, o.id)
            self.outline_list.addItem(item)

    def create_subject_dialog(self) -> None:
        dlg = SubjectDialog(self)
        if dlg.exec() == SubjectDialog.DialogCode.Accepted:
            vals = dlg.values()
            subj = self._ctx.subject_service.create_subject(self._ctx.workspace_id, **vals)
            self._selected_subject_id = subj.id
            self._ctx.event_bus.subjects_changed.emit()

    def _edit_selected_subject(self) -> None:
        ov = self._current_overview()
        if ov is None:
            return
        dlg = SubjectDialog(
            self,
            title_window="Chỉnh sửa môn học",
            name=ov.name,
            code=ov.code,
            description=ov.description,
            icon=ov.icon,
            color=ov.color,
        )
        if dlg.exec() == SubjectDialog.DialogCode.Accepted:
            self._ctx.subject_service.update_subject(ov.id, **dlg.values())
            self._ctx.event_bus.subjects_changed.emit()

    def _toggle_archive_selected(self) -> None:
        ov = self._current_overview()
        if ov is None:
            return
        self._ctx.subject_service.toggle_archive_subject(ov.id, not ov.is_archived)
        self._ctx.event_bus.subjects_changed.emit()

    def _delete_selected_subject(self) -> None:
        ov = self._current_overview()
        if ov is None:
            return
        ans = QMessageBox.question(
            self,
            "Xóa môn học",
            f"Bạn có chắc chắn muốn xóa môn '{ov.name}' cùng toàn bộ học phần, đề cương và Mindmap thuộc môn này?",
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._ctx.subject_service.delete_subject(ov.id)
            self._selected_subject_id = None
            self._ctx.event_bus.subjects_changed.emit()

    def _move_subject(self, delta: int) -> None:
        row = self.subject_list.currentRow()
        if row < 0 or not self._overviews:
            return
        nxt = max(0, min(len(self._overviews) - 1, row + delta))
        if nxt == row:
            return
        ids = [o.id for o in self._overviews]
        ids.insert(nxt, ids.pop(row))
        self._ctx.subject_service.reorder_subjects(ids)
        self._ctx.event_bus.subjects_changed.emit()

    def _add_course(self) -> None:
        ov = self._current_overview()
        if ov is None:
            return
        dlg = CourseOrTopicDialog(self, window_title="Thêm Học phần")
        if dlg.exec() == CourseOrTopicDialog.DialogCode.Accepted:
            vals = dlg.values()
            self._ctx.subject_service.create_course(ov.id, vals["name"], vals["description"])
            self._ctx.event_bus.subjects_changed.emit()

    def _edit_course(self) -> None:
        item = self.course_list.currentItem()
        if item is None:
            return
        cid = str(item.data(Qt.ItemDataRole.UserRole))
        ov = self._current_overview()
        if ov is None:
            return
        courses = {c.id: c for c in self._ctx.subject_service.list_courses(ov.id)}
        course = courses.get(cid)
        if course is None:
            return
        dlg = CourseOrTopicDialog(
            self,
            window_title="Sửa Học phần",
            name=course.name,
            description=course.description,
        )
        if dlg.exec() == CourseOrTopicDialog.DialogCode.Accepted:
            vals = dlg.values()
            self._ctx.subject_service.update_course(cid, vals["name"], vals["description"])
            self._ctx.event_bus.subjects_changed.emit()

    def _delete_course(self) -> None:
        item = self.course_list.currentItem()
        if item is None:
            return
        cid = str(item.data(Qt.ItemDataRole.UserRole))
        if QMessageBox.question(self, "Xóa học phần", "Xóa học phần này?") == QMessageBox.StandardButton.Yes:
            self._ctx.subject_service.delete_course(cid)
            self._ctx.event_bus.subjects_changed.emit()

    def _add_topic(self) -> None:
        ov = self._current_overview()
        if ov is None:
            return
        courses = [(c.id, c.name) for c in self._ctx.subject_service.list_courses(ov.id)]
        dlg = CourseOrTopicDialog(
            self,
            window_title="Thêm Chủ đề",
            courses=courses,
            show_course_selector=True,
        )
        if dlg.exec() == CourseOrTopicDialog.DialogCode.Accepted:
            vals = dlg.values()
            self._ctx.subject_service.create_topic(
                ov.id,
                vals["name"],
                course_id=vals["course_id"],
                description=vals["description"],
            )
            self._ctx.event_bus.subjects_changed.emit()

    def _delete_topic(self) -> None:
        item = self.topic_list.currentItem()
        if item is None:
            return
        tid = str(item.data(Qt.ItemDataRole.UserRole))
        if QMessageBox.question(self, "Xóa chủ đề", "Xóa chủ đề này?") == QMessageBox.StandardButton.Yes:
            self._ctx.subject_service.delete_topic(tid)
            self._ctx.event_bus.subjects_changed.emit()

    def _create_topic_mindmap(self) -> None:
        ov = self._current_overview()
        if ov is None:
            return
        item = self.topic_list.currentItem()
        tid = str(item.data(Qt.ItemDataRole.UserRole)) if item else None
        title_guess = item.text().replace("🧩 ", "").split("  [")[0] if item else ov.name
        dlg = CreateMindmapDialog(
            self,
            subjects=[(ov.id, f"{ov.icon} {ov.name}")],
            default_title=title_guess,
            default_subject_id=ov.id,
            default_theme_id=self._ctx.config.get("default_mindmap_theme", "ocean_blue"),
        )
        if dlg.exec() == CreateMindmapDialog.DialogCode.Accepted:
            vals = dlg.values()
            mm = self._ctx.mindmap_service.create_mindmap(
                self._ctx.workspace_id,
                vals["title"],
                subject_id=vals["subject_id"],
                topic_id=tid,
                theme_id=vals["theme_id"],
                root_summary=vals["root_summary"],
            )
            self._ctx.event_bus.mindmap_changed.emit(mm.id)
            self._ctx.event_bus.open_mindmap_requested.emit(mm.id)

    def _create_outline_for_subject(self) -> None:
        ov = self._current_overview()
        if ov is None:
            return
        dlg = OutlineDialog(
            self,
            subjects=[(ov.id, f"{ov.icon} {ov.name}")],
            selected_subject_id=ov.id,
            allow_subject_change=False,
        )
        if dlg.exec() == OutlineDialog.DialogCode.Accepted:
            vals = dlg.values()
            out = self._ctx.outline_service.create_outline(
                vals["subject_id"], vals["title"], description=vals["description"]
            )
            self._ctx.event_bus.outlines_changed.emit()
            self._ctx.event_bus.open_outline_requested.emit(out.id, "")

    def _open_selected_outline(self) -> None:
        item = self.outline_list.currentItem()
        if item is None:
            return
        oid = str(item.data(Qt.ItemDataRole.UserRole))
        self._ctx.event_bus.open_outline_requested.emit(oid, "")
