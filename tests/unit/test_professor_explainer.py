"""Unit tests for the AI Professor / Expert Deep-Understanding engine & persistence."""

from __future__ import annotations

from pathlib import Path

import fitz

from study_map_studio.export.professor_pdf_exporter import (
    MODE_FILE_SUFFIXES,
    build_professor_pdf_filename,
    export_professor_lecture_pdf,
    render_lecture_page_images,
    resolve_pdf_export_dir,
    sanitize_pdf_filename,
)
from study_map_studio.learning.media_renderer import render_markdown_into_browser
from study_map_studio.learning.professor_explainer import (
    PROFESSOR_MODES,
    SELECTION_AI_PROMPTS,
    build_offline_understanding_guide,
    build_professor_prompt,
    build_selection_prompt,
    render_professor_html,
    render_professor_html_with_media,
    serialize_mindmap_for_professor,
)
from study_map_studio.learning.structure_recall import render_feedback_html
from study_map_studio.mindmap.models import NodeData
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.widgets.answer_overlay import AnswerOverlay


def _build_sample_mindmap(app_ctx: AppContext) -> str:
    mm = app_ctx.mindmap_service.create_mindmap(app_ctx.workspace_id, "Sinh lý hô hấp")
    agg = app_ctx.mindmap_service.load_mindmap(mm.id)
    root_id = agg.root_node_id

    agg.nodes["b1"] = NodeData(
        id="b1",
        parent_id=root_id,
        title="Thông khí phổi",
        summary="Chênh lệch áp suất giữa khí quyển và phế nang tạo dòng khí",
        detail="Khi cơ hoành hạ xuống, thể tích lồng ngực tăng -> áp suất phế nang giảm theo định luật Boyle.",
        keywords=["Boyle", "cơ hoành", "áp suất âm"],
        sort_order=0,
        depth=1,
        node_type="branch",
    )
    agg.nodes["c1"] = NodeData(
        id="c1",
        parent_id="b1",
        title="Cơ chế hít vào",
        summary="Co cơ hoành và cơ liên sườn ngoài",
        detail="Là quá trình chủ động tiêu tốn năng lượng.",
        sort_order=0,
        depth=2,
        node_type="leaf",
    )
    agg.nodes["b2"] = NodeData(
        id="b2",
        parent_id=root_id,
        title="Trao đổi khí tại phổi",
        summary="Khuếch tán O2 và CO2 qua màng hô hấp theo bậc thang phân áp",
        keywords=["phân áp", "khuếch tán"],
        sort_order=1,
        depth=1,
        node_type="leaf",
    )
    app_ctx.mindmap_service.save_mindmap_state(
        mm.id,
        agg.nodes,
        root_id,
        agg.view_state,
    )
    return mm.id


def test_professor_prompt_and_offline_scaffold(app_ctx: AppContext) -> None:
    mm_id = _build_sample_mindmap(app_ctx)
    agg = app_ctx.mindmap_service.load_mindmap(mm_id)

    assert len(PROFESSOR_MODES) == 6
    full_tree = serialize_mindmap_for_professor(agg)
    assert "Thông khí phổi" in full_tree
    assert "định luật Boyle" in full_tree

    branch_only = serialize_mindmap_for_professor(agg, focus_node_id="b1")
    assert "Cơ chế hít vào" in branch_only
    assert "Trao đổi khí tại phổi" not in branch_only

    prompt = build_professor_prompt(
        agg,
        mode="deduce_without_rote",
        focus_node_id="b1",
        custom_question="Tại sao áp suất khoang màng phổi luôn âm?",
    )
    assert "GIÁO SƯ ĐẠI HỌC" in prompt
    assert "học vẹt" in prompt
    assert "Thông khí phổi" in prompt
    assert "Tại sao áp suất khoang màng phổi luôn âm?" in prompt

    scaffold = build_offline_understanding_guide(agg, mode="deep_mechanism")
    assert "Thông khí phổi" in scaffold
    assert "Trao đổi khí tại phổi" in scaffold
    assert "2 trụ cột" in scaffold


