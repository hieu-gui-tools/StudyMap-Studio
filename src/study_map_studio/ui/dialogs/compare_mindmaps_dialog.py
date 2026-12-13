"""Knowledge Comparison Dialog: compare two Mindmaps side-by-side."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.ui.context import AppContext


class CompareMindmapsDialog(QDialog):
    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("So sánh Kiến thức giữa 2 Mindmap")
        self.resize(840, 560)
        self._ctx = ctx

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        top = QHBoxLayout()
        self.combo_a = QComboBox()
        self.combo_b = QComboBox()
        mms = ctx.mindmap_service.list_mindmaps(ctx.workspace_id)
        for m in mms:
            self.combo_a.addItem(f"{m.title} ({m.node_count})", m.id)
            self.combo_b.addItem(f"{m.title} ({m.node_count})", m.id)
        if len(mms) >= 2:
            self.combo_b.setCurrentIndex(1)

        cmp_btn = QPushButton("🔍 So sánh ngay")
        cmp_btn.setObjectName("primaryBtn")
        cmp_btn.clicked.connect(self._run_compare)
        top.addWidget(QLabel("Mindmap A:"))
        top.addWidget(self.combo_a, 1)
        top.addWidget(QLabel("Mindmap B:"))
        top.addWidget(self.combo_b, 1)
        top.addWidget(cmp_btn)
        layout.addLayout(top)

        self.summary_lbl = QLabel("Chọn 2 Mindmap rồi bấm 'So sánh ngay'.")
        self.summary_lbl.setObjectName("badgePill")
        layout.addWidget(self.summary_lbl)

        cols = QHBoxLayout()
        self.list_common = QListWidget()
        self.list_only_a = QListWidget()
        self.list_only_b = QListWidget()

        for title, lst in (
            ("Điểm chung", self.list_common),
            ("Chỉ có ở Mindmap A", self.list_only_a),
            ("Chỉ có ở Mindmap B", self.list_only_b),
        ):
            box = QVBoxLayout()
            box.addWidget(QLabel(title))
            box.addWidget(lst, 1)
            cols.addLayout(box, 1)
        layout.addLayout(cols, 1)

        if len(mms) >= 2:
            self._run_compare()

    def _run_compare(self) -> None:
        id_a = self.combo_a.currentData()
        id_b = self.combo_b.currentData()
        if not id_a or not id_b:
            return
        rep = self._ctx.compare_service.compare_mindmaps(str(id_a), str(id_b))
        self.summary_lbl.setText(
            f"Độ tương đồng: {rep.similarity_percent}%  •  "
            f"Chung: {len(rep.common_nodes)}  •  "
            f"Chỉ ở A ({rep.count_a} nodes): {len(rep.only_in_a)}  •  "
            f"Chỉ ở B ({rep.count_b} nodes): {len(rep.only_in_b)}"
        )
        self.list_common.clear()
        for title, s_a, s_b in rep.common_nodes:
            diff_note = " (khác mô tả)" if s_a.strip() != s_b.strip() else ""
            self.list_common.addItem(f"✓ {title}{diff_note}")

        self.list_only_a.clear()
        for t in rep.only_in_a:
            self.list_only_a.addItem(f"• {t}")

        self.list_only_b.clear()
        for t in rep.only_in_b:
            self.list_only_b.addItem(f"• {t}")
