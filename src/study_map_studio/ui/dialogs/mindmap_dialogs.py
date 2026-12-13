"""Create Mindmap & Version History modal dialogs."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.ai_prompt.schemas import MindmapDocumentSchema, MindmapNodeSchema
from study_map_studio.mindmap.themes import MINDMAP_THEMES
from study_map_studio.services.mindmap_service import MindmapService, MindmapVersionItem


class CreateMindmapDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        subjects: list[tuple[str, str]] | None = None,
        default_title: str = "",
        default_subject_id: str | None = None,
        default_theme_id: str = "ocean_blue",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tạo Mindmap mới")
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.title_edit = QLineEdit(default_title)
        self.title_edit.setPlaceholderText("Ví dụ: Sinh lý hô hấp — Cơ chế thông khí")
        form.addRow("Tên Mindmap (Root Node) *:", self.title_edit)

        self.subject_combo = QComboBox()
        self.subject_combo.addItem("(Chủ đề độc lập — chưa gắn môn)", None)
        for sid, sname in subjects or []:
            self.subject_combo.addItem(sname, sid)
        if default_subject_id:
            idx = self.subject_combo.findData(default_subject_id)
            if idx >= 0:
                self.subject_combo.setCurrentIndex(idx)
        form.addRow("Môn học:", self.subject_combo)

        self.theme_combo = QComboBox()
        for tid, theme in MINDMAP_THEMES.items():
            self.theme_combo.addItem(theme.name, tid)
        t_idx = self.theme_combo.findData(default_theme_id)
        if t_idx >= 0:
            self.theme_combo.setCurrentIndex(t_idx)
        form.addRow("Giao diện Mindmap:", self.theme_combo)

        self.summary_edit = QPlainTextEdit()
        self.summary_edit.setMaximumHeight(85)
        self.summary_edit.setPlaceholderText("Tóm tắt ngắn hiển thị ngay trên Root Node...")
        form.addRow("Tóm tắt Root:", self.summary_edit)

        layout.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = QPushButton("Hủy")
        cancel_btn.clicked.connect(self.reject)
        create_btn = QPushButton("Tạo Mindmap")
        create_btn.setObjectName("primaryBtn")
        create_btn.clicked.connect(self._on_accept)
        btns.addWidget(cancel_btn)
        btns.addWidget(create_btn)
        layout.addLayout(btns)

    def _on_accept(self) -> None:
        if not self.title_edit.text().strip():
            QMessageBox.warning(self, "Thiếu tên", "Vui lòng nhập tên Mindmap.")
            self.title_edit.setFocus()
            return
        self.accept()

    def values(self) -> dict:
        return {
            "title": self.title_edit.text().strip(),
            "subject_id": self.subject_combo.currentData(),
            "theme_id": self.theme_combo.currentData() or "ocean_blue",
            "root_summary": self.summary_edit.toPlainText().strip(),
        }


class VersionHistoryDialog(QDialog):
    """View, create, preview, and restore Mindmap version snapshots."""

    def __init__(
        self,
        service: MindmapService,
        mindmap_id: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Lịch sử phiên bản Mindmap")
        self.resize(760, 500)
        self._service = service
        self._mindmap_id = mindmap_id
        self.restored = False
        self._versions: list[MindmapVersionItem] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        top_bar = QHBoxLayout()
        top_bar.addWidget(QLabel("Danh sách các bản chụp lịch sử của Mindmap:"))
        top_bar.addStretch(1)
        snap_btn = QPushButton("📸 Lưu phiên bản mới")
        snap_btn.setObjectName("primaryBtn")
        snap_btn.clicked.connect(self._create_snapshot)
        top_bar.addWidget(snap_btn)
        layout.addLayout(top_bar)

        body = QHBoxLayout()
        self.ver_list = QListWidget()
        self.ver_list.currentRowChanged.connect(self._on_version_selected)
        body.addWidget(self.ver_list, 2)

        self.preview_tree = QTreeWidget()
        self.preview_tree.setHeaderLabels(["Cấu trúc cây phiên bản", "Tóm tắt"])
        body.addWidget(self.preview_tree, 3)
        layout.addLayout(body, 1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.restore_btn = QPushButton("⏪ Khôi phục phiên bản này")
        self.restore_btn.setObjectName("warningBtn")
        self.restore_btn.setEnabled(False)
        self.restore_btn.clicked.connect(self._restore_selected)
        close_btn = QPushButton("Đóng")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(self.restore_btn)
        btns.addWidget(close_btn)
        layout.addLayout(btns)

        self._reload()

    def _reload(self) -> None:
        self._versions = self._service.list_versions(self._mindmap_id)
        self.ver_list.clear()
        self.preview_tree.clear()
        for ver in self._versions:
            item = QListWidgetItem(
                f"v{ver.version_number} — {ver.label}\n"
                f"({ver.node_count} nodes • {ver.created_at_text})"
            )
            item.setData(Qt.ItemDataRole.UserRole, ver.id)
            self.ver_list.addItem(item)
        if self._versions:
            self.ver_list.setCurrentRow(0)
        self.restore_btn.setEnabled(bool(self._versions))

    def _on_version_selected(self, row: int) -> None:
        self.preview_tree.clear()
        if row < 0 or row >= len(self._versions):
            self.restore_btn.setEnabled(False)
            return
        self.restore_btn.setEnabled(True)
        ver = self._versions[row]
        try:
            doc = MindmapDocumentSchema.model_validate_json(ver.snapshot_json)
        except Exception:
            return

        def add_tree_item(parent_widget, node: MindmapNodeSchema) -> None:
            tw = QTreeWidgetItem([node.title, node.summary])
            if parent_widget is None:
                self.preview_tree.addTopLevelItem(tw)
            else:
                parent_widget.addChild(tw)
            for ch in node.children:
                add_tree_item(tw, ch)

        add_tree_item(None, doc.root)
        self.preview_tree.expandAll()

    def _create_snapshot(self) -> None:
        label, ok = QInputDialog.getText(
            self,
            "Tạo phiên bản",
            "Nhập nhãn gợi nhớ cho phiên bản:",
            text="Bản lưu thủ công",
        )
        if ok:
            self._service.create_version_snapshot(self._mindmap_id, label=label)
            self._reload()

    def _restore_selected(self) -> None:
        row = self.ver_list.currentRow()
        if row < 0 or row >= len(self._versions):
            return
        ver = self._versions[row]
        ans = QMessageBox.question(
            self,
            "Xác nhận khôi phục",
            f"Khôi phục Mindmap về v{ver.version_number} ({ver.label})?\n"
            "Hệ thống sẽ tự động chụp thêm bản lưu hiện tại trước khi khôi phục.",
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._service.restore_version(self._mindmap_id, ver.id)
            self.restored = True
            self.accept()