def test_render_professor_html_light_and_dark() -> None:
    md = (
        "# Bản chất gốc\n\n"
        "> Mẹo tư duy: **P tăng khi V giảm** (định luật `Boyle`).\n\n"
        "| Khâu | Cơ chế | Kết quả |\n"
        "|---|---|---|\n"
        "| Hít vào | Cơ hoành hạ | Áp suất *giảm* |\n\n"
        "- Bước 1: Co cơ\n"
        "- Bước 2: Khí vào\n\n"
        "```text\nP1 * V1 = P2 * V2\n```\n"
    )
    light_html = render_professor_html(md, dark=False)
    dark_html = render_professor_html(md, dark=True)

    assert "background:#FFFFFF" in light_html
    assert "background:#181B24" in dark_html
    assert "<table" in light_html and "<blockquote" in light_html
    assert "Boyle" in dark_html and "P1 * V1 = P2 * V2" in light_html


def test_professor_explanations_persist_alongside_word_bank(app_ctx: AppContext) -> None:
    mm_id = _build_sample_mindmap(app_ctx)

    app_ctx.mindmap_service.save_mindmap_word_bank(mm_id, ["áp suất âm", "cơ hoành"])
    saved = app_ctx.mindmap_service.save_mindmap_explanation(
        mm_id,
        key="deep_mechanism:all",
        mode="deep_mechanism",
        focus_node_id="",
        focus_title="Sinh lý hô hấp",
        content_md="## Cơ chế\nKhông khí đi từ nơi áp suất cao đến thấp.",
        source="pasted",
    )
    assert "deep_mechanism:all" in saved

    reloaded = app_ctx.mindmap_service.load_mindmap(mm_id)
    assert reloaded.word_bank == ["áp suất âm", "cơ hoành"]
    assert "deep_mechanism:all" in reloaded.ai_explanations
    assert "áp suất cao đến thấp" in reloaded.ai_explanations["deep_mechanism:all"]["content_md"]

    exported = app_ctx.mindmap_service.export_schema_document(mm_id).model_dump(mode="json")
    assert exported["word_bank"] == ["áp suất âm", "cơ hoành"]
    assert "deep_mechanism:all" in exported["ai_explanations"]

    after_del = app_ctx.mindmap_service.delete_mindmap_explanation(mm_id, "deep_mechanism:all")
    assert "deep_mechanism:all" not in after_del
    reloaded2 = app_ctx.mindmap_service.load_mindmap(mm_id)
    assert reloaded2.word_bank == ["áp suất âm", "cơ hoành"]
    assert reloaded2.ai_explanations == {}


def _count_non_bg_pixels(img, bg_hex: str) -> int:
    from PySide6.QtGui import QColor

    bg_rgb = QColor(bg_hex).rgb()
    hits = 0
    for y in range(0, img.height(), 8):
        for x in range(0, img.width(), 8):
            if img.pixel(x, y) != bg_rgb:
                hits += 1
    return hits


def test_professor_pdf_filename_includes_method_and_caps_length() -> None:
    assert set(MODE_FILE_SUFFIXES) == set(PROFESSOR_MODES)
    assert len(set(MODE_FILE_SUFFIXES.values())) == len(PROFESSOR_MODES)

    short_name = build_professor_pdf_filename("Câu 01: Thông khí phổi?", "deep_mechanism")
    assert short_name == "GiaoSuAI_Câu 01 Thông khí phổi_BanChat_CoChe.pdf"

    names_across_modes = {
        build_professor_pdf_filename("Thông khí phổi", m) for m in PROFESSOR_MODES
    }
    assert len(names_across_modes) == len(PROFESSOR_MODES)

    very_long_title = (
        "Câu 15: Trình bày thật chi tiết cơ chế điều hòa hô hấp theo phân áp O2 CO2 pH máu "
        "tại trung tâm hô hấp hành não và cầu não cùng các thụ thể hóa học ngoại biên và trung ương "
        "trong mọi tình huống lâm sàng phức tạp nhất"
    )
    for m, suffix in MODE_FILE_SUFFIXES.items():
        fname = build_professor_pdf_filename(very_long_title, m)
        assert fname.endswith(f"_{suffix}.pdf")
        assert len(Path(fname).stem) <= 64
        for bad in '<>:"/\\|?*':
            assert bad not in fname


