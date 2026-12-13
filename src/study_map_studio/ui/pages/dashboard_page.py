"""Dashboard Page: live statistics, Quick Actions, Continue Learning, and My Subjects cards."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.core.constants import APP_NAME, APP_TAGLINE
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.widgets.adaptive_button import AdaptivePushButton
from study_map_studio.ui.widgets.empty_state import EmptyStateWidget
from study_map_studio.ui.widgets.page_header import PageHeaderBar


def _clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.deleteLater()
        elif item.layout() is not None:
            _clear_layout(item.layout())


class DashboardPage(QWidget):
    open_search_requested = Signal()
    create_subject_requested = Signal()
    create_outline_requested = Signal()
    create_mindmap_requested = Signal()
    import_document_requested = Signal()
    open_ai_prompt_requested = Signal()
    start_study_requested = Signal()
    seed_demo_requested = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setObjectName("dashboardPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(14)

        self.header = PageHeaderBar(
            title=f"Chào mừng trở lại — {APP_NAME}",
            subtitle=f"{APP_TAGLINE} • Hôm nay: {datetime.now().strftime('%d/%m/%Y')}",
            breadcrumb="Tổng quan (Dashboard)",
        )
        self.header.search_requested.connect(self.open_search_requested.emit)
        self.header.quick_create_subject.connect(self.create_subject_requested.emit)
        self.header.quick_create_outline.connect(self.create_outline_requested.emit)
        self.header.quick_create_mindmap.connect(self.create_mindmap_requested.emit)
        outer.addWidget(self.header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll, 1)

        content = QWidget()
        self._body = QVBoxLayout(content)
        self._body.setContentsMargins(0, 0, 6, 12)
        self._body.setSpacing(14)
        scroll.setWidget(content)

        # Quick Actions Bar
        qa_card = QFrame()
        qa_card.setObjectName("SectionCard")
        qa_lay = QHBoxLayout(qa_card)
        qa_lay.setContentsMargins(16, 12, 16, 12)
        qa_lay.setSpacing(10)

        btn_subj = AdaptivePushButton("📘 Môn học mới\n(Tổ chức kiến thức)")
        btn_subj.setObjectName("primaryBtn")
        btn_subj.clicked.connect(self.create_subject_requested.emit)

        btn_out = AdaptivePushButton("📑 Bộ đề cương mới\n(Quản lý câu hỏi)")
        btn_out.clicked.connect(self.create_outline_requested.emit)

        btn_mm = AdaptivePushButton("🗺 Mindmap mới\n(Sơ đồ tư duy)")
        btn_mm.setObjectName("successBtn")
        btn_mm.clicked.connect(self.create_mindmap_requested.emit)

        btn_doc = AdaptivePushButton("📄 Nhập tài liệu\n(PDF / DOCX / PPTX)")
        btn_doc.clicked.connect(self.import_document_requested.emit)

        btn_ai = AdaptivePushButton("🤖 Paste Text\n(Tạo Prompt AI)")
        btn_ai.clicked.connect(self.open_ai_prompt_requested.emit)

        btn_study = AdaptivePushButton("🧠 Bắt đầu học\n(Study Mode)")
        btn_study.clicked.connect(self.start_study_requested.emit)

        btn_demo = AdaptivePushButton("🫁 Dữ liệu mẫu\n(Sinh lý 20 câu)")
        btn_demo.setToolTip("Tạo nhanh môn Sinh lý học với bộ đề cương 20 câu và Mindmap 4 tầng")
        btn_demo.clicked.connect(self.seed_demo_requested.emit)

        for b in (btn_subj, btn_out, btn_mm, btn_doc, btn_ai, btn_study, btn_demo):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            qa_lay.addWidget(b, 1)
        self._body.addWidget(qa_card)

        # Statistics Cards Row
        self._stats_grid = QGridLayout()
        self._stats_grid.setSpacing(12)
        self._stat_labels: dict[str, QLabel] = {}
        stat_defs = [
            ("subjects", "Môn học", "📘"),
            ("outlines", "Bộ đề cương", "📑"),
            ("questions", "Tổng câu hỏi", "❓"),
            ("mindmaps", "Sơ đồ Mindmap", "🗺"),
            ("mastered", "Câu đã thuộc", "✅"),
            ("hours", "Giờ học", "⏱"),
        ]
        for col_idx, (key, title, icon) in enumerate(stat_defs):
            card = QFrame()
            card.setObjectName("StatCard")
            c_lay = QVBoxLayout(card)
            c_lay.setContentsMargins(16, 14, 16, 14)
            c_lay.setSpacing(4)
            top = QLabel(f"{icon}  {title}")
            top.setObjectName("mutedLabel")
            val = QLabel("0")
            val.setObjectName("statValue")
            c_lay.addWidget(top)
            c_lay.addWidget(val)
            self._stat_labels[key] = val
            self._stats_grid.addWidget(card, 0, col_idx)
        self._body.addLayout(self._stats_grid)

        # Two-column section: Continue Learning & My Subjects
        cols = QHBoxLayout()
        cols.setSpacing(14)

        recent_card = QFrame()
        recent_card.setObjectName("SectionCard")
        recent_wrap = QVBoxLayout(recent_card)
        recent_wrap.setContentsMargins(16, 14, 16, 14)
        recent_wrap.setSpacing(10)
        r_title = QLabel("⏱ Tiếp tục học gần đây")
        r_title.setObjectName("sectionTitle")
        recent_wrap.addWidget(r_title)
        self._recent_box = QVBoxLayout()
        self._recent_box.setSpacing(8)
        recent_wrap.addLayout(self._recent_box)

        rev_title = QLabel("🔔 Ôn tập hôm nay")
        rev_title.setObjectName("sectionTitle")
        recent_wrap.addWidget(rev_title)
        self._review_today_box = QVBoxLayout()
        self._review_today_box.setSpacing(6)
        recent_wrap.addLayout(self._review_today_box)

        recent_wrap.addStretch(1)
        cols.addWidget(recent_card, 1)

        subj_card = QFrame()
        subj_card.setObjectName("SectionCard")
        subj_wrap = QVBoxLayout(subj_card)
        subj_wrap.setContentsMargins(16, 14, 16, 14)
        subj_wrap.setSpacing(10)
        s_title = QLabel("📚 Môn học của tôi")
        s_title.setObjectName("sectionTitle")
        subj_wrap.addWidget(s_title)
        self._subjects_grid = QGridLayout()
        self._subjects_grid.setSpacing(10)
        subj_wrap.addLayout(self._subjects_grid)
        subj_wrap.addStretch(1)
        cols.addWidget(subj_card, 2)

        self._body.addLayout(cols, 1)

    def refresh_data(self) -> None:
        ws_id = self._ctx.workspace_id
        summary = self._ctx.workspace_service.get_dashboard_summary(ws_id)
        self.header.set_breadcrumb(f"Không gian: {summary.workspace_name}  ›  Tổng quan")

        self._stat_labels["subjects"].setText(str(summary.total_subjects))
        self._stat_labels["outlines"].setText(str(summary.total_outlines))
        self._stat_labels["questions"].setText(str(summary.total_questions))
        self._stat_labels["mindmaps"].setText(str(summary.total_mindmaps))
        self._stat_labels["mastered"].setText(str(summary.mastered_questions))
        ov = self._ctx.analytics_service.get_overview(ws_id)
        self._stat_labels["hours"].setText(f"{ov.study_hours:.1f}h")

        # Recent Mindmaps
        _clear_layout(self._recent_box)
        recents = self._ctx.workspace_service.list_recent_mindmaps(ws_id, limit=6)
        if not recents:
            empty = EmptyStateWidget(
                "🗺",
                "Chưa có Mindmap nào",
                "Hãy tạo Mindmap mới hoặc nạp bộ dữ liệu mẫu Sinh lý học (20 câu) để trải nghiệm ngay.",
                "Nạp dữ liệu mẫu",
            )
            empty.action_clicked.connect(self.seed_demo_requested.emit)
            self._recent_box.addWidget(empty)
        else:
            for item in recents:
                row = QFrame()
                row.setObjectName("SubCard")
                r_lay = QHBoxLayout(row)
                r_lay.setContentsMargins(12, 10, 12, 10)
                r_lay.setSpacing(8)
                info = QVBoxLayout()
                info.setSpacing(2)
                lbl = QLabel(item.title)
                lbl.setStyleSheet("font-weight: 600;")
                sub = QLabel(f"{item.subject_name} • {item.node_count} nodes • {item.updated_at_text}")
                sub.setObjectName("mutedLabel")
                info.addWidget(lbl)
                info.addWidget(sub)
                r_lay.addLayout(info, 1)

                open_btn = QPushButton("Mở")
                open_btn.setObjectName("primaryBtn")
                open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                mid = item.mindmap_id
                open_btn.clicked.connect(
                    lambda _checked=False, m=mid: self._ctx.event_bus.open_mindmap_requested.emit(m)
                )
                r_lay.addWidget(open_btn)
                self._recent_box.addWidget(row)

        # Review Today
        _clear_layout(self._review_today_box)
        due_qs = self._ctx.analytics_service.list_review_today_questions(ws_id, limit=4)
        if not due_qs:
            empty_r = QLabel("Chưa có câu hỏi nào cần ôn gấp hôm nay.")
            empty_r.setObjectName("mutedLabel")
            self._review_today_box.addWidget(empty_r)
        else:
            for qid, oid, q_lbl, st_vi in due_qs:
                r_row = QFrame()
                r_row.setObjectName("SubCard")
                rl = QHBoxLayout(r_row)
                rl.setContentsMargins(10, 8, 10, 8)
                t_lbl = QLabel(f"[{st_vi}] {q_lbl}")
                t_lbl.setWordWrap(True)
                rl.addWidget(t_lbl, 1)
                go_btn = QPushButton("Ôn")
                go_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                go_btn.clicked.connect(
                    lambda _c=False, o=oid, q=qid: self._ctx.event_bus.open_outline_requested.emit(o, q)
                )
                rl.addWidget(go_btn)
                self._review_today_box.addWidget(r_row)

        # Subjects grid
        _clear_layout(self._subjects_grid)
        subjects = self._ctx.subject_service.list_subject_overviews(ws_id)
        if not subjects:
            empty_s = EmptyStateWidget(
                "📘",
                "Chưa có môn học nào",
                "Tạo môn học đầu tiên để bắt đầu quản lý học phần, chủ đề và đề cương ôn thi.",
                "➕ Tạo môn học",
            )
            empty_s.action_clicked.connect(self.create_subject_requested.emit)
            self._subjects_grid.addWidget(empty_s, 0, 0)
        else:
            for idx, subj in enumerate(subjects):
                card = QFrame()
                card.setObjectName("SubCard")
                c_lay = QVBoxLayout(card)
                c_lay.setContentsMargins(14, 12, 14, 12)
                c_lay.setSpacing(6)

                top = QHBoxLayout()
                name_lbl = QLabel(f"{subj.icon}  {subj.name}")
                name_lbl.setStyleSheet("font-size: 14px; font-weight: 700;")
                name_lbl.setWordWrap(True)
                top.addWidget(name_lbl, 1)
                c_lay.addLayout(top)

                meta = QLabel(
                    f"{subj.course_count} học phần • {subj.topic_count} chủ đề • "
                    f"{subj.outline_count} đề cương"
                )
                meta.setObjectName("mutedLabel")
                c_lay.addWidget(meta)

                q_meta = QLabel(
                    f"{subj.question_count} câu hỏi • {subj.mindmap_count} Mindmap • "
                    f"{subj.mastered_count} đã thuộc"
                )
                q_meta.setObjectName("mutedLabel")
                c_lay.addWidget(q_meta)

                bar = QProgressBar()
                pct = int((subj.mastered_count / subj.question_count) * 100) if subj.question_count else 0
                bar.setValue(pct)
                bar.setTextVisible(False)
                c_lay.addWidget(bar)

                btn = QPushButton("Mở môn học")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                sid = subj.id
                btn.clicked.connect(
                    lambda _checked=False, s_id=sid: self._ctx.event_bus.open_subject_requested.emit(s_id)
                )
                c_lay.addWidget(btn)
                self._subjects_grid.addWidget(card, idx // 2, idx % 2)
