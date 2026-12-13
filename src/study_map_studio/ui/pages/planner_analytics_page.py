"""Study Planner & Learning Progress Analytics Page (Day/Week/Month QPainter Chart)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.learning.progress_tracker import TimeSeriesPoint
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.widgets.adaptive_button import AdaptivePushButton
from study_map_studio.ui.widgets.page_header import PageHeaderBar


class ProgressBarChartWidget(QWidget):
    """Crisp Light/Dark-aware QPainter bar chart for daily/weekly/monthly study minutes."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(230)
        self._points: list[TimeSeriesPoint] = []
        self._is_dark = False

    def set_data(self, points: list[TimeSeriesPoint], is_dark: bool) -> None:
        self._points = points
        self._is_dark = is_dark
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        rect = self.rect()
        bg = QColor("#1E242E" if self._is_dark else "#FFFFFF")
        grid_col = QColor("#2F3947" if self._is_dark else "#E2E8F0")
        txt_col = QColor("#9AA8BC" if self._is_dark else "#475569")
        bar_col = QColor("#38BDF8" if self._is_dark else "#0B6E8C")

        painter.fillRect(rect, bg)
        if not self._points:
            painter.setPen(txt_col)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "Chưa có dữ liệu phiên học.")
            return

        pad_l, pad_r, pad_t, pad_b = 44, 20, 22, 34
        plot = QRectF(pad_l, pad_t, max(80, rect.width() - pad_l - pad_r), max(60, rect.height() - pad_t - pad_b))
        max_val = max(10, max(p.minutes for p in self._points))

        # Horizontal grid lines
        painter.setFont(QFont("Segoe UI", 8))
        for step in range(4):
            frac = step / 3.0
            gy = plot.bottom() - frac * plot.height()
            painter.setPen(grid_col)
            painter.drawLine(int(plot.left()), int(gy), int(plot.right()), int(gy))
            painter.setPen(txt_col)
            val_lbl = str(int(round(max_val * frac)))
            painter.drawText(QRectF(4, gy - 8, pad_l - 8, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, val_lbl)

        n = len(self._points)
        slot_w = plot.width() / max(1, n)
        bar_w = min(44.0, slot_w * 0.52)

        for idx, pt in enumerate(self._points):
            cx = plot.left() + slot_w * (idx + 0.5)
            h_frac = pt.minutes / max_val
            bh = max(3.0 if pt.minutes > 0 else 0.0, h_frac * plot.height())
            bar_rect = QRectF(cx - bar_w / 2.0, plot.bottom() - bh, bar_w, bh)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bar_col)
            painter.drawRoundedRect(bar_rect, 4.0, 4.0)

            painter.setPen(txt_col)
            if pt.minutes > 0:
                painter.drawText(
                    QRectF(cx - slot_w / 2, bar_rect.top() - 18, slot_w, 16),
                    Qt.AlignmentFlag.AlignCenter,
                    f"{pt.minutes}p",
                )
            painter.drawText(
                QRectF(cx - slot_w / 2, plot.bottom() + 6, slot_w, 20),
                Qt.AlignmentFlag.AlignCenter,
                pt.label,
            )