def test_resolve_pdf_export_dir_creates_subject_subfolder(app_ctx: AppContext, tmp_path: Path) -> None:
    custom_root = tmp_path / "CustomPDF"
    fallback_root = tmp_path / "DefaultExports"

    resolved_custom = resolve_pdf_export_dir(
        str(custom_root),
        fallback_root,
        "Sinh lý học: Cơ chế?",
        create=True,
    )
    assert resolved_custom == custom_root / "Sinh lý học Cơ chế"
    assert resolved_custom.is_dir()

    resolved_fallback = resolve_pdf_export_dir(
        "",
        fallback_root,
        "Giải phẫu học",
        create=True,
    )
    assert resolved_fallback == fallback_root / "Giải phẫu học"
    assert resolved_fallback.is_dir()

    resolved_no_subject = resolve_pdf_export_dir(str(custom_root), fallback_root, "", create=True)
    assert resolved_no_subject == custom_root

    subj = app_ctx.subject_service.create_subject(app_ctx.workspace_id, "Sinh lý Y học")
    mm = app_ctx.mindmap_service.create_mindmap(app_ctx.workspace_id, "Câu 01", subject_id=subj.id)
    loaded = app_ctx.mindmap_service.load_mindmap(mm.id)
    assert loaded.subject_name == "Sinh lý Y học"


def test_export_professor_lecture_pdf_via_images_multipage_and_themes(qapp, tmp_path) -> None:
    assert sanitize_pdf_filename('Câu 01: Hô hấp / Áp suất?*') == "Câu 01 Hô hấp Áp suất"
    assert sanitize_pdf_filename("///") == "GiaoSuAI_BaiGiang"

    sections = "\n\n".join(
        f"## Phần {idx}: Cơ chế suy luận tầng {idx}\n\n"
        f"> **Mẹo bản chất {idx}:** Khi thể tích tăng thì áp suất *giảm* theo định luật `Boyle`.\n\n"
        "| Bước | Cơ chế sinh lý | Hệ quả |\n"
        "|---|---|---|\n"
        f"| {idx}.1 | Co cơ hoành | Hạ vòm hoành, tăng đường kính dọc |\n"
        f"| {idx}.2 | Áp suất khoang màng phổi âm thêm | Phổi nở theo lồng ngực |\n\n"
        "- Nhánh A: Luôn kiểm tra chênh lệch áp suất trước.\n"
        "- Nhánh B: Đối chiếu quy luật bù trừ."
        for idx in range(1, 10)
    )

    light_imgs = render_lecture_page_images(
        sections,
        title="Sinh lý hô hấp — Toàn bài",
        subtitle="🧠 Giải mã bản chất • 15/12/2026",
        dark=False,
        dpi=150,
    )
    assert len(light_imgs) >= 2
    for img in light_imgs:
        assert _count_non_bg_pixels(img, "#FFFFFF") > 50

    dark_imgs = render_lecture_page_images(
        sections,
        title="Sinh lý hô hấp — Bản tối",
        subtitle="🗝️ Tự suy luận",
        dark=True,
        dpi=150,
    )
    assert len(dark_imgs) >= 2
    for img in dark_imgs:
        assert _count_non_bg_pixels(img, "#181B24") > 50

    out_pdf, page_count = export_professor_lecture_pdf(
        sections,
        tmp_path / "lecture_image_based.pdf",
        title="Sinh lý hô hấp — Toàn bài",
        subtitle="🧠 Giải mã bản chất • 15/12/2026",
        dark=False,
        dpi=150,
    )
    assert out_pdf.is_file()
    assert page_count == len(light_imgs)
    doc = fitz.open(str(out_pdf))
    try:
        assert doc.page_count == page_count
        for page_idx in range(doc.page_count):
            assert len(doc[page_idx].get_images()) == 1
    finally:
        doc.close()


