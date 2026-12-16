"""Pedagogical AI Professor prompt generator & rich Markdown/HTML renderer.

Helps learners move from rote memorization to deep understanding, first-principles
reasoning, causal chains, exam deduction strategies, and Feynman analogies.
"""

from __future__ import annotations

import html
import re
from typing import TYPE_CHECKING, Any

from study_map_studio.learning.latex_html import (
    latex_expr_to_html,
    replace_inline_math_with_placeholders,
)

if TYPE_CHECKING:
    from study_map_studio.mindmap.models import NodeData
    from study_map_studio.services.mindmap_service import MindmapAggregate

PROFESSOR_MODES: dict[str, dict[str, str]] = {
    "deep_mechanism": {
        "label": "🧠 Giải mã bản chất & Cơ chế gốc",
        "short_desc": "Phân tích 'Tại sao?' & 'Như thế nào?' ở tầng bản chất, biến các nhánh rời rạc thành một bức tranh logic thống nhất.",
        "instruction": (
            "1. Bắt đầu bằng BẢN CHẤT CỐT LÕI (Big Picture trong 3–4 câu): Tại sao hệ thống/vấn đề này tồn tại và vận hành theo quy luật đó?\n"
            "2. Giải thích CƠ CHẾ TỪNG BƯỚC THEO QUAN HỆ NHÂN QUẢ (A dẫn tới B vì sao? Nếu không có B thì sao?). Không liệt kê xuôi như đề cương.\n"
            "3. Kết nối các nhánh trong Mindmap thành một mạch logic liên hoàn: chỉ ra sợi dây liên kết giữa các nhánh chính.\n"
            "4. Đưa ra BẢNG TÓM TẮT ĐỂ SUY LUẬN: chỉ cần nhớ 2–3 nguyên lý gốc để tự tái tạo lại toàn bộ các nhánh con khi đi thi."
        ),
    },
    "deduce_without_rote": {
        "label": "🗝️ Cách tự suy luận không cần học vẹt",
        "short_desc": "Hướng dẫn quy tắc suy ngược: chỉ nhớ từ khóa neo & logic nền để tự viết ra đầy đủ ý khi vào phòng thi.",
        "instruction": (
            "1. Tách kiến thức thành 2 phần rõ ràng: (a) TỐI THIỂU PHẢI NHỚ (chỉ 3–5 mỏ neo cốt lõi / con số bắt buộc) và (b) PHẦN TỰ SUY LUẬN ĐƯỢC (chỉ rõ cách suy ra từng nhánh từ mỏ neo).\n"
            "2. Với mỗi nhánh lớn trong Mindmap, trình bày công thức tư duy: 'Từ [khái niệm nền] -> suy ra [hệ quả/cơ chế] -> giải thích [chi tiết]'.\n"
            "3. Chỉ ra QUY LUẬT TÊN GỌI / MẸO GHI NHỚ TỰ NHIÊN (nguyên lý vật lý/sinh học/pháp lý/logic đằng sau thuật ngữ để đọc tên là hiểu bản chất).\n"
            "4. Hướng dẫn cách trình bày bài thi / vấn đáp mạch lạc từ khung suy luận đó khi quên chi tiết."
        ),
    },
    "feynman_analogy": {
        "label": "💡 Ẩn dụ trực quan & Feynman (Dễ hiểu như kể chuyện)",
        "short_desc": "Biến kiến thức hàn lâm phức tạp thành hình ảnh đời thường sinh động, giúp hiểu ngay từ lần đọc đầu tiên.",
        "instruction": (
            "1. Mở đầu bằng một ẨN DỤ ĐỜI THƯỜNG (Analogy) thật sắc nét và chính xác về mặt khoa học (ví dụ: dòng điện như dòng nước, hệ miễn dịch như an ninh quốc gia...) và lập bảng ánh xạ từng thành phần trong Mindmap vào ẩn dụ.\n"
            "2. Giảng giải lại toàn bộ cấu trúc Mindmap bằng ngôn ngữ tự nhiên, súc tích, như một giáo sư đang giảng trực tiếp cho sinh viên thông minh.\n"
            "3. Ghi chú rõ GIỚI HẠN CỦA ẨN DỤ (điểm nào thực tế khác ẩn dụ để tránh hiểu sai chuyên môn).\n"
            "4. Chốt lại bằng 3 câu tự kiểm tra theo phương pháp Feynman (nếu giảng cho người mới bắt đầu trong 60 giây)."
        ),
    },
    "cause_effect_clinical": {
        "label": "🔗 Chuỗi nhân quả & Điều gì xảy ra nếu hỏng mắt xích?",
        "short_desc": "Phân tích theo sơ đồ nguyên nhân → cơ chế → biểu hiện/ứng dụng và đặt giả định 'Nếu X mất/tăng/giảm thì sao?'.",
        "instruction": (
            "1. Chuyển hóa nội dung Mindmap thành CÁC CHUỖI NHÂN QUẢ (Trigger -> Cơ chế trung gian -> Kết quả/Biểu hiện -> Cơ chế bù trừ/phản hồi).\n"
            "2. Đặt và giải đáp 3–4 tình huống 'NẾU MẮT XÍCH BỊ RỐI LOẠN / THAY ĐỔI THÌ SAO?' (ứng dụng thực tế / lâm sàng / giải quyết vấn đề) để khắc sâu logic vận hành.\n"
            "3. Lập bảng liên hệ: Tác nhân thay đổi | Khâu bị ảnh hưởng | Hệ quả suy luận được.\n"
            "4. Phân tích cách nhìn nhận tổng thể thay vì học từng triệu chứng hay gạch đầu dòng rời rạc."
        ),
    },
    "compare_traps": {
        "label": "⚖️ So sánh phân biệt & Bẫy dễ nhầm lẫn",
        "short_desc": "Làm rõ ranh giới giữa các nhánh dễ lẫn lộn, chỉ ra các bẫy đề thi thường gặp và mẹo phân biệt dứt điểm.",
        "instruction": (
            "1. Xác định các cặp/nhóm khái niệm TRONG MINDMAP dễ bị nhầm lẫn với nhau nhất.\n"
            "2. Tạo BẢNG SO SÁNH ĐỐI CHIẾU sắc bén theo tiêu chí: Bản chất | Điều kiện xảy ra | Cơ chế | Điểm khác biệt then chốt.\n"
            "3. Liệt kê 4–5 CẠM BẪY ĐỀ THI / NGỘ NHẬN PHỔ BIẾN ('Nhiều người tưởng X là Y, thực ra...') và giải thích lý do khoa học.\n"
            "4. Đưa ra mẹo kiểm tra nhanh trong 5 giây để không bao giờ chọn nhầm."
        ),
    },
    "socratic_coach": {
        "label": "🎯 Giáo sư hỏi ngược & Tự kiểm chứng hiểu sâu",
        "short_desc": "Tạo bộ câu hỏi tư duy bậc cao kèm lời giải phân tích sâu để kiểm tra xem bạn đã thực sự hiểu bài chưa.",
        "instruction": (
            "1. Tóm tắt khung logic tổng quát của Mindmap trong 5 dòng cô đọng.\n"
            "2. Đưa ra 5 CÂU HỎI TƯ DUY / TÌNH HUỐNG (mức độ hiểu bản chất & vận dụng, tuyệt đối không hỏi kiểu chép lại định nghĩa).\n"
            "3. Sau mỗi câu hỏi, cung cấp ĐÁP ÁN PHÂN TÍCH TỪNG BƯỚC: Gợi ý hướng suy luận -> Lời giải chi tiết -> Kết nối lại đúng nhánh trong Mindmap.\n"
            "4. Kết thúc bằng danh sách tự đánh giá: 'Bạn thực sự hiểu bài khi giải thích trôi chảy được 4 ý sau...'."
        ),
    },
}

