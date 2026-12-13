"""Mindmap Templates Service: 6 built-in academic templates + save custom templates."""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import select

from study_map_studio.ai_prompt.import_service import MindmapImportService
from study_map_studio.ai_prompt.schemas import MindmapDocumentSchema
from study_map_studio.core.exceptions import NotFoundError
from study_map_studio.database.database import DatabaseManager
from study_map_studio.models.export import MindmapTemplate
from study_map_studio.services.mindmap_service import MindmapService

_BUILTIN_TEMPLATES: list[dict] = [
    {
        "name": "Bệnh học Lâm sàng (Clinical Pathology)",
        "category": "Y khoa",
        "description": "Cấu trúc chuẩn ôn thi lâm sàng: Định nghĩa -> Nguyên nhân -> Cơ chế -> Triệu chứng -> Chẩn đoán -> Điều trị.",
        "theme_id": "medical_teal",
        "root": {
            "id": "root",
            "title": "Tên Bệnh Lý / Hội Chứng",
            "summary": "Tổng quan bệnh học lâm sàng",
            "children": [
                {"id": "t1", "title": "1. Định nghĩa & Dịch tễ", "summary": "Khái niệm cốt lõi", "children": []},
                {"id": "t2", "title": "2. Nguyên nhân & Yếu tố nguy cơ", "summary": "Căn nguyên gây bệnh", "children": []},
                {"id": "t3", "title": "3. Cơ chế bệnh sinh", "summary": "Quá trình sinh lý bệnh", "children": []},
                {"id": "t4", "title": "4. Triệu chứng lâm sàng & Cận lâm sàng", "summary": "Dấu hiệu nhận biết", "children": []},
                {"id": "t5", "title": "5. Chẩn đoán xác định & Phân biệt", "summary": "Tiêu chuẩn chẩn đoán", "children": []},
                {"id": "t6", "title": "6. Nguyên tắc điều trị & Dự phòng", "summary": "Phác đồ xử trí", "children": []},
            ],
        },
    },
    {
        "name": "Sinh lý Hệ cơ quan",
        "category": "Y sinh",
        "description": "Phân tích chức năng sinh lý cơ quan theo cơ chế, thông số và điều hòa.",
        "theme_id": "ocean_blue",
        "root": {
            "id": "root",
            "title": "Chức năng Sinh lý",
            "summary": "Tổng quan hoạt động sinh lý",
            "children": [
                {"id": "s1", "title": "1. Cấu trúc chức năng liên quan", "summary": "Đặc điểm giải phẫu - mô học", "children": []},
                {"id": "s2", "title": "2. Cơ chế hoạt động chính", "summary": "Các bước sinh lý cốt lõi", "children": []},
                {"id": "s3", "title": "3. Các thông số & Giá trị bình thường", "summary": "Chỉ số cần nhớ", "children": []},
                {"id": "s4", "title": "4. Cơ chế điều hòa", "summary": "Thần kinh và thể dịch", "children": []},
            ],
        },
    },
    {
        "name": "So sánh & Đối chiếu (Compare & Contrast)",
        "category": "Tư duy phản biện",
        "description": "Đặt hai khái niệm/cơ chế cạnh nhau để nắm rõ điểm giống, khác và ứng dụng.",
        "theme_id": "professional_navy",
        "root": {
            "id": "root",
            "title": "So sánh Khái niệm A vs B",
            "summary": "Phân tích đối chiếu hệ thống",
            "children": [
                {"id": "c1", "title": "1. Điểm giống nhau", "summary": "Bản chất chung", "children": []},
                {"id": "c2", "title": "2. Điểm khác nhau cốt lõi", "summary": "Cơ chế, đặc trưng, chỉ số", "children": []},
                {"id": "c3", "title": "3. Ý nghĩa ứng dụng / Phân biệt", "summary": "Khi nào chọn A hoặc B", "children": []},
            ],
        },
    },
    {
        "name": "Đề cương Ôn thi Tiêu chuẩn",
        "category": "Ôn thi",
        "description": "Mẫu trả lời câu hỏi tự luận đại học & sau đại học mạch lạc, dễ chấm điểm.",
        "theme_id": "academic_paper",
        "root": {
            "id": "root",
            "title": "Câu hỏi Ôn tập",
            "summary": "Tóm tắt luận điểm chính",
            "children": [
                {"id": "e1", "title": "1. Khái niệm / Mở đầu", "summary": "Định nghĩa ngắn gọn", "children": []},
                {"id": "e2", "title": "2. Nội dung trọng tâm", "summary": "Các ý lớn bắt buộc có", "children": []},
                {"id": "e3", "title": "3. Ví dụ / Liên hệ thực tế", "summary": "Minh họa tăng điểm", "children": []},
                {"id": "e4", "title": "4. Ghi nhớ nhanh (Keywords)", "summary": "Từ khóa ôn trước giờ thi", "children": []},
            ],
        },
    },
    {
        "name": "Tóm tắt 5W1H",
        "category": "Tổng hợp",
        "description": "Phân tích bất kỳ vấn đề nào qua 6 câu hỏi: What, Why, Who, When, Where, How.",
        "theme_id": "warm_pastel",
        "root": {
            "id": "root",
            "title": "Chủ đề 5W1H",
            "summary": "Bản đồ câu hỏi cốt lõi",
            "children": [
                {"id": "w1", "title": "What — Là gì?", "summary": "Bản chất", "children": []},
                {"id": "w2", "title": "Why — Tại sao?", "summary": "Nguyên nhân & ý nghĩa", "children": []},
                {"id": "w3", "title": "How — Như thế nào?", "summary": "Quy trình / Cơ chế", "children": []},
                {"id": "w4", "title": "When & Where — Khi nào / Ở đâu?", "summary": "Bối cảnh áp dụng", "children": []},
            ],
        },
    },
    {
        "name": "Báo cáo Nghiên cứu Khoa học",
        "category": "Nghiên cứu",
        "description": "Tóm tắt bài báo khoa học hoặc luận văn theo chuẩn IMRAD.",
        "theme_id": "forest_green",
        "root": {
            "id": "root",
            "title": "Tên Đề tài / Bài báo",
            "summary": "Tóm tắt nghiên cứu",
            "children": [
                {"id": "r1", "title": "1. Đặt vấn đề & Mục tiêu", "summary": "Khoảng trống nghiên cứu", "children": []},
                {"id": "r2", "title": "2. Đối tượng & Phương pháp", "summary": "Thiết kế nghiên cứu, cỡ mẫu", "children": []},
                {"id": "r3", "title": "3. Kết quả chính", "summary": "Số liệu nổi bật", "children": []},
                {"id": "r4", "title": "4. Bàn luận & Kết luận", "summary": "Hạn chế và hướng mở", "children": []},
            ],
        },
    },
]


