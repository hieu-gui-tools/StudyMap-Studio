"""AI Professor / Expert Deep-Understanding Studio Widget.

Helps learners grasp core mechanisms, causal chains, first-principles deduction
(learning without rote memorization), Feynman analogies, and exam pitfalls.
"""

from __future__ import annotations

import base64
import html as html_lib
import re
from pathlib import Path
from typing import Any

from PySide6.QtCore import QBuffer, QIODevice, QMimeData, QPoint, Qt, QThreadPool, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import isDarkTheme

from study_map_studio.ai_prompt.providers import AIProviderConfig, invoke_ai_provider
from study_map_studio.core.coordinator import BackgroundWorker
from study_map_studio.export.professor_pdf_exporter import (
    build_professor_pdf_filename,
    export_professor_lecture_pdf,
    resolve_pdf_export_dir,
)
from study_map_studio.learning.media_renderer import (
    fetch_remote_image_bytes,
    render_markdown_into_browser,
)
from study_map_studio.learning.professor_explainer import (
    PROFESSOR_MODES,
    SELECTION_AI_PROMPTS,
    build_offline_understanding_guide,
    build_professor_prompt,
    build_selection_prompt,
    get_selection_prompt_spec,
)
from study_map_studio.services.mindmap_service import MindmapAggregate
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.themes.app_theme import normalize_theme_name
from study_map_studio.ui.widgets.adaptive_button import AdaptivePushButton
from study_map_studio.ui.widgets.answer_overlay import AnswerOverlay

_PASTE_HTML_IMG_RE = re.compile(
    r"""<img\b[^>]*src\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s>]+))[^>]*>""",
    re.IGNORECASE,
)
_PASTE_HTML_ALT_RE = re.compile(r"""alt\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)


class _RichPasteTextEdit(QPlainTextEdit):
    """QPlainTextEdit that also accepts pasted clipboard images & HTML <img> tags as Markdown."""

    def canInsertFromMimeData(self, source: QMimeData) -> bool:
        return source.hasImage() or source.hasHtml() or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source: QMimeData) -> None:
        if source.hasImage():
            raw_img = source.imageData()
            qimg = raw_img if isinstance(raw_img, QImage) else QImage(raw_img)
            if not qimg.isNull():
                buf = QBuffer()
                buf.open(QIODevice.OpenModeFlag.WriteOnly)
                try:
                    ok = qimg.save(buf, "PNG")
                    raw_bytes = bytes(buf.data()) if ok else b""
                finally:
                    buf.close()
                if raw_bytes:
                    b64 = base64.b64encode(raw_bytes).decode("ascii")
                    self.insertPlainText(f"\n![Hình minh họa](data:image/png;base64,{b64})\n")
                    return

        text = source.text() or ""
        if source.hasHtml() and "<img" in (source.html() or "").lower() and "![" not in text:
            img_lines: list[str] = []
            for m in _PASTE_HTML_IMG_RE.finditer(source.html()):
                src = html_lib.unescape(next((g for g in m.groups() if g), "").strip())
                if not src:
                    continue
                alt_m = _PASTE_HTML_ALT_RE.search(m.group(0))
                alt = html_lib.unescape(
                    next((g for g in alt_m.groups() if g), "Hình minh họa") if alt_m else "Hình minh họa"
                )
                img_lines.append(f"![{alt}]({src})")
            if img_lines:
                combined = (text.rstrip() + "\n\n" + "\n".join(img_lines) + "\n").lstrip()
                self.insertPlainText(combined)
                return

        super().insertFromMimeData(source)


class _PasteProfessorLectureDialog(QDialog):
    """Dialog for pasting a lecture produced by an external AI (ChatGPT/Claude/Gemini)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Dán bài giảng từ Giáo sư AI")
        self.resize(700, 460)
        lay = QVBoxLayout(self)
        tip = QLabel(
            "Dán nội dung bài giảng Markdown (kèm sơ đồ SVG / ảnh dán trực tiếp từ Clipboard) "
            "từ ChatGPT / Claude / Gemini / DeepSeek vào ô bên dưới."
        )
        tip.setWordWrap(True)
        tip.setObjectName("mutedLabel")
        lay.addWidget(tip)

        self.editor = _RichPasteTextEdit()
        self.editor.setPlaceholderText(
            "# Bản chất & Cơ chế gốc...\n\nDán toàn bộ câu trả lời hoặc ảnh của AI vào đây..."
        )
        lay.addWidget(self.editor, 1)

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = btns.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setText("Lưu & Hiển thị bài giảng")
        cancel_btn = btns.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel_btn is not None:
            cancel_btn.setText("Hủy")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)


