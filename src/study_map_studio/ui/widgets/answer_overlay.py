"""Right-edge slide-in Answer Overlay with horizontal resizing for selection AI Q&A."""

from __future__ import annotations

import contextlib
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRect, Qt, QThreadPool, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.core.coordinator import BackgroundWorker
from study_map_studio.learning.media_renderer import (
    fetch_remote_image_bytes,
    render_markdown_into_browser,
)


class _HorizontalResizeGrip(QWidget):
    """Left-edge grip allowing horizontal drag-resizing while keeping the right edge pinned."""

    def __init__(self, overlay: AnswerOverlay) -> None:
        super().__init__(overlay)
        self._overlay = overlay
        self._dragging = False
        self._avail = QRect()
        self.setFixedWidth(overlay.HANDLE_WIDTH)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setToolTip("Kéo ngang để điều chỉnh độ rộng Overlay")
        self.setObjectName("OverlayResizeGrip")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._avail = self._overlay.target_screen_geometry()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self._dragging:
            return
        avail = self._avail if self._avail.isValid() else self._overlay.target_screen_geometry()
        gx = int(event.globalPosition().x())
        right_edge = avail.right()
        max_w = min(self._overlay.MAX_WIDTH, max(self._overlay.MIN_WIDTH, avail.width() - 80))
        new_w = max(self._overlay.MIN_WIDTH, min(max_w, right_edge - gx + 1))
        self._overlay.apply_resized_width(new_w, avail)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            self._overlay.commit_resized_width()
            event.accept()


