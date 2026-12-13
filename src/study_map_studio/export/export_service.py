"""ExportService: executes exports and records ExportHistory in SQLite."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select

from study_map_studio.core.exceptions import ValidationError
from study_map_studio.database.database import DatabaseManager
from study_map_studio.export.docx_exporter import export_mindmap_docx, export_outline_set_docx
from study_map_studio.export.image_exporter import export_mindmap_png
from study_map_studio.export.models import ExportOptions
from study_map_studio.export.pdf_exporter import export_mindmap_pdf
from study_map_studio.export.svg_exporter import export_mindmap_svg
from study_map_studio.models.export import ExportHistory
from study_map_studio.models.outline import OutlineSet
from study_map_studio.models.subject import Subject
from study_map_studio.services.mindmap_service import MindmapAggregate, MindmapService
from study_map_studio.services.outline_service import OutlineService


@dataclass(slots=True)
class ExportHistoryItem:
    id: str
    export_format: str
    scope: str
    file_path: str
    file_size: int
    created_at_text: str


class ExportService:
    def __init__(
        self,
        db: DatabaseManager,
        mindmap_service: MindmapService,
        outline_service: OutlineService,
    ) -> None:
        self._db = db
        self._mm_svc = mindmap_service
        self._out_svc = outline_service

    def export_mindmap(
        self,
        mindmap_id: str,
        dest_path: Path,
        options: ExportOptions,
    ) -> Path:
        agg = self._mm_svc.load_mindmap(mindmap_id)
        if agg.subject_id and not options.subject_name:
            with self._db.session_scope() as session:
                subj = session.get(Subject, agg.subject_id)
                if subj:
                    options.subject_name = subj.name

        fmt = options.export_format.lower().strip()
        if fmt == "png":
            out = export_mindmap_png(agg, dest_path, options)
        elif fmt == "svg":
            out = export_mindmap_svg(agg, dest_path, options)
        elif fmt == "pdf":
            out = export_mindmap_pdf(agg, dest_path, options)
        elif fmt == "docx":
            out = export_mindmap_docx(agg, dest_path, options)
        elif fmt == "json":
            out = Path(dest_path)
            out.parent.mkdir(parents=True, exist_ok=True)
            schema_doc = self._mm_svc.export_schema_document(mindmap_id)
            out.write_text(schema_doc.model_dump_json(indent=2), encoding="utf-8")
        else:
            raise ValidationError(f"Định dạng xuất không hỗ trợ: {fmt}")

        self._record_history(
            mindmap_id=mindmap_id,
            outline_set_id=None,
            export_format=fmt,
            scope=options.scope,
            file_path=out,
        )
        return out

    def export_outline_docx(
        self,
        outline_set_id: str,
        dest_path: Path,
        options: ExportOptions,
    ) -> Path:
        with self._db.session_scope() as session:
            outline = session.get(OutlineSet, outline_set_id)
            if outline is None:
                raise ValidationError("Không tìm thấy bộ đề cương.")
            subj = session.get(Subject, outline.subject_id)
            outline_title = outline.title
            subject_name = subj.name if subj else ""

        rows, _ = self._out_svc.get_outline_questions(outline_set_id)
        payload: list[tuple[str, MindmapAggregate | None]] = []
        for q in rows:
            label = f"{q.question_number}: {q.title}"
            agg = self._mm_svc.load_mindmap(q.mindmap_id) if q.mindmap_id else None
            payload.append((label, agg))

        out = export_outline_set_docx(
            outline_title, subject_name, payload, dest_path, options
        )
        self._record_history(
            mindmap_id=None,
            outline_set_id=outline_set_id,
            export_format="docx",
            scope="outline_set",
            file_path=out,
        )
        return out

    def _record_history(
        self,
        *,
        mindmap_id: str | None,
        outline_set_id: str | None,
        export_format: str,
        scope: str,
        file_path: Path,
    ) -> None:
        size = int(file_path.stat().st_size) if file_path.is_file() else 0
        with self._db.session_scope() as session:
            session.add(
                ExportHistory(
                    mindmap_id=mindmap_id,
                    outline_set_id=outline_set_id,
                    export_format=export_format,
                    scope=scope,
                    file_path=str(file_path),
                    file_size=size,
                )
            )

    def list_history(self, limit: int = 30) -> list[ExportHistoryItem]:
        with self._db.session_scope() as session:
            rows = list(
                session.scalars(
                    select(ExportHistory).order_by(ExportHistory.created_at.desc()).limit(limit)
                )
            )
            return [
                ExportHistoryItem(
                    id=r.id,
                    export_format=r.export_format.upper(),
                    scope=r.scope,
                    file_path=r.file_path,
                    file_size=r.file_size,
                    created_at_text=r.created_at.astimezone().strftime("%d/%m/%Y %H:%M"),
                )
                for r in rows
            ]
