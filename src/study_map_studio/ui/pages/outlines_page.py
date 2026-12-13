"""Outline Sets & Question Workspace Page with drag-and-drop, bulk paste, status & Mindmap launch."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.core.constants import QuestionStatus
from study_map_studio.export.models import ExportOptions
from study_map_studio.services.outline_service import OutlineListItem, QuestionRowItem
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.dialogs.ai_studio_dialog import AIStudioDialog
from study_map_studio.ui.dialogs.mindmap_dialogs import VersionHistoryDialog
from study_map_studio.ui.dialogs.outline_dialog import OutlineDialog
from study_map_studio.ui.dialogs.question_dialogs import (
    BulkPasteQuestionsDialog,
    QuestionDialog,
)
from study_map_studio.ui.widgets.adaptive_button import AdaptivePushButton
from study_map_studio.ui.widgets.page_header import PageHeaderBar


class ReorderableQuestionList(QListWidget):
    """QListWidget supporting internal drag-and-drop reordering and emitting new ID order."""

    order_changed = Signal(list)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def dropEvent(self, event) -> None:
        super().dropEvent(event)
        ids = [
            str(self.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(self.count())
            if self.item(i).data(Qt.ItemDataRole.UserRole)
        ]
        self.order_changed.emit(ids)


class OutlinesPage(QWidget):
    open_search_requested = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setObjectName("outlinesPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self._outlines: list[OutlineListItem] = []
        self._questions: list[QuestionRowItem] = []
        self._selected_outline_id: str | None = None
        self._selected_question_id: str | None = None
        self._syncing_q_panel = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(12)

        self.header = PageHeaderBar(
            title="Bộ đề cương & Không gian Câu hỏi",
            subtitle="Nhập hàng loạt 20+ câu hỏi, kéo thả sắp xếp, theo dõi trạng thái và tạo Mindmap từng câu.",
            breadcrumb="StudyMap Studio  ›  Bộ đề cương ôn tập",
        )
        self.header.search_requested.connect(self.open_search_requested.emit)
        self.header.quick_create_outline.connect(self.create_outline_dialog)
        outer.addWidget(self.header)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        outer.addWidget(splitter, 1)

        # Left Pane: Outline Sets
        left_card = QFrame()
        left_card.setObjectName("SectionCard")
        left_lay = QVBoxLayout(left_card)
        left_lay.setContentsMargins(12, 12, 12, 12)
        left_lay.setSpacing(8)

        l_hdr = QHBoxLayout()
        l_lbl = QLabel("📑 Bộ đề cương")
        l_lbl.setObjectName("sectionTitle")
        l_hdr.addWidget(l_lbl, 1)
        add_o_btn = QPushButton("+ Mới")
        add_o_btn.setObjectName("primaryBtn")
        add_o_btn.clicked.connect(self.create_outline_dialog)
        l_hdr.addWidget(add_o_btn)
        left_lay.addLayout(l_hdr)

        self.subject_filter_combo = QComboBox()
        self.subject_filter_combo.currentIndexChanged.connect(lambda _i: self._reload_outlines())
        left_lay.addWidget(self.subject_filter_combo)

        self.outline_list = QListWidget()
        self.outline_list.currentRowChanged.connect(self._on_outline_changed)
        left_lay.addWidget(self.outline_list, 1)

        o_btns = QHBoxLayout()
        edit_o_btn = QPushButton("✏ Sửa")
        edit_o_btn.clicked.connect(self._edit_outline)
        del_o_btn = QPushButton("🗑 Xóa")
        del_o_btn.setObjectName("dangerBtn")
        del_o_btn.clicked.connect(self._delete_outline)
        o_btns.addWidget(edit_o_btn)
        o_btns.addWidget(del_o_btn)
        left_lay.addLayout(o_btns)

        o_exp_btns = QHBoxLayout()
        exp_o_btn = QPushButton("📄 Xuất Word")
        exp_o_btn.setToolTip("Xuất toàn bộ bộ đề cương và Mindmap sang Word (.docx)")
        exp_o_btn.clicked.connect(self._export_outline_word)
        self.export_outline_json_btn = QPushButton("📱 Xuất JSON")
        self.export_outline_json_btn.setObjectName("successBtn")
        self.export_outline_json_btn.setToolTip(
            "Xuất toàn bộ Mindmap của bộ đề cương thành 1 file JSON để import vào StudyMap Android"
        )
        self.export_outline_json_btn.clicked.connect(self._export_outline_json)
        o_exp_btns.addWidget(exp_o_btn)
        o_exp_btns.addWidget(self.export_outline_json_btn)
        left_lay.addLayout(o_exp_btns)
        splitter.addWidget(left_card)

        # Center Pane: Question List + KPI + Bulk Paste + Drag-Drop
        center_card = QFrame()
        center_card.setObjectName("SectionCard")
        center_lay = QVBoxLayout(center_card)
        center_lay.setContentsMargins(14, 12, 14, 12)
        center_lay.setSpacing(8)

        self.kpi_lbl = QLabel("Tổng: 0 • Có Mindmap: 0 • Chưa có: 0 • Đã học: 0 • Cần ôn: 0")
        self.kpi_lbl.setObjectName("badgePill")
        center_lay.addWidget(self.kpi_lbl)

        filter_row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Lọc nhanh câu hỏi (hỗ trợ không dấu)...")
        self.search_edit.textChanged.connect(lambda _t: self._reload_questions())
        filter_row.addWidget(self.search_edit, 2)

        self.status_filter_combo = QComboBox()
        self.status_filter_combo.addItem("Tất cả trạng thái", "all")
        for st in QuestionStatus:
            self.status_filter_combo.addItem(st.label_vi, st.value)
        self.status_filter_combo.currentIndexChanged.connect(lambda _i: self._reload_questions())
        filter_row.addWidget(self.status_filter_combo, 1)

        self.fav_only_chk = QCheckBox("★ Quan trọng")
        self.fav_only_chk.setToolTip("Chỉ hiển thị các câu hỏi đã đánh dấu sao ★")
        self.fav_only_chk.toggled.connect(lambda _c: self._reload_questions())
        filter_row.addWidget(self.fav_only_chk)
        center_lay.addLayout(filter_row)

        q_toolbar = QHBoxLayout()
        q_toolbar.setSpacing(6)
        add_q_btn = AdaptivePushButton("➕ Thêm câu hỏi")
        add_q_btn.setObjectName("primaryBtn")
        add_q_btn.clicked.connect(self._add_question)
        bulk_q_btn = AdaptivePushButton("📋 Dán danh sách")
        bulk_q_btn.clicked.connect(self._bulk_add_questions)
        file_q_btn = AdaptivePushButton("📂 Import File")
        file_q_btn.setToolTip("Nhập danh sách câu hỏi từ DOCX, PDF, TXT, Markdown hoặc Excel")
        file_q_btn.clicked.connect(self._import_questions_from_file)
        renum_btn = AdaptivePushButton("🔢 Đánh số")
        renum_btn.setToolTip("Đánh số lại Câu 01..N và đồng bộ tiêu đề + node gốc Mindmap")
        renum_btn.clicked.connect(self._renumber_questions)
        del_q_btn = AdaptivePushButton("🗑 Xóa câu")
        del_q_btn.setObjectName("dangerBtn")
        del_q_btn.clicked.connect(self._delete_question)
        for b in (add_q_btn, bulk_q_btn, file_q_btn, renum_btn, del_q_btn):
            q_toolbar.addWidget(b)
        center_lay.addLayout(q_toolbar)

        order_bar = QHBoxLayout()
        order_bar.setSpacing(6)
        drag_hint = QLabel("Kéo thả hoặc dùng nút để sắp xếp (tự đánh số & đồng bộ Mindmap):")
        drag_hint.setObjectName("mutedLabel")
        drag_hint.setWordWrap(True)
        order_bar.addWidget(drag_hint, 1)

        self.move_up_btn = QPushButton("⬆ Lên")
        self.move_up_btn.setToolTip("Chuyển câu hỏi đang chọn lên 1 vị trí, tự đổi số và đồng bộ Mindmap")
        self.move_up_btn.clicked.connect(lambda: self._move_selected_question(-1))
        order_bar.addWidget(self.move_up_btn)

        self.move_down_btn = QPushButton("⬇ Xuống")
        self.move_down_btn.setToolTip("Chuyển câu hỏi đang chọn xuống 1 vị trí, tự đổi số và đồng bộ Mindmap")
        self.move_down_btn.clicked.connect(lambda: self._move_selected_question(1))
        order_bar.addWidget(self.move_down_btn)

        self.move_pos_btn = QPushButton("↕ Vị trí")
        self.move_pos_btn.setToolTip("Nhập số thứ tự mới để chuyển nhanh câu hỏi đến vị trí mong muốn")
        self.move_pos_btn.clicked.connect(self._move_selected_question_to_dialog)
        order_bar.addWidget(self.move_pos_btn)
        center_lay.addLayout(order_bar)

        self.question_list = ReorderableQuestionList()
        self.question_list.currentRowChanged.connect(self._on_question_changed)
        self.question_list.order_changed.connect(self._on_questions_reordered)
        center_lay.addWidget(self.question_list, 1)
        splitter.addWidget(center_card)

        # Right Pane: Question Workspace & Mindmap Actions
        right_card = QFrame()
        right_card.setObjectName("SectionCard")
        right_lay = QVBoxLayout(right_card)
        right_lay.setContentsMargins(14, 12, 14, 12)
        right_lay.setSpacing(10)

        r_title = QLabel("📝 Không gian Câu hỏi")
        r_title.setObjectName("sectionTitle")
        right_lay.addWidget(r_title)

        self.q_meta_lbl = QLabel("Chọn một câu hỏi ở danh sách giữa")
        self.q_meta_lbl.setObjectName("mutedLabel")
        right_lay.addWidget(self.q_meta_lbl)

        st_row = QHBoxLayout()
        st_row.addWidget(QLabel("Trạng thái:"))
        self.q_status_combo = QComboBox()
        for st in QuestionStatus:
            self.q_status_combo.addItem(st.label_vi, st.value)
        self.q_status_combo.currentIndexChanged.connect(self._save_question_quick)
        st_row.addWidget(self.q_status_combo, 1)
        self.q_fav_chk = QCheckBox("⭐ Quan trọng")
        self.q_fav_chk.toggled.connect(self._save_question_quick)
        st_row.addWidget(self.q_fav_chk)
        right_lay.addLayout(st_row)

        right_lay.addWidget(QLabel("Tiêu đề câu hỏi:"))
        self.q_title_edit = QLineEdit()
        right_lay.addWidget(self.q_title_edit)

        right_lay.addWidget(QLabel("Nội dung chi tiết:"))
        self.q_content_edit = QPlainTextEdit()
        self.q_content_edit.setMaximumHeight(95)
        right_lay.addWidget(self.q_content_edit)

        right_lay.addWidget(QLabel("Ghi chú ôn tập:"))
        self.q_notes_edit = QPlainTextEdit()
        self.q_notes_edit.setMaximumHeight(80)
        right_lay.addWidget(self.q_notes_edit)

        save_q_btn = QPushButton("💾 Lưu thay đổi câu hỏi")
        save_q_btn.clicked.connect(self._save_question_edits)
        right_lay.addWidget(save_q_btn)

        # Mindmap contextual box
        self.mm_box = QFrame()
        self.mm_box.setObjectName("SubCard")
        mm_lay = QVBoxLayout(self.mm_box)
        mm_lay.setContentsMargins(12, 12, 12, 12)
        mm_lay.setSpacing(8)

        self.mm_state_lbl = QLabel("Sơ đồ tư duy Mindmap")
        self.mm_state_lbl.setStyleSheet("font-weight: 700;")
        mm_lay.addWidget(self.mm_state_lbl)

        self.create_mm_btn = AdaptivePushButton("🗺 Tạo Mindmap trống\ncho câu hỏi này")
        self.create_mm_btn.setObjectName("primaryBtn")
        self.create_mm_btn.clicked.connect(self._create_mindmap_for_question)
        mm_lay.addWidget(self.create_mm_btn)

        ai_row = QHBoxLayout()
        self.ai_prompt_btn = AdaptivePushButton("🤖 Tạo Prompt AI\n(Từ nội dung)")
        self.ai_prompt_btn.clicked.connect(lambda: self._open_ai_studio_for_question(0))
        self.ai_json_btn = AdaptivePushButton("📥 Import JSON\n(Từ AI)")
        self.ai_json_btn.clicked.connect(lambda: self._open_ai_studio_for_question(1))
        ai_row.addWidget(self.ai_prompt_btn)
        ai_row.addWidget(self.ai_json_btn)
        mm_lay.addLayout(ai_row)

        self.open_mm_btn = AdaptivePushButton("🚀 Mở & Chỉnh sửa Mindmap")
        self.open_mm_btn.setObjectName("successBtn")
        self.open_mm_btn.clicked.connect(self._open_question_mindmap)
        mm_lay.addWidget(self.open_mm_btn)

        mm_actions = QHBoxLayout()
        self.dup_mm_btn = QPushButton("📑 Nhân bản")
        self.dup_mm_btn.clicked.connect(self._duplicate_question_mindmap)
        self.ver_mm_btn = QPushButton("🕒 Phiên bản")
        self.ver_mm_btn.clicked.connect(self._open_question_mm_history)
        self.del_mm_btn = QPushButton("🗑 Xóa")
        self.del_mm_btn.setObjectName("dangerBtn")
        self.del_mm_btn.clicked.connect(self._delete_question_mindmap)
        mm_actions.addWidget(self.dup_mm_btn)
        mm_actions.addWidget(self.ver_mm_btn)
        mm_actions.addWidget(self.del_mm_btn)
        mm_lay.addLayout(mm_actions)

        right_lay.addWidget(self.mm_box)
        right_lay.addStretch(1)
        splitter.addWidget(right_card)

        splitter.setSizes([250, 420, 340])

    def open_target(self, outline_set_id: str, question_id: str = "") -> None:
        self._selected_outline_id = outline_set_id or self._selected_outline_id
        if question_id:
            self._selected_question_id = question_id
        self.refresh_data()

    def refresh_data(self) -> None:
        subjects = self._ctx.subject_service.list_subject_overviews(self._ctx.workspace_id)
        cur_subj = self.subject_filter_combo.currentData()
        self.subject_filter_combo.blockSignals(True)
        try:
            self.subject_filter_combo.clear()
            self.subject_filter_combo.addItem("Tất cả môn học", None)
            for s in subjects:
                self.subject_filter_combo.addItem(f"{s.icon} {s.name}", s.id)
            if cur_subj:
                idx = self.subject_filter_combo.findData(cur_subj)
                if idx >= 0:
                    self.subject_filter_combo.setCurrentIndex(idx)
        finally:
            self.subject_filter_combo.blockSignals(False)

        self._reload_outlines()

    def _reload_outlines(self) -> None:
        subj_id = self.subject_filter_combo.currentData()
        self._outlines = self._ctx.outline_service.list_outlines(
            self._ctx.workspace_id, subject_id=subj_id
        )
        self.outline_list.blockSignals(True)
        self.outline_list.setUpdatesEnabled(False)
        try:
            self.outline_list.clear()
            target_row = 0 if self._outlines else -1
            for idx, o in enumerate(self._outlines):
                item = QListWidgetItem(
                    f"{o.subject_icon} {o.title}\n"
                    f"   {o.subject_name} • {o.question_count} câu ({o.mindmap_count} Mindmap)"
                )
                item.setData(Qt.ItemDataRole.UserRole, o.id)
                self.outline_list.addItem(item)
                if o.id == self._selected_outline_id:
                    target_row = idx
            if target_row >= 0:
                self.outline_list.setCurrentRow(target_row)
                self._selected_outline_id = self._outlines[target_row].id
            else:
                self._selected_outline_id = None
        finally:
            self.outline_list.setUpdatesEnabled(True)
            self.outline_list.blockSignals(False)

        self._reload_questions()

    def _on_outline_changed(self, row: int) -> None:
        if 0 <= row < len(self._outlines):
            self._selected_outline_id = self._outlines[row].id
        else:
            self._selected_outline_id = None
        self._selected_question_id = None
        self._reload_questions()

    def _reload_questions(self) -> None:
        if not self._selected_outline_id:
            self._questions = []
            self.question_list.clear()
            self.kpi_lbl.setText("Chưa chọn bộ đề cương")
            self._refresh_question_workspace()
            return

        rows, kpi = self._ctx.outline_service.get_outline_questions(
            self._selected_outline_id,
            search_query=self.search_edit.text(),
            status_filter=str(self.status_filter_combo.currentData() or "all"),
            favorite_only=self.fav_only_chk.isChecked(),
        )
        self._questions = rows
        self.kpi_lbl.setText(
            f"Tổng: {kpi.total}  •  Có Mindmap: {kpi.with_mindmap}  •  "
            f"Chưa có: {kpi.without_mindmap}  •  Đã học: {kpi.studied}  •  Cần ôn: {kpi.needs_review}"
        )

        self.question_list.blockSignals(True)
        self.question_list.setUpdatesEnabled(False)
        try:
            self.question_list.clear()
            target_row = 0 if rows else -1
            for idx, q in enumerate(rows):
                st_label = QuestionStatus(q.status).label_vi if q.status in QuestionStatus._value2member_map_ else q.status
                mm_mark = "🗺" if q.mindmap_id else "○"
                fav_mark = "★ " if q.is_favorite else ""
                item = QListWidgetItem(
                    f"{mm_mark} {fav_mark}{q.question_number}: {q.title}\n"
                    f"   [{st_label}]"
                )
                item.setData(Qt.ItemDataRole.UserRole, q.id)
                self.question_list.addItem(item)
                if q.id == self._selected_question_id:
                    target_row = idx
            if target_row >= 0:
                self.question_list.setCurrentRow(target_row)
                self._selected_question_id = rows[target_row].id
            else:
                self._selected_question_id = None
        finally:
            self.question_list.setUpdatesEnabled(True)
            self.question_list.blockSignals(False)

        self._refresh_question_workspace()
        self._update_reorder_buttons()

    def _on_question_changed(self, row: int) -> None:
        if 0 <= row < len(self._questions):
            self._selected_question_id = self._questions[row].id
        else:
            self._selected_question_id = None
        self._refresh_question_workspace()
        self._update_reorder_buttons()

    def _can_reorder_questions(self) -> bool:
        return (
            bool(self._selected_outline_id)
            and not self.search_edit.text().strip()
            and self.status_filter_combo.currentData() == "all"
            and not self.fav_only_chk.isChecked()
            and len(self._questions) > 1
        )

    def _update_reorder_buttons(self) -> None:
        can_reorder = self._can_reorder_questions()
        self.question_list.setDragEnabled(can_reorder)
        row = self.question_list.currentRow()
        has_sel = can_reorder and 0 <= row < len(self._questions)
        self.move_up_btn.setEnabled(has_sel and row > 0)
        self.move_down_btn.setEnabled(has_sel and row < len(self._questions) - 1)
        self.move_pos_btn.setEnabled(has_sel)

    def _current_question(self) -> QuestionRowItem | None:
        for q in self._questions:
            if q.id == self._selected_question_id:
                return q
        return None

    def _refresh_question_workspace(self) -> None:
        q = self._current_question()
        has_q = q is not None
        self.q_status_combo.setEnabled(has_q)
        self.q_fav_chk.setEnabled(has_q)
        self.q_title_edit.setEnabled(has_q)
        self.q_content_edit.setEnabled(has_q)
        self.q_notes_edit.setEnabled(has_q)
        self.mm_box.setEnabled(has_q)

        if q is None:
            self.q_meta_lbl.setText("Chọn hoặc thêm câu hỏi để bắt đầu.")
            self.q_title_edit.clear()
            self.q_content_edit.clear()
            self.q_notes_edit.clear()
            self.create_mm_btn.setVisible(True)
            self.open_mm_btn.setVisible(False)
            self.dup_mm_btn.setVisible(False)
            self.ver_mm_btn.setVisible(False)
            self.del_mm_btn.setVisible(False)
            return

        self._syncing_q_panel = True
        try:
            self.q_meta_lbl.setText(f"{q.question_number} • Học gần nhất: {q.last_studied_text}")
            idx_st = self.q_status_combo.findData(q.status)
            self.q_status_combo.setCurrentIndex(idx_st if idx_st >= 0 else 0)
            self.q_fav_chk.setChecked(q.is_favorite)
            self.q_title_edit.setText(q.title)
            self.q_content_edit.setPlainText(q.content)
            self.q_notes_edit.setPlainText(q.notes)
        finally:
            self._syncing_q_panel = False

        has_mm = bool(q.mindmap_id)
        self.mm_state_lbl.setText(
            "🗺 Câu hỏi đã có Mindmap" if has_mm else "○ Câu hỏi chưa có Mindmap"
        )
        self.create_mm_btn.setVisible(not has_mm)
        self.open_mm_btn.setVisible(has_mm)
        self.dup_mm_btn.setVisible(has_mm)
        self.ver_mm_btn.setVisible(has_mm)
        self.del_mm_btn.setVisible(has_mm)

    def create_outline_dialog(self) -> None:
        subjects = [
            (s.id, f"{s.icon} {s.name}")
            for s in self._ctx.subject_service.list_subject_overviews(self._ctx.workspace_id)
        ]
        if not subjects:
            QMessageBox.information(
                self,
                "Chưa có môn học",
                "Hãy tạo ít nhất một Môn học trước khi tạo Bộ đề cương.",
            )
            return
        dlg = OutlineDialog(
            self,
            subjects=subjects,
            selected_subject_id=self.subject_filter_combo.currentData(),
        )
        if dlg.exec() == OutlineDialog.DialogCode.Accepted:
            vals = dlg.values()
            out = self._ctx.outline_service.create_outline(
                vals["subject_id"], vals["title"], description=vals["description"]
            )
            self._selected_outline_id = out.id
            self._ctx.event_bus.outlines_changed.emit()

    def _edit_outline(self) -> None:
        if not self._selected_outline_id:
            return
        cur = next((o for o in self._outlines if o.id == self._selected_outline_id), None)
        if cur is None:
            return
        dlg = OutlineDialog(
            self,
            window_title="Sửa bộ đề cương",
            subjects=[(cur.subject_id, cur.subject_name)],
            selected_subject_id=cur.subject_id,
            title=cur.title,
            description=cur.description,
            allow_subject_change=False,
        )
        if dlg.exec() == OutlineDialog.DialogCode.Accepted:
            vals = dlg.values()
            self._ctx.outline_service.update_outline(cur.id, vals["title"], vals["description"])
            self._ctx.event_bus.outlines_changed.emit()

    def _delete_outline(self) -> None:
        if not self._selected_outline_id:
            return
        if (
            QMessageBox.question(
                self, "Xóa bộ đề cương", "Xóa bộ đề cương này và toàn bộ câu hỏi bên trong?"
            )
            == QMessageBox.StandardButton.Yes
        ):
            self._ctx.outline_service.delete_outline(self._selected_outline_id)
            self._selected_outline_id = None
            self._ctx.event_bus.outlines_changed.emit()

    def _add_question(self) -> None:
        if not self._selected_outline_id:
            return
        dlg = QuestionDialog(self)
        if dlg.exec() == QuestionDialog.DialogCode.Accepted:
            vals = dlg.values()
            q = self._ctx.outline_service.add_question(self._selected_outline_id, **vals)
            self._selected_question_id = q.id
            self._ctx.event_bus.questions_changed.emit(self._selected_outline_id)

    def _bulk_add_questions(self) -> None:
        if not self._selected_outline_id:
            return
        dlg = BulkPasteQuestionsDialog(self, start_index=len(self._questions) + 1)
        if dlg.exec() == BulkPasteQuestionsDialog.DialogCode.Accepted:
            created = self._ctx.outline_service.bulk_add_questions(
                self._selected_outline_id, dlg.raw_text()
            )
            if created:
                self._selected_question_id = created[0].id
            self._ctx.event_bus.questions_changed.emit(self._selected_outline_id)

    def _renumber_questions(self) -> None:
        if not self._selected_outline_id:
            return
        self._ctx.outline_service.renumber_questions(
            self._selected_outline_id, sync_mindmaps=True
        )
        self._ctx.event_bus.questions_changed.emit(self._selected_outline_id)

    def _move_selected_question(self, delta: int) -> None:
        if not self._selected_outline_id or not self._selected_question_id:
            return
        if not self._can_reorder_questions():
            QMessageBox.information(
                self,
                "Đang bật bộ lọc",
                "Hãy xóa ô tìm kiếm và chọn 'Tất cả trạng thái' trước khi sắp xếp thứ tự câu.",
            )
            return
        cur_idx = next(
            (i for i, q in enumerate(self._questions) if q.id == self._selected_question_id),
            -1,
        )
        if cur_idx < 0:
            return
        target_pos = max(1, min(len(self._questions), cur_idx + 1 + delta))
        if target_pos == cur_idx + 1:
            return
        self._ctx.outline_service.move_question_to_position(
            self._selected_outline_id,
            self._selected_question_id,
            target_pos,
            auto_renumber=True,
            sync_mindmaps=True,
        )
        self._ctx.event_bus.questions_changed.emit(self._selected_outline_id)

    def _move_selected_question_to_dialog(self) -> None:
        if not self._selected_outline_id or not self._selected_question_id:
            return
        if not self._can_reorder_questions():
            return
        cur_idx = next(
            (i for i, q in enumerate(self._questions) if q.id == self._selected_question_id),
            -1,
        )
        if cur_idx < 0:
            return
        new_pos, ok = QInputDialog.getInt(
            self,
            "Chuyển vị trí câu hỏi",
            f"Nhập vị trí mới (1 – {len(self._questions)}):",
            value=cur_idx + 1,
            minValue=1,
            maxValue=len(self._questions),
        )
        if ok and new_pos != cur_idx + 1:
            self._ctx.outline_service.move_question_to_position(
                self._selected_outline_id,
                self._selected_question_id,
                new_pos,
                auto_renumber=True,
                sync_mindmaps=True,
            )
            self._ctx.event_bus.questions_changed.emit(self._selected_outline_id)

    def _delete_question(self) -> None:
        if not self._selected_question_id:
            return
        if QMessageBox.question(self, "Xóa câu hỏi", "Xóa câu hỏi đang chọn?") == QMessageBox.StandardButton.Yes:
            self._ctx.outline_service.delete_question(self._selected_question_id)
            self._selected_question_id = None
            self._ctx.event_bus.questions_changed.emit(self._selected_outline_id or "")

    def _on_questions_reordered(self, ordered_ids: list[str]) -> None:
        if not self._selected_outline_id or not ordered_ids:
            return
        if not self._can_reorder_questions():
            self._reload_questions()
            return
        self._ctx.outline_service.reorder_questions(
            self._selected_outline_id,
            ordered_ids,
            auto_renumber=True,
            sync_mindmaps=True,
        )
        self._ctx.event_bus.questions_changed.emit(self._selected_outline_id)

    def _save_question_quick(self) -> None:
        if self._syncing_q_panel or not self._selected_question_id:
            return
        self._ctx.outline_service.update_question(
            self._selected_question_id,
            status=str(self.q_status_combo.currentData()),
            is_favorite=self.q_fav_chk.isChecked(),
        )
        self._reload_questions()

    def _save_question_edits(self) -> None:
        if not self._selected_question_id:
            return
        title = self.q_title_edit.text().strip()
        if not title:
            QMessageBox.warning(self, "Thiếu tiêu đề", "Tiêu đề câu hỏi không được để trống.")
            return
        self._ctx.outline_service.update_question(
            self._selected_question_id,
            title=title,
            content=self.q_content_edit.toPlainText(),
            notes=self.q_notes_edit.toPlainText(),
            sync_mindmap=True,
        )
        self._ctx.event_bus.questions_changed.emit(self._selected_outline_id or "")

    def _create_mindmap_for_question(self) -> None:
        q = self._current_question()
        if q is None:
            return
        mm = self._ctx.mindmap_service.create_mindmap(
            self._ctx.workspace_id,
            f"{q.question_number}. {q.title}",
            question_id=q.id,
            theme_id=self._ctx.config.get("default_mindmap_theme", "ocean_blue"),
            root_summary=q.content if q.content != q.title else "",
        )
        self._ctx.event_bus.mindmap_changed.emit(mm.id)
        self._ctx.event_bus.questions_changed.emit(q.outline_set_id)
        self._ctx.event_bus.open_mindmap_requested.emit(mm.id)

    def _open_question_mindmap(self) -> None:
        q = self._current_question()
        if q and q.mindmap_id:
            self._ctx.event_bus.open_mindmap_requested.emit(q.mindmap_id)

    def _duplicate_question_mindmap(self) -> None:
        q = self._current_question()
        if q and q.mindmap_id:
            dup = self._ctx.mindmap_service.duplicate_mindmap(q.mindmap_id)
            self._ctx.event_bus.mindmap_changed.emit(dup.id)
            self._ctx.event_bus.open_mindmap_requested.emit(dup.id)

    def _open_question_mm_history(self) -> None:
        q = self._current_question()
        if q and q.mindmap_id:
            dlg = VersionHistoryDialog(self._ctx.mindmap_service, q.mindmap_id, self)
            dlg.exec()
            if dlg.restored:
                self._ctx.event_bus.mindmap_changed.emit(q.mindmap_id)

    def _delete_question_mindmap(self) -> None:
        q = self._current_question()
        if q and q.mindmap_id:
            if QMessageBox.question(self, "Xóa Mindmap", "Xóa Mindmap của câu hỏi này?") == QMessageBox.StandardButton.Yes:
                self._ctx.mindmap_service.delete_mindmap(q.mindmap_id)
                self._ctx.event_bus.mindmap_changed.emit("")
                self._ctx.event_bus.questions_changed.emit(q.outline_set_id)

    def _import_questions_from_file(self) -> None:
        if not self._selected_outline_id:
            return
        file_str, _ = QFileDialog.getOpenFileName(
            self,
            "Chọn tệp đề cương",
            "",
            "Đề cương (*.docx *.pdf *.txt *.md *.xlsx);;Tất cả (*.*)",
        )
        if not file_str:
            return
        try:
            raw_text = self._ctx.document_service.extract_text_from_external_file(Path(file_str))
            created = self._ctx.outline_service.bulk_add_questions(
                self._selected_outline_id, raw_text
            )
        except Exception as exc:
            QMessageBox.warning(self, "Lỗi nhập file", str(exc))
            return
        if created:
            self._selected_question_id = created[0].id
        self._ctx.event_bus.questions_changed.emit(self._selected_outline_id)
        QMessageBox.information(
            self, "Nhập thành công", f"Đã nhập {len(created)} câu hỏi từ tệp."
        )

    def _open_ai_studio_for_question(self, tab_idx: int) -> None:
        q = self._current_question()
        if q is None:
            return
        cur_out = next((o for o in self._outlines if o.id == self._selected_outline_id), None)
        dlg = AIStudioDialog(
            self._ctx,
            self,
            initial_topic=f"{q.question_number}: {q.title}",
            initial_source_text=q.content or q.title,
            initial_source_label=f"Câu hỏi {q.question_number}",
            subject_id=cur_out.subject_id if cur_out else None,
            topic_id=cur_out.topic_id if cur_out else None,
            question_id=q.id,
            target_mindmap_id=q.mindmap_id,
            start_tab=tab_idx,
        )
        if dlg.exec() == AIStudioDialog.DialogCode.Accepted and dlg.imported_mindmap_id:
            self._ctx.event_bus.questions_changed.emit(q.outline_set_id)
            self._ctx.event_bus.open_mindmap_requested.emit(dlg.imported_mindmap_id)

    def _export_outline_word(self) -> None:
        if not self._selected_outline_id:
            return
        cur = next((o for o in self._outlines if o.id == self._selected_outline_id), None)
        safe = "".join(c if c.isalnum() or c in " _-" else "_" for c in (cur.title if cur else "de_cuong")).strip()
        dest_str, _ = QFileDialog.getSaveFileName(
            self,
            "Xuất bộ đề cương sang Word (.docx)",
            str(self._ctx.paths.exports_dir / f"{safe}.docx"),
            "Word Document (*.docx)",
        )
        if not dest_str:
            return
        saved = self._ctx.export_service.export_outline_docx(
            self._selected_outline_id, Path(dest_str), ExportOptions(export_format="docx")
        )
        QMessageBox.information(self, "Xuất Word thành công", f"Đã lưu tại:\n{saved}")

    def _export_outline_json(self) -> None:
        if not self._selected_outline_id:
            return
        _rows, kpi = self._ctx.outline_service.get_outline_questions(self._selected_outline_id)
        if kpi.total == 0:
            QMessageBox.information(
                self, "Bộ đề cương trống", "Bộ đề cương này chưa có câu hỏi nào để xuất JSON."
            )
            return

        include_empty = False
        if kpi.with_mindmap == 0:
            ans = QMessageBox.question(
                self,
                "Chưa có Mindmap chi tiết",
                f"Bộ đề cương có {kpi.total} câu hỏi nhưng chưa có câu nào gắn Mindmap.\n"
                "Bạn có muốn xuất sẵn cấu trúc Mindmap khởi đầu (1 node gốc/câu) để import lên Android không?",
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
            include_empty = True

        cur = next((o for o in self._outlines if o.id == self._selected_outline_id), None)
        safe = "".join(
            c if c.isalnum() or c in " _-" else "_"
            for c in (cur.title if cur else "de_cuong")
        ).strip()
        dest_str, _ = QFileDialog.getSaveFileName(
            self,
            "Xuất JSON Mindmap cả bộ đề cương (Android)",
            str(self._ctx.paths.exports_dir / f"{safe}_android.json"),
            "StudyMap Android JSON (*.json)",
        )
        if not dest_str:
            return

        try:
            res = self._ctx.export_service.export_outline_json(
                self._selected_outline_id,
                Path(dest_str),
                include_empty_questions=include_empty,
            )
        except Exception as exc:
            QMessageBox.warning(self, "Không thể xuất JSON", str(exc))
            return

        extra = (
            f"\n(Đã bỏ qua {res.skipped_count} câu chưa tạo Mindmap.)"
            if res.skipped_count > 0
            else ""
        )
        QMessageBox.information(
            self,
            "Xuất JSON thành công",
            f"Đã xuất {res.exported_count}/{res.total_questions} Mindmap trong bộ đề cương.{extra}\n\n"
            f"Tệp đã lưu tại:\n{res.file_path}\n\n"
            "Mở tệp .json này trong StudyMap Android (hoặc nút Import JSON) để học toàn bộ đề cương.",
        )
