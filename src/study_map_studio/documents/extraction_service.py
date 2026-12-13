"""Unified Document extraction, offline storage, chunking, and DocumentService."""

from __future__ import annotations

import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select

from study_map_studio.core.exceptions import NotFoundError, ValidationError
from study_map_studio.database.database import DatabaseManager
from study_map_studio.documents.docx_parser import parse_docx
from study_map_studio.documents.models import ExtractedDocument
from study_map_studio.documents.pdf_parser import parse_pdf
from study_map_studio.documents.pptx_parser import parse_pptx
from study_map_studio.documents.text_parser import parse_text_or_markdown, parse_xlsx
from study_map_studio.models.document import Document, DocumentChunk, DocumentPage
from study_map_studio.models.subject import Subject
from study_map_studio.utils.text import normalize_vi_search

SUPPORTED_DOC_EXTENSIONS = {".pdf", ".docx", ".pptx", ".txt", ".md", ".markdown", ".xlsx"}


def extract_document_file(file_path: Path) -> ExtractedDocument:
    ext = file_path.suffix.lower()
    if ext == ".pdf":
        return parse_pdf(file_path)
    if ext == ".docx":
        return parse_docx(file_path)
    if ext == ".pptx":
        return parse_pptx(file_path)
    if ext in (".txt", ".md", ".markdown"):
        return parse_text_or_markdown(file_path)
    if ext == ".xlsx":
        return parse_xlsx(file_path)
    raise ValidationError(f"Định dạng tài liệu '{ext}' chưa được hỗ trợ.")


def _chunk_text(text: str, max_chars: int = 1200) -> list[str]:
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]
    chunks: list[str] = []
    start = 0
    while start < len(cleaned):
        end = min(len(cleaned), start + max_chars)
        if end < len(cleaned):
            split_at = cleaned.rfind("\n", start, end)
            if split_at > start + 200:
                end = split_at
        chunks.append(cleaned[start:end].strip())
        start = end
    return [c for c in chunks if c]


@dataclass(slots=True)
class DocumentSummaryItem:
    id: str
    workspace_id: str
    subject_id: str | None
    subject_name: str
    file_name: str
    file_type: str
    stored_path: str
    file_size: int
    page_count: int
    processing_status: str
    title: str
    created_at_text: str


@dataclass(slots=True)
class DocumentPageItem:
    id: str
    page_number: int
    chapter_title: str
    text_content: str
    is_bookmarked: bool