class PlannerAnalyticsPage(QWidget):
    """Study Planner + Learning Progress Analytics Page."""

    open_search_requested = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setObjectName("plannerAnalyticsPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(12)

        self.header = PageHeaderBar(
            title="Kế Hoạch Học Tập && Thống Kê Tiến Độ",
            subtitle="Đặt mục tiêu theo ngày, quản lý lịch ôn tập và theo dõi biểu đồ thời gian học.",
            breadcrumb="StudyMap Studio  ›  Kế hoạch & Thống kê",
        )
        self.header.search_requested.connect(self.open_search_requested.emit)
        outer.addWidget(self.header)

        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)

        # --- Tab 1: Statistics & Progress Chart ---
        stat_tab = QWidget()
        st_lay = QVBoxLayout(stat_tab)
        st_lay.setContentsMargins(12, 12, 12, 12)
        st_lay.setSpacing(12)

        self._kpi_grid = QGridLayout()
        self._kpi_vals: dict[str, QLabel] = {}
        for idx, (k, title) in enumerate(
            [
                ("subjects", "Môn học"),
                ("questions", "Tổng câu hỏi"),
                ("mindmaps", "Tổng Mindmap"),
                ("studied", "Câu đã học"),
                ("mastered", "Câu đã thuộc"),
                ("hours", "Giờ học (h)"),
                ("due_fc", "Flashcard đến hạn"),
            ]
        ):
            card = QFrame()
            card.setObjectName("StatCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 10)
            cl.addWidget(QLabel(title))
            v = QLabel("0")
            v.setObjectName("statValue")
            self._kpi_vals[k] = v
            cl.addWidget(v)
            self._kpi_grid.addWidget(card, 0, idx)
        st_lay.addLayout(self._kpi_grid)

        chart_card = QFrame()
        chart_card.setObjectName("SectionCard")
        ch_lay = QVBoxLayout(chart_card)
        ch_lay.setContentsMargins(14, 12, 14, 12)
        ch_hdr = QHBoxLayout()
        ch_title = QLabel("📈 Biểu đồ thời gian học (phút)")
        ch_title.setObjectName("sectionTitle")
        ch_hdr.addWidget(ch_title, 1)
        self.period_combo = QComboBox()
        self.period_combo.addItem("Theo ngày (7 ngày)", "day")
        self.period_combo.addItem("Theo tuần (4 tuần)", "week")
        self.period_combo.addItem("Theo tháng (6 tháng)", "month")
        self.period_combo.currentIndexChanged.connect(lambda _i: self._refresh_chart())
        ch_hdr.addWidget(self.period_combo)
        ch_lay.addLayout(ch_hdr)

        self.chart_widget = ProgressBarChartWidget()
        ch_lay.addWidget(self.chart_widget, 1)
        st_lay.addWidget(chart_card, 1)

        rev_card = QFrame()
        rev_card.setObjectName("SectionCard")
        rv_lay = QVBoxLayout(rev_card)
        rv_lay.setContentsMargins(14, 10, 14, 10)
        rv_lay.addWidget(QLabel("🔔 Nội dung cần ôn lại hôm nay:"))
        self.review_today_list = QListWidget()
        self.review_today_list.setMaximumHeight(130)
        rv_lay.addWidget(self.review_today_list)
        st_lay.addWidget(rev_card)

        self.tabs.addTab(stat_tab, "1. Thống kê Tiến độ")

        # --- Tab 2: Study Planner & Review Schedule ---
        plan_tab = QWidget()
        pl_lay = QHBoxLayout(plan_tab)
        pl_lay.setContentsMargins(12, 12, 12, 12)
        pl_lay.setSpacing(12)

        # Left: Plans
        p_card = QFrame()
        p_card.setObjectName("SectionCard")
        p_l = QVBoxLayout(p_card)
        p_l.setContentsMargins(14, 12, 14, 12)
        p_l.setSpacing(8)
        p_l.addWidget(QLabel("🎯 Kế hoạch & Mục tiêu ngày"))

        p_form = QHBoxLayout()
        self.plan_title_edit = QLineEdit()
        self.plan_title_edit.setPlaceholderText("Tên kế hoạch (ví dụ: Ôn hết 20 câu Sinh lý)...")
        self.plan_goal_spin = QSpinBox()
        self.plan_goal_spin.setRange(1, 100)
        self.plan_goal_spin.setValue(5)
        self.plan_goal_spin.setSuffix(" câu/ngày")
        add_p_btn = AdaptivePushButton("+ Tạo kế hoạch")
        add_p_btn.setObjectName("primaryBtn")
        add_p_btn.clicked.connect(self._create_plan)
        p_form.addWidget(self.plan_title_edit, 1)
        p_form.addWidget(self.plan_goal_spin)
        p_form.addWidget(add_p_btn)
        p_l.addLayout(p_form)

        self.plan_list = QListWidget()
        p_l.addWidget(self.plan_list, 1)

        p_btns = QHBoxLayout()
        inc_p_btn = QPushButton("✅ +1 câu hoàn thành")
        inc_p_btn.setObjectName("successBtn")
        inc_p_btn.clicked.connect(self._increment_plan)
        del_p_btn = QPushButton("🗑 Xóa kế hoạch")
        del_p_btn.setObjectName("dangerBtn")
        del_p_btn.clicked.connect(self._delete_plan)
        p_btns.addWidget(inc_p_btn)
        p_btns.addWidget(del_p_btn)
        p_l.addLayout(p_btns)
        pl_lay.addWidget(p_card, 1)

        # Right: Review Schedule
        s_card = QFrame()
        s_card.setObjectName("SectionCard")
        s_l = QVBoxLayout(s_card)
        s_l.setContentsMargins(14, 12, 14, 12)
        s_l.setSpacing(8)
        s_l.addWidget(QLabel("📅 Lịch ôn tập & Nhắc nhở"))

        s_form = QHBoxLayout()
        self.sched_title_edit = QLineEdit()
        self.sched_title_edit.setPlaceholderText("Nội dung cần ôn tập...")
        self.sched_days_spin = QSpinBox()
        self.sched_days_spin.setRange(0, 90)
        self.sched_days_spin.setValue(1)
        self.sched_days_spin.setPrefix("Sau ")
        self.sched_days_spin.setSuffix(" ngày")
        add_s_btn = AdaptivePushButton("+ Thêm lịch")
        add_s_btn.setObjectName("primaryBtn")
        add_s_btn.clicked.connect(self._add_schedule)
        s_form.addWidget(self.sched_title_edit, 1)
        s_form.addWidget(self.sched_days_spin)
        s_form.addWidget(add_s_btn)
        s_l.addLayout(s_form)

        self.sched_list = QListWidget()
        s_l.addWidget(self.sched_list, 1)

        s_btns = QHBoxLayout()
        tog_s_btn = QPushButton("✓ Đánh dấu Đã ôn / Chưa ôn")
        tog_s_btn.clicked.connect(self._toggle_schedule)
        del_s_btn = QPushButton("🗑 Xóa")
        del_s_btn.setObjectName("dangerBtn")
        del_s_btn.clicked.connect(self._delete_schedule)
        s_btns.addWidget(tog_s_btn)
        s_btns.addWidget(del_s_btn)
        s_l.addLayout(s_btns)
        pl_lay.addWidget(s_card, 1)

        self.tabs.addTab(plan_tab, "2. Kế hoạch && Lịch ôn tập")

    def refresh_data(self) -> None:
        ov = self._ctx.analytics_service.get_overview(self._ctx.workspace_id)
        self._kpi_vals["subjects"].setText(str(ov.total_subjects))
        self._kpi_vals["questions"].setText(str(ov.total_questions))
        self._kpi_vals["mindmaps"].setText(str(ov.total_mindmaps))
        self._kpi_vals["studied"].setText(str(ov.studied_questions))
        self._kpi_vals["mastered"].setText(str(ov.mastered_questions))
        self._kpi_vals["hours"].setText(f"{ov.study_hours:.2f}")
        self._kpi_vals["due_fc"].setText(str(ov.due_flashcards))

        self._refresh_chart()

        self.review_today_list.clear()
        for _qid, _oid, lbl, st_vi in self._ctx.analytics_service.list_review_today_questions(
            self._ctx.workspace_id
        ):
            self.review_today_list.addItem(f"[{st_vi}] {lbl}")

        self._refresh_planner()

    def _refresh_chart(self) -> None:
        period = str(self.period_combo.currentData() or "day")
        pts = self._ctx.analytics_service.get_study_series(self._ctx.workspace_id, period)
        is_dark = self._ctx.config.get("theme", "light") == "dark"
        self.chart_widget.set_data(pts, is_dark)

    def _refresh_planner(self) -> None:
        self.plan_list.clear()
        for p in self._ctx.planner_service.list_plans(self._ctx.workspace_id):
            it = QListWidgetItem(
                f"🎯 {p.title}\n   Mục tiêu: {p.completed_questions}/{p.daily_goal_questions} câu/ngày • Hạn: {p.target_date}"
            )
            it.setData(Qt.ItemDataRole.UserRole, p.id)
            self.plan_list.addItem(it)

        self.sched_list.clear()
        for s in self._ctx.planner_service.list_schedules(self._ctx.workspace_id):
            mark = "✅" if s.is_completed else "⏰"
            it = QListWidgetItem(f"{mark} {s.title}  —  Ngày: {s.due_date_text}")
            it.setData(Qt.ItemDataRole.UserRole, s.id)
            self.sched_list.addItem(it)

    def _create_plan(self) -> None:
        title = self.plan_title_edit.text().strip()
        if not title:
            QMessageBox.warning(self, "Thiếu tên", "Vui lòng nhập tên kế hoạch.")
            return
        target = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d")
        self._ctx.planner_service.create_plan(
            self._ctx.workspace_id,
            title,
            target_date=target,
            daily_goal=int(self.plan_goal_spin.value()),
        )
        self.plan_title_edit.clear()
        self._refresh_planner()

    def _increment_plan(self) -> None:
        it = self.plan_list.currentItem()
        if it:
            self._ctx.planner_service.increment_plan_progress(str(it.data(Qt.ItemDataRole.UserRole)), 1)
            self._refresh_planner()

    def _delete_plan(self) -> None:
        it = self.plan_list.currentItem()
        if it:
            self._ctx.planner_service.delete_plan(str(it.data(Qt.ItemDataRole.UserRole)))
            self._refresh_planner()

    def _add_schedule(self) -> None:
        title = self.sched_title_edit.text().strip()
        if not title:
            return
        due = datetime.now(UTC) + timedelta(days=int(self.sched_days_spin.value()))
        self._ctx.planner_service.add_schedule(self._ctx.workspace_id, title, due)
        self.sched_title_edit.clear()
        self._refresh_planner()

    def _toggle_schedule(self) -> None:
        it = self.sched_list.currentItem()
        if it:
            self._ctx.planner_service.toggle_schedule_done(str(it.data(Qt.ItemDataRole.UserRole)))
            self._refresh_planner()

    def _delete_schedule(self) -> None:
        it = self.sched_list.currentItem()
        if it:
            self._ctx.planner_service.delete_schedule(str(it.data(Qt.ItemDataRole.UserRole)))
            self._refresh_planner()
