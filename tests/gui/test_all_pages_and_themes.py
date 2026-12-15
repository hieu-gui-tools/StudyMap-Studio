"""GUI integration tests covering all 11 FluentWindow pages, Light/Dark themes & Phase 2-5 dialogs."""

from __future__ import annotations

import json

import fitz
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QIcon, QWheelEvent
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QWidget

from study_map_studio.ai_prompt.import_service import MindmapImportService
from study_map_studio.ai_prompt.json_validator import repair_and_validate_mindmap_json
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.dialogs.ai_studio_dialog import AIStudioDialog
from study_map_studio.ui.dialogs.export_studio_dialog import ExportStudioDialog
from study_map_studio.ui.widgets.structure_recall_widget import FlowLayout, StructureRecallWidget
from study_map_studio.ui.windows.main_window import StudyMapMainWindow


def _avg_luma(widget: QWidget) -> float:
    img = widget.grab().toImage()
    total, count = 0.0, 0
    for y in range(0, img.height(), 14):
        for x in range(0, img.width(), 14):
            c = img.pixelColor(x, y)
            total += 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
            count += 1
    return total / max(1, count)


def test_all_11_pages_light_dark_and_phase2_to_5_interactions(
    qtbot, app_ctx: AppContext
) -> None:
    outline_id = app_ctx.demo_service.seed_physiology_demo(app_ctx.workspace_id)
    rows, _ = app_ctx.outline_service.get_outline_questions(outline_id)
    mm_id = rows[0].mindmap_id
    assert mm_id is not None

    win = StudyMapMainWindow(app_ctx, QIcon())
    qtbot.addWidget(win)
    win.resize(1200, 760)
    win.show()
    qtbot.wait(35)

    # Navigate across ALL 11 pages and verify Light/Dark luminance on new pages
    pages_to_visit = [
        win.dashboard_page,
        win.subjects_page,
        win.outlines_page,
        win.mindmap_page,
        win.library_page,
        win.documents_page,
        win.study_center_page,
        win.flashcards_page,
        win.quiz_page,
        win.planner_analytics_page,
        win.settings_page,
    ]
    for page in pages_to_visit:
        win.switchTo(page)
        qtbot.wait(15)

    win.apply_theme("light", persist=True)
    for page in (win.documents_page, win.flashcards_page, win.planner_analytics_page):
        win.switchTo(page)
        qtbot.wait(20)
        assert _avg_luma(page) > 180.0

    win.apply_theme("dark", persist=True)
    for page in (win.documents_page, win.flashcards_page, win.planner_analytics_page):
        win.switchTo(page)
        qtbot.wait(20)
        assert _avg_luma(page) < 75.0

    # Study Center: Hide/Reveal mode & Reveal Next
    win.switchTo(win.study_center_page)
    qtbot.wait(20)
    win.study_center_page._hide_children_nodes()
    assert len(win.study_center_page._masked_ids) >= 5
    before_mask = len(win.study_center_page._masked_ids)
    win.study_center_page._reveal_next_node()
    assert len(win.study_center_page._masked_ids) == before_mask - 1

    # Study Center & Quiz Center: Cascading Subject / Topic / Outline Set filters
    subj2 = app_ctx.subject_service.create_subject(app_ctx.workspace_id, "Sinh hóa thử nghiệm")
    win.study_center_page.refresh_data()
    sc_bar = win.study_center_page.filter_bar
    assert sc_bar.outline_combo.findData(outline_id) >= 1
    sc_bar.set_filters(outline_set_id=outline_id)
    assert win.study_center_page.mm_combo.count() == 1
    sc_bar.set_filters(subject_id=subj2.id)
    assert win.study_center_page.mm_combo.currentData() is None
    assert win.study_center_page.controller.mindmap_id == ""
    sc_bar.reset_filters()
    assert win.study_center_page.mm_combo.count() >= 2

    # Study Center: Filter toggle badge, Recall panel toggle, and Expand Study Area
    base_canvas_h = win.study_center_page.canvas.height()
    sc_bar.set_filters(outline_set_id=outline_id)
    win.study_center_page.toggle_filter_btn.click()
    assert sc_bar.isVisible() is False
    assert "●" in win.study_center_page.toggle_filter_btn.text()
    win.study_center_page.toggle_filter_btn.click()
    assert sc_bar.isVisible() is True
    assert win.study_center_page.toggle_filter_btn.text() == "🔎 Lọc"

    win.study_center_page.toggle_recall_btn.click()
    assert win.study_center_page.recall_card.isVisible() is False
    win.study_center_page.toggle_recall_btn.click()
    assert win.study_center_page.recall_card.isVisible() is True

    win.study_center_page.set_study_area_expanded(True)
    qtbot.wait(25)
    assert win.study_center_page.header.isVisible() is False
    assert sc_bar.isVisible() is False
    assert win.study_center_page.tabs.tabBar().isVisible() is False
    assert win.study_center_page.canvas.height() > base_canvas_h
    win.study_center_page.set_study_area_expanded(False)
    qtbot.wait(20)
    assert win.study_center_page.header.isVisible() is True
    assert sc_bar.isVisible() is True
    assert win.study_center_page.tabs.tabBar().isVisible() is True
    sc_bar.reset_filters()

    win.switchTo(win.quiz_page)
    win.quiz_page.refresh_data()
    qtbot.wait(20)
    qz_bar = win.quiz_page.filter_bar
    qz_bar.set_filters(outline_set_id=outline_id)
    assert win.quiz_page.mm_combo.count() == 1
    win.quiz_page.quiz_title_edit.setText("Đề lọc theo Bộ đề cương")
    win.quiz_page._generate_quiz()
    assert win.quiz_page.quiz_list.count() == 1
    qz_bar.set_filters(subject_id=subj2.id)
    assert win.quiz_page.quiz_list.count() == 0
    qz_bar.reset_filters()
    assert win.quiz_page.quiz_list.count() == 1

    # Quiz Center: Filter toggle & Expand Quiz Area
    win.quiz_page.toggle_filter_btn.click()
    assert qz_bar.isVisible() is False
    win.quiz_page.toggle_filter_btn.click()
    assert qz_bar.isVisible() is True

    win.quiz_page.set_quiz_area_expanded(True)
    qtbot.wait(25)
    assert win.quiz_page.header.isVisible() is False
    assert qz_bar.isVisible() is False
    assert win.quiz_page.left_card.isVisible() is False
    win.quiz_page.set_quiz_area_expanded(False)
    qtbot.wait(20)
    assert win.quiz_page.header.isVisible() is True
    assert qz_bar.isVisible() is True
    assert win.quiz_page.left_card.isVisible() is True

    # Flashcards: Auto-generate & Flip
    win.switchTo(win.flashcards_page)
    app_ctx.flashcard_service.generate_from_mindmap(app_ctx.workspace_id, mm_id)
    win.flashcards_page.refresh_cards()
    assert len(win.flashcards_page._cards) >= 5
    win.flashcards_page._flip_card()
    assert win.flashcards_page._flipped is True

    # Export Studio Dialog: live preview renders non-null pixmap
    exp_dlg = ExportStudioDialog(app_ctx, mm_id, parent=win)
    qtbot.addWidget(exp_dlg)
    assert exp_dlg.preview_lbl.pixmap() is not None
    assert not exp_dlg.preview_lbl.pixmap().isNull()

    # AI Studio Dialog: prompt generation & JSON validation + tree preview
    ai_dlg = AIStudioDialog(
        app_ctx,
        win,
        initial_topic="Trao đổi khí",
        initial_source_text="Khuếch tán qua màng phế nang mao mạch.",
    )
    qtbot.addWidget(ai_dlg)
    assert ai_dlg.include_wordbank_chk.isChecked() is True
    assert "Trao đổi khí" in ai_dlg.prompt_preview.toPlainText()
    assert "word_bank" in ai_dlg.prompt_preview.toPlainText()
    ai_dlg.json_edit.setPlainText(
        json.dumps(
            {
                "schema_version": "1.0",
                "title": "Trao đổi khí",
                "root": {
                    "id": "r",
                    "title": "Trao đổi khí",
                    "children": [{"id": "c1", "title": "Định luật Fick", "children": []}],
                },
            },
            ensure_ascii=False,
        )
    )
    ai_dlg._validate_and_preview()
    assert ai_dlg.confirm_import_btn.isEnabled() is True
    assert ai_dlg.preview_tree.topLevelItemCount() == 1

    # Outlines Page: Export JSON button & Reorder with auto-renumber + Mindmap sync
    assert win.outlines_page.export_outline_json_btn.isEnabled() is True
    win.mindmap_page.load_mindmap(mm_id)
    win.switchTo(win.outlines_page)
    win.outlines_page.open_target(outline_id, rows[0].id)
    qtbot.wait(20)
    win.outlines_page._move_selected_question(1)
    qtbot.wait(20)
    assert win.outlines_page._questions[1].id == rows[0].id
    assert win.outlines_page._questions[1].question_number == "Câu 02"
    assert win.outlines_page._questions[0].question_number == "Câu 01"
    synced_agg = app_ctx.mindmap_service.load_mindmap(mm_id)
    assert synced_agg.title.startswith("Câu 02.")
    assert synced_agg.nodes[synced_agg.root_node_id].title.startswith("Câu 02.")
    assert win.mindmap_page.controller.title.startswith("Câu 02.")
    assert win.mindmap_page.controller.nodes[win.mindmap_page.controller.root_id].title.startswith(
        "Câu 02."
    )

    # Outlines Page: Starred filter checkbox
    win.outlines_page.fav_only_chk.setChecked(True)
    qtbot.wait(15)
    assert len(win.outlines_page._questions) == 0
    win.outlines_page.fav_only_chk.setChecked(False)
    qtbot.wait(15)
    assert len(win.outlines_page._questions) == 20

    # Study Center: Next/Prev question switcher + Star toggle + Starred ScopeFilterBar
    win.switchTo(win.study_center_page)
    mm2 = app_ctx.mindmap_service.create_mindmap(
        app_ctx.workspace_id, "Câu 01. Ý đầu", question_id=win.outlines_page._questions[0].id
    )
    win.study_center_page.refresh_data()
    assert win.study_center_page.mm_combo.count() >= 2
    assert win.study_center_page.next_mm_btn.isEnabled() is True
    win.study_center_page._step_mindmap(1)
    assert win.study_center_page.prev_mm_btn.isEnabled() is True
    win.study_center_page._toggle_current_star()
    assert win.study_center_page.star_mm_btn.text() == "★"
    win.study_center_page.filter_bar.starred_only_btn.setChecked(True)
    assert win.study_center_page.mm_combo.count() == 1
    win.study_center_page.filter_bar.reset_filters()

    # Study Center: Hide & Reveal defaults to Level 1 (deeper branches stay collapsed)
    hr_idx = win.study_center_page.mode_combo.findData("hide_reveal")
    win.study_center_page.mode_combo.setCurrentIndex(hr_idx)
    sc_ctrl = win.study_center_page.controller
    assert sc_ctrl.view_state.expanded_ids == {sc_ctrl.root_id}
    assert sc_ctrl.root_id not in win.study_center_page._masked_ids
    assert all(nid in win.study_center_page._masked_ids for nid in sc_ctrl.nodes if nid != sc_ctrl.root_id)

    # Study Center: 2-Stage Structure Recall & Branch Cloze Practice (Levels 1, 2, 3, All)
    mm_idx = win.study_center_page.mm_combo.findData(mm_id)
    assert mm_idx >= 0
    win.study_center_page.mm_combo.setCurrentIndex(mm_idx)
    win.study_center_page.tabs.setCurrentIndex(1)
    rp = win.study_center_page.recall_practice
    rp.set_depth_level(1)
    qtbot.wait(20)
    # Stage 1: inline '+' button exists on Root and adds branches directly without top toolbar
    root_item = rp.s1_scene.node_items[rp.s1_ctrl.root_id]
    assert root_item.show_quick_add is True
    for _ in range(3):
        # Invoke the exact callback triggered by clicking the inline '+' circle on Root
        rp.s1_scene._callbacks["add_child"](rp.s1_ctrl.root_id)
    # At depth=1, child cards should not display '+' (already at max depth)
    child_ids = [nid for nid in rp.s1_ctrl.nodes if nid != rp.s1_ctrl.root_id]
    assert len(child_ids) == 3
    assert all(rp.s1_scene.node_items[cid].show_quick_add is False for cid in child_ids)
    s1_res = rp.check_structure()
    assert s1_res is not None
    assert s1_res.is_exact_match is True
    assert s1_res.accuracy_percent == 100.0

    # At depth=2, Level 1 child cards DO display inline '+' so user can sprout Level 2 branches directly
    rp.set_depth_level(2)
    qtbot.wait(15)
    c1_id = rp.add_structure_child(parent_id=rp.s1_ctrl.root_id)
    assert c1_id is not None
    assert rp.s1_scene.node_items[c1_id].show_quick_add is True
    c1_sub = rp.add_structure_child(parent_id=c1_id)
    assert c1_sub is not None
    assert rp.s1_scene.node_items[c1_sub].show_quick_add is False

    # Stage 2: Smart multi-blank Cloze, modes, Word Bank, progressive 3-level hints & offline grading
    rp.set_stage(1)
    rp.set_depth_level(2)
    qtbot.wait(20)
    assert len(rp._s2_slots) > 3
    first_slot = rp._s2_slots[0]
    first_edits = rp._slot_blank_inputs[first_slot.node_id]
    assert first_edits
    assert rp._slot_inputs[first_slot.node_id] is first_edits[0]
    for b_idx, ed in enumerate(first_edits):
        ed.setText(first_slot.cloze_blanks[b_idx].answer)
    s2_res = rp.check_fill_offline()
    assert s2_res is not None
    assert s2_res.correct_count >= 1
    assert first_slot.expected_title[:6].lower() in rp.s2_ctrl.nodes[first_slot.node_id].title.lower()

    # 3-level progressive hint cycling on slot 2
    second_slot = rp._s2_slots[1]
    rp._toggle_single_hint(second_slot.node_id)
    assert "Mức 1" in rp._slot_hint_labels[second_slot.node_id].text()
    rp._toggle_single_hint(second_slot.node_id)
    assert "Mức 2" in rp._slot_hint_labels[second_slot.node_id].text()
    rp._toggle_single_hint(second_slot.node_id)
    assert "Mức 3" in rp._slot_hint_labels[second_slot.node_id].text()
    rp._toggle_single_hint(second_slot.node_id)
    assert not rp._slot_hint_labels[second_slot.node_id].isVisible()

    # Word Bank toggle + responsive height clamping + click expand + focus-out collapse + AI merge
    rp.s2_wordbank_btn.setChecked(True)
    qtbot.wait(20)
    assert rp.s2_wordbank_card.isVisible()
    assert rp._wordbank_expanded is False
    assert rp._s2_wordbank_scroll.maximumHeight() <= 72
    assert rp._s2_wordbank_layout.count() >= 1
    assert len(rp._wordbank_pills) >= 2

    # Expand shows more space; focusing a blank auto-collapses it back down cleanly
    rp._set_wordbank_expanded(True)
    qtbot.wait(10)
    assert rp._wordbank_expanded is True
    rp._focus_fill_slot(second_slot.node_id)
    second_edit = rp._slot_blank_inputs[second_slot.node_id][0]
    qtbot.wait(15)
    assert rp._wordbank_expanded is False
    assert rp._s2_wordbank_scroll.maximumHeight() <= 72
    assert all(not pill.isHidden() for _t, _tn, pill in rp._wordbank_pills)

    # Saving AI Word Bank terms merges AI distractors with auto terms
    rp._apply_saved_ai_wordbank(["Tác nhân gây nhiễu AI Alpha", "Chỉ số AI Beta"])
    qtbot.wait(15)
    assert rp._wb_ai_extra_count >= 2
    assert any(t == "Tác nhân gây nhiễu AI Alpha" for t, _tn, _p in rp._wordbank_pills)
    assert "AI +" in rp._wordbank_default_title()
    rp._focus_fill_slot(second_slot.node_id)
    qtbot.wait(10)
    assert rp._wordbank_expanded is False

    # Word Bank stays unfiltered while typing into blank opens floating autocomplete popup above blank
    sample_term, sample_norm, _ = rp._wordbank_pills[-1]
    prefix_len = max(2, min(len(sample_term) - 1, 5))
    sample_query = sample_term[:prefix_len]
    second_edit.setText(sample_query)
    qtbot.wait(15)
    # Word Bank keeps all pills visible (does not filter inside the Word Bank panel)
    assert all(not p.isHidden() for _t, _tn, p in rp._wordbank_pills)
    assert rp._suggestion_popup.isVisible() is True
    popup_items = [rp._suggestion_popup.item(i).text() for i in range(rp._suggestion_popup.count())]
    assert any(sample_term in txt for txt in popup_items)

    # Unaccented prefix still surfaces accented Vietnamese suggestions
    ascii_prefix = sample_norm[: max(2, min(len(sample_norm) - 1, 5))]
    second_edit.setText(ascii_prefix)
    qtbot.wait(15)
    assert rp._suggestion_popup.isVisible() is True
    popup_items_ascii = [
        rp._suggestion_popup.item(i).text() for i in range(rp._suggestion_popup.count())
    ]
    assert any(sample_term in txt for txt in popup_items_ascii)

    # Non-matching query hides popup without hiding Word Bank pills
    second_edit.setText("zzzz_khong_khop_999")
    qtbot.wait(15)
    assert rp._suggestion_popup.isVisible() is False
    assert all(not p.isHidden() for _t, _tn, p in rp._wordbank_pills)

    # Clearing query hides popup cleanly
    second_edit.setText("")
    qtbot.wait(15)
    assert rp._suggestion_popup.isVisible() is False
    assert all(not p.isHidden() for _t, _tn, p in rp._wordbank_pills)

    ai_prompt = rp.copy_ai_review_prompt()
    assert first_slot.expected_title in ai_prompt
    assert "Cấp 2" in ai_prompt

    # Mode switching (easy / hard / blank / smart)
    idx_hard = rp.s2_mode_combo.findData("cloze_hard")
    assert idx_hard >= 0
    rp.s2_mode_combo.setCurrentIndex(idx_hard)
    qtbot.wait(10)
    assert rp._s2_slots[0].cloze_mode == "cloze_hard"
    rp.s2_mode_combo.setCurrentIndex(0)
    qtbot.wait(10)

    rp.set_depth_level(0)  # All levels
    assert len(rp._s2_slots) >= len(app_ctx.mindmap_service.load_mindmap(mm_id).nodes) - 1

    # Verify Mindmap Zoom In / Out / Reset / Fit controls in both Stage 1 & Stage 2 stay synced
    rp.set_stage(0)
    qtbot.wait(30)
    rp.s1_fit_btn.click()
    assert abs(rp.s1_canvas.zoom_level - rp.s1_canvas.transform().m11()) < 0.02
    assert rp.s1_canvas.zoom_level <= 1.15
    rp.s1_zoom_in_btn.click()
    z_in = rp.s1_canvas.zoom_level
    assert z_in > 1.05
    assert abs(z_in - rp.s1_canvas.transform().m11()) < 0.02
    rp.s1_zoom_out_btn.click()
    assert rp.s1_canvas.zoom_level < z_in
    rp.s1_reset_zoom_btn.click()
    assert rp.s1_zoom_lbl.text() == "100%"

    rp.set_stage(1)
    qtbot.wait(30)
    z2_before = rp.s2_canvas.zoom_level
    rp.s2_zoom_in_btn.click()
    z2_in = rp.s2_canvas.zoom_level
    assert z2_in > z2_before
    assert abs(z2_in - rp.s2_canvas.transform().m11()) < 0.02
    rp.s2_zoom_out_btn.click()
    assert rp.s2_canvas.zoom_level < z2_in
    rp.s2_reset_zoom_btn.click()
    assert rp.s2_zoom_lbl.text() == "100%"
    assert abs(rp.s2_canvas.transform().m11() - 1.0) < 0.02

    # Verify clicking real Expand, Filter, and Side-Panel buttons on Tab 2 works cleanly
    rp.expand_area_btn.click()
    qtbot.wait(20)
    assert win.study_center_page.header.isVisible() is False
    assert win.study_center_page.filter_bar.isVisible() is False
    assert win.study_center_page.tabs.tabBar().isVisible() is False
    assert "Thu gọn" in rp.expand_area_btn.text()
    rp.expand_area_btn.click()
    qtbot.wait(20)
    assert win.study_center_page.header.isVisible() is True
    assert win.study_center_page.tabs.tabBar().isVisible() is True

    rp.toggle_filter_btn.click()
    assert win.study_center_page.filter_bar.isVisible() is False
    rp.toggle_filter_btn.click()
    assert win.study_center_page.filter_bar.isVisible() is True

    rp.toggle_side_btn.click()
    assert rp.s1_right_card.isHidden() is True
    assert rp.s2_right_card.isVisible() is False
    rp.toggle_side_btn.click()
    assert rp.s1_right_card.isHidden() is False
    assert rp.s2_right_card.isVisible() is True

    # Depth-level color coding on Stage 2 Cloze cards updates cleanly across Light/Dark themes
    lvl1_slot = next(s for s in rp._s2_slots if s.depth == 1)
    lvl2_slot = next(s for s in rp._s2_slots if s.depth == 2)
    win.apply_theme("light", persist=False)
    light_c1_ss = rp._slot_cards[lvl1_slot.node_id].styleSheet()
    light_c2_ss = rp._slot_cards[lvl2_slot.node_id].styleSheet()
    assert light_c1_ss != light_c2_ss
    assert "#EFF6FF" in light_c1_ss
    assert "#ECFDF5" in light_c2_ss

    win.apply_theme("dark", persist=False)
    dark_c1_ss = rp._slot_cards[lvl1_slot.node_id].styleSheet()
    dark_c2_ss = rp._slot_cards[lvl2_slot.node_id].styleSheet()
    assert dark_c1_ss != dark_c2_ss
    assert "#172536" in dark_c1_ss
    assert "#132A24" in dark_c2_ss
    win.apply_theme("light", persist=False)

    # Tab 1 ask_professor_btn jumps to Tab 3 (AI Professor studio) & persists lectures cleanly
    win.switchTo(win.study_center_page)
    win.study_center_page.tabs.setCurrentIndex(0)
    win.study_center_page.ask_professor_btn.click()
    assert win.study_center_page.tabs.currentIndex() == 2

    prof = win.study_center_page.professor_explainer
    p_idx = prof.mode_combo.findData("deduce_without_rote")
    prof.mode_combo.setCurrentIndex(p_idx)
    prompt_txt = prof.copy_professor_prompt()
    assert "GIÁO SƯ ĐẠI HỌC" in prompt_txt
    prof.save_lecture_markdown("# Hiểu sâu\n\n- **Nguyên lý:** Nhớ bản chất để tự suy luận.", source="pasted")
    assert prof.saved_list.count() >= 1
    assert app_ctx.mindmap_service.load_mindmap(win.study_center_page.controller.mindmap_id).ai_explanations

    # Clicking offline scaffold clears selection, then clicking saved lecture item returns to it
    prof.offline_guide_btn.click()
    assert prof.saved_list.currentItem() is None
    assert prof.delete_saved_btn.isEnabled() is False
    assert prof.export_pdf_btn.isEnabled() is False
    assert "Khung Tự Hiểu Bản Chất (Offline)" in prof.reader_view.toPlainText()

    saved_item = prof.saved_list.item(0)
    assert saved_item is not None
    prof.saved_list.itemClicked.emit(saved_item)
    assert prof.saved_list.currentItem() is saved_item
    assert prof.delete_saved_btn.isEnabled() is True
    assert prof.export_pdf_btn.isEnabled() is True
    assert "Nhớ bản chất để tự suy luận" in prof.reader_view.toPlainText()

    # Export saved lecture to high-readability image-based PDF
    pdf_out = prof.export_selected_lecture_pdf(app_ctx.paths.exports_dir / "test_professor_lecture.pdf")
    assert pdf_out is not None and pdf_out.is_file()
    with fitz.open(str(pdf_out)) as pdf_doc:
        assert pdf_doc.page_count >= 1
        assert len(pdf_doc[0].get_images()) == 1

    win.apply_theme("dark", persist=False)
    assert "#181b24" in prof.reader_view.toHtml().lower()
    win.apply_theme("light", persist=False)
    assert "#ffffff" in prof.reader_view.toHtml().lower()

    # Expand and filter toggle work smoothly from Tab 3 too
    prof.expand_btn.click()
    qtbot.wait(20)
    assert win.study_center_page.header.isVisible() is False
    prof.expand_btn.click()
    qtbot.wait(20)
    assert win.study_center_page.header.isVisible() is True

    # Settings Page: Global Mindmap Theme & Default PDF Export Dir (auto subject subfolder)
    win.switchTo(win.settings_page)
    custom_pdf_root = app_ctx.paths.root / "MyCustomPDFs"
    win.settings_page.set_pdf_export_dir(str(custom_pdf_root))
    assert app_ctx.config.get("default_pdf_export_dir") == str(custom_pdf_root)

    win.switchTo(win.study_center_page)
    win.study_center_page.tabs.setCurrentIndex(2)
    auto_pdf = prof.export_selected_lecture_pdf(silent=True)
    assert auto_pdf is not None and auto_pdf.is_file()
    expected_subj_dir = custom_pdf_root / (prof._agg.subject_name or "Sinh lý học")
    assert auto_pdf.parent == expected_subj_dir
    assert auto_pdf.name.endswith("_TuSuyLuan.pdf")
    with fitz.open(str(auto_pdf)) as auto_doc:
        assert auto_doc.page_count >= 1

    # Right-click selection AI quick-prompts & slide-in AnswerOverlay
    ctx_menu = prof.build_reader_context_menu("Áp suất âm khoang màng phổi")
    action_texts = [a.text() for a in ctx_menu.actions()]
    assert any("Giải thích sâu đoạn này" in t for t in action_texts)
    assert any("Nội dung này có ý nghĩa gì?" in t for t in action_texts)
    assert any("Đặt câu hỏi riêng" in t for t in action_texts)
    ctx_menu.deleteLater()

    sel_prompt = prof.ask_ai_about_selection(
        "Áp suất âm khoang màng phổi",
        action_id="meaning_role",
        animated=False,
    )
    assert "Áp suất âm khoang màng phổi" in sel_prompt
    assert prof._answer_overlay is not None and prof._answer_overlay.isVisible() is True
    assert QApplication.clipboard().text() == sel_prompt

    prof._on_overlay_paste_answer("## Ý nghĩa\nGiúp phổi nở ($\\rightarrow$ giảm áp suất phế nang).")
    assert "→ giảm áp suất phế nang" in prof._answer_overlay.to_plain_text()

    win.apply_theme("dark", persist=False)
    assert "#181b24" in prof._answer_overlay.viewer.toHtml().lower()
    win.apply_theme("light", persist=False)

    exp_dlg = ExportStudioDialog(app_ctx, mm_id)
    qtbot.addWidget(exp_dlg)
    dlg_pdf_default = exp_dlg.default_export_path("pdf")
    assert dlg_pdf_default.parent.parent == custom_pdf_root
    exp_dlg.close()

    win.switchTo(win.settings_page)
    g_idx = win.settings_page.default_mm_theme_combo.findData("medical_teal")
    win.settings_page.default_mm_theme_combo.setCurrentIndex(g_idx)
    assert app_ctx.mindmap_service.load_mindmap(mm_id).view_state.theme_id == "medical_teal"
    assert app_ctx.mindmap_service.load_mindmap(mm2.id).view_state.theme_id == "medical_teal"

    win.cleanup()
    win.close()