class DocumentService:
    def __init__(self, db: DatabaseManager, documents_dir: Path) -> None:
        self._db = db
        self._docs_dir = Path(documents_dir)
        self._docs_dir.mkdir(parents=True, exist_ok=True)

    def import_file(
        self,
        workspace_id: str,
        src_path: Path,
        *,
        subject_id: str | None = None,
        course_id: str | None = None,
        topic_id: str | None = None,
    ) -> DocumentSummaryItem:
        src = Path(src_path)
        if not src.is_file():
            raise NotFoundError(f"Không tìm thấy tệp: {src}")
        ext = src.suffix.lower()
        if ext not in SUPPORTED_DOC_EXTENSIONS:
            raise ValidationError(f"Định dạng '{ext}' không được hỗ trợ.")

        extracted = extract_document_file(src)

        # Collision-safe copy into %LOCALAPPDATA%/StudyMapStudio/documents/
        self._docs_dir.mkdir(parents=True, exist_ok=True)
        dest_name = f"{uuid.uuid4().hex[:8]}_{src.name}"
        dest_path = self._docs_dir / dest_name
        shutil.copy2(src, dest_path)

        with self._db.session_scope() as session:
            doc = Document(
                workspace_id=workspace_id,
                subject_id=subject_id,
                course_id=course_id,
                topic_id=topic_id,
                file_name=src.name,
                file_type=extracted.file_type,
                stored_path=str(dest_path),
                file_size=int(dest_path.stat().st_size),
                page_count=extracted.page_count,
                processing_status="ready",
                title=extracted.title,
            )
            session.add(doc)
            session.flush()

            chunk_idx = 0
            for pg in extracted.pages:
                session.add(
                    DocumentPage(
                        document_id=doc.id,
                        page_number=pg.page_number,
                        chapter_title=pg.chapter_title[:255],
                        text_content=pg.text_content,
                    )
                )
                for chunk in _chunk_text(pg.text_content):
                    session.add(
                        DocumentChunk(
                            document_id=doc.id,
                            page_number=pg.page_number,
                            chunk_index=chunk_idx,
                            content=chunk,
                        )
                    )
                    chunk_idx += 1
            session.flush()
            subj_name = ""
            if subject_id:
                subj = session.get(Subject, subject_id)
                subj_name = subj.name if subj else ""
            return DocumentSummaryItem(
                id=doc.id,
                workspace_id=doc.workspace_id,
                subject_id=doc.subject_id,
                subject_name=subj_name or "Chưa phân môn",
                file_name=doc.file_name,
                file_type=doc.file_type,
                stored_path=doc.stored_path,
                file_size=doc.file_size,
                page_count=doc.page_count,
                processing_status=doc.processing_status,
                title=doc.title,
                created_at_text=doc.created_at.astimezone().strftime("%d/%m/%Y %H:%M"),
            )

    def import_folder(
        self,
        workspace_id: str,
        folder_path: Path,
        *,
        subject_id: str | None = None,
    ) -> list[DocumentSummaryItem]:
        """Iterative os.scandir stack traversal importing all supported documents."""
        root = Path(folder_path)
        if not root.is_dir():
            raise NotFoundError("Thư mục không tồn tại.")

        files: list[Path] = []
        stack = [root]
        while stack:
            cur = stack.pop()
            try:
                with os.scandir(cur) as entries:
                    for entry in entries:
                        if entry.is_symlink():
                            continue
                        p = Path(entry.path)
                        if entry.is_dir():
                            stack.append(p)
                        elif entry.is_file() and p.suffix.lower() in SUPPORTED_DOC_EXTENSIONS:
                            files.append(p)
            except OSError:
                continue

        files.sort()
        imported: list[DocumentSummaryItem] = []
        for f in files:
            imported.append(self.import_file(workspace_id, f, subject_id=subject_id))
        return imported

    def list_documents(
        self, workspace_id: str, *, subject_id: str | None = None, query: str = ""
    ) -> list[DocumentSummaryItem]:
        norm_q = normalize_vi_search(query)
        with self._db.session_scope() as session:
            stmt = select(Document).where(Document.workspace_id == workspace_id)
            if subject_id:
                stmt = stmt.where(Document.subject_id == subject_id)
            stmt = stmt.order_by(Document.created_at.desc())
            docs = list(session.scalars(stmt))
            subj_map = {
                s.id: s.name
                for s in session.scalars(select(Subject).where(Subject.workspace_id == workspace_id))
            }
            items: list[DocumentSummaryItem] = []
            for d in docs:
                subj_name = subj_map.get(d.subject_id or "", "Chưa phân môn")
                if norm_q and norm_q not in normalize_vi_search(
                    f"{d.file_name} {d.title} {subj_name} {d.file_type}"
                ):
                    continue
                items.append(
                    DocumentSummaryItem(
                        id=d.id,
                        workspace_id=d.workspace_id,
                        subject_id=d.subject_id,
                        subject_name=subj_name,
                        file_name=d.file_name,
                        file_type=d.file_type,
                        stored_path=d.stored_path,
                        file_size=d.file_size,
                        page_count=d.page_count,
                        processing_status=d.processing_status,
                        title=d.title,
                        created_at_text=d.created_at.astimezone().strftime("%d/%m/%Y %H:%M")
                        if d.created_at
                        else "",
                    )
                )
            return items

    def get_document_pages(self, document_id: str) -> list[DocumentPageItem]:
        with self._db.session_scope() as session:
            pages = list(
                session.scalars(
                    select(DocumentPage)
                    .where(DocumentPage.document_id == document_id)
                    .order_by(DocumentPage.page_number)
                )
            )
            return [
                DocumentPageItem(
                    id=p.id,
                    page_number=p.page_number,
                    chapter_title=p.chapter_title,
                    text_content=p.text_content,
                    is_bookmarked=p.is_bookmarked,
                )
                for p in pages
            ]

    def search_within_document(self, document_id: str, query: str) -> list[DocumentPageItem]:
        norm_q = normalize_vi_search(query)
        pages = self.get_document_pages(document_id)
        if not norm_q:
            return pages
        return [
            p
            for p in pages
            if norm_q in normalize_vi_search(f"{p.chapter_title} {p.text_content}")
        ]

    def toggle_page_bookmark(self, page_id: str) -> bool:
        with self._db.session_scope() as session:
            pg = session.get(DocumentPage, page_id)
            if pg is None:
                raise NotFoundError("Không tìm thấy trang tài liệu.")
            pg.is_bookmarked = not pg.is_bookmarked
            session.flush()
            return pg.is_bookmarked

    def delete_document(self, document_id: str) -> None:
        with self._db.session_scope() as session:
            doc = session.get(Document, document_id)
            if doc is None:
                raise NotFoundError("Không tìm thấy tài liệu.")
            stored = Path(doc.stored_path)
            session.delete(doc)
            session.flush()
            if stored.is_file():
                try:
                    stored.unlink()
                except OSError:
                    pass

    def extract_text_from_external_file(self, src_path: Path) -> str:
        """Extract raw text directly from DOCX/PDF/TXT/MD/XLSX/PPTX without storing."""
        extracted = extract_document_file(Path(src_path))
        return "\n".join(p.text_content for p in extracted.pages if p.text_content.strip())