SELECTION_AI_PROMPTS: tuple[dict[str, str], ...] = (
    {
        "id": "explain_deep",
        "label": "🧠 Giải thích sâu đoạn này",
        "instruction": (
            "Giải mã rõ BẢN CHẤT & CƠ CHẾ đằng sau câu/đoạn người học vừa chọn: "
            "vì sao nó lại diễn ra như vậy, từng bước nhân quả thế nào, tránh diễn giải chung chung."
        ),
    },
    {
        "id": "meaning_role",
        "label": "💡 Nội dung này có ý nghĩa gì?",
        "instruction": (
            "Làm rõ Ý NGHĨA & VAI TRÒ của đoạn này trong toàn bộ chủ đề: "
            "nó giải quyết vấn đề gì, liên kết với các phần khác ra sao và chuyện gì xảy ra nếu thiếu hoặc sai khâu này."
        ),
    },
    {
        "id": "example_analogy",
        "label": "🌱 Lấy ví dụ thực tế & Ẩn dụ dễ hiểu",
        "instruction": (
            "Minh họa đoạn đang chọn bằng 1–2 VÍ DỤ THỰC TẾ cụ thể (hoặc tình huống lâm sàng/ứng dụng) "
            "và 1 ẨN DỤ ĐỜI THƯỜNG thật dễ hình dung nhưng chính xác về khoa học."
        ),
    },
    {
        "id": "deduce_tip",
        "label": "🗝️ Cách nhớ bản chất & Tự suy luận",
        "instruction": (
            "Chỉ ra MỎ NEO LOGIC và quy tắc suy ngược từ nguyên lý gốc để người học tự viết lại được ý này khi đi thi "
            "mà không cần học vẹt máy móc."
        ),
    },
    {
        "id": "simplify_3bullets",
        "label": "✂️ Diễn đạt đơn giản trong 3 ý chốt",
        "instruction": (
            "Viết lại thật dễ hiểu dành cho người mới đọc lần đầu, cô đọng đúng 3 gạch đầu dòng ngắn gọn và sắc nét."
        ),
    },
    {
        "id": "common_traps",
        "label": "⚖️ Điểm dễ nhầm lẫn & Bẫy đề thi",
        "instruction": (
            "Chỉ rõ các cặp khái niệm dễ bị nhầm với đoạn này, 2–3 bẫy trắc nghiệm/vấn đáp phổ biến "
            "và mẹo kiểm tra nhanh để phân biệt dứt điểm."
        ),
    },
)