def test_katex_latex_rendering_arrows_formulas_and_currency(qapp, tmp_path: Path) -> None:
    md = (
        "# Sơ đồ tư duy & Công thức\n\n"
        "- Mạch ý: $\\rightarrow$ Thân bài 1 (Phạm vi - 3đ) $\\rightarrow$ Thân bài 2\n"
        "- Cân bằng: $CO_2 + H_2O \\rightleftharpoons H^+ + HCO_3^-$\n"
        "- Điều kiện: $\\Delta P \\ge 2\\text{ mmHg}$ và \\(\\alpha + \\beta \\approx \\gamma\\)\n"
        "- Vector & đóng khung: $\\vec{F} = m \\cdot a$ và $\\boxed{\\text{Đáp án A}}$\n"
        "- Giá tiền tham khảo: $100 và $200 (không phải công thức)\n"
        "- Mã nguồn giữ nguyên: `$\\rightarrow$`\n\n"
        "$$\\frac{P_1 V_1}{T_1} = \\frac{P_2 V_2}{T_2}$$\n\n"
        "\\[\\sqrt{a^2 + b^2} \\text{ và } \\begin{cases}x > 0 \\\\ y < 1\\end{cases}\\]\n"
    )
    rendered = render_professor_html(md, dark=False)

    assert "→ Thân bài 1 (Phạm vi - 3đ) → Thân bài 2" in rendered
    assert "⇌" in rendered
    assert "CO<sub" in rendered and "HCO<sub" in rendered and "<sup" in rendered
    assert "Δ" in rendered and "≥ 2 mmHg" in rendered
    assert "α + β ≈ γ" in rendered
    assert "Đáp án A" in rendered and "border:1.5px solid" in rendered
    assert "Giá tiền tham khảo: $100 và $200" in rendered
    assert "$\\rightarrow$</code>" in rendered
    assert "<table" in rendered and "P<sub" in rendered and "T<sub" in rendered
    assert "√(" in rendered and "&#x7B;" in rendered

    # Tab 2 AI feedback renderer also converts KaTeX without mangling subscripts into <em>
    fb_html = render_feedback_html(
        "Cơ chế: $\\rightarrow$ Khuếch tán $O_2$ và $CO_2$ ($\\Delta P \\ge 60$).",
        is_dark=True,
    )
    assert "→ Khuếch tán" in fb_html
    assert "O<sub" in fb_html and "CO<sub" in fb_html
    assert "<em>2</em>" not in fb_html

    # Export KaTeX lecture to image-based PDF cleanly
    katex_pdf, pages = export_professor_lecture_pdf(
        md,
        tmp_path / "katex_lecture.pdf",
        title="Kiểm tra KaTeX",
        dark=False,
        dpi=150,
    )
    assert pages >= 1 and katex_pdf.is_file()
    with fitz.open(str(katex_pdf)) as pdf_doc:
        assert pdf_doc.page_count == pages
        assert len(pdf_doc[0].get_images()) == 1


def test_selection_prompts_and_answer_overlay(qtbot) -> None:
    from PySide6.QtCore import QRect

    assert len(SELECTION_AI_PROMPTS) >= 6
    ids = [p["id"] for p in SELECTION_AI_PROMPTS]
    assert "explain_deep" in ids and "meaning_role" in ids

    prompt = build_selection_prompt(
        "Áp suất khoang màng phổi luôn âm từ -4 đến -7 mmHg.",
        action_id="meaning_role",
        topic_title="Thông khí phổi",
        lecture_context="## Thông khí phổi\nCần chênh lệch áp suất để khí vào phế nang.",
        custom_question="Nếu tràn khí màng phổi thì mất cơ chế này ra sao?",
    )
    assert "Áp suất khoang màng phổi luôn âm" in prompt
    assert "Thông khí phổi" in prompt
    assert "tràn khí màng phổi" in prompt

    overlay = AnswerOverlay(width=460, theme="light")
    qtbot.addWidget(overlay)
    avail = QRect(0, 0, 1440, 900)
    hidden, shown = overlay.compute_rects(avail)
    assert hidden.left() > avail.right()
    assert shown.right() == avail.right()
    assert shown.width() == 460
    assert shown.height() == 900

    overlay.slide_in(animated=False, avail=avail)
    assert overlay.isVisible() is True

    captured_widths: list[int] = []
    overlay.width_changed.connect(captured_widths.append)
    overlay.apply_resized_width(540, avail)
    overlay.commit_resized_width()
    assert overlay.overlay_width() == 540
    assert captured_widths == [540]

    overlay.render_markdown("## Ý nghĩa\nGiúp phổi **giãn nở** theo lồng ngực ($P_1 \\rightarrow P_2$).")
    assert "giãn nở" in overlay.to_plain_text()
    assert "→" in overlay.to_plain_text()

    overlay.set_theme("dark")
    assert "#181b24" in overlay.viewer.toHtml().lower()

    overlay.slide_out(animated=False)
    assert overlay.isVisible() is False
    overlay.dispose()


