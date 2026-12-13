"""Optional demo data seeder for showcasing StudyMap Studio (Sinh lý học — 20 questions)."""

from __future__ import annotations

from study_map_studio.core.constants import QuestionStatus
from study_map_studio.database.base import new_uuid
from study_map_studio.database.database import DatabaseManager
from study_map_studio.mindmap.models import NodeData, ViewStateData
from study_map_studio.services.mindmap_service import MindmapService
from study_map_studio.services.outline_service import OutlineService
from study_map_studio.services.subject_service import SubjectService


class DemoSeedService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db
        self._subject_svc = SubjectService(db)
        self._outline_svc = OutlineService(db)
        self._mindmap_svc = MindmapService(db)

    def seed_physiology_demo(self, workspace_id: str) -> str:
        """Create realistic 20-question Physiology outline and multi-level Progressive Mindmaps."""
        existing = self._subject_svc.list_subject_overviews(workspace_id, include_archived=True)
        for s in existing:
            if s.name == "Sinh lý học" and s.outline_count > 0:
                outlines = self._outline_svc.list_outlines(workspace_id, subject_id=s.id)
                if outlines:
                    return outlines[0].id

        subj = self._subject_svc.create_subject(
            workspace_id,
            "Sinh lý học",
            code="SLH-2026",
            description="Môn học nền tảng y sinh học về chức năng các hệ cơ quan.",
            icon="🫁",
            color="#0B6E8C",
        )
        course = self._subject_svc.create_course(
            subj.id,
            "Sinh lý hô hấp",
            description="Thông khí phổi, trao đổi khí, vận chuyển khí và điều hòa hô hấp.",
        )
        topic = self._subject_svc.create_topic(
            subj.id,
            "Sinh lý hô hấp tổng quan",
            course_id=course.id,
            description="Hệ thống hóa toàn bộ 4 giai đoạn của quá trình hô hấp.",
        )
        outline = self._outline_svc.create_outline(
            subj.id,
            "Đề cương ôn tập cuối kỳ — Sinh lý hô hấp",
            course_id=course.id,
            topic_id=topic.id,
            description="20 câu hỏi trọng tâm ôn thi sau đại học.",
        )

        questions_raw = "\n".join(
            [
                "Câu 01: Trình bày cơ chế thông khí phổi.",
                "Câu 02: Trình bày cơ chế trao đổi khí tại phổi và mô.",
                "Câu 03: Trình bày cơ chế vận chuyển oxy trong máu.",
                "Câu 04: Trình bày cơ chế vận chuyển CO2 trong máu.",
                "Câu 05: Phân tích đường cong phân ly Oxyhemoglobin (Barcroft).",
                "Câu 06: Vai trò của chất hoạt diện Surfactant ở phế nang.",
                "Câu 07: Các thể tích và dung tích hô hấp đo bằng phế dung ký.",
                "Câu 08: Phân tích thông khí phế nang và khoảng chết sinh lý.",
                "Câu 09: Cấu trúc và yếu tố ảnh hưởng khuếch tán qua màng phế nang - mao mạch.",
                "Câu 10: Áp suất âm khoang màng phổi và ý nghĩa sinh lý.",
                "Câu 11: Cơ chế điều hòa hô hấp bằng cơ chế thần kinh.",
                "Câu 12: Cơ chế điều hòa hô hấp bằng thể dịch (CO2, H+, O2).",
                "Câu 13: Phản xạ Hering-Breuer trong điều hòa nhịp thở.",
                "Câu 14: Thay đổi hô hấp khi vận động thể lực gắng sức.",
                "Câu 15: Thích nghi hô hấp ở vùng núi cao thiếu oxy.",
                "Câu 16: Khái niệm tỷ lệ thông khí / tưới máu (VA/Q).",
                "Câu 17: Sức cản đường dẫn khí và yếu tố điều hòa phế quản.",
                "Câu 18: Độ giãn nở (Compliance) của phổi và lồng ngực.",
                "Câu 19: Cân bằng toan - kiềm liên quan đến hô hấp.",
                "Câu 20: Rối loạn thông khí tắc nghẽn và hạn chế trên lâm sàng.",
            ]
        )
        created_questions = self._outline_svc.bulk_add_questions(outline.id, questions_raw)

        # Build a rich 4-level Progressive Mindmap for Question 01
        q1 = created_questions[0]
        mm1 = self._mindmap_svc.create_mindmap(
            workspace_id,
            "Câu 01. Cơ chế thông khí phổi",
            subject_id=subj.id,
            topic_id=topic.id,
            question_id=q1.id,
            description="Sơ đồ tư duy 4 tầng về cơ chế thông khí phổi.",
            theme_id="ocean_blue",
        )
        self._populate_ventilation_tree(mm1.id, mm1.root_node_id or "")
        self._outline_svc.update_question(q1.id, status=QuestionStatus.STUDYING.value)

        # Build a standalone Topic Mindmap for Sinh lý hô hấp
        mm_topic = self._mindmap_svc.create_mindmap(
            workspace_id,
            "Sinh lý hô hấp",
            subject_id=subj.id,
            topic_id=topic.id,
            description="Mindmap chủ đề tổng quan 3 trụ cột hô hấp.",
            theme_id="medical_teal",
        )
        self._populate_respiration_overview(mm_topic.id, mm_topic.root_node_id or "")
        return outline.id

    def _populate_ventilation_tree(self, mindmap_id: str, root_id: str) -> None:
        nodes: dict[str, NodeData] = {
            root_id: NodeData(
                id=root_id,
                parent_id=None,
                title="Câu 01. Cơ chế thông khí phổi",
                summary="Đưa không khí từ khí quyển vào phế nang và ngược lại nhờ chênh lệch áp suất.",
                detail="Thông khí phổi tuân theo định luật Boyle: P1.V1 = P2.V2.",
                keywords=["thông khí", "hít vào", "thở ra", "áp suất màng phổi"],
                sort_order=0,
                depth=0,
                node_type="root",
                icon="🫁",
            )
        }

        def add(
            parent_id: str,
            title: str,
            summary: str,
            detail: str = "",
            order: int = 0,
            depth: int = 1,
            icon: str = "",
        ) -> str:
            nid = new_uuid()
            nodes[nid] = NodeData(
                id=nid,
                parent_id=parent_id,
                title=title,
                summary=summary,
                detail=detail,
                sort_order=order,
                depth=depth,
                node_type="branch",
                icon=icon,
            )
            return nid

        b1 = add(root_id, "1. Cơ chế hít vào", "Quá trình chủ động làm tăng thể tích lồng ngực.", order=0, depth=1, icon="📌")
        b1_1 = add(b1, "Hít vào bình thường", "Do cơ hoành và cơ liên sườn ngoài co.", order=0, depth=2)
        add(b1_1, "Cơ hoành", "Hạ xuống 1.5 cm khi co, tăng đường kính dọc (chiếm 70%).", order=0, depth=3)
        add(b1_1, "Cơ liên sườn ngoài", "Nâng xương sườn lên trên và ra ngoài, tăng đường kính trước-sau.", order=1, depth=3)
        b1_2 = add(b1, "Hít vào gắng sức", "Huy động thêm nhóm cơ hô hấp phụ.", order=1, depth=2)
        add(b1_2, "Cơ ức đòn chũm & cơ bậc thang", "Kéo xương ức và xương sườn trên lên cao tối đa.", order=0, depth=3)

        b2 = add(root_id, "2. Cơ chế thở ra", "Thở ra bình thường là thụ động; gắng sức là chủ động.", order=1, depth=1, icon="⚙️")
        add(b2, "Thở ra bình thường", "Giãn cơ hít vào và lực đàn hồi nhu mô phổi đưa khí ra.", order=0, depth=2)
        add(b2, "Thở ra gắng sức", "Co cơ thành bụng và cơ liên sườn trong đẩy mạnh khí ra.", order=1, depth=2)

        b3 = add(root_id, "3. Áp suất lồng ngực", "Động lực trực tiếp làm không khí di chuyển.", order=2, depth=1, icon="📊")
        add(b3, "Áp suất phế nang (PA)", "Giảm -1 mmHg khi hít vào, tăng +1 mmHg khi thở ra.", order=0, depth=2)
        add(b3, "Áp suất âm khoang màng phổi", "Luôn âm (-4 đến -7 mmHg) giúp phổi bám sát thành ngực.", order=1, depth=2)

        # Save with Level 1 expanded so progressive learning opens cleanly
        vs = ViewStateData(
            expanded_ids={root_id, b1, b2, b3},
            selected_node_id=root_id,
            theme_id="ocean_blue",
        )
        self._mindmap_svc.save_mindmap_state(mindmap_id, nodes, root_id, vs)

    def _populate_respiration_overview(self, mindmap_id: str, root_id: str) -> None:
        nodes: dict[str, NodeData] = {
            root_id: NodeData(
                id=root_id,
                parent_id=None,
                title="Sinh lý hô hấp",
                summary="Ba giai đoạn cốt lõi đảm bảo cung cấp O2 và thải CO2 cho tế bào.",
                sort_order=0,
                depth=0,
                node_type="root",
                icon="🫁",
            )
        }

        def add(parent_id: str, title: str, summary: str, order: int, depth: int) -> str:
            nid = new_uuid()
            nodes[nid] = NodeData(
                id=nid,
                parent_id=parent_id,
                title=title,
                summary=summary,
                sort_order=order,
                depth=depth,
                node_type="branch",
            )
            return nid

        b1 = add(root_id, "1. Thông khí phổi", "Trao đổi khí giữa khí quyển và phế nang.", 0, 1)
        add(b1, "Cơ chế hít vào", "Chủ động co cơ hô hấp.", 0, 2)
        add(b1, "Cơ chế thở ra", "Thụ động do đàn hồi phổi.", 1, 2)
        add(b1, "Áp lực lồng ngực", "Chênh lệch áp suất phế nang - khí quyển.", 2, 2)

        b2 = add(root_id, "2. Trao đổi khí", "Khuếch tán O2 và CO2 theo gradient phân áp.", 1, 1)
        add(b2, "Khuếch tán khí", "Tuân theo định luật Fick.", 0, 2)
        add(b2, "Màng phế nang - mao mạch", "6 lớp mỏng ~0.5 micromet.", 1, 2)

        b3 = add(root_id, "3. Vận chuyển khí", "Đưa O2 từ phổi đến mô và CO2 theo chiều ngược lại.", 2, 1)
        add(b3, "Vận chuyển oxy", "98.5% gắn HbO2, 1.5% hòa tan.", 0, 2)
        add(b3, "Vận chuyển CO2", "Chủ yếu dạng ion HCO3- (70%).", 1, 2)

        vs = ViewStateData(
            expanded_ids={root_id, b1},
            selected_node_id=root_id,
            theme_id="medical_teal",
        )
        self._mindmap_svc.save_mindmap_state(mindmap_id, nodes, root_id, vs)