def get_selection_prompt_spec(action_id: str) -> dict[str, str]:
    """Return metadata for a curated selection quick-prompt preset."""
    for spec in SELECTION_AI_PROMPTS:
        if spec["id"] == action_id:
            return spec
    return SELECTION_AI_PROMPTS[0]


def build_selection_prompt(
    selected_text: str,
    action_id: str = "explain_deep",
    *,
    topic_title: str = "",
    lecture_context: str = "",
    custom_question: str = "",
) -> str:
    """Build a focused AI prompt targeting a highlighted excerpt from a Professor lecture."""
    snippet = " ".join(selected_text.strip().splitlines()).strip()
    if len(snippet) > 1500:
        snippet = snippet[:1500].rstrip() + "…"

    ctx_trimmed = lecture_context.strip()
    if len(ctx_trimmed) > 1400:
        ctx_trimmed = ctx_trimmed[:1400].rstrip() + "\n…(lược bớt ngữ cảnh)…"

    spec = get_selection_prompt_spec(action_id)
    title_line = f"Chủ đề đang học: {topic_title.strip()}\n" if topic_title.strip() else ""
    q_line = custom_question.strip()
    task_instruction = (
        f"Câu hỏi riêng của người học: {q_line}\n\nYêu cầu kèm theo: {spec['instruction']}"
        if q_line
        else f"Yêu cầu ({spec['label']}): {spec['instruction']}"
    )
    ctx_block = f"\n\nNGỮ CẢNH BÀI GIẢNG XUNG QUANH (tham khảo):\n{ctx_trimmed}" if ctx_trimmed else ""

    return (
        "Bạn là GIÁO SƯ & TRỢ GIẢNG CHUYÊN SÂU đang ngồi kèm trực tiếp 1-1 cho người học.\n"
        f"{title_line}"
        "Người học vừa BÔI ĐEN đoạn nội dung dưới đây trong bài giảng và muốn hiểu thật sâu.\n\n"
        f"ĐOẠN ĐANG CHỌN:\n\"{snippet}\"\n\n"
        f"{task_instruction}\n\n"
        "CÁCH TRẢ LỜI:\n"
        "- Đi thẳng vào trọng tâm đoạn được hỏi, trình bày ngắn gọn, mạch lạc bằng Markdown tiếng Việt.\n"
        "- Có thể dùng **in đậm**, danh sách gạch đầu dòng, blockquote > cho mẹo nhớ, và công thức KaTeX ($...$) nếu cần.\n"
        "- Nếu sơ đồ cơ chế / luồng nhân quả giúp dễ hiểu hơn, vẽ thêm 1 sơ đồ SVG gọn trong block ```svg (<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 700 280\">, chữ tiếng Việt rõ nét); KHÔNG bịa URL ảnh web bên ngoài.\n"
        "- Tập trung giúp hiểu TẠI SAO và CÁCH SUY LUẬN, không chép lại lan man."
        f"{ctx_block}"
    )


def _children_map(agg: MindmapAggregate) -> dict[str, list[NodeData]]:
    children: dict[str, list[NodeData]] = {}
    for node in agg.nodes.values():
        if node.parent_id:
            children.setdefault(node.parent_id, []).append(node)
    for items in children.values():
        items.sort(key=lambda item: (item.sort_order, item.title.lower()))
    return children


def serialize_mindmap_for_professor(
    agg: MindmapAggregate,
    focus_node_id: str | None = None,
) -> str:
    """Serialize Mindmap (or a selected branch) with summaries, details, keywords & notes."""
    nodes = agg.nodes
    if not nodes:
        return "(Mindmap chưa có nội dung)"

    root = nodes.get(agg.root_node_id)
    if root is None:
        return "(Mindmap thiếu Root Node)"

    start_node = nodes.get(focus_node_id) if focus_node_id else root
    if start_node is None:
        start_node = root

    cmap = _children_map(agg)
    lines: list[str] = [f"Chủ đề tổng quát: {agg.title or root.title}"]
    if start_node.id != root.id:
        lines.append(f"Trọng tâm nhánh đang học: {start_node.title}")
    lines.append("")

    def walk(node: NodeData, level: int) -> None:
        indent = "  " * level
        prefix = "ROOT" if node.id == root.id else f"Cấp {level}"
        lines.append(f"{indent}- [{prefix}] {node.title}")
        if node.summary.strip():
            lines.append(f"{indent}  * Tóm tắt: {node.summary.strip()}")
        if node.detail.strip():
            detail_clean = " ".join(node.detail.strip().splitlines())
            lines.append(f"{indent}  * Chi tiết: {detail_clean}")
        if node.keywords:
            lines.append(f"{indent}  * Từ khóa: {', '.join(node.keywords)}")
        if node.notes.strip():
            lines.append(f"{indent}  * Ghi chú: {node.notes.strip()}")
        for child in cmap.get(node.id, []):
            walk(child, level + 1)

    walk(start_node, 0)
    return "\n".join(lines)


