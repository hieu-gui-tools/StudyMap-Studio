"""Document Library Page: Import PDF/DOCX/PPTX/XLSX/TXT, PDF Viewer, Search & AI Prompt."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.documents.extraction_service import DocumentPageItem, DocumentSummaryItem
from study_map_studio.documents.pdf_parser import render_pdf_page_png
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.dialogs.ai_studio_dialog import AIStudioDialog
from study_map_studio.ui.widgets.adaptive_button import AdaptivePushButton
from study_map_studio.ui.widgets.page_header import PageHeaderBar


class DocumentLibraryPage(QWidget):
    """Offline Document Library with built-in PDF Viewer, page extraction, and AI Prompt hook."""

    open_search_requested = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setObjectName("documentsPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self._docs: list[DocumentSummaryItem] = []
        self._pages: list[DocumentPageItem] = []
        self._selected_doc: DocumentSummaryItem | None = None
        self._cur_page_idx = 0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(12)

        self.header = PageHeaderBar(
            title="Kho Tài Liệu Học Tập (Offline)",
            subtitle="Nhập PDF, DOCX, PPTX, XLSX, TXT/MD, xem trang, đánh dấu và tạo Prompt AI tạo Mindmap.",
            breadcrumb="StudyMap Studio  ›  Kho tài liệu",
        )
        self.header.search_requested.connect(self.open_search_requested.emit)
        outer.addWidget(self.header)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        outer.addWidget(splitter, 1)

        # Left column: Documents list + import
        left_card = QFrame()
        left_card.setObjectName("SectionCard")
        left_lay = QVBoxLayout(left_card)
        left_lay.setContentsMargins(12, 12, 12, 12)
        left_lay.setSpacing(8)

        imp_row = QHBoxLayout()
        imp_file_btn = AdaptivePushButton("📄 Nhập File")
        imp_file_btn.setObjectName("primaryBtn")
        imp_file_btn.clicked.connect(self.import_file_dialog)
        imp_dir_btn = AdaptivePushButton("📁 Nhập Thư mục")
        imp_dir_btn.clicked.connect(self.import_folder_dialog)
        imp_row.addWidget(imp_file_btn, 1)
        imp_row.addWidget(imp_dir_btn, 1)
        left_lay.addLayout(imp_row)

        self.subj_filter = QComboBox()
        self.subj_filter.currentIndexChanged.connect(lambda _i: self.refresh_data())
        left_lay.addWidget(self.subj_filter)

        self.doc_search_edit = QLineEdit()
        self.doc_search_edit.setPlaceholderText("Tìm tài liệu theo tên / môn...")
        self.doc_search_edit.textChanged.connect(lambda _t: self.refresh_data())
        left_lay.addWidget(self.doc_search_edit)

        self.doc_list = QListWidget()
        self.doc_list.currentRowChanged.connect(self._on_doc_selected)
        left_lay.addWidget(self.doc_list, 1)

        del_btn = QPushButton("🗑 Xóa tài liệu khỏi kho")
        del_btn.setObjectName("dangerBtn")
        del_btn.clicked.connect(self._delete_selected_doc)
        left_lay.addWidget(del_btn)
        splitter.addWidget(left_card)

        # Right column: Document Viewer, Page Navigation, Text Extraction & AI Prompt
        right_card = QFrame()
        right_card.setObjectName("SectionCard")
        right_lay = QVBoxLayout(right_card)
        right_lay.setContentsMargins(14, 12, 14, 12)
        right_lay.setSpacing(10)

        self.doc_meta_lbl = QLabel("Chọn một tài liệu bên trái để xem nội dung và trích xuất.")
        self.doc_meta_lbl.setObjectName("mutedLabel")
        self.doc_meta_lbl.setWordWrap(True)
        right_lay.addWidget(self.doc_meta_lbl)

        # In-doc search & page controls
        nav_row = QHBoxLayout()
        self.in_doc_search = QLineEdit()
        self.in_doc_search.setPlaceholderText("Tìm nội dung bên trong tài liệu...")
        self.in_doc_search.textChanged.connect(self._filter_pages)
        nav_row.addWidget(self.in_doc_search, 2)

        self.prev_pg_btn = QPushButton("◀ Trước")
        self.prev_pg_btn.clicked.connect(lambda: self._step_page(-1))
        self.page_lbl = QLabel("Trang 0/0")
        self.next_pg_btn = QPushButton("Sau ▶")
        self.next_pg_btn.clicked.connect(lambda: self._step_page(1))
        self.bm_pg_btn = QPushButton("⭐ Đánh dấu trang")
        self.bm_pg_btn.clicked.connect(self._toggle_bookmark_page)

        for w in (self.prev_pg_btn, self.page_lbl, self.next_pg_btn, self.bm_pg_btn):
            nav_row.addWidget(w)
        right_lay.addLayout(nav_row)

        self.viewer_tabs = QTabWidget()
        self.text_preview = QPlainTextEdit()
        self.text_preview.setReadOnly(True)
        self.viewer_tabs.addTab(self.text_preview, "📝 Văn bản trích xuất")

        self.pdf_img_lbl = QLabel("Chọn tài liệu PDF để xem bản hiển thị trực quan từng trang.")
        self.pdf_img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.viewer_tabs.addTab(self.pdf_img_lbl, "🖼 Xem trang PDF")
        right_lay.addWidget(self.viewer_tabs, 1)

        # Range Selection + Actions
        act_row = QHBoxLayout()
        act_row.addWidget(QLabel("Chọn khoảng trang:"))
        self.from_spin = QSpinBox()
        self.from_spin.setMinimum(1)
        self.to_spin = QSpinBox()
        self.to_spin.setMinimum(1)
        act_row.addWidget(self.from_spin)
        act_row.addWidget(QLabel("đến"))
        act_row.addWidget(self.to_spin)

        copy_txt_btn = AdaptivePushButton("📋 Copy nội dung\n(khoảng trang)")
        copy_txt_btn.clicked.connect(self._copy_range_text)

        ai_prompt_btn = AdaptivePushButton("🤖 Tạo Prompt AI\n(tạo Mindmap)")
        ai_prompt_btn.setObjectName("primaryBtn")
        ai_prompt_btn.clicked.connect(self._send_to_ai_studio)

        attach_mm_btn = AdaptivePushButton("📎 Gắn nguồn vào\nMindmap đang mở")
        attach_mm_btn.clicked.connect(self._attach_source_to_active_mindmap)

        for w in (copy_txt_btn, ai_prompt_btn, attach_mm_btn):
            act_row.addWidget(w)
        right_lay.addLayout(act_row)

        splitter.addWidget(right_card)
        splitter.setSizes([320, 680])

    def refresh_data(self) -> None:
        subjects = self._ctx.subject_service.list_subject_overviews(self._ctx.workspace_id)
        cur = self.subj_filter.currentData()
        self.subj_filter.blockSignals(True)
        try:
            self.subj_filter.clear()
            self.subj_filter.addItem("Tất cả môn học", None)
            for s in subjects:
                self.subj_filter.addItem(f"{s.icon} {s.name}", s.id)
            if cur:
                idx = self.subj_filter.findData(cur)
                if idx >= 0:
                    self.subj_filter.setCurrentIndex(idx)
        finally:
            self.subj_filter.blockSignals(False)

        self._docs = self._ctx.document_service.list_documents(
            self._ctx.workspace_id,
            subject_id=self.subj_filter.currentData(),
            query=self.doc_search_edit.text(),
        )
        self.doc_list.blockSignals(True)
        self.doc_list.setUpdatesEnabled(False)
        try:
            self.doc_list.clear()
            for d in self._docs:
                kb = max(1, d.file_size // 1024)
                item = QListWidgetItem(
                    f"📄 {d.file_name} [{d.file_type.upper()}]\n"
                    f"   {d.subject_name} • {d.page_count} trang • {kb} KB"
                )
                item.setData(Qt.ItemDataRole.UserRole, d.id)
                self.doc_list.addItem(item)
            if self._docs:
                self.doc_list.setCurrentRow(0)
                self._selected_doc = self._docs[0]
            else:
                self._selected_doc = None
        finally:
            self.doc_list.setUpdatesEnabled(True)
            self.doc_list.blockSignals(False)

        self._load_selected_doc_pages()

    def _on_doc_selected(self, row: int) -> None:
        if 0 <= row < len(self._docs):
            self._selected_doc = self._docs[row]
        else:
            self._selected_doc = None
        self._load_selected_doc_pages()

    def _load_selected_doc_pages(self) -> None:
        self._cur_page_idx = 0
        if self._selected_doc is None:
            self._pages = []
            self.doc_meta_lbl.setText("Chưa có tài liệu nào được chọn.")
            self.text_preview.clear()
            self.page_lbl.setText("Trang 0/0")
            return
        d = self._selected_doc
        self.doc_meta_lbl.setText(
            f"{d.title} ({d.file_name}) • Loại: {d.file_type.upper()} • "
            f"{d.page_count} trang/slide • Nhập lúc: {d.created_at_text}"
        )
        self._pages = self._ctx.document_service.search_within_document(
            d.id, self.in_doc_search.text()
        )
        max_p = max(1, d.page_count)
        self.from_spin.setMaximum(max_p)
        self.to_spin.setMaximum(max_p)
        self.from_spin.setValue(1)
        self.to_spin.setValue(min(max_p, 5))
        self._render_current_page()

    def _filter_pages(self) -> None:
        if self._selected_doc is None:
            return
        self._pages = self._ctx.document_service.search_within_document(
            self._selected_doc.id, self.in_doc_search.text()
        )
        self._cur_page_idx = 0
        self._render_current_page()

    def _step_page(self, delta: int) -> None:
        if not self._pages:
            return
        self._cur_page_idx = max(0, min(len(self._pages) - 1, self._cur_page_idx + delta))
        self._render_current_page()

    def _render_current_page(self) -> None:
        if not self._pages or self._selected_doc is None:
            self.page_lbl.setText("Trang 0/0")
            self.text_preview.setPlainText("Không có trang phù hợp.")
            self.pdf_img_lbl.setText("Không có dữ liệu trang.")
            return
        pg = self._pages[self._cur_page_idx]
        star = " ★" if pg.is_bookmarked else ""
        self.page_lbl.setText(f"Trang {pg.page_number}/{self._selected_doc.page_count}{star}")
        self.bm_pg_btn.setText("★ Bỏ đánh dấu" if pg.is_bookmarked else "⭐ Đánh dấu trang")
        header = f"[{pg.chapter_title}]\n\n" if pg.chapter_title else ""
        self.text_preview.setPlainText(header + pg.text_content)

        if self._selected_doc.file_type == "pdf" and Path(self._selected_doc.stored_path).is_file():
            try:
                png_bytes = render_pdf_page_png(
                    Path(self._selected_doc.stored_path), pg.page_number, zoom=1.45
                )
                pm = QPixmap()
                pm.loadFromData(png_bytes, "PNG")
                self.pdf_img_lbl.setPixmap(
                    pm.scaled(
                        620,
                        460,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
            except Exception as exc:
                self.pdf_img_lbl.setText(f"Không thể hiển thị ảnh trang PDF: {exc}")
        else:
            self.pdf_img_lbl.setText("Chế độ xem ảnh trực quan áp dụng cho tệp PDF.")

    def _toggle_bookmark_page(self) -> None:
        if not self._pages:
            return
        pg = self._pages[self._cur_page_idx]
        new_state = self._ctx.document_service.toggle_page_bookmark(pg.id)
        pg.is_bookmarked = new_state
        self._render_current_page()

    def _collect_range_text(self) -> str:
        if self._selected_doc is None:
            return ""
        all_pages = self._ctx.document_service.get_document_pages(self._selected_doc.id)
        p_from = min(self.from_spin.value(), self.to_spin.value())
        p_to = max(self.from_spin.value(), self.to_spin.value())
        chunks: list[str] = []
        for pg in all_pages:
            if p_from <= pg.page_number <= p_to and pg.text_content.strip():
                ch = f" ({pg.chapter_title})" if pg.chapter_title else ""
                chunks.append(f"--- Trang {pg.page_number}{ch} ---\n{pg.text_content}")
        return "\n\n".join(chunks)

    def _copy_range_text(self) -> None:
        txt = self._collect_range_text()
        if not txt:
            return
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(txt)
        QMessageBox.information(self, "Đã sao chép", "Đã sao chép nội dung khoảng trang đã chọn.")

    def _send_to_ai_studio(self) -> None:
        if self._selected_doc is None:
            return
        txt = self._collect_range_text() or self.text_preview.toPlainText()
        dlg = AIStudioDialog(
            self._ctx,
            self,
            initial_topic=self._selected_doc.title,
            initial_source_text=txt,
            initial_source_label=f"{self._selected_doc.file_name} (Trang {self.from_spin.value()}-{self.to_spin.value()})",
            subject_id=self._selected_doc.subject_id,
        )
        if dlg.exec() == AIStudioDialog.DialogCode.Accepted and dlg.imported_mindmap_id:
            self._ctx.event_bus.open_mindmap_requested.emit(dlg.imported_mindmap_id)

    def _attach_source_to_active_mindmap(self) -> None:
        if self._selected_doc is None:
            return
        mm_id = self._ctx.config.get("last_opened_mindmap_id")
        if not mm_id:
            QMessageBox.information(self, "Chưa có Mindmap", "Hãy mở một Mindmap trước khi gắn nguồn.")
            return
        pg = self._pages[self._cur_page_idx] if self._pages else None
        self._ctx.mindmap_service.add_source_ref(
            str(mm_id),
            None,
            self._selected_doc.title,
            page_ref=str(pg.page_number) if pg else "",
            chapter_ref=pg.chapter_title if pg else "",
            excerpt=(pg.text_content[:240] if pg else ""),
        )
        QMessageBox.information(self, "Đã gắn nguồn", "Đã gắn trích dẫn tài liệu vào Mindmap đang mở.")

    def import_file_dialog(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Chọn tài liệu học tập",
            "",
            "Tài liệu (*.pdf *.docx *.pptx *.xlsx *.txt *.md);;Tất cả (*.*)",
        )
        if not files:
            return
        subj_id = self.subj_filter.currentData()
        for f in files:
            self._ctx.document_service.import_file(
                self._ctx.workspace_id, Path(f), subject_id=subj_id
            )
        self.refresh_data()

    def import_folder_dialog(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục chứa tài liệu")
        if not folder:
            return
        subj_id = self.subj_filter.currentData()
        imported = self._ctx.document_service.import_folder(
            self._ctx.workspace_id, Path(folder), subject_id=subj_id
        )
        self.refresh_data()
        QMessageBox.information(self, "Hoàn tất", f"Đã nhập {len(imported)} tài liệu vào kho offline.")

    def _delete_selected_doc(self) -> None:
        if self._selected_doc is None:
            return
        if (
            QMessageBox.question(
                self, "Xóa tài liệu", f"Xóa '{self._selected_doc.file_name}' khỏi kho tài liệu?"
            )
            == QMessageBox.StandardButton.Yes
        ):
            self._ctx.document_service.delete_document(self._selected_doc.id)
            self.refresh_data()
