"""2-tab AI Prompt & JSON Import Studio Dialog (Offline-first + Optional AI API)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThreadPool, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.ai_prompt.import_service import MindmapImportService
from study_map_studio.ai_prompt.json_validator import (
    ValidationReport,
    repair_and_validate_mindmap_json,
)
from study_map_studio.ai_prompt.prompt_builder import PromptBuilder, PromptConfig
from study_map_studio.ai_prompt.providers import AIProviderConfig, invoke_ai_provider
from study_map_studio.ai_prompt.schemas import MindmapNodeSchema
from study_map_studio.ai_prompt.templates import (
    BRANCH_OPTIONS,
    DENSITY_OPTIONS,
    DEPTH_OPTIONS,
    LEARNING_STYLES,
    OUTPUT_STRUCTURES,
)
from study_map_studio.core.coordinator import BackgroundWorker
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.widgets.adaptive_button import AdaptivePushButton


class AIStudioDialog(QDialog):
    """Offline AI Prompt Generator + JSON Schema v1.0 Validator/Importer + Optional AI API."""

    mindmap_imported = Signal(str)  # mindmap_id

    def __init__(
        self,
        ctx: AppContext,
        parent: QWidget | None = None,
        *,
        initial_topic: str = "",
        initial_source_text: str = "",
        initial_source_label: str = "Văn bản người dùng nhập",
        subject_id: str | None = None,
        topic_id: str | None = None,
        question_id: str | None = None,
        target_mindmap_id: str | None = None,
        start_tab: int = 0,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("AI Prompt && Mindmap JSON Import Studio")
        self.resize(980, 680)
        self._ctx = ctx
        self._import_svc = MindmapImportService(ctx.mindmap_service)
        self._subject_id = subject_id
        self._topic_id = topic_id
        self._question_id = question_id
        self._target_mindmap_id = target_mindmap_id
        self._source_label = initial_source_label
        self._last_report: ValidationReport | None = None
        self.imported_mindmap_id: str | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)

        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)

        # --- Tab 1: Prompt Generator ---
        tab1 = QWidget()
        t1_lay = QVBoxLayout(tab1)
        t1_lay.setContentsMargins(12, 12, 12, 12)
        t1_lay.setSpacing(10)

        split1 = QSplitter(Qt.Orientation.Horizontal)
        t1_lay.addWidget(split1, 1)

        left1 = QWidget()
        l1_lay = QVBoxLayout(left1)
        l1_lay.setContentsMargins(0, 0, 8, 0)
        l1_lay.setSpacing(8)

        form = QFormLayout()
        form.setSpacing(7)
        self.topic_edit = QLineEdit(initial_topic)
        self.topic_edit.setPlaceholderText("Ví dụ: Cơ chế thông khí phổi")
        form.addRow("Chủ đề / Câu hỏi:", self.topic_edit)

        self.struct_combo = QComboBox()
        for k, label in OUTPUT_STRUCTURES.items():
            self.struct_combo.addItem(label, k)
        form.addRow("Cấu trúc Output:", self.struct_combo)

        self.style_combo = QComboBox()
        for k, label in LEARNING_STYLES.items():
            self.style_combo.addItem(label, k)
        form.addRow("Phong cách học:", self.style_combo)

        self.depth_combo = QComboBox()
        for k, label in DEPTH_OPTIONS.items():
            self.depth_combo.addItem(label, k)
        form.addRow("Độ sâu Mindmap:", self.depth_combo)

        self.branch_combo = QComboBox()
        for k, label in BRANCH_OPTIONS.items():
            self.branch_combo.addItem(label, k)
        form.addRow("Số nhánh chính:", self.branch_combo)

        self.density_combo = QComboBox()
        for k, label in DENSITY_OPTIONS.items():
            self.density_combo.addItem(label, k)
        self.density_combo.setCurrentIndex(2)
        form.addRow("Mật độ nội dung:", self.density_combo)

        self.include_wordbank_chk = QCheckBox(
            "Tạo kèm Ngân hàng từ Cloze (word_bank + từ gây nhiễu)"
        )
        self.include_wordbank_chk.setChecked(True)
        form.addRow("Luyện điền ý:", self.include_wordbank_chk)
        l1_lay.addLayout(form)

        l1_lay.addWidget(QLabel(f"Nội dung nguồn ({initial_source_label}):"))
        self.source_edit = QPlainTextEdit(initial_source_text)
        self.source_edit.setPlaceholderText("Dán nội dung bài học, ghi chú hoặc đoạn tài liệu vào đây...")
        l1_lay.addWidget(self.source_edit, 1)
        split1.addWidget(left1)

        right1 = QWidget()
        r1_lay = QVBoxLayout(right1)
        r1_lay.setContentsMargins(8, 0, 0, 0)
        r1_lay.setSpacing(8)

        r1_lay.addWidget(QLabel("Prompt chuẩn hóa (Dán vào ChatGPT / Claude / Gemini):"))
        self.prompt_preview = QPlainTextEdit()
        self.prompt_preview.setReadOnly(True)
        r1_lay.addWidget(self.prompt_preview, 1)

        self.api_progress = QProgressBar()
        self.api_progress.setRange(0, 0)
        self.api_progress.setVisible(False)
        r1_lay.addWidget(self.api_progress)

        btn_row1 = QHBoxLayout()
        gen_btn = AdaptivePushButton("⚡ Tạo Prompt")
        gen_btn.setObjectName("primaryBtn")
        gen_btn.clicked.connect(self._generate_prompt)

        copy_btn = AdaptivePushButton("📋 Copy Prompt")
        copy_btn.setObjectName("successBtn")
        copy_btn.clicked.connect(self._copy_prompt)

        self.ai_api_btn = AdaptivePushButton("🤖 Gọi AI API\n(Tùy chọn)")
        self.ai_api_btn.clicked.connect(self._call_optional_ai_api)

        to_import_btn = AdaptivePushButton("Sang bước\nImport JSON ➡")
        to_import_btn.clicked.connect(lambda: self.tabs.setCurrentIndex(1))

        for b in (gen_btn, copy_btn, self.ai_api_btn, to_import_btn):
            btn_row1.addWidget(b)
        r1_lay.addLayout(btn_row1)
        split1.addWidget(right1)
        split1.setSizes([450, 490])

        self.tabs.addTab(tab1, "1. Tạo Prompt AI (Offline && API)")

        # --- Tab 2: JSON Validator & Importer ---
        tab2 = QWidget()
        t2_lay = QVBoxLayout(tab2)
        t2_lay.setContentsMargins(12, 12, 12, 12)
        t2_lay.setSpacing(10)

        top2 = QHBoxLayout()
        paste_cb_btn = QPushButton("📋 Dán từ Clipboard")
        paste_cb_btn.clicked.connect(self._paste_json_clipboard)
        load_file_btn = QPushButton("📂 Mở file .json")
        load_file_btn.clicked.connect(self._load_json_file)
        self.auto_repair_chk = QCheckBox("Tự sửa lỗi nhỏ (Code Fence / ID trùng)")
        self.auto_repair_chk.setChecked(True)
        validate_btn = QPushButton("✓ Kiểm tra && Xem trước")
        validate_btn.setObjectName("primaryBtn")
        validate_btn.clicked.connect(self._validate_and_preview)
        top2.addWidget(paste_cb_btn)
        top2.addWidget(load_file_btn)
        top2.addWidget(self.auto_repair_chk)
        top2.addStretch(1)
        top2.addWidget(validate_btn)
        t2_lay.addLayout(top2)

        split2 = QSplitter(Qt.Orientation.Horizontal)
        self.json_edit = QPlainTextEdit()
        self.json_edit.setPlaceholderText("Dán JSON kết quả từ AI theo Schema v1.0 vào đây...")
        split2.addWidget(self.json_edit)

        prev_box = QWidget()
        pv_lay = QVBoxLayout(prev_box)
        pv_lay.setContentsMargins(8, 0, 0, 0)
        pv_lay.setSpacing(6)
        self.val_status_lbl = QLabel("Chưa kiểm tra JSON.")
        self.val_status_lbl.setWordWrap(True)
        pv_lay.addWidget(self.val_status_lbl)

        self.preview_tree = QTreeWidget()
        self.preview_tree.setHeaderLabels(["Cấu trúc cây Mindmap", "Tóm tắt"])
        pv_lay.addWidget(self.preview_tree, 1)

        self.diff_lbl = QLabel("")
        self.diff_lbl.setWordWrap(True)
        pv_lay.addWidget(self.diff_lbl)
        split2.addWidget(prev_box)
        split2.setSizes([450, 490])
        t2_lay.addWidget(split2, 1)

        # Import Mode Bar
        imp_row = QHBoxLayout()
        imp_row.addWidget(QLabel("Chế độ ghi dữ liệu:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Tạo Mindmap mới", "new")
        if self._target_mindmap_id:
            self.mode_combo.addItem("Merge thêm nhánh vào Mindmap hiện tại", "merge")
            self.mode_combo.addItem("Replace toàn bộ Mindmap hiện tại (tự lưu bản cũ)", "replace")
        imp_row.addWidget(self.mode_combo, 1)

        self.confirm_import_btn = AdaptivePushButton("✅ Xác nhận Lưu Mindmap")
        self.confirm_import_btn.setObjectName("successBtn")
        self.confirm_import_btn.setEnabled(False)
        self.confirm_import_btn.clicked.connect(self._commit_import)
        imp_row.addWidget(self.confirm_import_btn)
        t2_lay.addLayout(imp_row)

        self.tabs.addTab(tab2, "2. Import Kết Quả JSON")
        self.tabs.setCurrentIndex(start_tab)

        if initial_source_text.strip():
            self._generate_prompt()

    def _generate_prompt(self) -> None:
        cfg = PromptConfig(
            topic_title=self.topic_edit.text().strip() or "Chủ đề học tập",
            source_content=self.source_edit.toPlainText(),
            source_label=self._source_label,
            output_structure=str(self.struct_combo.currentData()),
            learning_style=str(self.style_combo.currentData()),
            depth=str(self.depth_combo.currentData()),
            branch_count=str(self.branch_combo.currentData()),
            content_density=str(self.density_combo.currentData()),
            include_word_bank=self.include_wordbank_chk.isChecked(),
        )
        self.prompt_preview.setPlainText(PromptBuilder.build(cfg))

    def _copy_prompt(self) -> None:
        if not self.prompt_preview.toPlainText().strip():
            self._generate_prompt()
        from PySide6.QtWidgets import QApplication

        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self.prompt_preview.toPlainText())
        QMessageBox.information(
            self,
            "Đã sao chép Prompt",
            "Đã copy Prompt chuẩn hóa vào Clipboard! Bạn có thể dán vào ChatGPT / Claude / Gemini rồi lấy JSON dán sang Tab 2.",
        )

    def _call_optional_ai_api(self) -> None:
        cfg = AIProviderConfig(
            provider=str(self._ctx.config.get("ai_provider", "none")),
            api_key=str(self._ctx.config.get("ai_api_key", "")),
            base_url=str(self._ctx.config.get("ai_base_url", "")),
            model=str(self._ctx.config.get("ai_model", "")),
        )
        if not cfg.is_configured():
            QMessageBox.information(
                self,
                "Chưa cấu hình AI API",
                "Ứng dụng đang chạy chế độ Offline-first.\n"
                "Bạn có thể bấm 'Copy Prompt' để dùng miễn phí với AI bên ngoài, hoặc bật AI API trong mục Cài đặt.",
            )
            return
        if not self.prompt_preview.toPlainText().strip():
            self._generate_prompt()
        prompt_txt = self.prompt_preview.toPlainText()
        self.api_progress.setVisible(True)
        self.ai_api_btn.setEnabled(False)

        def task(_stop_evt, _emit_prog):
            return invoke_ai_provider(cfg, prompt_txt)

        worker = BackgroundWorker(task)
        worker.signals.finished.connect(self._on_ai_api_success)
        worker.signals.error.connect(self._on_ai_api_error)
        QThreadPool.globalInstance().start(worker)

    def _on_ai_api_success(self, response_text: str) -> None:
        self.api_progress.setVisible(False)
        self.ai_api_btn.setEnabled(True)
        self.json_edit.setPlainText(str(response_text))
        self.tabs.setCurrentIndex(1)
        self._validate_and_preview()

    def _on_ai_api_error(self, err_msg: str) -> None:
        self.api_progress.setVisible(False)
        self.ai_api_btn.setEnabled(True)
        QMessageBox.warning(self, "Lỗi gọi AI API", f"Không thể nhận kết quả từ AI API:\n{err_msg}")

    def _paste_json_clipboard(self) -> None:
        from PySide6.QtWidgets import QApplication

        cb = QApplication.clipboard()
        if cb is not None and cb.text().strip():
            self.json_edit.setPlainText(cb.text())
            self._validate_and_preview()

    def _load_json_file(self) -> None:
        p, _ = QFileDialog.getOpenFileName(
            self, "Chọn tệp JSON Mindmap", "", "JSON Files (*.json);;All Files (*.*)"
        )
        if p:
            self.json_edit.setPlainText(Path(p).read_text(encoding="utf-8", errors="replace"))
            self._validate_and_preview()

    def _validate_and_preview(self) -> None:
        report = repair_and_validate_mindmap_json(
            self.json_edit.toPlainText(),
            auto_repair_ids=self.auto_repair_chk.isChecked(),
        )
        self._last_report = report
        self.preview_tree.clear()
        self.diff_lbl.clear()

        if not report.is_valid or report.document is None:
            self.confirm_import_btn.setEnabled(False)
            self.val_status_lbl.setText("❌ Lỗi JSON:\n" + "\n".join(report.errors))
            return

        warn_txt = (" • Lưu ý: " + "; ".join(report.warnings)) if report.warnings else ""
        self.val_status_lbl.setText(
            f"✅ Hợp lệ! Tổng {report.node_count} nodes • Độ sâu tối đa: {report.max_depth}{warn_txt}"
        )

        def add_item(parent_w, node: MindmapNodeSchema) -> None:
            tw = QTreeWidgetItem([node.title, node.summary])
            if parent_w is None:
                self.preview_tree.addTopLevelItem(tw)
            else:
                parent_w.addChild(tw)
            for ch in node.children:
                add_item(tw, ch)

        add_item(None, report.document.root)
        self.preview_tree.expandAll()

        if self._target_mindmap_id:
            diff = self._import_svc.preview_diff(self._target_mindmap_id, report.document)
            self.diff_lbl.setText(
                f"So sánh với Mindmap hiện tại ({diff.existing_count} nodes): "
                f"Trùng tên {len(diff.matched_titles)} • Thêm mới {len(diff.added_titles)} • "
                f"Không có trong bản mới {len(diff.removed_titles)}"
            )
        self.confirm_import_btn.setEnabled(True)

    def _commit_import(self) -> None:
        if self._last_report is None or not self._last_report.is_valid or self._last_report.document is None:
            return
        doc = self._last_report.document
        mode = str(self.mode_combo.currentData())

        if mode == "replace" and self._target_mindmap_id:
            ans = QMessageBox.question(
                self,
                "Xác nhận Replace Mindmap",
                "Hệ thống sẽ chụp một phiên bản sao lưu tự động trước khi thay thế toàn bộ Mindmap hiện tại. Tiếp tục?",
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
            mm_id = self._import_svc.import_replace(self._target_mindmap_id, doc)
        elif mode == "merge" and self._target_mindmap_id:
            mm_id = self._import_svc.import_merge(self._target_mindmap_id, doc)
        else:
            mm_id = self._import_svc.import_as_new(
                self._ctx.workspace_id,
                doc,
                subject_id=self._subject_id,
                topic_id=self._topic_id,
                question_id=self._question_id,
                theme_id=str(self._ctx.config.get("default_mindmap_theme", "ocean_blue")),
            )

        self.imported_mindmap_id = mm_id
        self.mindmap_imported.emit(mm_id)
        self._ctx.event_bus.mindmap_changed.emit(mm_id)
        self.accept()