@dataclass(slots=True)
class MindmapTemplateItem:
    id: str
    name: str
    category: str
    description: str
    theme_id: str
    structure_json: str
    is_builtin: bool


class TemplateService:
    def __init__(self, db: DatabaseManager, mindmap_service: MindmapService) -> None:
        self._db = db
        self._mm_svc = mindmap_service
        self._import_svc = MindmapImportService(mindmap_service)

    def ensure_builtin_templates(self) -> None:
        with self._db.session_scope() as session:
            existing_names = set(session.scalars(select(MindmapTemplate.name)))
            for tpl in _BUILTIN_TEMPLATES:
                if tpl["name"] in existing_names:
                    continue
                doc = {
                    "schema_version": "1.0",
                    "title": tpl["root"]["title"],
                    "description": tpl["description"],
                    "root": tpl["root"],
                }
                session.add(
                    MindmapTemplate(
                        name=tpl["name"],
                        category=tpl["category"],
                        description=tpl["description"],
                        theme_id=tpl["theme_id"],
                        structure_json=json.dumps(doc, ensure_ascii=False),
                        is_builtin=True,
                    )
                )
            session.flush()

    def list_templates(self) -> list[MindmapTemplateItem]:
        self.ensure_builtin_templates()
        with self._db.session_scope() as session:
            rows = list(
                session.scalars(
                    select(MindmapTemplate).order_by(
                        MindmapTemplate.is_builtin.desc(), MindmapTemplate.name
                    )
                )
            )
            return [
                MindmapTemplateItem(
                    id=r.id,
                    name=r.name,
                    category=r.category,
                    description=r.description,
                    theme_id=r.theme_id,
                    structure_json=r.structure_json,
                    is_builtin=r.is_builtin,
                )
                for r in rows
            ]

    def save_mindmap_as_template(
        self, mindmap_id: str, template_name: str, category: str = "Tùy chỉnh"
    ) -> MindmapTemplateItem:
        doc = self._mm_svc.export_schema_document(mindmap_id)
        agg = self._mm_svc.load_mindmap(mindmap_id)
        with self._db.session_scope() as session:
            tpl = MindmapTemplate(
                name=template_name.strip() or agg.title,
                category=category.strip() or "Tùy chỉnh",
                description=agg.description,
                theme_id=agg.view_state.theme_id,
                structure_json=doc.model_dump_json(indent=2),
                is_builtin=False,
            )
            session.add(tpl)
            session.flush()
            return MindmapTemplateItem(
                id=tpl.id,
                name=tpl.name,
                category=tpl.category,
                description=tpl.description,
                theme_id=tpl.theme_id,
                structure_json=tpl.structure_json,
                is_builtin=tpl.is_builtin,
            )

    def create_mindmap_from_template(
        self,
        workspace_id: str,
        template_id: str,
        *,
        custom_title: str = "",
        subject_id: str | None = None,
    ) -> str:
        with self._db.session_scope() as session:
            tpl = session.get(MindmapTemplate, template_id)
            if tpl is None:
                raise NotFoundError("Không tìm thấy mẫu Mindmap.")
            doc = MindmapDocumentSchema.model_validate_json(tpl.structure_json)
            theme_id = tpl.theme_id

        if custom_title.strip():
            doc.title = custom_title.strip()
            doc.root.title = custom_title.strip()
        return self._import_svc.import_as_new(
            workspace_id, doc, subject_id=subject_id, theme_id=theme_id
        )
