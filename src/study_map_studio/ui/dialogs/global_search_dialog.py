"""Global Search Dialog (Ctrl+K) with Vietnamese diacritic-insensitive grouped results."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.services.search_service import SearchHit, SearchService


class GlobalSearchDialog(QDialog):
    hit_activated = Signal(object)  # SearchHit

    def __init__(
        self,
        search_service: SearchService,
        workspace_id: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tìm kiếm toàn cục (Ctrl+K)")
        self.resize(640, 460)
        self._service = search_service
        self._workspace_id = workspace_id
        self._hits: list[SearchHit] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        self.query_edit = QLineEdit()
        self.query_edit.setPlaceholderText(
            "Gõ từ khóa (hỗ trợ tiếng Việt không dấu): môn học, đề cương, câu hỏi, node Mindmap..."
        )
        self.query_edit.textChanged.connect(self._run_search)
        layout.addWidget(self.query_edit)

        self.status_lbl = QLabel("Nhập từ khóa để tìm kiếm nhanh trên toàn bộ không gian học tập.")
        layout.addWidget(self.status_lbl)

        self.result_list = QListWidget()
        self.result_list.itemActivated.connect(self._activate_item)
        self.result_list.itemClicked.connect(self._activate_item)
        layout.addWidget(self.result_list, 1)

        self.query_edit.setFocus()

    def _run_search(self, text: str) -> None:
        self.result_list.clear()
        self._hits = self._service.search(self._workspace_id, text)
        if not text.strip():
            self.status_lbl.setText("Nhập từ khóa để tìm kiếm nhanh.")
            return
        self.status_lbl.setText(f"Tìm thấy {len(self._hits)} kết quả phù hợp:")
        for hit in self._hits:
            item = QListWidgetItem(f"[{hit.category}] {hit.title}\n    {hit.subtitle}")
            item.setData(Qt.ItemDataRole.UserRole, hit)
            self.result_list.addItem(item)
        if self._hits:
            self.result_list.setCurrentRow(0)

    def _activate_item(self, item: QListWidgetItem) -> None:
        hit = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(hit, SearchHit):
            self.hit_activated.emit(hit)
            self.accept()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.result_list.currentItem():
            self._activate_item(self.result_list.currentItem())
            return
        if event.key() == Qt.Key.Key_Down and self.query_edit.hasFocus() and self.result_list.count() > 0:
            self.result_list.setFocus()
            return
        super().keyPressEvent(event)
