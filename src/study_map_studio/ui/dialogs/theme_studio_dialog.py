"""Mindmap Theme Studio Dialog (Themes, Background, Typography, Node Style & Reset)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.mindmap.engine import MindmapDocumentController
from study_map_studio.mindmap.models import MindmapVisualOptions
from study_map_studio.mindmap.themes import MINDMAP_THEMES


class ThemeStudioDialog(QDialog):
    """Customize Mindmap theme, background pattern, typography, node card style & spacing."""

    def __init__(
        self,
        controller: MindmapDocumentController,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Mindmap Theme Studio")
        self.setMinimumWidth(460)
        self._ctrl = controller

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(9)

        self.theme_combo = QComboBox()
        for tid, th in MINDMAP_THEMES.items():
            self.theme_combo.addItem(th.name, tid)
        t_idx = self.theme_combo.findData(controller.view_state.theme_id)
        if t_idx >= 0:
            self.theme_combo.setCurrentIndex(t_idx)
        form.addRow("Bảng màu Theme:", self.theme_combo)

        vis = controller.view_state.visual
        self.bg_combo = QComboBox()
        for k, lbl in (
            ("theme", "Theo Theme mặc định"),
            ("solid", "Màu đơn (Solid)"),
            ("gradient", "Chuyển sắc nhẹ (Gradient)"),
            ("dots", "Lưới chấm (Dotted)"),
            ("grid", "Ô vuông (Grid)"),
            ("paper", "Giấy học thuật (Paper)"),
            ("transparent", "Trong suốt"),
        ):
            self.bg_combo.addItem(lbl, k)
        b_idx = self.bg_combo.findData(vis.bg_style)
        if b_idx >= 0:
            self.bg_combo.setCurrentIndex(b_idx)
        form.addRow("Nền Canvas:", self.bg_combo)

        self.node_style_combo = QComboBox()
        for k, lbl in (
            ("rounded_card", "Rounded Card (Mặc định)"),
            ("soft_card", "Soft Card"),
            ("outline_card", "Outline Card"),
            ("minimal", "Minimal Node"),
            ("filled", "Filled Node"),
            ("border_left", "Border Left Accent"),
        ):
            self.node_style_combo.addItem(lbl, k)
        ns_idx = self.node_style_combo.findData(vis.node_style)
        if ns_idx >= 0:
            self.node_style_combo.setCurrentIndex(ns_idx)
        form.addRow("Kiểu Node Card:", self.node_style_combo)

        self.font_combo = QComboBox()
        for fam in ("Segoe UI", "Aptos", "Arial", "Noto Sans"):
            self.font_combo.addItem(fam, fam)
        f_idx = self.font_combo.findData(vis.font_family)
        if f_idx >= 0:
            self.font_combo.setCurrentIndex(f_idx)
        form.addRow("Font chữ (Tiếng Việt):", self.font_combo)

        self.title_sz_spin = QSpinBox()
        self.title_sz_spin.setRange(8, 16)
        self.title_sz_spin.setValue(int(vis.title_size))
        form.addRow("Cỡ chữ Tiêu đề:", self.title_sz_spin)

        self.body_sz_spin = QSpinBox()
        self.body_sz_spin.setRange(7, 14)
        self.body_sz_spin.setValue(int(vis.body_size))
        form.addRow("Cỡ chữ Tóm tắt:", self.body_sz_spin)

        self.radius_spin = QDoubleSpinBox()
        self.radius_spin.setRange(0.0, 20.0)
        self.radius_spin.setValue(float(vis.border_radius))
        form.addRow("Độ bo góc (px):", self.radius_spin)

        self.conn_w_spin = QDoubleSpinBox()
        self.conn_w_spin.setRange(1.0, 5.0)
        self.conn_w_spin.setSingleStep(0.5)
        self.conn_w_spin.setValue(float(vis.connector_width))
        form.addRow("Độ dày đường nối:", self.conn_w_spin)

        layout.addLayout(form)

        btns = QHBoxLayout()
        reset_btn = QPushButton("↺ Đặt lại mặc định")
        reset_btn.clicked.connect(self._reset_defaults)
        btns.addWidget(reset_btn)
        btns.addStretch(1)
        cancel_btn = QPushButton("Đóng")
        cancel_btn.clicked.connect(self.reject)
        apply_btn = QPushButton("✓ Áp dụng Theme")
        apply_btn.setObjectName("primaryBtn")
        apply_btn.clicked.connect(self._apply)
        btns.addWidget(cancel_btn)
        btns.addWidget(apply_btn)
        layout.addLayout(btns)

    def _reset_defaults(self) -> None:
        self.theme_combo.setCurrentIndex(0)
        self.bg_combo.setCurrentIndex(0)
        self.node_style_combo.setCurrentIndex(0)
        self.font_combo.setCurrentIndex(0)
        self.title_sz_spin.setValue(10)
        self.body_sz_spin.setValue(9)
        self.radius_spin.setValue(10.0)
        self.conn_w_spin.setValue(2.0)

    def _apply(self) -> None:
        self._ctrl.view_state.theme_id = str(self.theme_combo.currentData())
        self._ctrl.view_state.visual = MindmapVisualOptions(
            node_style=str(self.node_style_combo.currentData()),
            bg_style=str(self.bg_combo.currentData()),
            font_family=str(self.font_combo.currentData()),
            title_size=int(self.title_sz_spin.value()),
            body_size=int(self.body_sz_spin.value()),
            border_radius=float(self.radius_spin.value()),
            connector_width=float(self.conn_w_spin.value()),
        )
        self._ctrl._notify_changed()
        self.accept()
