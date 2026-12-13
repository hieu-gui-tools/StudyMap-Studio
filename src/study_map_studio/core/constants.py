"""Application-wide constants and domain enumerations."""

from __future__ import annotations

from enum import StrEnum

APP_NAME = "StudyMap Studio"
APP_TAGLINE = "Organize Knowledge. Visualize Learning. Master Every Topic."
APP_VERSION = "0.1.0"
APP_USER_MODEL_ID = "StudyMapStudio.Desktop.App.1"
DEFAULT_INSTANCE_KEY = "StudyMapStudio.SingleInstance.v1"


class QuestionStatus(StrEnum):
    NOT_STARTED = "not_started"
    NO_MINDMAP = "no_mindmap"
    DRAFT = "draft"
    READY = "ready"
    STUDYING = "studying"
    REVIEWED = "reviewed"
    MASTERED = "mastered"

    @property
    def label_vi(self) -> str:
        return _QUESTION_STATUS_LABELS[self]

    @property
    def badge_color(self) -> str:
        return _QUESTION_STATUS_COLORS[self]


_QUESTION_STATUS_LABELS: dict[QuestionStatus, str] = {
    QuestionStatus.NOT_STARTED: "Chưa bắt đầu",
    QuestionStatus.NO_MINDMAP: "Chưa có Mindmap",
    QuestionStatus.DRAFT: "Bản nháp",
    QuestionStatus.READY: "Sẵn sàng",
    QuestionStatus.STUDYING: "Đang học",
    QuestionStatus.REVIEWED: "Cần ôn lại",
    QuestionStatus.MASTERED: "Đã thuộc",
}

_QUESTION_STATUS_COLORS: dict[QuestionStatus, str] = {
    QuestionStatus.NOT_STARTED: "#64748B",
    QuestionStatus.NO_MINDMAP: "#94A3B8",
    QuestionStatus.DRAFT: "#D97706",
    QuestionStatus.READY: "#0284C7",
    QuestionStatus.STUDYING: "#2563EB",
    QuestionStatus.REVIEWED: "#EA580C",
    QuestionStatus.MASTERED: "#16A34A",
}


class MindmapStatus(StrEnum):
    DRAFT = "draft"
    READY = "ready"
    STUDYING = "studying"
    REVIEWED = "reviewed"
    MASTERED = "mastered"

    @property
    def label_vi(self) -> str:
        return _MINDMAP_STATUS_LABELS[self]


_MINDMAP_STATUS_LABELS: dict[MindmapStatus, str] = {
    MindmapStatus.DRAFT: "Bản nháp",
    MindmapStatus.READY: "Sẵn sàng",
    MindmapStatus.STUDYING: "Đang học",
    MindmapStatus.REVIEWED: "Đã ôn tập",
    MindmapStatus.MASTERED: "Đã thành thạo",
}

SUBJECT_COLORS: tuple[str, ...] = (
    "#0B6E8C",
    "#2563EB",
    "#0D9488",
    "#15803D",
    "#7C3AED",
    "#C2410C",
    "#BE185D",
    "#475569",
)

SUBJECT_ICONS: tuple[str, ...] = (
    "📘",
    "🫁",
    "🧠",
    "🧬",
    "⚗️",
    "📐",
    "💻",
    "🩺",
    "⚖️",
    "📊",
    "🏛️",
    "🔬",
)

NODE_ICONS: tuple[str, ...] = (
    "",
    "📌",
    "🔑",
    "💡",
    "⚙️",
    "🧬",
    "🩺",
    "📊",
    "📐",
    "⚠️",
    "⭐",
    "📝",
)