def test_flow_layout_centers_leading_label_before_input(qtbot) -> None:
    host = QWidget()
    host.resize(520, 120)
    flow = FlowLayout(host, margin=0, h_spacing=5, v_spacing=6)

    leading_lbl = QLabel("1. Quá trình")
    leading_lbl.setFixedHeight(18)
    blank_edit = QLineEdit()
    blank_edit.setFixedHeight(32)
    blank_edit.setMinimumWidth(140)
    trailing_lbl = QLabel("trao đổi")
    trailing_lbl.setFixedHeight(18)

    flow.addWidget(leading_lbl)
    flow.addWidget(blank_edit)
    flow.addWidget(trailing_lbl)

    qtbot.addWidget(host)
    host.show()
    qtbot.wait(20)

    assert abs(leading_lbl.geometry().center().y() - blank_edit.geometry().center().y()) <= 1
    assert abs(trailing_lbl.geometry().center().y() - blank_edit.geometry().center().y()) <= 1
    host.close()


def test_wordbank_repeat_counts_and_never_disabled(qtbot, app_ctx: AppContext) -> None:
    payload = json.dumps(
        {
            "schema_version": "1.0",
            "title": "Khuếch tán khí",
            "root": {
                "id": "r",
                "title": "Khuếch tán khí",
                "children": [
                    {
                        "id": "b1",
                        "title": "1. Áp suất khuếch tán",
                        "keywords": ["khuếch tán"],
                        "children": [],
                    },
                    {
                        "id": "b2",
                        "title": "2. Màng khuếch tán",
                        "keywords": ["khuếch tán"],
                        "children": [],
                    },
                    {
                        "id": "b3",
                        "title": "3. Quá trình khuếch tán của CO2",
                        "keywords": ["khuếch tán", "CO2"],
                        "children": [],
                    },
                ],
            },
        },
        ensure_ascii=False,
    )
    doc = repair_and_validate_mindmap_json(payload).document
    assert doc is not None
    mm_id = MindmapImportService(app_ctx.mindmap_service).import_as_new(app_ctx.workspace_id, doc)
    agg = app_ctx.mindmap_service.load_mindmap(mm_id)

    rp = StructureRecallWidget(app_ctx)
    qtbot.addWidget(rp)
    rp.resize(980, 680)
    rp.show()
    rp.set_mindmap(agg)
    rp.set_depth_level(1)
    rp.set_stage(1)
    rp.s2_wordbank_btn.setChecked(True)
    qtbot.wait(25)

    pills_by_word = {w: btn for w, _wn, btn in rp._wordbank_pills}
    pill_kt = pills_by_word["khuếch tán"]
    pill_co2 = pills_by_word["CO2"]

    # Unique 1-time term shows no count; 3-time term shows '(3)'
    assert pill_co2.text() == "CO2"
    assert pill_kt.text() == "khuếch tán (3)"
    assert pill_kt.isEnabled() is True

    # Selecting the repeated pill fills blank 1 and decrements badge to '(2)' without disabling
    pill_kt.click()
    qtbot.wait(10)
    assert pill_kt.isEnabled() is True
    assert pill_kt.text() == "khuếch tán (2)"

    # Selecting it again fills blank 2 and hides badge cleanly when 1 remains
    pill_kt.click()
    qtbot.wait(10)
    assert pill_kt.isEnabled() is True
    assert pill_kt.text() == "khuếch tán"

    # Clearing blank 2 restores '(2)'
    second_node_id = rp._s2_slots[1].node_id
    third_node_id = rp._s2_slots[2].node_id
    rp._slot_blank_inputs[second_node_id][0].setText("")
    qtbot.wait(10)
    assert pill_kt.text() == "khuếch tán (2)"

    # Direct manual typing (without clicking pill) also decrements/dims automatically:
    # 1) Typing unaccented 'khuech tan' into blank 2 decrements '(2)' -> 'khuếch tán'
    rp._slot_blank_inputs[second_node_id][0].setText("khuech tan")
    qtbot.wait(10)
    assert pill_kt.text() == "khuếch tán"
    assert pill_kt.isEnabled() is True

    # 2) Typing into blank 3 exhausts all 3 occurrences -> pill dims/disables
    rp._slot_blank_inputs[third_node_id][0].setText("khuếch tán")
    qtbot.wait(10)
    assert pill_kt.isEnabled() is False

    # Clearing blank 3 re-enables pill_kt immediately
    rp._slot_blank_inputs[third_node_id][0].setText("")
    qtbot.wait(10)
    assert pill_kt.isEnabled() is True

    # 3) Direct manual typing of a 1-time term ('CO2') disables pill_co2 immediately; clearing re-enables
    co2_edit = rp._slot_blank_inputs[third_node_id][1]
    assert pill_co2.isEnabled() is True
    co2_edit.setText("CO2")
    qtbot.wait(10)
    assert pill_co2.isEnabled() is False
    co2_edit.setText("")
    qtbot.wait(10)
    assert pill_co2.isEnabled() is True

    rp.cleanup()
    rp.close()


