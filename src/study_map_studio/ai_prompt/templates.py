"""Master AI Prompt template and configuration presets (Section 7.1 & 7.2)."""

from __future__ import annotations

OUTPUT_STRUCTURES: dict[str, str] = {
    "mindmap": "Mindmap chuẩn phân cấp (chủ đề -> ý chính -> ý nhỏ)",
    "mindmap_notes": "Mindmap + Giải thích chi tiết (Detailed Notes) cho từng node",
    "mindmap_flashcards": "Mindmap + Gợi ý câu hỏi ôn tập/Flashcard ở trường detail",
    "mindmap_questions": "Mindmap + Câu hỏi kiểm tra trọng tâm trong phần ghi chú",
}

LEARNING_STYLES: dict[str, str] = {
    "concise_exam": "Đề cương ôn thi súc tích (Concise Exam Outline)",
    "detailed_academic": "Học thuật chuyên sâu (Detailed Academic)",
    "memorization": "Tối ưu ghi nhớ nhanh (Memorization Focus)",
    "clinical": "Học lâm sàng & cơ chế bệnh sinh (Clinical Learning)",
    "lecture_summary": "Tóm tắt bài giảng (Lecture Summary)",
    "compare_contrast": "So sánh & Đối chiếu (Compare and Contrast)",
}

DEPTH_OPTIONS: dict[str, str] = {
    "auto": "Tự động phù hợp nội dung",
    "2": "2 tầng (Root -> Ý chính -> Ý nhỏ)",
    "3": "3 tầng",
    "4": "4 tầng",
    "5": "5 tầng chuyên sâu",
}

BRANCH_OPTIONS: dict[str, str] = {
    "auto": "Tự động theo logic bài học",
    "3-5": "3–5 nhánh chính",
    "5-7": "5–7 nhánh chính",
    "custom": "Theo cấu hình tùy chỉnh",
}

DENSITY_OPTIONS: dict[str, str] = {
    "very_concise": "Rất ngắn gọn (từ khóa + 1 câu ngắn)",
    "concise": "Ngắn gọn dễ nhớ",
    "balanced": "Cân bằng giữa tóm tắt và giải thích",
    "detailed": "Chi tiết đầy đủ công thức, ví dụ và số liệu",
}

MINDMAP_JSON_SCHEMA_EXAMPLE = """{
  "schema_version": "1.0",
  "title": "Tên chủ đề trung tâm",
  "description": "Mô tả ngắn gọn về sơ đồ",
  "word_bank": [
    "cụm từ khóa 1",
    "số liệu hoặc công thức quan trọng",
    "từ gây nhiễu sát nghĩa cùng chuyên ngành"
  ],
  "root": {
    "id": "root",
    "title": "Tên chủ đề trung tâm",
    "summary": "Tóm tắt 1-2 câu về toàn bài",
    "detail": "Giải thích chuyên sâu (nếu có)",
    "keywords": ["từ khóa 1", "từ khóa 2"],
    "source_refs": ["Tên tài liệu - Trang X"],
    "children": [
      {
        "id": "node_001",
        "title": "1. Ý chính thứ nhất",
        "summary": "Mô tả ngắn gọn",
        "detail": "Giải thích đầy đủ, ví dụ, công thức...",
        "keywords": ["từ khóa"],
        "source_refs": [],
        "children": [
          {
            "id": "node_002",
            "title": "Ý phụ 1.1",
            "summary": "Ý ngắn gọn",
            "detail": "",
            "keywords": [],
            "source_refs": [],
            "children": []
          }
        ]
      }
    ]
  }
}"""

MASTER_PROMPT_TEMPLATE = """Bạn là chuyên gia tổ chức kiến thức và thiết kế sơ đồ tư duy phục vụ học tập học thuật.

NHIỆM VỤ:
Chuyển nội dung nguồn được cung cấp thành sơ đồ tư duy theo cấu trúc phân cấp từ tổng quát đến chi tiết.

YÊU CẦU:
1. Giữ nguyên chủ đề trung tâm.
2. Tổ chức kiến thức theo logic khoa học.
3. Phân chia thành các ý lớn.
4. Mỗi ý lớn tiếp tục chia thành các ý nhỏ.
5. Có thể mở rộng nhiều tầng.
6. Sắp xếp nội dung từ khái quát đến cụ thể.
7. Không bỏ sót ý quan trọng.
8. Không lặp lại nội dung.
9. Ưu tiên câu ngắn, dễ nhớ.
10. Trường `summary` (Short Description) phải ngắn gọn 1–2 câu.
11. Trường `detail` (Detailed Content) chứa giải thích đầy đủ hơn, ví dụ, công thức hoặc số liệu.
12. Không tự tạo dữ kiện không có trong tài liệu.
13. Không thay đổi công thức, số liệu hoặc đơn vị.
14. Nếu thiếu thông tin, không tự suy đoán.
15. Gắn nguồn và số trang vào `source_refs` nếu có dữ liệu.
16. Mọi node phải có `id` duy nhất và `children` là mảng (`[]` đối với node lá). Không tự thêm trường đếm số lượng con.
17. Nếu được yêu cầu tạo kèm Ngân hàng từ Cloze, bổ sung trường `word_bank` ở cấp gốc gồm 8–20 cụm từ khóa ngắn, số liệu/công thức chốt và một số từ gây nhiễu sát nghĩa cùng chủ đề để luyện điền khuyết.

CẤU TRÚC OUTPUT:
Xuất dữ liệu theo JSON Schema v1.0 của StudyMap Studio.
Không thêm văn bản giải thích bên ngoài JSON.
Không sử dụng Markdown Code Fence (```json).
Đảm bảo JSON hợp lệ và có thể parse tự động.

NỘI DUNG NGUỒN:
{{SOURCE_CONTENT}}

THÔNG TIN CHỦ ĐỀ:
{{TOPIC_TITLE}}

CẤU TRÚC MINDMAP:
{{MINDMAP_SCHEMA}}

YÊU CẦU CHI TIẾT:
{{USER_CONFIGURATION}}"""