def test_render_inline_svg_base64_local_images_overlay_paste_and_pdf(
    qtbot, app_ctx: AppContext, tmp_path: Path
) -> None:
    import base64

    from PySide6.QtCore import QBuffer, QIODevice, QMimeData, QUrl
    from PySide6.QtGui import QColor, QImage, QTextDocument
    from PySide6.QtWidgets import QTextBrowser

    from study_map_studio.ui.widgets.professor_explainer_widget import _RichPasteTextEdit

    mm_id = _build_sample_mindmap(app_ctx)
    agg = app_ctx.mindmap_service.load_mindmap(mm_id)
    prof_prompt = build_professor_prompt(agg, mode="deep_mechanism")
    assert "```svg" in prof_prompt
    sel_prompt = build_selection_prompt("Cơ chế thông khí", topic_title="Hô hấp")
    assert "```svg" in sel_prompt

    # Create a real local PNG and base64 PNG URI
    sample_png = QImage(40, 24, QImage.Format.Format_ARGB32)
    sample_png.fill(QColor("#0B6E8C"))
    local_png = tmp_path / "diagram_local.png"
    assert sample_png.save(str(local_png), "PNG")

    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    sample_png.save(buf, "PNG")
    b64_str = base64.b64encode(bytes(buf.data())).decode("ascii")
    buf.close()
    data_uri = f"data:image/png;base64,{b64_str}"

    md = (
        "# Minh họa cơ chế\n\n"
        "```svg\n"
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 140">\n'
        '  <rect x="10" y="20" width="140" height="50" rx="8" fill="#DBEAFE" stroke="#1D4ED8"/>\n'
        '  <text x="25" y="50" font-size="14" fill="#1E293B">Hít vào &amp; Co cơ</text>\n'
        "</svg>\n"
        "```\n\n"
        f"![Ảnh Base64]({data_uri})\n\n"
        f'<img src="{local_png.as_uri()}" alt="Ảnh cục bộ"/>\n'
    )

    html_out, media = render_professor_html_with_media(md, dark=False)
    assert "ai-svg://svg_0" in html_out
    assert "ai-svg://svg_0" in media["svgs"]
    assert data_uri in media["images"]
    assert local_png.as_uri() in media["images"]

    browser = QTextBrowser()
    qtbot.addWidget(browser)
    _m, pending = render_markdown_into_browser(
        browser,
        md,
        dark=False,
        cache_dir=tmp_path / "img_cache",
    )
    assert pending == []

    doc = browser.document()
    for res_uri in ("ai-svg://svg_0", data_uri, local_png.as_uri()):
        res = doc.resource(QTextDocument.ResourceType.ImageResource, QUrl(res_uri))
        assert isinstance(res, QImage)
        assert not res.isNull() and res.width() > 0

    overlay = AnswerOverlay(width=480, theme="dark", cache_dir=tmp_path / "img_cache")
    qtbot.addWidget(overlay)
    overlay.render_markdown(md)
    ov_svg = overlay.viewer.document().resource(
        QTextDocument.ResourceType.ImageResource, QUrl("ai-svg://svg_0")
    )
    assert isinstance(ov_svg, QImage) and not ov_svg.isNull()
    overlay.dispose()

    # Verify PDF export renders pages cleanly with SVG + PNG embedded
    out_pdf, pages = export_professor_lecture_pdf(
        md,
        tmp_path / "lecture_with_svg.pdf",
        title="Sơ đồ minh họa",
        dark=False,
        dpi=150,
    )
    assert pages >= 1 and out_pdf.is_file()

    # Verify rich paste handles clipboard QImage and HTML <img> tags
    paste_ed = _RichPasteTextEdit()
    qtbot.addWidget(paste_ed)
    mime_img = QMimeData()
    mime_img.setImageData(sample_png)
    paste_ed.insertFromMimeData(mime_img)
    assert "![Hình minh họa](data:image/png;base64," in paste_ed.toPlainText()

    paste_ed.clear()
    mime_html = QMimeData()
    mime_html.setText("Giải thích nhanh")
    mime_html.setHtml(f'<p>Giải thích nhanh</p><img src="{local_png.as_uri()}" alt="Sơ đồ tim"/>')
    paste_ed.insertFromMimeData(mime_html)
    assert f"![Sơ đồ tim]({local_png.as_uri()})" in paste_ed.toPlainText()