class AnswerOverlay(QWidget):
    """Right-edge slide-in overlay showing contextual AI explanations for highlighted text."""

    MIN_WIDTH = 340
    MAX_WIDTH = 1200
    HANDLE_WIDTH = 6

    width_changed = Signal(int)
    closed_by_user = Signal()
    follow_up_requested = Signal(str)
    paste_answer_requested = Signal()

    def __init__(
        self,
        *,
        width: int = 480,
        theme: str = "light",
        cache_dir: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setWindowTitle("Trợ lý Giáo sư AI")

        self._overlay_width = self._clamp_width(width)
        self._theme = "dark" if str(theme).lower() == "dark" else "light"
        self._cache_dir = cache_dir
        self._anim: QPropertyAnimation | None = None
        self._disposed = False
        self._active_markdown = ""
        self._last_prompt = ""
        self._fetching_urls: set[str] = set()

        self._build_ui()
        self.set_theme(self._theme)

    @classmethod
    def _clamp_width(cls, width: int) -> int:
        return max(cls.MIN_WIDTH, min(cls.MAX_WIDTH, int(width)))

    def _build_ui(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._grip = _HorizontalResizeGrip(self)
        outer.addWidget(self._grip)

        body = QWidget(self)
        body.setObjectName("OverlayBody")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)

        # Header Bar
        self._header = QFrame(body)
        self._header.setObjectName("OverlayHeader")
        self._header.setFixedHeight(40)
        hl = QHBoxLayout(self._header)
        hl.setContentsMargins(12, 4, 8, 4)
        hl.setSpacing(6)

        self._lbl_title = QLabel("✨ Trợ lý Giáo sư AI")
        self._lbl_title.setObjectName("OverlayTitle")
        self._lbl_width = QLabel(f"{self._overlay_width} px")
        self._lbl_width.setObjectName("OverlayMeta")

        self._btn_copy_ans = QPushButton("📋 Chép")
        self._btn_copy_ans.setObjectName("OverlaySmallBtn")
        self._btn_copy_ans.setToolTip("Sao chép câu trả lời hiện tại")
        self._btn_copy_ans.clicked.connect(self._copy_current_answer)

        self._btn_close = QPushButton("✕")
        self._btn_close.setObjectName("OverlayCloseBtn")
        self._btn_close.setFixedSize(28, 28)
        self._btn_close.setToolTip("Ẩn overlay (Esc)")
        self._btn_close.clicked.connect(self._on_close_clicked)

        hl.addWidget(self._lbl_title)
        hl.addWidget(self._lbl_width)
        hl.addStretch(1)
        hl.addWidget(self._btn_copy_ans)
        hl.addWidget(self._btn_close)
        bl.addWidget(self._header)

        # Highlighted Excerpt Context Banner
        self._ctx_bar = QFrame(body)
        self._ctx_bar.setObjectName("OverlayContextBar")
        cl = QVBoxLayout(self._ctx_bar)
        cl.setContentsMargins(12, 8, 12, 8)
        cl.setSpacing(4)

        self._lbl_action = QLabel("")
        self._lbl_action.setObjectName("OverlayActionBadge")
        self._lbl_excerpt = QLabel("")
        self._lbl_excerpt.setObjectName("OverlayExcerpt")
        self._lbl_excerpt.setWordWrap(True)

        self._progress = QProgressBar()
        self._progress.setRange(0, 0)
        self._progress.setFixedHeight(4)
        self._progress.setVisible(False)

        cl.addWidget(self._lbl_action)
        cl.addWidget(self._lbl_excerpt)
        cl.addWidget(self._progress)
        bl.addWidget(self._ctx_bar)

        # Result Viewer (full Markdown + KaTeX support)
        self.viewer = QTextBrowser(body)
        self.viewer.setOpenExternalLinks(True)
        self.viewer.setFrameShape(QFrame.Shape.NoFrame)
        bl.addWidget(self.viewer, 1)

        # Footer Bar: Follow-up input + Copy Prompt + Paste Answer
        self._footer = QFrame(body)
        self._footer.setObjectName("OverlayFooter")
        fl = QVBoxLayout(self._footer)
        fl.setContentsMargins(10, 8, 10, 8)
        fl.setSpacing(6)

        ask_row = QHBoxLayout()
        ask_row.setSpacing(6)
        self.follow_up_edit = QLineEdit()
        self.follow_up_edit.setObjectName("OverlayFollowInput")
        self.follow_up_edit.setPlaceholderText("Hỏi thêm về đoạn đang chọn (Enter)...")
        self.follow_up_edit.returnPressed.connect(self._emit_follow_up)

        self._btn_send = QPushButton("Hỏi tiếp")
        self._btn_send.setObjectName("OverlayPrimaryBtn")
        self._btn_send.clicked.connect(self._emit_follow_up)
        ask_row.addWidget(self.follow_up_edit, 1)
        ask_row.addWidget(self._btn_send)
        fl.addLayout(ask_row)

        util_row = QHBoxLayout()
        util_row.setSpacing(6)
        self._btn_copy_prompt = QPushButton("📋 Copy Prompt")
        self._btn_copy_prompt.setObjectName("OverlaySmallBtn")
        self._btn_copy_prompt.setToolTip("Sao chép Prompt kèm đoạn vừa bôi đen để dán vào ChatGPT / Gemini / Claude")
        self._btn_copy_prompt.clicked.connect(self._copy_last_prompt)

        self._btn_paste_ans = QPushButton("📥 Dán trả lời AI")
        self._btn_paste_ans.setObjectName("OverlaySmallBtn")
        self._btn_paste_ans.setToolTip("Dán kết quả từ AI bên ngoài vào để đọc rõ ràng kèm công thức")
        self._btn_paste_ans.clicked.connect(self.paste_answer_requested.emit)

        util_row.addWidget(self._btn_copy_prompt, 1)
        util_row.addWidget(self._btn_paste_ans, 1)
        fl.addLayout(util_row)
        bl.addWidget(self._footer)

        outer.addWidget(body, 1)

    def overlay_width(self) -> int:
        return self._overlay_width

    def set_theme(self, theme_name: str) -> None:
        self._theme = "dark" if str(theme_name).lower() == "dark" else "light"
        if self._theme == "dark":
            bg, hdr_bg, ctx_bg, border, fg, muted, accent, grip_hover = (
                "#181B24",
                "#13161E",
                "#1F2433",
                "#2E3440",
                "#E6EDF3",
                "#94A3B8",
                "#60A5FA",
                "#60A5FA",
            )
            btn_bg, input_bg = "#252B3B", "#11141C"
        else:
            bg, hdr_bg, ctx_bg, border, fg, muted, accent, grip_hover = (
                "#FFFFFF",
                "#F1F5F9",
                "#F8FAFC",
                "#CBD5E1",
                "#1E293B",
                "#475569",
                "#0B6E8C",
                "#0B6E8C",
            )
            btn_bg, input_bg = "#E2E8F0", "#FFFFFF"

        self.setStyleSheet(
            f"""
            AnswerOverlay, QWidget#OverlayBody {{
                background-color: {bg};
                color: {fg};
                font-family: "Segoe UI", "Segoe UI Emoji", sans-serif;
            }}
            QFrame#OverlayHeader, QFrame#OverlayFooter {{
                background-color: {hdr_bg};
                border-bottom: 1px solid {border};
                border-top: 1px solid {border};
            }}
            QFrame#OverlayContextBar {{
                background-color: {ctx_bg};
                border-bottom: 1px solid {border};
            }}
            QLabel#OverlayTitle {{
                color: {accent};
                font-weight: 700;
                font-size: 10.5pt;
                background: transparent;
            }}
            QLabel#OverlayActionBadge {{
                color: {accent};
                font-weight: 700;
                font-size: 9.5pt;
                background: transparent;
            }}
            QLabel#OverlayExcerpt {{
                color: {muted};
                font-size: 9pt;
                font-style: italic;
                background: transparent;
            }}
            QLabel#OverlayMeta {{
                color: {muted};
                font-size: 8.5pt;
                background: transparent;
            }}
            QWidget#OverlayResizeGrip {{
                background-color: {border};
            }}
            QWidget#OverlayResizeGrip:hover {{
                background-color: {grip_hover};
            }}
            QLineEdit#OverlayFollowInput {{
                background-color: {input_bg};
                color: {fg};
                border: 1px solid {border};
                border-radius: 6px;
                padding: 5px 8px;
            }}
            QPushButton#OverlayPrimaryBtn {{
                background-color: {accent};
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 5px 10px;
                font-weight: 600;
            }}
            QPushButton#OverlaySmallBtn {{
                background-color: {btn_bg};
                color: {fg};
                border: 1px solid {border};
                border-radius: 6px;
                padding: 4px 8px;
                font-weight: 600;
            }}
            QPushButton#OverlaySmallBtn:hover {{
                border-color: {accent};
            }}
            QPushButton#OverlayCloseBtn {{
                background-color: transparent;
                color: {muted};
                border: none;
                border-radius: 6px;
                font-weight: 700;
                font-size: 10.5pt;
            }}
            QPushButton#OverlayCloseBtn:hover {{
                background-color: {border};
                color: {fg};
            }}
            """
        )
        if self._active_markdown:
            self._apply_rendered_markdown(self._active_markdown)

    def target_screen_geometry(self) -> QRect:
        sc = QGuiApplication.screenAt(QCursor.pos()) or self.screen() or QGuiApplication.primaryScreen()
        if sc is not None:
            avail = sc.availableGeometry()
            if avail.isValid():
                return avail
        return QRect(0, 0, 1280, 720)

    def compute_rects(self, avail: QRect | None = None) -> tuple[QRect, QRect]:
        area = avail if (avail is not None and avail.isValid()) else self.target_screen_geometry()
        max_w = min(self.MAX_WIDTH, max(self.MIN_WIDTH, area.width() - 80))
        w = max(self.MIN_WIDTH, min(max_w, self._overlay_width))
        shown_x = area.right() - w + 1
        hidden_x = area.right() + 2
        shown = QRect(shown_x, area.top(), w, area.height())
        hidden = QRect(hidden_x, area.top(), w, area.height())
        return hidden, shown

    def set_overlay_width(self, width: int) -> None:
        self._overlay_width = self._clamp_width(width)
        self._lbl_width.setText(f"{self._overlay_width} px")
        if self.isVisible():
            _, shown = self.compute_rects()
            self.setGeometry(shown)

    def apply_resized_width(self, new_w: int, avail: QRect) -> None:
        self._overlay_width = self._clamp_width(new_w)
        self._lbl_width.setText(f"{self._overlay_width} px")
        _, shown = self.compute_rects(avail)
        self.setGeometry(shown)

    def commit_resized_width(self) -> None:
        self.width_changed.emit(self._overlay_width)

    def _stop_animation(self) -> None:
        if self._anim is not None:
            with contextlib.suppress(Exception):
                self._anim.stop()
                self._anim.deleteLater()
            self._anim = None

    def slide_in(self, *, animated: bool = True, avail: QRect | None = None) -> None:
        if self._disposed:
            return
        hidden, shown = self.compute_rects(avail)
        self._lbl_width.setText(f"{shown.width()} px")
        if self.isVisible():
            self.setGeometry(shown)
            self.raise_()
            return

        self._stop_animation()
        if not animated:
            self.setGeometry(shown)
            self.show()
            self.raise_()
            return

        self.setGeometry(hidden)
        self.show()
        self.raise_()
        anim = QPropertyAnimation(self, b"geometry", self)
        anim.setDuration(200)
        anim.setStartValue(hidden)
        anim.setEndValue(shown)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim = anim
        anim.start()

    def slide_out(self, *, animated: bool = True) -> None:
        if not self.isVisible():
            return
        self._stop_animation()
        if not animated:
            self.hide()
            return

        hidden, shown = self.compute_rects(self.screen().availableGeometry() if self.screen() else None)
        anim = QPropertyAnimation(self, b"geometry", self)
        anim.setDuration(160)
        anim.setStartValue(self.geometry() if self.geometry().isValid() else shown)
        anim.setEndValue(hidden)
        anim.setEasingCurve(QEasingCurve.Type.InCubic)

        def _done() -> None:
            self.hide()

        anim.finished.connect(_done)
        self._anim = anim
        anim.start()

    def _set_context_header(self, excerpt: str, action_label: str, prompt_text: str) -> None:
        self._last_prompt = prompt_text
        self._lbl_action.setText(action_label or "✨ Giải thích đoạn đang chọn")
        trimmed = " ".join(excerpt.strip().splitlines())
        if len(trimmed) > 160:
            trimmed = trimmed[:160].rstrip() + "…"
        self._lbl_excerpt.setText(f"“{trimmed}”" if trimmed else "")

    def show_context_and_loading(
        self,
        excerpt: str,
        action_label: str,
        prompt_text: str,
    ) -> None:
        self._set_context_header(excerpt, action_label, prompt_text)
        self._progress.setVisible(True)
        self.render_markdown(
            "### 🤖 Đang nhờ Giáo sư AI phân tích...\n\n"
            "> Đang xử lý đoạn nội dung bạn vừa chọn theo ngữ cảnh bài giảng."
        )

    def show_offline_prompt(
        self,
        excerpt: str,
        action_label: str,
        prompt_text: str,
    ) -> None:
        self._set_context_header(excerpt, action_label, prompt_text)
        self._progress.setVisible(False)
        self.render_markdown(
            "## 📋 Prompt đã được sao chép vào Clipboard\n\n"
            "> Chế độ **Offline (không cần AI API)**: hãy dán Prompt vừa sao chép vào "
            "**ChatGPT / Gemini / Claude / DeepSeek**, sau đó bấm nút **📥 Dán trả lời AI** bên dưới để đọc hiển thị đẹp kèm công thức ngay tại đây.\n\n"
            "### Xem nhanh Prompt vừa tạo:\n\n"
            f"```text\n{prompt_text}\n```"
        )

    def render_markdown(self, markdown_text: str) -> None:
        self._progress.setVisible(False)
        self._active_markdown = markdown_text
        self._apply_rendered_markdown(markdown_text)

    def _apply_rendered_markdown(self, markdown_text: str) -> None:
        max_w = max(280, self._overlay_width - 44)
        _media, pending = render_markdown_into_browser(
            self.viewer,
            markdown_text,
            dark=(self._theme == "dark"),
            cache_dir=self._cache_dir,
            max_width=max_w,
        )
        if pending and self._cache_dir is not None:
            to_fetch = [u for u in pending if u not in self._fetching_urls]
            if to_fetch:
                self._fetching_urls.update(to_fetch)
                cdir = self._cache_dir
                snap = markdown_text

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
            max_w = max(280, self._overlay_width - 44)
            render_markdown_into_browser(
                self.viewer,
                md_snap,
                dark=(self._theme == "dark"),
                cache_dir=self._cache_dir,
                max_width=max_w,
            )

    def show_error(self, message: str) -> None:
        self._progress.setVisible(False)
        self.render_markdown(
            "## ⚠️ Không gọi được AI API\n\n"
            f"> {message}\n\n"
            "Bạn vẫn có thể bấm **📋 Copy Prompt** bên dưới để hỏi miễn phí trên ChatGPT/Gemini rồi bấm **📥 Dán trả lời AI**."
        )

    def to_plain_text(self) -> str:
        return self.viewer.toPlainText()

    def _emit_follow_up(self) -> None:
        q = self.follow_up_edit.text().strip()
        if not q:
            return
        self.follow_up_edit.clear()
        self.follow_up_requested.emit(q)

    def _copy_current_answer(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self._active_markdown or self.viewer.toPlainText())

    def _copy_last_prompt(self) -> None:
        if not self._last_prompt:
            return
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self._last_prompt)

    def _on_close_clicked(self) -> None:
        self.slide_out()
        self.closed_by_user.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._on_close_clicked()
            return
        super().keyPressEvent(event)

    def dispose(self) -> None:
        if self._disposed:
            return
        self._disposed = True
        self._stop_animation()
        self.hide()
        self.deleteLater()
