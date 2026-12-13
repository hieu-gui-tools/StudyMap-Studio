"""Mindmap Template Gallery Dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.ai_prompt.schemas import MindmapDocumentSchema, MindmapNodeSchema
from study_map_studio.services.template_service import MindmapTemplateItem
from study_map_studio.ui.context import AppContext


class TemplateGalleryDialog(QDialog):
    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Thư viện Mẫu Mindmap (Templates)")
        self.resize(780, 520)
        self._ctx = ctx
        self._templates: list[MindmapTemplateItem] = ctx.template_service.list_templates()
        self.created_mindmap_id: str | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        form = QFormLayout()
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Nhập tên Mindmap mới của bạn (hoặc giữ tên mẫu)...")
        form.addRow("Tên Mindmap mới:", self.title_edit)

        self.subject_combo = QComboBox()
        self.subject_combo.addItem("(Độc lập — không gắn môn)", None)
        for s in ctx.subject_service.list_subject_overviews(ctx.workspace_id):
            self.subject_combo.addItem(f"{s.icon} {s.name}", s.id)
        form.addRow("Thuộc Môn học:", self.subject_combo)
        layout.addLayout(form)

        body = QHBoxLayout()
        self.tpl_list = QListWidget()
        self.tpl_list.currentRowChanged.connect(self._on_selected)
        body.addWidget(self.tpl_list, 2)

        right = QVBoxLayout()
        self.desc_lbl = QLabel("")
        self.desc_lbl.setWordWrap(True)
        right.addWidget(self.desc_lbl)
        self.preview_tree = QTreeWidget()
        self.preview_tree.setHeaderHidden(True)
        right.addWidget(self.preview_tree, 1)
        body.addLayout(right, 3)
        layout.addLayout(body, 1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = QPushButton("Hủy")
        cancel_btn.clicked.connect(self.reject)
        use_btn = QPushButton("🚀 Tạo Mindmap từ Mẫu này")
        use_btn.setObjectName("primaryBtn")
        use_btn.clicked.connect(self._create_from_selected)
        btns.addWidget(cancel_btn)
        btns.addWidget(use_btn)
        layout.addLayout(btns)

        for t in self._templates:
            tag = "Tích hợp" if t.is_builtin else "Cá nhân"
            it = QListWidgetItem(f"[{t.category} • {tag}] {t.name}")
            it.setData(Qt.ItemDataRole.UserRole, t.id)
            self.tpl_list.addItem(it)
        if self._templates:
            self.tpl_list.setCurrentRow(0)

    def _on_selected(self, row: int) -> None:
        self.preview_tree.clear()
        if row < 0 or row >= len(self._templates):
            return
        tpl = self._templates[row]
        self.desc_lbl.setText(tpl.description or tpl.name)
        doc = MindmapDocumentSchema.model_validate_json(tpl.structure_json)

        def add_node(parent_w, node: MindmapNodeSchema) -> None:
            tw = QTreeWidgetItem([node.title])
            if parent_w is None:
                self.preview_tree.addTopLevelItem(tw)
            else:
                parent_w.addChild(tw)
            for ch in node.children:
                add_node(tw, ch)

        add_node(None, doc.root)
        self.preview_tree.expandAll()

    def _create_from_selected(self) -> None:
        row = self.tpl_list.currentRow()
        if row < 0 or row >= len(self._templates):
            return
        tpl = self._templates[row]
        self.created_mindmap_id = self._ctx.template_service.create_mindmap_from_template(
            self._ctx.workspace_id,
            tpl.id,
            custom_title=self.title_edit.text(),
            subject_id=self.subject_combo.currentData(),
        )
        self._ctx.event_bus.mindmap_changed.emit(self.created_mindmap_id)
        self.accept()
