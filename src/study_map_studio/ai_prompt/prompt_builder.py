"""PromptBuilder for generating structured offline AI Mindmap prompts."""

from __future__ import annotations

from dataclasses import dataclass

from study_map_studio.ai_prompt.templates import (
    BRANCH_OPTIONS,
    DENSITY_OPTIONS,
    DEPTH_OPTIONS,
    LEARNING_STYLES,
    MASTER_PROMPT_TEMPLATE,
    MINDMAP_JSON_SCHEMA_EXAMPLE,
    OUTPUT_STRUCTURES,
)


@dataclass(slots=True)
class PromptConfig:
    topic_title: str
    source_content: str
    source_label: str = "Văn bản người dùng nhập"
    output_structure: str = "mindmap_notes"
    learning_style: str = "concise_exam"
    depth: str = "auto"
    branch_count: str = "auto"
    custom_branches: str = ""
    content_density: str = "balanced"
    include_word_bank: bool = True
    extra_instructions: str = ""


class PromptBuilder:
    @staticmethod
    def build(cfg: PromptConfig) -> str:
        topic_block = (
            f"- Chủ đề / Câu hỏi: {cfg.topic_title.strip() or 'Chủ đề học tập'}\n"
            f"- Nguồn đầu vào: {cfg.source_label}"
        )

        branch_text = BRANCH_OPTIONS.get(cfg.branch_count, cfg.branch_count)
        if cfg.branch_count == "custom" and cfg.custom_branches.strip():
            branch_text = f"Số nhánh mong muốn: {cfg.custom_branches.strip()}"

        wb_line = (
            "- Ngân hàng từ Cloze (`word_bank`): Bắt buộc tạo thêm mảng word_bank (8–20 cụm từ trọng tâm + từ gây nhiễu cùng chuyên ngành) cho luyện điền từ Cloze"
            if cfg.include_word_bank
            else "- Ngân hàng từ Cloze (`word_bank`): Không cần tạo trường word_bank (có thể để mảng rỗng [])"
        )

        config_lines = [
            f"- Định dạng nội dung: {OUTPUT_STRUCTURES.get(cfg.output_structure, cfg.output_structure)}",
            f"- Phong cách học tập: {LEARNING_STYLES.get(cfg.learning_style, cfg.learning_style)}",
            f"- Độ sâu sơ đồ: {DEPTH_OPTIONS.get(cfg.depth, cfg.depth)}",
            f"- Số nhánh chính: {branch_text}",
            f"- Mật độ nội dung: {DENSITY_OPTIONS.get(cfg.content_density, cfg.content_density)}",
            wb_line,
        ]
        if cfg.extra_instructions.strip():
            config_lines.append(f"- Ghi chú thêm: {cfg.extra_instructions.strip()}")

        prompt = MASTER_PROMPT_TEMPLATE
        prompt = prompt.replace("{{SOURCE_CONTENT}}", cfg.source_content.strip())
        prompt = prompt.replace("{{TOPIC_TITLE}}", topic_block)
        prompt = prompt.replace("{{MINDMAP_SCHEMA}}", MINDMAP_JSON_SCHEMA_EXAMPLE)
        prompt = prompt.replace("{{USER_CONFIGURATION}}", "\n".join(config_lines))
        return prompt