def build_professor_prompt(
    agg: MindmapAggregate,
    mode: str = "deep_mechanism",
    focus_node_id: str | None = None,
    custom_question: str = "",
) -> str:
    """Build a structured pedagogical prompt asking an AI Professor to explain deeply."""
    mode_info = PROFESSOR_MODES.get(mode, PROFESSOR_MODES["deep_mechanism"])
    serialized = serialize_mindmap_for_professor(agg, focus_node_id=focus_node_id)
    focus_note = ""
    if focus_node_id and focus_node_id in agg.nodes and focus_node_id != agg.root_node_id:
        focus_note = f"\nPHẠM VI TẬP TRUNG: Giải thích chuyên sâu nhánh \"{agg.nodes[focus_node_id].title}\" trong bối cảnh tổng thể của bài \"{agg.title}\"."
    custom_block = ""
    if custom_question.strip():
        custom_block = f"\n\nCÂU HỎI / ĐIỂM ĐANG THẮC MẮC CỦA NGƯỜI HỌC:\n{custom_question.strip()}"

    return (
        "Bạn là một GIÁO SƯ ĐẠI HỌC & CHUYÊN GIA SƯ PHẠM xuất sắc trong lĩnh vực này.\n"
        "Mục tiêu của bạn KHÔNG phải là tóm tắt lại đề cương để học vẹt, mà là giúp người học "
        "HIỂU THẤU BẢN CHẤT, NẮM CHẮC CƠ CHẾ VẬN HÀNH VÀ TƯ DUY SUY LUẬN ĐỂ TỰ LÀM ĐƯỢC BÀI.\n\n"
        f"CHẾ ĐỘ GIẢNG GIẢI: {mode_info['label']}\n"
        f"Mục tiêu sư phạm: {mode_info['short_desc']}{focus_note}\n\n"
        "YÊU CẦU GIẢNG DẠY CỤ THỂ:\n"
        f"{mode_info['instruction']}\n\n"
        "NGUYÊN TẮC BẮT BUỘC:\n"
        "- Trình bày bằng tiếng Việt học thuật rõ ràng, mạch lạc, sinh động bằng Markdown (dùng tiêu đề ##, ###, danh sách, bảng so sánh, blockquote > cho mẹo/bản chất, **in đậm** khái niệm chìa khóa).\n"
        "- Khi cần trực quan hóa cơ chế, chu trình hoặc cấu trúc liên hệ, hãy vẽ 1 sơ đồ SVG tự chứa gọn đẹp bên trong block ```svg (<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 720 320\">, hộp bo góc, mũi tên và nhãn tiếng Việt tương phản cao); TUYỆT ĐỐI KHÔNG tự bịa đường dẫn ảnh http:// hay ![...](example.com).\n"
        "- Bám sát dữ kiện chuyên môn trong Mindmap; không bịa đặt công thức hay số liệu trái ngược tài liệu gốc.\n"
        "- Luôn trả lời câu hỏi ngầm: 'Vì sao lại như vậy?' và 'Làm sao suy ra ý này mà không cần học thuộc lòng?'.\n\n"
        f"NỘI DUNG MINDMAP CẦN GIẢNG:\n{serialized}{custom_block}"
    )