def test_study_center_state_persistence_across_reopen(qtbot, app_ctx: AppContext) -> None:
    outline_id = app_ctx.demo_service.seed_physiology_demo(app_ctx.workspace_id)
    rows, _ = app_ctx.outline_service.get_outline_questions(outline_id)
    target_mm_id = rows[1].mindmap_id or rows[0].mindmap_id
    assert target_mm_id is not None

    win1 = StudyMapMainWindow(app_ctx, QIcon())
    qtbot.addWidget(win1)
    win1.resize(1200, 760)
    win1.show()
    win1.switchTo(win1.study_center_page)
    qtbot.wait(25)

    sc1 = win1.study_center_page
    sc1.filter_bar.set_filters(outline_set_id=outline_id)
    mm_idx = sc1.mm_combo.findData(target_mm_id)
    assert mm_idx >= 0
    sc1.mm_combo.setCurrentIndex(mm_idx)

    hr_idx = sc1.mode_combo.findData("hide_reveal")
    assert hr_idx >= 0
    sc1.mode_combo.setCurrentIndex(hr_idx)
    masked_before = len(sc1._masked_ids)
    sc1._reveal_next_node()
    assert len(sc1._masked_ids) == masked_before - 1

    sc1.tabs.setCurrentIndex(1)
    rp1 = sc1.recall_practice
    rp1.set_depth_level(2)
    rp1.add_structure_child(parent_id=rp1.s1_ctrl.root_id)
    rp1.add_structure_child(parent_id=rp1.s1_ctrl.root_id)
    assert len(rp1.s1_ctrl.nodes) == 3

    rp1.set_stage(1)
    rp1.s2_wordbank_btn.setChecked(True)
    rp1.toggle_side_btn.click()
    first_slot = rp1._s2_slots[0]
    saved_val = first_slot.cloze_blanks[0].answer
    rp1._slot_blank_inputs[first_slot.node_id][0].setText(saved_val)
    qtbot.wait(25)

    win1.cleanup()
    win1.close()

    # Reload config cleanly from disk & open a brand-new window
    app_ctx.config.load()
    win2 = StudyMapMainWindow(app_ctx, QIcon())
    qtbot.addWidget(win2)
    win2.resize(1200, 760)
    win2.show()
    win2.switchTo(win2.study_center_page)
    qtbot.wait(30)

    sc2 = win2.study_center_page
    rp2 = sc2.recall_practice
    assert sc2.filter_bar.outline_set_id == outline_id
    assert sc2.mm_combo.currentData() == target_mm_id
    assert sc2.tabs.currentIndex() == 1
    assert sc2.mode_combo.currentData() == "hide_reveal"
    assert len(sc2._masked_ids) == masked_before - 1
    assert rp2._max_depth == 2
    assert rp2._stage_index == 1
    assert len(rp2.s1_ctrl.nodes) == 3
    assert rp2.s2_wordbank_btn.isChecked() is True
    assert rp2.toggle_side_btn.isChecked() is False
    assert rp2._slot_blank_inputs[first_slot.node_id][0].text() == saved_val

    win2.cleanup()
    win2.close()