class _PromptPreviewDialog(QDialog):
    """Inspectable & editable preview dialog for the generated AI Professor prompt."""

    def __init__(self, prompt_text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Xem trước Prompt gửi Giáo sư AI")
        self.resize(760, 520)
        lay = QVBoxLayout(self)

        tip = QLabel(
            "Bạn có thể xem trước hoặc chỉnh sửa thêm Prompt trước khi sao chép gửi sang ChatGPT / Claude / Gemini."
        )
        tip.setWordWrap(True)
        tip.setObjectName("mutedLabel")
        lay.addWidget(tip)

        self.editor = QPlainTextEdit()
        self.editor.setPlainText(prompt_text)
        lay.addWidget(self.editor, 1)

        row = QHBoxLayout()
        copy_btn = AdaptivePushButton("📋 Sao chép Prompt này & Đóng")
        copy_btn.setObjectName("primaryBtn")
        copy_btn.clicked.connect(self._copy_and_close)
        close_btn = QPushButton("Đóng")
        close_btn.clicked.connect(self.reject)
        row.addStretch(1)
        row.addWidget(close_btn)
        row.addWidget(copy_btn)
        lay.addLayout(row)

    def _copy_and_close(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self.editor.toPlainText())
        self.accept()


class ProfessorExplainerWidget(QWidget):
    """Deep-understanding studio: AI Professor prompt/API, offline logic scaffold & saved lectures."""

    prev_requested = Signal()
    next_requested = Signal()
    toggle_expand_requested = Signal()
    toggle_filter_requested = Signal()
    toggle_star_requested = Signal()
    state_changed = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._agg: MindmapAggregate | None = None
        self._active_markdown = ""
        self._active_key = ""
        self._task_name = f"professor_explain_{id(self)}"
        self._selection_task_name = f"professor_selection_{id(self)}"
        self._restoring_prefs = False
        self._saved_mode_pref = "deep_mechanism"
        self._saved_focus_node_id = ""
        self._answer_overlay: AnswerOverlay | None = None
        self._last_selected_text = ""
        self._last_selection_action_id = "explain_deep"
        self._image_cache_dir = self._ctx.paths.cache_dir / "ai_images"
        self._fetching_urls: set[str] = set()
        self._disposed = False

        root_lay = QVBoxLayout(self)
        root_lay.setContentsMargins(10, 10, 10, 10)
        root_lay.setSpacing(8)
        self._outer_layout = root_lay

        # --- Top Navigation & Focus Header ---
        top_card = QFrame()
        top_card.setObjectName("cardFrame")
        top_v = QVBoxLayout(top_card)
        top_v.setContentsMargins(10, 8, 10, 8)
        top_v.setSpacing(6)

        nav_row = QHBoxLayout()
        nav_row.setSpacing(6)
        self.prev_btn = QPushButton("◀ Trước")
        self.prev_btn.setToolTip("Chuyển sang câu/Mindmap trước trong danh sách đang lọc")
        self.prev_btn.clicked.connect(self.prev_requested.emit)

        self.next_btn = QPushButton("Tiếp ▶")
        self.next_btn.setToolTip("Chuyển sang câu/Mindmap kế tiếp trong danh sách đang lọc")
        self.next_btn.clicked.connect(self.next_requested.emit)

        self.nav_pos_lbl = QLabel("Chưa chọn Mindmap")
        self.nav_pos_lbl.setObjectName("sectionLabel")

        self.star_btn = QPushButton("☆ Câu khó")
        self.star_btn.setCheckable(True)
        self.star_btn.setToolTip("Đánh dấu ★ Câu khó / quan trọng")
        self.star_btn.clicked.connect(self.toggle_star_requested.emit)

        self.filter_toggle_btn = QPushButton("🗂️ Bộ lọc")
        self.filter_toggle_btn.setCheckable(True)
        self.filter_toggle_btn.setChecked(True)
        self.filter_toggle_btn.setToolTip("Ẩn/hiện cột lọc & danh sách câu hỏi bên trái")
        self.filter_toggle_btn.clicked.connect(self.toggle_filter_requested.emit)

        self.expand_btn = QPushButton("⛶ Mở rộng vùng đọc")
        self.expand_btn.setCheckable(True)
        self.expand_btn.setToolTip("Phóng rộng tối đa khu vực bài giảng Giáo sư")
        self.expand_btn.clicked.connect(self.toggle_expand_requested.emit)

        nav_row.addWidget(self.prev_btn)
        nav_row.addWidget(self.next_btn)
        nav_row.addSpacing(4)
        nav_row.addWidget(self.nav_pos_lbl, 1)
        nav_row.addWidget(self.star_btn)
        nav_row.addWidget(self.filter_toggle_btn)
        nav_row.addWidget(self.expand_btn)
        top_v.addLayout(nav_row)

        # Controls Row 1: Scope + Pedagogical Mode + Custom Question
        cfg_row = QHBoxLayout()
        cfg_row.setSpacing(8)

        cfg_row.addWidget(QLabel("Phạm vi:"))
        self.scope_combo = QComboBox()
        self.scope_combo.setMinimumWidth(210)
        self.scope_combo.setToolTip("Chọn giải thích toàn bộ Mindmap hay đi sâu vào một nhánh cụ thể")
        self.scope_combo.currentIndexChanged.connect(self._on_scope_or_mode_changed)
        cfg_row.addWidget(self.scope_combo, 2)

        cfg_row.addWidget(QLabel("Phương pháp giảng:"))
        self.mode_combo = QComboBox()
        self.mode_combo.setMinimumWidth(260)
        for mode_id, info in PROFESSOR_MODES.items():
            self.mode_combo.addItem(info["label"], mode_id)
        self.mode_combo.setToolTip("Chọn góc tiếp cận sư phạm để hiểu bản chất bài học")
        self.mode_combo.currentIndexChanged.connect(self._on_scope_or_mode_changed)
        cfg_row.addWidget(self.mode_combo, 2)

        self.custom_q_edit = QLineEdit()
        self.custom_q_edit.setPlaceholderText(
            "Điểm bạn còn vướng? (VD: Tại sao bước này không đi ngược lại được?)"
        )
        self.custom_q_edit.setToolTip(
            "Tùy chọn: nhập câu hỏi cụ thể hoặc đoạn khó hiểu để lồng vào Prompt gửi Giáo sư AI"
        )
        cfg_row.addWidget(self.custom_q_edit, 3)
        top_v.addLayout(cfg_row)

        # Controls Row 2: Actions
        act_row = QHBoxLayout()
        act_row.setSpacing(8)

        self.ask_ai_btn = AdaptivePushButton("🤖 Nhờ Giáo sư AI\n(Gọi API trực tiếp)")
        self.ask_ai_btn.setObjectName("primaryBtn")
        self.ask_ai_btn.setToolTip(
            "Gọi trực tiếp AI API (nếu đã cấu hình trong Cài đặt) để giảng sâu bản chất & lưu vào Mindmap.\n"
            "Nếu chưa có API, ứng dụng sẽ tự sao chép Prompt chuẩn để bạn dán sang ChatGPT / Claude / Gemini miễn phí."
        )
        self.ask_ai_btn.clicked.connect(self.request_ai_explanation)

        self.copy_prompt_btn = AdaptivePushButton("📋 Copy Prompt AI\n(Dùng ChatGPT/Gemini)")
        self.copy_prompt_btn.setToolTip(
            "Sao chép Prompt Giáo sư chuẩn hóa (gồm toàn bộ nhánh, tóm tắt, chi tiết và mục tiêu hiểu sâu) vào Clipboard."
        )
        self.copy_prompt_btn.clicked.connect(self.copy_professor_prompt)

        self.paste_ai_btn = AdaptivePushButton("📥 Dán bài giảng AI\n(Lưu vào Mindmap)")
        self.paste_ai_btn.setObjectName("successBtn")
        self.paste_ai_btn.setToolTip(
            "Dán bài giảng từ ChatGPT / Claude / Gemini / DeepSeek để định dạng đẹp và lưu vĩnh viễn cùng Mindmap."
        )
        self.paste_ai_btn.clicked.connect(self._open_paste_dialog)

        self.preview_prompt_btn = AdaptivePushButton("📝 Xem Prompt\n(Tùy chỉnh thêm)")
        self.preview_prompt_btn.setToolTip("Xem trước và chỉnh sửa nội dung Prompt trước khi sao chép.")
        self.preview_prompt_btn.clicked.connect(self._open_prompt_preview)

        self.offline_guide_btn = AdaptivePushButton("🧭 Khung suy luận\n(Offline ngay)")
        self.offline_guide_btn.setToolTip(
            "Sinh ngay bản đồ tư duy nhân quả & câu hỏi tự vấn bản chất từ dữ liệu Mindmap hiện có (không cần mạng)."
        )
        self.offline_guide_btn.clicked.connect(self.show_offline_scaffold)

        for btn in (
            self.ask_ai_btn,
            self.copy_prompt_btn,
            self.paste_ai_btn,
            self.preview_prompt_btn,
            self.offline_guide_btn,
        ):
            act_row.addWidget(btn, 1)
        top_v.addLayout(act_row)

        # Status & Progress bar
        stat_row = QHBoxLayout()
        self.status_lbl = QLabel("Chọn một Mindmap để nhận phân tích bản chất từ Giáo sư AI.")
        self.status_lbl.setObjectName("mutedLabel")
        self.ai_progress = QProgressBar()
        self.ai_progress.setRange(0, 0)
        self.ai_progress.setFixedWidth(180)
        self.ai_progress.setFixedHeight(14)
        self.ai_progress.setVisible(False)
        stat_row.addWidget(self.status_lbl, 1)
        stat_row.addWidget(self.ai_progress)
        top_v.addLayout(stat_row)
        root_lay.addWidget(top_card)

        # --- Main Splitter: Left Saved Lectures + Right Lecture Reader ---
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        left_card = QFrame()
        left_card.setObjectName("cardFrame")
        left_card.setMinimumWidth(220)
        left_v = QVBoxLayout(left_card)
        left_v.setContentsMargins(10, 10, 10, 10)
        left_v.setSpacing(6)

        saved_hdr = QLabel("📚 Bài giảng đã lưu")
        saved_hdr.setObjectName("sectionLabel")
        left_v.addWidget(saved_hdr)

        self.mode_desc_lbl = QLabel("")
        self.mode_desc_lbl.setWordWrap(True)
        self.mode_desc_lbl.setObjectName("mutedLabel")
        left_v.addWidget(self.mode_desc_lbl)

        self.saved_list = QListWidget()
        self.saved_list.setToolTip("Các bài giảng Giáo sư đã lưu theo từng chế độ & nhánh của Mindmap này")
        self.saved_list.currentItemChanged.connect(self._on_saved_item_selected)
        self.saved_list.itemClicked.connect(self._on_saved_item_clicked)
        left_v.addWidget(self.saved_list, 1)

        self.export_pdf_btn = AdaptivePushButton("📄 Xuất PDF bài giảng")
        self.export_pdf_btn.setObjectName("primaryBtn")
        self.export_pdf_btn.setEnabled(False)
        self.export_pdf_btn.setToolTip(
            "Xuất bài giảng đã lưu đang chọn thành file PDF (kết xuất từng trang thành ảnh sắc nét rồi đóng gói PDF để giữ nguyên bố cục, bảng và độ dễ đọc)."
        )
        self.export_pdf_btn.clicked.connect(lambda: self.export_selected_lecture_pdf(None))
        left_v.addWidget(self.export_pdf_btn)

        self.delete_saved_btn = AdaptivePushButton("🗑️ Xóa bài giảng đang chọn")
        self.delete_saved_btn.setObjectName("dangerBtn")
        self.delete_saved_btn.setEnabled(False)
        self.delete_saved_btn.clicked.connect(self._delete_selected_lecture)
        left_v.addWidget(self.delete_saved_btn)

        right_card = QFrame()
        right_card.setObjectName("cardFrame")
        right_v = QVBoxLayout(right_card)
        right_v.setContentsMargins(8, 8, 8, 8)
        right_v.setSpacing(6)

        self.reader_view = QTextBrowser()
        self.reader_view.setOpenExternalLinks(True)
        self.reader_view.setFrameShape(QFrame.Shape.NoFrame)
        self.reader_view.setToolTip(
            "Bôi đen câu/đoạn văn bất kỳ rồi bấm chuột phải để hỏi AI nhanh về nội dung đó."
        )
        self.reader_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.reader_view.customContextMenuRequested.connect(self._show_reader_context_menu)
        right_v.addWidget(self.reader_view, 1)

        splitter.addWidget(left_card)
        splitter.addWidget(right_card)
        splitter.setSizes([260, 740])
        root_lay.addWidget(splitter, 1)

        self._update_mode_description()
        self._render_markdown(
            "## 🎓 Chào mừng tới Phòng Giảng Chuyên Sâu\n\n"
            "Chọn một Mindmap ở cột bên trái để bắt đầu.\n\n"
            "- **Mục tiêu:** Hiểu thấu bản chất & cơ chế gốc để tự suy luận khi làm bài, thay vì học thuộc lòng rời rạc.\n"
            "- **Cách dùng không cần API:** Chọn phương pháp giảng → **📋 Copy Prompt AI** → dán sang ChatGPT / Claude / Gemini → **📥 Dán bài giảng AI** để lưu vĩnh viễn."
        )

    def _is_dark(self) -> bool:
        if self.window() is not self:
            return bool(isDarkTheme())
        return normalize_theme_name(self._ctx.config.get("theme", "light")) == "dark"

    def _current_mode(self) -> str:
        return str(self.mode_combo.currentData() or "deep_mechanism")

    def _current_focus_node_id(self) -> str:
        return str(self.scope_combo.currentData() or "")

    def _explanation_key(self, mode: str | None = None, focus_id: str | None = None) -> str:
        m = mode or self._current_mode()
        fid = self._current_focus_node_id() if focus_id is None else focus_id
        return f"{m}:{fid or 'all'}"

    def _update_mode_description(self) -> None:
        info = PROFESSOR_MODES.get(self._current_mode(), PROFESSOR_MODES["deep_mechanism"])
        self.mode_desc_lbl.setText(f"Phương pháp hiện tại: {info['short_desc']}")

    def _render_markdown(self, md_text: str) -> None:
        self._active_markdown = md_text
        self._render_reader_browser(md_text)

    def _render_reader_browser(self, md_text: str) -> None:
        _media, pending = render_markdown_into_browser(
            self.reader_view,
            md_text,
            dark=self._is_dark(),
            cache_dir=self._image_cache_dir,
            max_width=640,
        )
        if pending:
            to_fetch = [u for u in pending if u not in self._fetching_urls]
            if to_fetch:
                self._fetching_urls.update(to_fetch)
                cdir = self._image_cache_dir
                snap = md_text

                def _task(_evt, _emit):
                    fetched = 0
                    for url in to_fetch:
                        if fetch_remote_image_bytes(url, cache_dir=cdir) is not None:
                            fetched += 1
                    return fetched

                worker = BackgroundWorker(_task)
                worker.signals.finished.connect(
                    lambda cnt, urls=to_fetch, md=snap: self._on_remote_images_ready(cnt, urls, md)
                )
                QThreadPool.globalInstance().start(worker)

    def _on_remote_images_ready(self, fetched_count: int, urls: list[str], md_snap: str) -> None:
        for u in urls:
            self._fetching_urls.discard(u)
        if not self._disposed and fetched_count > 0 and self._active_markdown == md_snap:
            render_markdown_into_browser(
                self.reader_view,
                md_snap,
                dark=self._is_dark(),
                cache_dir=self._image_cache_dir,
                max_width=640,
            )

    def refresh_theme(self) -> None:
        dark = self._is_dark()
        self._render_reader_browser(self._active_markdown)
        if self._answer_overlay is not None:
            self._answer_overlay.set_theme("dark" if dark else "light")

    def set_expanded_mode(self, expanded: bool) -> None:
        self.expand_btn.blockSignals(True)
        self.expand_btn.setChecked(expanded)
        self.expand_btn.setText("🗗 Thu gọn vùng đọc" if expanded else "⛶ Mở rộng vùng đọc")
        self.expand_btn.blockSignals(False)
        if expanded:
            self._outer_layout.setContentsMargins(4, 4, 4, 4)
            self._outer_layout.setSpacing(4)
        else:
            self._outer_layout.setContentsMargins(10, 10, 10, 10)
            self._outer_layout.setSpacing(8)

    def set_filter_panel_visible(self, visible: bool) -> None:
        self.filter_toggle_btn.blockSignals(True)
        self.filter_toggle_btn.setChecked(visible)
        self.filter_toggle_btn.setText("🗂️ Ẩn bộ lọc" if visible else "🗂️ Hiện bộ lọc")
        self.filter_toggle_btn.blockSignals(False)

    def set_mindmap_context(
        self,
        title: str,
        *,
        is_starred: bool,
        pos_text: str,
        total_count: int,
        can_prev: bool | None = None,
        can_next: bool | None = None,
    ) -> None:
        if total_count > 0:
            self.nav_pos_lbl.setText(f"{pos_text}  •  {title}")
        else:
            self.nav_pos_lbl.setText(title or "Chưa chọn Mindmap")
        self.prev_btn.setEnabled((total_count > 1) if can_prev is None else can_prev)
        self.next_btn.setEnabled((total_count > 1) if can_next is None else can_next)
        self.star_btn.setEnabled(self._agg is not None)
        self.star_btn.blockSignals(True)
        self.star_btn.setChecked(is_starred)
        self.star_btn.setText("★ Câu khó" if is_starred else "☆ Câu khó")
        self.star_btn.blockSignals(False)

    def load_mindmap(
        self,
        agg: MindmapAggregate | None,
        *,
        is_starred: bool = False,
        pos_text: str = "",
        total_count: int = 0,
    ) -> None:
        self._agg = agg
        self.set_mindmap_context(
            agg.title if agg is not None else "Chưa chọn Mindmap",
            is_starred=is_starred,
            pos_text=pos_text,
            total_count=total_count,
        )
        self._populate_scope_combo()
        self._rebuild_saved_list()
        if agg is None:
            self.status_lbl.setText("Chọn một Mindmap để nhờ Giáo sư AI giải thích sâu.")
            self._render_markdown("## Chưa chọn Mindmap\n\nHãy chọn một câu hỏi hoặc chủ đề ở danh sách bên trái.")
            return

        self._display_saved_or_offline_for_current()

    def _populate_scope_combo(self) -> None:
        self.scope_combo.blockSignals(True)
        prev_focus = str(self.scope_combo.currentData() or self._saved_focus_node_id or "")
        self.scope_combo.clear()
        if self._agg is None or not self._agg.nodes:
            self.scope_combo.addItem("Toàn bộ Mindmap", "")
            self.scope_combo.blockSignals(False)
            return

        self.scope_combo.addItem(f"🌐 Toàn bộ Mindmap ({len(self._agg.nodes)} node)", "")
        children_map: dict[str, list[Any]] = {}
        for nd in self._agg.nodes.values():
            if nd.parent_id:
                children_map.setdefault(nd.parent_id, []).append(nd)
        for ch_list in children_map.values():
            ch_list.sort(key=lambda x: (x.sort_order, x.title.lower()))

        def _walk(nid: str, depth: int) -> None:
            nd = self._agg.nodes.get(nid) if self._agg is not None else None
            if nd is None:
                return
            if nid != self._agg.root_node_id:
                prefix = "  " * max(0, depth - 1) + "└─ "
                self.scope_combo.addItem(f"{prefix}{nd.title}", nd.id)
            if depth < 3:
                for ch in children_map.get(nid, []):
                    _walk(ch.id, depth + 1)

        if self._agg.root_node_id:
            _walk(self._agg.root_node_id, 0)

        idx = self.scope_combo.findData(prev_focus)
        self.scope_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.scope_combo.blockSignals(False)

    def select_focus_node(self, node_id: str | None) -> None:
        """Focus the Professor studio on a specific Mindmap branch (or full Mindmap if None)."""
        target = node_id or ""
        if self._agg is not None and target == self._agg.root_node_id:
            target = ""
        idx = self.scope_combo.findData(target)
        if idx >= 0:
            self.scope_combo.setCurrentIndex(idx)
        elif self.scope_combo.count() > 0:
            self.scope_combo.setCurrentIndex(0)

    def _set_saved_actions_enabled(self, enabled: bool) -> None:
        self.delete_saved_btn.setEnabled(enabled)
        self.export_pdf_btn.setEnabled(enabled)

    def _rebuild_saved_list(self) -> None:
        self.saved_list.blockSignals(True)
        self.saved_list.clear()
        if self._agg is None or not self._agg.ai_explanations:
            self._set_saved_actions_enabled(False)
            self.saved_list.blockSignals(False)
            return

        sorted_items = sorted(
            self._agg.ai_explanations.items(),
            key=lambda kv: str(kv[1].get("updated_at", "")),
            reverse=True,
        )
        for key, entry in sorted_items:
            mode = str(entry.get("mode", "deep_mechanism"))
            mode_label = PROFESSOR_MODES.get(mode, {}).get("label", mode)
            focus_title = str(entry.get("focus_title", "Toàn bộ Mindmap"))
            updated = str(entry.get("updated_at", ""))
            source_tag = "AI API" if entry.get("source") == "api" else "Đã dán"
            item = QListWidgetItem(f"{mode_label}\n📌 {focus_title}  •  {source_tag} ({updated})")
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.saved_list.addItem(item)
            if key == self._active_key:
                self.saved_list.setCurrentItem(item)

        self._set_saved_actions_enabled(self.saved_list.currentItem() is not None)
        self.saved_list.blockSignals(False)

    def _on_scope_or_mode_changed(self) -> None:
        self._update_mode_description()
        if self._agg is not None:
            self._display_saved_or_offline_for_current()
        if not self._restoring_prefs:
            self.state_changed.emit()

    def _display_saved_or_offline_for_current(self) -> None:
        if self._agg is None:
            return
        key = self._explanation_key()
        self._active_key = key
        saved = self._agg.ai_explanations.get(key)
        if saved and str(saved.get("content_md", "")).strip():
            focus_title = str(saved.get("focus_title", self._agg.title))
            updated = str(saved.get("updated_at", ""))
            self.status_lbl.setText(f"✅ Đang hiển thị bài giảng đã lưu ({focus_title} • {updated})")
            self._render_markdown(str(saved["content_md"]))
            self._select_saved_key(key)
        else:
            self.show_offline_scaffold()

    def _select_saved_key(self, key: str) -> None:
        self.saved_list.blockSignals(True)
        matched = False
        for i in range(self.saved_list.count()):
            it = self.saved_list.item(i)
            if it is not None and it.data(Qt.ItemDataRole.UserRole) == key:
                self.saved_list.setCurrentItem(it)
                matched = True
                break
        if not matched:
            self.saved_list.setCurrentRow(-1)
        self._set_saved_actions_enabled(matched)
        self.saved_list.blockSignals(False)

    def _on_saved_item_selected(self, current: QListWidgetItem | None, _prev: QListWidgetItem | None) -> None:
        self._open_saved_item(current)

    def _on_saved_item_clicked(self, item: QListWidgetItem | None) -> None:
        self._open_saved_item(item)

    def _open_saved_item(self, item: QListWidgetItem | None) -> None:
        if item is None or self._agg is None:
            self._set_saved_actions_enabled(False)
            return
        key = str(item.data(Qt.ItemDataRole.UserRole) or "")
        entry = self._agg.ai_explanations.get(key)
        if entry is None:
            self._set_saved_actions_enabled(False)
            return
        self._active_key = key
        self.saved_list.blockSignals(True)
        self.saved_list.setCurrentItem(item)
        self.saved_list.blockSignals(False)
        self._set_saved_actions_enabled(True)
        mode = str(entry.get("mode", ""))
        focus_nid = str(entry.get("focus_node_id", ""))
        self.mode_combo.blockSignals(True)
        m_idx = self.mode_combo.findData(mode)
        if m_idx >= 0:
            self.mode_combo.setCurrentIndex(m_idx)
        self.mode_combo.blockSignals(False)
        self.scope_combo.blockSignals(True)
        s_idx = self.scope_combo.findData(focus_nid)
        if s_idx >= 0:
            self.scope_combo.setCurrentIndex(s_idx)
        self.scope_combo.blockSignals(False)
        self._update_mode_description()
        focus_title = str(entry.get("focus_title", self._agg.title))
        updated = str(entry.get("updated_at", ""))
        self.status_lbl.setText(f"✅ Đang đọc bài giảng đã lưu: {focus_title} ({updated})")
        self._render_markdown(str(entry.get("content_md", "")))

    def show_offline_scaffold(self) -> None:
        if self._agg is None:
            return
        self._active_key = ""
        self.saved_list.blockSignals(True)
        self.saved_list.clearSelection()
        self.saved_list.setCurrentRow(-1)
        self.saved_list.blockSignals(False)
        self._set_saved_actions_enabled(False)
        focus_id = self._current_focus_node_id() or None
        md = build_offline_understanding_guide(
            self._agg,
            mode=self._current_mode(),
            focus_node_id=focus_id,
        )
        hint = (
            " — bấm vào bài giảng bên trái để quay lại"
            if self._agg.ai_explanations
            else " — bấm 'Nhờ Giáo sư AI' hoặc 'Copy Prompt AI' để đào sâu"
        )
        self.status_lbl.setText(f"🧭 Đang hiển thị khung tự hiểu bản chất (Offline){hint}.")
        self._render_markdown(md)

    def build_current_prompt(self) -> str:
        if self._agg is None:
            return ""
        focus_id = self._current_focus_node_id() or None
        return build_professor_prompt(
            self._agg,
            mode=self._current_mode(),
            focus_node_id=focus_id,
            custom_question=self.custom_q_edit.text(),
        )

    def copy_professor_prompt(self) -> str:
        prompt = self.build_current_prompt()
        if not prompt:
            QMessageBox.information(self, "Chưa chọn Mindmap", "Hãy chọn một Mindmap trước khi sao chép Prompt.")
            return ""
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(prompt)
        self.status_lbl.setText(
            "📋 Đã sao chép Prompt Giáo sư vào Clipboard! Hãy dán vào ChatGPT/Claude/Gemini rồi bấm 'Dán bài giảng AI'."
        )
        return prompt

    def _open_prompt_preview(self) -> None:
        prompt = self.build_current_prompt()
        if not prompt:
            QMessageBox.information(self, "Chưa chọn Mindmap", "Hãy chọn một Mindmap trước khi xem Prompt.")
            return
        dlg = _PromptPreviewDialog(prompt, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.status_lbl.setText("📋 Đã sao chép Prompt tùy chỉnh vào Clipboard!")

    def _open_paste_dialog(self) -> None:
        if self._agg is None:
            QMessageBox.information(self, "Chưa chọn Mindmap", "Hãy chọn một Mindmap trước khi lưu bài giảng.")
            return
        dlg = _PasteProfessorLectureDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            txt = dlg.editor.toPlainText().strip()
            if txt:
                self.save_lecture_markdown(txt, source="pasted")

    def save_lecture_markdown(self, markdown_text: str, *, source: str = "ai") -> None:
        if self._agg is None or not markdown_text.strip():
            return
        mode = self._current_mode()
        focus_id = self._current_focus_node_id()
        focus_title = (
            self._agg.nodes[focus_id].title
            if focus_id and focus_id in self._agg.nodes
            else (self._agg.title or "Toàn bộ Mindmap")
        )
        key = self._explanation_key(mode, focus_id)
        updated_map = self._ctx.mindmap_service.save_mindmap_explanation(
            self._agg.mindmap_id,
            key=key,
            mode=mode,
            focus_node_id=focus_id,
            focus_title=focus_title,
            content_md=markdown_text.strip(),
            source=source,
        )
        self._agg.ai_explanations = updated_map
        self._active_key = key
        self._rebuild_saved_list()
        self._select_saved_key(key)
        self._render_markdown(markdown_text.strip())
        self.status_lbl.setText(f"💾 Đã lưu bài giảng Giáo sư AI cho '{focus_title}'.")

    def _delete_selected_lecture(self) -> None:
        if self._agg is None:
            return
        item = self.saved_list.currentItem()
        if item is None:
            return
        key = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if not key:
            return
        updated_map = self._ctx.mindmap_service.delete_mindmap_explanation(self._agg.mindmap_id, key)
        self._agg.ai_explanations = updated_map
        self._rebuild_saved_list()
        self._display_saved_or_offline_for_current()

    def export_selected_lecture_pdf(
        self,
        dest_path: Path | None = None,
        *,
        silent: bool = False,
    ) -> Path | None:
        """Export the active saved Professor lecture to a multi-page A4 PDF via crisp page images."""
        if self._agg is None:
            if dest_path is None and not silent:
                QMessageBox.information(self, "Chưa chọn Mindmap", "Hãy chọn một Mindmap và bài giảng đã lưu.")
            return None

        key = self._active_key
        if not key:
            cur_item = self.saved_list.currentItem()
            if cur_item is not None:
                key = str(cur_item.data(Qt.ItemDataRole.UserRole) or "")
        entry = self._agg.ai_explanations.get(key) if key else None
        if not entry or not str(entry.get("content_md", "")).strip():
            if dest_path is None and not silent:
                QMessageBox.information(
                    self,
                    "Chưa chọn bài giảng đã lưu",
                    "Hãy chọn một bài giảng trong danh sách '📚 Bài giảng đã lưu' để xuất PDF.",
                )
            return None

        focus_title = str(entry.get("focus_title", self._agg.title or "Bài giảng Giáo sư AI"))
        mode_id = str(entry.get("mode", "deep_mechanism"))
        mode_label = PROFESSOR_MODES.get(mode_id, {}).get("label", mode_id)
        updated = str(entry.get("updated_at", ""))
        subtitle = f"{mode_label}  •  {updated}" if updated else mode_label

        target = dest_path
        interactive = target is None
        if target is None:
            configured = str(self._ctx.config.get("default_pdf_export_dir", "") or "").strip()
            pdf_dir = resolve_pdf_export_dir(
                configured,
                self._ctx.paths.exports_dir,
                self._agg.subject_name,
                create=True,
            )
            default_file = pdf_dir / build_professor_pdf_filename(focus_title, mode_id)
            if configured:
                target = default_file
            else:
                selected, _ = QFileDialog.getSaveFileName(
                    self,
                    "Xuất bài giảng Giáo sư sang PDF",
                    str(default_file),
                    "PDF Document (*.pdf)",
                )
                if not selected:
                    return None
                target = Path(selected)
        if target.suffix.lower() != ".pdf":
            target = target.with_suffix(".pdf")

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            out_path, page_count = export_professor_lecture_pdf(
                str(entry["content_md"]),
                target,
                title=focus_title,
                subtitle=subtitle,
                dark=self._is_dark(),
                cache_dir=self._image_cache_dir,
            )
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            if interactive and not silent:
                QMessageBox.warning(self, "Lỗi xuất PDF", f"Không thể xuất bài giảng sang PDF:\n{exc}")
                return None
            raise
        else:
            QApplication.restoreOverrideCursor()

        rel_display = (
            f"{out_path.parent.name}/{out_path.name}"
            if self._agg.subject_name.strip()
            else out_path.name
        )
        self.status_lbl.setText(f"📄 Đã xuất PDF bài giảng ({page_count} trang): {rel_display}")
        if interactive and not silent:
            QMessageBox.information(
                self,
                "Xuất PDF thành công",
                f"Đã xuất bài giảng Giáo sư ({page_count} trang) ra file:\n{out_path}",
            )
        return out_path

    def request_ai_explanation(self) -> None:
        if self._agg is None:
            QMessageBox.information(self, "Chưa chọn Mindmap", "Hãy chọn một Mindmap trước.")
            return
        cfg = AIProviderConfig(
            provider=str(self._ctx.config.get("ai_provider", "none")),
            api_key=str(self._ctx.config.get("ai_api_key", "")),
            base_url=str(self._ctx.config.get("ai_base_url", "")),
            model=str(self._ctx.config.get("ai_model", "")),
        )
        if not cfg.is_configured():
            self.copy_professor_prompt()
            QMessageBox.information(
                self,
                "Chưa cấu hình AI API",
                "Bạn chưa cấu hình AI API trong mục Cài đặt.\n\n"
                "Ứng dụng đã tự động SAO CHÉP Prompt Giáo sư vào Clipboard — bạn có thể dán trực tiếp "
                "vào ChatGPT / Claude / Gemini / DeepSeek miễn phí, rồi bấm 'Dán bài giảng AI' để lưu vĩnh viễn!",
            )
            return

        stop_evt = self._ctx.coordinator.try_acquire_task(self._task_name)
        if stop_evt is None:
            return

        prompt_text = self.build_current_prompt()
        self.ai_progress.setVisible(True)
        self.ask_ai_btn.setEnabled(False)
        self.status_lbl.setText("🤖 Giáo sư AI đang biên soạn bài giảng phân tích bản chất...")

        def _task(_evt, _emit_prog):
            return invoke_ai_provider(cfg, prompt_text)

        worker = BackgroundWorker(_task, stop_event=stop_evt)
        worker.signals.finished.connect(self._on_ai_success)
        worker.signals.error.connect(self._on_ai_error)
        QThreadPool.globalInstance().start(worker)

    def _on_ai_success(self, response_text: str) -> None:
        self._ctx.coordinator.release_task(self._task_name)
        self.ai_progress.setVisible(False)
        self.ask_ai_btn.setEnabled(True)
        self.save_lecture_markdown(str(response_text), source="api")

    def _on_ai_error(self, err_msg: str) -> None:
        self._ctx.coordinator.release_task(self._task_name)
        self.ai_progress.setVisible(False)
        self.ask_ai_btn.setEnabled(True)
        self.status_lbl.setText("⚠️ Không gọi được AI API — đã sẵn sàng Copy Prompt miễn phí.")
        QMessageBox.warning(
            self,
            "Lỗi gọi AI API",
            f"Không thể kết nối AI API:\n{err_msg}\n\nBạn vẫn có thể dùng nút 'Copy Prompt AI' miễn phí.",
        )

    def export_prefs(self) -> dict[str, Any]:
        return {
            "mode": self._current_mode(),
            "focus_node_id": self._current_focus_node_id(),
            "custom_question": self.custom_q_edit.text(),
        }

    def restore_prefs(self, prefs: dict[str, Any]) -> None:
        if not isinstance(prefs, dict):
            return
        self._restoring_prefs = True
        try:
            mode = str(prefs.get("mode", "deep_mechanism"))
            self._saved_mode_pref = mode
            idx = self.mode_combo.findData(mode)
            if idx >= 0:
                self.mode_combo.setCurrentIndex(idx)
            self._saved_focus_node_id = str(prefs.get("focus_node_id", ""))
            s_idx = self.scope_combo.findData(self._saved_focus_node_id)
            if s_idx >= 0:
                self.scope_combo.setCurrentIndex(s_idx)
            cq = prefs.get("custom_question")
            if isinstance(cq, str):
                self.custom_q_edit.setText(cq)
            self._update_mode_description()
        finally:
            self._restoring_prefs = False

    def cleanup(self) -> None:
        self._disposed = True
        self._ctx.coordinator.release_task(self._task_name)
        self._ctx.coordinator.release_task(self._selection_task_name)
        if self._answer_overlay is not None:
            self._answer_overlay.dispose()
            self._answer_overlay = None

    # --- Right-Click Text Selection -> Slide-in Right-Edge AI Answer Overlay ---

    def _ensure_answer_overlay(self) -> AnswerOverlay:
        if self._answer_overlay is None:
            width = int(self._ctx.config.get("answer_overlay_width", 480) or 480)
            theme = "dark" if self._is_dark() else "light"
            overlay = AnswerOverlay(
                width=width,
                theme=theme,
                cache_dir=self._image_cache_dir,
                parent=None,
            )
            overlay.width_changed.connect(
                lambda w: self._ctx.config.set("answer_overlay_width", int(w), persist=True)
            )
            overlay.follow_up_requested.connect(self._on_overlay_follow_up)
            overlay.paste_answer_requested.connect(self._on_overlay_paste_answer)
            self._answer_overlay = overlay
        return self._answer_overlay

    def build_reader_context_menu(self, selected_text: str) -> QMenu:
        """Build right-click context menu for the lecture reader with curated AI quick-prompts."""
        menu = QMenu(self.reader_view)
        cleaned = selected_text.strip()

        act_copy = menu.addAction("📋 Sao chép đoạn đang chọn")
        act_copy.setEnabled(bool(cleaned))
        act_copy.triggered.connect(self.reader_view.copy)

        act_all = menu.addAction("Chọn toàn bộ bài giảng")
        act_all.triggered.connect(self.reader_view.selectAll)
        menu.addSeparator()

        if cleaned:
            hdr = menu.addAction("🤖 Hỏi Giáo sư AI về đoạn đang chọn:")
            hdr.setEnabled(False)
            for spec in SELECTION_AI_PROMPTS:
                aid = spec["id"]
                act = menu.addAction(spec["label"])
                act.triggered.connect(
                    lambda _checked=False, text=cleaned, preset=aid: self.ask_ai_about_selection(
                        text, preset
                    )
                )
            menu.addSeparator()
            custom_act = menu.addAction("✏️ Đặt câu hỏi riêng cho AI...")
            custom_act.triggered.connect(
                lambda _checked=False, text=cleaned: self._ask_custom_selection_question(text)
            )
        else:
            hint_act = menu.addAction("💡 Bôi đen một câu/đoạn văn để hỏi nhanh Giáo sư AI")
            hint_act.setEnabled(False)

        return menu

    def _show_reader_context_menu(self, pos: QPoint) -> None:
        selected = self.reader_view.textCursor().selectedText().replace("\u2029", "\n")
        menu = self.build_reader_context_menu(selected)
        menu.exec(self.reader_view.viewport().mapToGlobal(pos))

    def _ask_custom_selection_question(self, selected_text: str) -> None:
        q, ok = QInputDialog.getText(
            self,
            "Hỏi Giáo sư AI về đoạn đang chọn",
            "Nhập câu hỏi của bạn về câu/đoạn vừa bôi đen:",
        )
        if ok and q.strip():
            self.ask_ai_about_selection(selected_text, "explain_deep", custom_question=q.strip())

    def ask_ai_about_selection(
        self,
        selected_text: str,
        action_id: str = "explain_deep",
        *,
        custom_question: str = "",
        animated: bool = True,
    ) -> str:
        """Open right-edge AnswerOverlay and explain the highlighted excerpt via AI API or Clipboard Prompt."""
        cleaned = selected_text.strip()
        if not cleaned:
            return ""

        self._last_selected_text = cleaned
        self._last_selection_action_id = action_id

        focus_id = self._current_focus_node_id()
        topic_title = (
            self._agg.nodes[focus_id].title
            if self._agg is not None and focus_id and focus_id in self._agg.nodes
            else (self._agg.title if self._agg is not None else "")
        )
        spec = get_selection_prompt_spec(action_id)
        badge_label = (
            f"✏️ Câu hỏi riêng: {custom_question.strip()}"
            if custom_question.strip()
            else spec["label"]
        )
        prompt_text = build_selection_prompt(
            cleaned,
            action_id=action_id,
            topic_title=topic_title,
            lecture_context=self._active_markdown,
            custom_question=custom_question,
        )

        overlay = self._ensure_answer_overlay()
        overlay.set_theme("dark" if self._is_dark() else "light")
        overlay.slide_in(animated=animated)

        cfg = AIProviderConfig(
            provider=str(self._ctx.config.get("ai_provider", "none")),
            api_key=str(self._ctx.config.get("ai_api_key", "")),
            base_url=str(self._ctx.config.get("ai_base_url", "")),
            model=str(self._ctx.config.get("ai_model", "")),
        )
        if not cfg.is_configured():
            cb = QApplication.clipboard()
            if cb is not None:
                cb.setText(prompt_text)
            overlay.show_offline_prompt(cleaned, badge_label, prompt_text)
            self.status_lbl.setText(
                "📋 Đã chép Prompt hỏi đoạn vừa chọn & mở Overlay bên phải."
            )
            return prompt_text

        self._ctx.coordinator.release_task(self._selection_task_name)
        stop_evt = self._ctx.coordinator.try_acquire_task(self._selection_task_name)
        if stop_evt is None:
            return prompt_text

        overlay.show_context_and_loading(cleaned, badge_label, prompt_text)
        self.status_lbl.setText(f"🤖 Đang hỏi Giáo sư AI: {badge_label}...")

        def _task(_evt, _emit_prog):
            return invoke_ai_provider(cfg, prompt_text)

        worker = BackgroundWorker(_task, stop_event=stop_evt)
        worker.signals.finished.connect(self._on_selection_ai_success)
        worker.signals.error.connect(self._on_selection_ai_error)
        QThreadPool.globalInstance().start(worker)
        return prompt_text

    def _on_selection_ai_success(self, response_text: str) -> None:
        self._ctx.coordinator.release_task(self._selection_task_name)
        if self._answer_overlay is not None:
            self._answer_overlay.render_markdown(str(response_text))
        self.status_lbl.setText("✨ Đã hiển thị giải thích AI ở Overlay cạnh phải.")

    def _on_selection_ai_error(self, err_msg: str) -> None:
        self._ctx.coordinator.release_task(self._selection_task_name)
        if self._answer_overlay is not None:
            self._answer_overlay.show_error(str(err_msg))
        self.status_lbl.setText("⚠️ Không gọi được AI API cho đoạn đang chọn.")

    def _on_overlay_follow_up(self, question: str) -> None:
        if not self._last_selected_text:
            return
        self.ask_ai_about_selection(
            self._last_selected_text,
            action_id=self._last_selection_action_id,
            custom_question=question,
            animated=False,
        )

    def _on_overlay_paste_answer(self, pasted_md: str | None = None) -> None:
        overlay = self._ensure_answer_overlay()
        if isinstance(pasted_md, str) and pasted_md.strip():
            overlay.render_markdown(pasted_md.strip())
            return
        dlg = _PasteProfessorLectureDialog(overlay)
        dlg.setWindowTitle("Dán câu trả lời AI vào Overlay")
        if dlg.exec() == QDialog.DialogCode.Accepted:
            txt = dlg.editor.toPlainText().strip()
            if txt:
                overlay.render_markdown(txt)
