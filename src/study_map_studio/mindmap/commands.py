"""QUndoCommand implementations for Mindmap editing, reordering, copy/paste, and layout."""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

from PySide6.QtGui import QUndoCommand

from study_map_studio.mindmap.models import NodeData

if TYPE_CHECKING:
    from study_map_studio.mindmap.engine import MindmapDocumentController


class AddNodeCommand(QUndoCommand):
    def __init__(
        self,
        controller: MindmapDocumentController,
        new_node: NodeData,
        *,
        expand_parent: bool = True,
        text: str = "Thêm node",
    ) -> None:
        super().__init__(text)
        self._ctrl = controller
        self._node = copy.deepcopy(new_node)
        self._expand_parent = expand_parent
        self._prev_selected = controller.view_state.selected_node_id

    def redo(self) -> None:
        self._ctrl._insert_node_internal(copy.deepcopy(self._node), expand_parent=self._expand_parent)
        self._ctrl.select_node(self._node.id)
        self._ctrl._notify_changed()

    def undo(self) -> None:
        self._ctrl._remove_subtree_internal(self._node.id)
        self._ctrl.select_node(self._prev_selected or self._ctrl.root_id)
        self._ctrl._notify_changed()


class DeleteSubtreeCommand(QUndoCommand):
    def __init__(self, controller: MindmapDocumentController, node_id: str) -> None:
        super().__init__("Xóa nhánh")
        self._ctrl = controller
        self._target_id = node_id
        self._snapshot = controller.collect_subtree_copy(node_id)
        self._parent_id = controller.nodes[node_id].parent_id if node_id in controller.nodes else None

    def redo(self) -> None:
        self._ctrl._remove_subtree_internal(self._target_id)
        self._ctrl.select_node(self._parent_id or self._ctrl.root_id)
        self._ctrl._notify_changed()

    def undo(self) -> None:
        for nd in self._snapshot:
            self._ctrl.nodes[nd.id] = copy.deepcopy(nd)
        if self._parent_id:
            self._ctrl.view_state.expanded_ids.add(self._parent_id)
        self._ctrl._recompute_depths_and_orders()
        self._ctrl.select_node(self._target_id)
        self._ctrl._notify_changed()


class EditNodeCommand(QUndoCommand):
    def __init__(
        self,
        controller: MindmapDocumentController,
        node_id: str,
        new_fields: dict,
        text: str = "Cập nhật node",
    ) -> None:
        super().__init__(text)
        self._ctrl = controller
        self._node_id = node_id
        self._new_fields = copy.deepcopy(new_fields)
        nd = controller.nodes[node_id]
        self._old_fields = {k: copy.deepcopy(getattr(nd, k)) for k in new_fields}

    def redo(self) -> None:
        nd = self._ctrl.nodes.get(self._node_id)
        if nd is not None:
            for k, v in self._new_fields.items():
                setattr(nd, k, copy.deepcopy(v))
            self._ctrl._notify_changed()

    def undo(self) -> None:
        nd = self._ctrl.nodes.get(self._node_id)
        if nd is not None:
            for k, v in self._old_fields.items():
                setattr(nd, k, copy.deepcopy(v))
            self._ctrl._notify_changed()


class ReorderNodeCommand(QUndoCommand):
    def __init__(
        self,
        controller: MindmapDocumentController,
        parent_id: str,
        old_order_ids: list[str],
        new_order_ids: list[str],
    ) -> None:
        super().__init__("Sắp xếp thứ tự node")
        self._ctrl = controller
        self._parent_id = parent_id
        self._old_ids = list(old_order_ids)
        self._new_ids = list(new_order_ids)

    def _apply_order(self, order_ids: list[str]) -> None:
        for idx, nid in enumerate(order_ids):
            nd = self._ctrl.nodes.get(nid)
            if nd is not None and nd.parent_id == self._parent_id:
                nd.sort_order = idx
        self._ctrl._notify_changed()

    def redo(self) -> None:
        self._apply_order(self._new_ids)

    def undo(self) -> None:
        self._apply_order(self._old_ids)


class PasteSubtreeCommand(QUndoCommand):
    def __init__(
        self,
        controller: MindmapDocumentController,
        subtree_nodes: list[NodeData],
        target_root_id: str,
        parent_id: str,
        text: str = "Dán nhánh",
    ) -> None:
        super().__init__(text)
        self._ctrl = controller
        self._subtree = [copy.deepcopy(n) for n in subtree_nodes]
        self._target_root_id = target_root_id
        self._parent_id = parent_id

    def redo(self) -> None:
        for nd in self._subtree:
            self._ctrl.nodes[nd.id] = copy.deepcopy(nd)
        self._ctrl.view_state.expanded_ids.add(self._parent_id)
        self._ctrl._recompute_depths_and_orders()
        self._ctrl.select_node(self._target_root_id)
        self._ctrl._notify_changed()

    def undo(self) -> None:
        self._ctrl._remove_subtree_internal(self._target_root_id)
        self._ctrl.select_node(self._parent_id)
        self._ctrl._notify_changed()


class MoveNodeCommand(QUndoCommand):
    def __init__(
        self,
        controller: MindmapDocumentController,
        node_id: str,
        old_mode: str,
        old_manual_positions: dict[str, tuple[float | None, float | None]],
        new_pos: tuple[float, float],
    ) -> None:
        super().__init__("Di chuyển node")
        self._ctrl = controller
        self._node_id = node_id
        self._old_mode = old_mode
        self._old_positions = copy.deepcopy(old_manual_positions)
        self._new_pos = new_pos

    def redo(self) -> None:
        self._ctrl.view_state.layout_mode = "manual"
        # Initialize manual positions for visible nodes that don't have one yet
        for nid, box in self._ctrl.last_layout_boxes.items():
            nd = self._ctrl.nodes.get(nid)
            if nd is not None and nd.manual_x is None:
                nd.manual_x = box.x
                nd.manual_y = box.y
        target = self._ctrl.nodes.get(self._node_id)
        if target is not None:
            target.manual_x, target.manual_y = self._new_pos
        self._ctrl._notify_changed()

    def undo(self) -> None:
        self._ctrl.view_state.layout_mode = self._old_mode
        for nid, (mx, my) in self._old_positions.items():
            nd = self._ctrl.nodes.get(nid)
            if nd is not None:
                nd.manual_x = mx
                nd.manual_y = my
        self._ctrl._notify_changed()


class ResetAutoLayoutCommand(QUndoCommand):
    def __init__(self, controller: MindmapDocumentController) -> None:
        super().__init__("Đặt lại Auto Layout")
        self._ctrl = controller
        self._old_mode = controller.view_state.layout_mode
        self._old_positions = {
            nid: (nd.manual_x, nd.manual_y) for nid, nd in controller.nodes.items()
        }

    def redo(self) -> None:
        self._ctrl.view_state.layout_mode = "auto"
        for nd in self._ctrl.nodes.values():
            nd.manual_x = None
            nd.manual_y = None
        self._ctrl._notify_changed()

    def undo(self) -> None:
        self._ctrl.view_state.layout_mode = self._old_mode
        for nid, (mx, my) in self._old_positions.items():
            nd = self._ctrl.nodes.get(nid)
            if nd is not None:
                nd.manual_x = mx
                nd.manual_y = my
        self._ctrl._notify_changed()