def build_offline_understanding_guide(
    agg: MindmapAggregate,
    mode: str = "deep_mechanism",
    focus_node_id: str | None = None,
) -> str:
    """Generate a deterministic local deep-learning study scaffold when offline / no API."""
    nodes = agg.nodes
    root = nodes.get(agg.root_node_id)
    if root is None:
        return "## Chưa có nội dung Mindmap\n\nHãy chọn hoặc tạo Mindmap trước khi xây dựng khung hiểu sâu."

    target = nodes.get(focus_node_id) if focus_node_id else root
    if target is None:
        target = root

    cmap = _children_map(agg)
    direct_children = cmap.get(target.id, [])
    mode_info = PROFESSOR_MODES.get(mode, PROFESSOR_MODES["deep_mechanism"])

    lines: list[str] = [
        f"# 🎓 Khung Tự Hiểu Bản Chất (Offline): {target.title}",
        "",
        f"> **Gợi ý phương pháp ({mode_info['label']}):** {mode_info['short_desc']}",
        "> Đây là khung phân tích tự động từ cấu trúc Mindmap. Để có bài giảng chuyên sâu từ Giáo sư AI, hãy bấm **🤖 Nhờ Giáo sư AI** (nếu đã cấu hình API) hoặc **📋 Copy Prompt** -> dán vào ChatGPT / Claude / Gemini -> rồi bấm **📥 Dán bài giảng AI** để lưu lại học lâu dài.",
        "",
        "## 1. Bức tranh tổng thể & Câu hỏi bản chất",
        f"- **Chủ đề cốt lõi:** {target.title}",
    ]
    if target.summary.strip():
        lines.append(f"- **Tóm tắt hiện có:** {target.summary.strip()}")
    lines.extend([
        f"- **Câu hỏi trục chính:** Vì sao `{target.title}` lại được chia thành **{len(direct_children)} trụ cột** dưới đây? Trụ cột trước tạo tiền đề gì cho trụ cột sau?",
        "",
        "## 2. Bản đồ liên kết logic giữa các nhánh chính",
    ])

    if not direct_children:
        lines.append("- *(Nhánh này chưa có nhánh con; hãy đọc phần chi tiết/ghi chú và tự đặt câu hỏi 'Cơ chế nào tạo ra kết quả này?')*")
    else:
        for idx, ch in enumerate(direct_children, start=1):
            sub = cmap.get(ch.id, [])
            summary_txt = f" — {ch.summary.strip()}" if ch.summary.strip() else ""
            lines.append(f"### Nhánh {idx}: {ch.title}{summary_txt}")
            if ch.detail.strip():
                lines.append(f"- **Cơ chế/Chi tiết:** {ch.detail.strip()}")
            if sub:
                chain = " → ".join(s.title for s in sub[:6])
                if len(sub) > 6:
                    chain += f" → ... (+{len(sub) - 6} ý)"
                lines.append(f"- **Mạch triển khai ({len(sub)} ý):** {chain}")
            if ch.keywords:
                lines.append(f"- **Từ khóa mỏ neo để tự suy luận:** `{'`, `'.join(ch.keywords[:8])}`")
            lines.append("- **Tự kiểm tra hiểu sâu:** *Nếu thiếu mắt xích này, toàn bộ quá trình ở trên sẽ thay đổi thế nào?*")
            lines.append("")

    lines.extend([
        "## 3. Quy trình 3 bước ôn tập không học vẹt",
        "1. **Hiểu trước — Nhớ sau:** Đọc cột 1 từ trên xuống và tự giải thích bằng lời của bạn trước khi nhìn chi tiết.",
        "2. **Chuyển sang Tab 2 (Luyện dựng nhánh & Điền ý):** Thử tự khôi phục cấu trúc nhánh từ lý giải bản chất thay vì nhớ máy móc thứ tự.",
        "3. **Lưu bài giảng Giáo sư AI:** Khi bạn đã Copy Prompt sang AI bên ngoài, hãy dán bài giảng hoàn chỉnh vào đây để lưu vĩnh viễn cùng Mindmap.",
    ])
    return "\n".join(lines)


_MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+(?:\s+[^)]*)?)\)")
_HTML_IMG_RE = re.compile(r"<img\b([^>]*)/?>", re.IGNORECASE)
_HTML_ATTR_SRC_RE = re.compile(r"""src\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s>]+))""", re.IGNORECASE)
_HTML_ATTR_ALT_RE = re.compile(r"""alt\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)
_MD_LINK_RE = re.compile(r"(?<!!)\[([^\]]+)\]\((https?://[^)\s]+)\)")


def _clean_image_src(raw_src: str) -> str:
    src = raw_src.strip()
    if src.startswith("<") and ">" in src:
        src = src[1 : src.find(">")].strip()
    elif " " in src and not src.lower().startswith("data:"):
        src = src.split(" ", 1)[0].strip().strip('"').strip("'")
    return src


def _extract_media_and_links_outside_code(
    text: str,
    *,
    is_dark: bool,
    image_collector: list[str] | None,
) -> tuple[str, list[str]]:
    """Replace Markdown `![alt](src)`, raw `<img>`, and links outside backticks with placeholders."""
    link_fg = "#93C5FD" if is_dark else "#1D4ED8"
    caption_fg = "#94A3B8" if is_dark else "#475569"
    border = "#2E3440" if is_dark else "#CBD5E1"
    media_htmls: list[str] = []

    def _add_img(alt: str, raw_src: str) -> str:
        src = _clean_image_src(raw_src)
        if not src:
            return html.escape(alt)
        if image_collector is not None and src not in image_collector:
            image_collector.append(src)
        idx = len(media_htmls)
        esc_src = html.escape(src, quote=True)
        esc_alt = html.escape(alt.strip() or "Hình minh họa", quote=True)
        cap_html = (
            f'<div style="font-size:12px;color:{caption_fg};font-style:italic;margin-top:4px;">{esc_alt}</div>'
            if alt.strip()
            else ""
        )
        media_htmls.append(
            f'<div style="margin:8px 0;text-align:center;">'
            f'<img src="{esc_src}" alt="{esc_alt}" style="border:1px solid {border};border-radius:6px;"/>'
            f"{cap_html}</div>"
        )
        return f"@@MEDIAIMG{idx}@@"

    def _add_link(label: str, url: str) -> str:
        idx = len(media_htmls)
        esc_url = html.escape(url.strip(), quote=True)
        esc_lbl = html.escape(label.strip())
        media_htmls.append(
            f'<a href="{esc_url}" style="color:{link_fg};text-decoration:underline;">{esc_lbl}</a>'
        )
        return f"@@MEDIAIMG{idx}@@"

    def _process_chunk(chunk: str) -> str:
        res = _MD_IMAGE_RE.sub(lambda m: _add_img(m.group(1), m.group(2)), chunk)

        def _sub_raw_img(m: re.Match[str]) -> str:
            attrs = m.group(1)
            sm = _HTML_ATTR_SRC_RE.search(attrs)
            if sm is None:
                return m.group(0)
            src = next((g for g in sm.groups() if g), "")
            am = _HTML_ATTR_ALT_RE.search(attrs)
            alt = next((g for g in am.groups() if g), "") if am else ""
            return _add_img(alt, src)

        res = _HTML_IMG_RE.sub(_sub_raw_img, res)
        res = _MD_LINK_RE.sub(lambda m: _add_link(m.group(1), m.group(2)), res)
        return res

    out_parts: list[str] = []
    pos = 0
    n = len(text)
    while pos < n:
        if text[pos] == "`":
            ticks = 1
            while pos + ticks < n and text[pos + ticks] == "`":
                ticks += 1
            fence = "`" * ticks
            close = text.find(fence, pos + ticks)
            if close >= 0:
                out_parts.append(text[pos : close + ticks])
                pos = close + ticks
                continue
        next_tick = text.find("`", pos)
        chunk = text[pos:] if next_tick < 0 else text[pos:next_tick]
        out_parts.append(_process_chunk(chunk))
        if next_tick < 0:
            break
        pos = next_tick

    return "".join(out_parts), media_htmls


def _format_inline(
    text: str,
    is_dark: bool,
    image_collector: list[str] | None = None,
) -> str:
    media_masked, media_htmls = _extract_media_and_links_outside_code(
        text,
        is_dark=is_dark,
        image_collector=image_collector,
    )
    masked, math_htmls = replace_inline_math_with_placeholders(media_masked, dark=is_dark)
    escaped = html.escape(masked)
    code_bg = "#313244" if is_dark else "#E2E8F0"
    code_fg = "#F9E2AF" if is_dark else "#0F172A"
    bold_fg = "#F9E2AF" if is_dark else "#0F172A"
    em_fg = "#CBA6F7" if is_dark else "#4338CA"

    code_placeholders: list[str] = []

    def _sub_code(m: re.Match[str]) -> str:
        idx = len(code_placeholders)
        code_placeholders.append(
            f'<code style="background:{code_bg};color:{code_fg};padding:1px 6px;'
            f'border-radius:4px;font-family:Consolas,monospace;font-size:0.92em;">'
            f"{m.group(1)}</code>"
        )
        return f"@@CODE{idx}@@"

    escaped = re.sub(r"`([^`]+)`", _sub_code, escaped)
    escaped = re.sub(
        r"\*\*(.+?)\*\*",
        rf'<strong style="color:{bold_fg};font-weight:700;">\1</strong>',
        escaped,
    )
    escaped = re.sub(
        r"__(.+?)__",
        rf'<strong style="color:{bold_fg};font-weight:700;">\1</strong>',
        escaped,
    )
    escaped = re.sub(
        r"(?<!\*)\*([^*]+?)\*(?!\*)",
        rf'<em style="color:{em_fg};">\1</em>',
        escaped,
    )
    for idx, replacement in enumerate(media_htmls):
        escaped = escaped.replace(f"@@MEDIAIMG{idx}@@", replacement)
    for idx, replacement in enumerate(math_htmls):
        escaped = escaped.replace(f"@@MATH{idx}@@", replacement)
    for idx, replacement in enumerate(code_placeholders):
        escaped = escaped.replace(f"@@CODE{idx}@@", replacement)
    return escaped


def render_professor_html(markdown_text: str, dark: bool = False) -> str:
    """Render AI Professor Markdown explanations into clean, high-contrast HTML."""
    rendered_html, _media = render_professor_html_with_media(markdown_text, dark=dark)
    return rendered_html


def render_professor_html_with_media(
    markdown_text: str,
    *,
    dark: bool = False,
) -> tuple[str, dict[str, Any]]:
    """Render Markdown + KaTeX + SVG/Images into HTML plus extracted media descriptors."""
    raw = (markdown_text or "").replace("\r\n", "\n").strip()
    if not raw:
        raw = "> Chưa có nội dung bài giảng."

    svgs: dict[str, str] = {}
    images: list[str] = []

    def _register_svg(svg_xml: str, caption: str = "Sơ đồ minh họa") -> str:
        uri = f"ai-svg://svg_{len(svgs)}"
        svgs[uri] = svg_xml
        esc_cap = html.escape(caption)
        return (
            f'<div style="margin:12px 0;text-align:center;">'
            f'<img src="{uri}" alt="{esc_cap}"/>'
            f"</div>"
        )

    bg = "#181B24" if dark else "#FFFFFF"
    fg = "#E6EDF3" if dark else "#1E293B"
    muted = "#94A3B8" if dark else "#475569"
    h1_fg = "#89B4FA" if dark else "#1D4ED8"
    h2_fg = "#A6E3A1" if dark else "#0F766E"
    h3_fg = "#CBA6F7" if dark else "#4338CA"
    h4_fg = "#F9E2AF" if dark else "#B45309"
    border = "#2E3440" if dark else "#CBD5E1"
    quote_bg = "#1F2433" if dark else "#F0F9FF"
    quote_border = "#60A5FA" if dark else "#0284C7"
    pre_bg = "#11141C" if dark else "#F1F5F9"
    th_bg = "#252B3B" if dark else "#E2E8F0"
    td_even = "#1D2230" if dark else "#F8FAFC"

    lines = raw.split("\n")
    out: list[str] = []
    i = 0
    in_ul = False
    in_ol = False

    def close_lists() -> None:
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Fenced code or inline SVG diagram block
        if stripped.startswith("```"):
            close_lists()
            fence_lang = stripped[3:].strip().lower()
            raw_block_lines: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                raw_block_lines.append(lines[i])
                i += 1
            raw_block = "\n".join(raw_block_lines)
            if fence_lang == "svg" or (
                not fence_lang and raw_block.lstrip().lower().startswith("<svg")
            ):
                out.append(_register_svg(raw_block))
            else:
                out.append(
                    f'<pre style="background:{pre_bg};border:1px solid {border};border-radius:8px;'
                    f'padding:12px 14px;overflow-x:auto;font-family:Consolas,monospace;font-size:13px;line-height:1.5;">'
                    + "\n".join(html.escape(ln) for ln in raw_block_lines)
                    + "</pre>"
                )
            i += 1
            continue

        # Raw standalone <svg ...>...</svg> block outside code fences
        if stripped.lower().startswith("<svg"):
            close_lists()
            svg_lines: list[str] = [line]
            if "</svg>" not in stripped.lower():
                i += 1
                while i < len(lines) and "</svg>" not in lines[i].lower():
                    svg_lines.append(lines[i])
                    i += 1
                if i < len(lines):
                    svg_lines.append(lines[i])
            out.append(_register_svg("\n".join(svg_lines)))
            i += 1
            continue

        # Display math blocks: $$...$$ or \[...\] (single-line or multi-line)
        if stripped.startswith("$$"):
            close_lists()
            if len(stripped) > 4 and stripped.endswith("$$"):
                formula = stripped[2:-2].strip()
                out.append(latex_expr_to_html(formula, display=True, dark=dark))
                i += 1
                continue
            math_lines: list[str] = [stripped[2:]]
            i += 1
            while i < len(lines) and "$$" not in lines[i]:
                math_lines.append(lines[i])
                i += 1
            if i < len(lines):
                before_end = lines[i].split("$$", 1)[0]
                if before_end.strip():
                    math_lines.append(before_end)
                i += 1
            out.append(latex_expr_to_html("\n".join(math_lines).strip(), display=True, dark=dark))
            continue

        if stripped.startswith("\\["):
            close_lists()
            if stripped.endswith("\\]") and len(stripped) > 4:
                formula = stripped[2:-2].strip()
                out.append(latex_expr_to_html(formula, display=True, dark=dark))
                i += 1
                continue
            math_lines = [stripped[2:]]
            i += 1
            while i < len(lines) and "\\]" not in lines[i]:
                math_lines.append(lines[i])
                i += 1
            if i < len(lines):
                before_end = lines[i].split("\\]", 1)[0]
                if before_end.strip():
                    math_lines.append(before_end)
                i += 1
            out.append(latex_expr_to_html("\n".join(math_lines).strip(), display=True, dark=dark))
            continue

        if not stripped:
            close_lists()
            i += 1
            continue

        # Horizontal rule
        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", stripped):
            close_lists()
            out.append(f'<hr style="border:none;border-top:1px solid {border};margin:14px 0;"/>')
            i += 1
            continue

        # Markdown table
        if "|" in stripped and i + 1 < len(lines) and re.match(r"^\s*\|?[\s:\-|]+\|[\s:\-|]*$", lines[i + 1]):
            close_lists()
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and "|" in lines[i].strip() and lines[i].strip():
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            tbl = [
                f'<table style="width:100%;border-collapse:collapse;margin:12px 0;font-size:13.5px;border:1px solid {border};">',
                "<thead><tr>",
            ]
            for h in headers:
                tbl.append(
                    f'<th style="background:{th_bg};color:{fg};text-align:left;padding:8px 10px;'
                    f'border:1px solid {border};font-weight:700;">{_format_inline(h, dark, images)}</th>'
                )
            tbl.append("</tr></thead><tbody>")
            for r_idx, row in enumerate(rows):
                row_bg = td_even if r_idx % 2 == 1 else "transparent"
                tbl.append(f'<tr style="background:{row_bg};">')
                for c_idx in range(len(headers)):
                    cell = row[c_idx] if c_idx < len(row) else ""
                    tbl.append(
                        f'<td style="padding:7px 10px;border:1px solid {border};vertical-align:top;">'
                        f"{_format_inline(cell, dark, images)}</td>"
                    )
                tbl.append("</tr>")
            tbl.append("</tbody></table>")
            out.append("".join(tbl))
            continue

        # Headings
        hm = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if hm:
            close_lists()
            lvl = len(hm.group(1))
            text = _format_inline(hm.group(2).strip(), dark, images)
            if lvl == 1:
                out.append(
                    f'<h1 style="font-size:20px;color:{h1_fg};margin:6px 0 12px 0;'
                    f'padding-bottom:6px;border-bottom:1.5px solid {border};">{text}</h1>'
                )
            elif lvl == 2:
                out.append(
                    f'<h2 style="font-size:17px;color:{h2_fg};margin:18px 0 8px 0;'
                    f'padding-left:10px;border-left:4px solid {h2_fg};">{text}</h2>'
                )
            elif lvl == 3:
                out.append(f'<h3 style="font-size:15.5px;color:{h3_fg};margin:14px 0 6px 0;">{text}</h3>')
            else:
                out.append(f'<h4 style="font-size:14.5px;color:{h4_fg};margin:10px 0 4px 0;">{text}</h4>')
            i += 1
            continue

        # Blockquote
        if stripped.startswith(">"):
            close_lists()
            quote_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote_lines.append(_format_inline(lines[i].strip().lstrip(">").strip(), dark, images))
                i += 1
            out.append(
                f'<blockquote style="margin:10px 0;padding:10px 14px;background:{quote_bg};'
                f'border-left:4px solid {quote_border};border-radius:6px;color:{fg};">'
                + "<br/>".join(quote_lines)
                + "</blockquote>"
            )
            continue

        # Ordered list
        om = re.match(r"^(\d+)[.)]\s+(.+)$", stripped)
        if om:
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append('<ol style="margin:6px 0 12px 0;padding-left:22px;">')
                in_ol = True
            out.append(f'<li style="margin:5px 0;">{_format_inline(om.group(2), dark, images)}</li>')
            i += 1
            continue

        # Unordered list
        um = re.match(r"^[-*•●▸➤]\s+(.+)$", stripped)
        if um:
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append('<ul style="margin:6px 0 12px 0;padding-left:22px;">')
                in_ul = True
            out.append(f'<li style="margin:5px 0;">{_format_inline(um.group(1), dark, images)}</li>')
            i += 1
            continue

        # Paragraph
        close_lists()
        para_lines: list[str] = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith(("#", ">", "```", "$$", "\\["))
                or nxt.lower().startswith("<svg")
                or re.match(r"^(\d+[.)]|[-*•●▸➤])\s+", nxt)
                or re.match(r"^(-{3,}|\*{3,}|_{3,})$", nxt)
                or ("|" in nxt and i + 1 < len(lines) and re.match(r"^\s*\|?[\s:\-|]+\|[\s:\-|]*$", lines[i + 1]))
            ):
                break
            para_lines.append(nxt)
            i += 1
        out.append(
            '<p style="margin:0 0 10px 0;">'
            + "<br/>".join(_format_inline(p, dark, images) for p in para_lines)
            + "</p>"
        )

    close_lists()
    body = "\n".join(out)
    html_doc = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'></head>"
        f"<body style=\"background:{bg};color:{fg};font-family:'Segoe UI',Arial,sans-serif;"
        "font-size:14.5px;line-height:1.68;padding:12px 16px;margin:0;\">"
        f"{body}"
        f"<div style='margin-top:16px;font-size:11.5px;color:{muted};'></div>"
        "</body></html>"
    )
    return html_doc, {"svgs": svgs, "images": images}
