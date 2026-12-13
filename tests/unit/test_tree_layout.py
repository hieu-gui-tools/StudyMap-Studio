"""Unit tests for Progressive Horizontal Tree Layout Engine & MindmapDocumentController."""

from __future__ import annotations

from study_map_studio.mindmap.engine import MindmapDocumentController
from study_map_studio.mindmap.models import NodeBox, NodeData, ViewStateData
from study_map_studio.mindmap.tree_layout import HorizontalTreeLayoutEngine


def _boxes_overlap(a: NodeBox, b: NodeBox) -> bool:
    return not (a.right <= b.x or b.right <= a.x or a.bottom <= b.y or b.bottom <= a.y)


def _build_large_tree(branches: int = 5, l2: int = 4, l3: int = 5) -> tuple[dict[str, NodeData], str]:
    nodes: dict[str, NodeData] = {
        "root": NodeData(
            id="root",
            parent_id=None,
            title="Sinh lý hô hấp tổng hợp nâng cao",
            summary="Quá trình sinh lý đảm bảo trao đổi khí liên tục.",
            depth=0,
            sort_order=0,
            node_type="root",
        )
    }
    for i in range(branches):
        b_id = f"b_{i}"
        nodes[b_id] = NodeData(
            id=b_id,
            parent_id="root",
            title=f"Nhánh {i + 1}: Cơ chế chính rất dài để kiểm tra tự giãn chiều rộng",
            summary="Mô tả ngắn cho nhánh cấp 1." if i % 2 == 0 else "",
            depth=1,
            sort_order=i,
        )
        for j in range(l2):
            c_id = f"c_{i}_{j}"
            nodes[c_id] = NodeData(
                id=c_id,
                parent_id=b_id,
                title=f"Ý phụ {i + 1}.{j + 1}",
                summary="Giải thích ngắn gọn của ý phụ.",
                depth=2,
                sort_order=j,
            )
            for k in range(l3):
                g_id = f"g_{i}_{j}_{k}"
                nodes[g_id] = NodeData(
                    id=g_id,
                    parent_id=c_id,
                    title=f"Chi tiết {i + 1}.{j + 1}.{k + 1}",
                    depth=3,
                    sort_order=k,
                )
    return nodes, "root"


def test_layout_zero_overlaps_and_left_to_right_on_126_nodes() -> None:
    nodes, root_id = _build_large_tree(branches=5, l2=4, l3=5)  # 1 + 5 + 20 + 100 = 126 nodes
    expanded = {nid for nid, nd in nodes.items() if nd.depth < 3}
    vs = ViewStateData(expanded_ids=expanded)

    layout = HorizontalTreeLayoutEngine().compute(nodes, root_id, vs)
    assert len(layout.visible_ids) == 126

    # Root must sit to the left of all depth=1 nodes, depth=1 left of depth=2, etc.
    root_box = layout.boxes[root_id]
    for parent_id, child_id in layout.edges:
        assert layout.boxes[child_id].x > layout.boxes[parent_id].right

    # Strict zero bounding-box overlap across all 126 visible cards
    all_boxes = list(layout.boxes.values())
    for i in range(len(all_boxes)):
        for j in range(i + 1, len(all_boxes)):
            assert not _boxes_overlap(all_boxes[i], all_boxes[j])

    assert abs(root_box.center_y) < 1e-3


def test_progressive_expansion_levels_and_undo_redo() -> None:
    nodes, root_id = _build_large_tree(branches=3, l2=2, l3=2)
    ctrl = MindmapDocumentController()
    ctrl.load_document("mm1", "Test", "draft", root_id, nodes, ViewStateData())
    engine = HorizontalTreeLayoutEngine()

    # Collapse All -> only root visible
    ctrl.collapse_all()
    assert engine.compute(ctrl.nodes, root_id, ctrl.view_state).visible_ids == ["root"]

    # Expand Level 1 -> root + 3 branches
    ctrl.expand_to_level(1)
    l1 = engine.compute(ctrl.nodes, root_id, ctrl.view_state)
    assert len(l1.visible_ids) == 4
    assert all(l1.depths[nid] <= 1 for nid in l1.visible_ids)

    # Expand Level 2 -> root + 3 + 6 = 10
    ctrl.expand_to_level(2)
    l2 = engine.compute(ctrl.nodes, root_id, ctrl.view_state)
    assert len(l2.visible_ids) == 10
    assert all(l2.depths[nid] <= 2 for nid in l2.visible_ids)

    # Expand All -> all 1 + 3 + 6 + 12 = 22
    ctrl.expand_all()
    assert len(engine.compute(ctrl.nodes, root_id, ctrl.view_state).visible_ids) == 22

    # Expand Next Level step-by-step from collapsed
    ctrl.collapse_all()
    ctrl.expand_next_level()  # expands root -> depth 1 visible
    assert len(engine.compute(ctrl.nodes, root_id, ctrl.view_state).visible_ids) == 4
    ctrl.expand_next_level()  # expands depth 1 -> depth 2 visible
    assert len(engine.compute(ctrl.nodes, root_id, ctrl.view_state).visible_ids) == 10

    # Add child + Undo + Redo
    before = len(ctrl.nodes)
    added = ctrl.add_child_node("b_0", title="Ý mới test")
    assert added is not None
    assert len(ctrl.nodes) == before + 1
    ctrl.undo_stack.undo()
    assert len(ctrl.nodes) == before
    ctrl.undo_stack.redo()
    assert len(ctrl.nodes) == before + 1

    # Manual move + Reset Auto Layout
    ctrl.commit_manual_move("b_0", 420.0, -150.0)
    assert ctrl.view_state.layout_mode == "manual"
    manual_layout = engine.compute(ctrl.nodes, root_id, ctrl.view_state)
    assert manual_layout.boxes["b_0"].x == 420.0
    assert manual_layout.boxes["b_0"].y == -150.0
    ctrl.reset_to_auto_layout()
    assert ctrl.view_state.layout_mode == "auto"