def test_inline_suggestion_popup_above_blank_capped_at_5_and_scrollable(
    qtbot, app_ctx: AppContext
) -> None:
    terms = [
        "khí phế nang",
        "khí cặn chức năng",
        "khí lưu thông",
        "khí dự trữ hít vào",
        "khí dự trữ thở ra",
        "khí dung tích sống",
        "khí khuếch tán",
    ]
    payload = json.dumps(
        {
            "schema_version": "1.0",
            "title": "Các thể tích khí hô hấp",
            "word_bank": terms,
            "root": {
                "id": "r",
                "title": "Các thể tích khí",
                "children": [
                    {
                        "id": "b1",
                        "title": "1. Dung tích chứa khí lưu thông",
                        "keywords": ["khí lưu thông"],
                        "children": [],
                    },
                    {
                        "id": "b2",
                        "title": "2. Thể tích chứa khí phế nang",
                        "keywords": ["khí phế nang"],
                        "children": [],
                    },
                ],
            },
        },
        ensure_ascii=False,
    )
    doc = repair_and_validate_mindmap_json(payload).document
    assert doc is not None
    mm_id = MindmapImportService(app_ctx.mindmap_service).import_as_new(app_ctx.workspace_id, doc)
    agg = app_ctx.mindmap_service.load_mindmap(mm_id)

    rp = StructureRecallWidget(app_ctx)
    qtbot.addWidget(rp)
    rp.resize(980, 680)
    rp.move(40, 80)
    rp.show()
    rp.set_mindmap(agg)
    rp.set_depth_level(1)
    rp.set_stage(1)
    rp.s2_wordbank_btn.setChecked(True)
    qtbot.wait(25)

    first_slot = rp._s2_slots[0]
    first_edit = rp._slot_blank_inputs[first_slot.node_id][0]
    first_edit.setFocus()
    first_edit.setText("khi")
    qtbot.wait(20)

    popup = rp._suggestion_popup
    assert popup.isVisible() is True
    assert popup.count() == len(terms)  # > 5 total suggestions
    assert popup.height() <= popup.MAX_VISIBLE_ITEMS * popup.ROW_HEIGHT + 10
    assert popup.verticalScrollBar().maximum() > 0

    # Popup renders directly above the active blank input
    edit_top_y = first_edit.mapTo(rp, QPoint(0, 0)).y()
    assert popup.y() + popup.height() <= edit_top_y + 2

    # Mouse wheel scrolls smoothly through suggestions beyond the first 5
    scroll_before = popup.verticalScrollBar().value()
    center = QPointF(popup.viewport().rect().center())
    g_center = QPointF(popup.mapToGlobal(popup.viewport().rect().center()))
    wheel_ev = QWheelEvent(
        center,
        g_center,
        QPoint(0, -120),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(popup.viewport(), wheel_ev)
    qtbot.wait(10)
    assert popup.verticalScrollBar().value() > scroll_before

    # Clicking/selecting a suggestion fills the blank, closes popup & disables 1-time pill
    second_item = popup.item(1)
    assert second_item is not None
    chosen_text = str(second_item.data(Qt.ItemDataRole.UserRole))
    popup.itemClicked.emit(second_item)
    qtbot.wait(15)
    assert first_edit.text() == chosen_text
    assert popup.isVisible() is False
    wb_map = {w: btn for w, _wn, btn in rp._wordbank_pills}
    assert wb_map[chosen_text].isEnabled() is False

    rp.cleanup()
    rp.close()
