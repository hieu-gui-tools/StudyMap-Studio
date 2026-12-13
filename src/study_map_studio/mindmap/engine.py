"""MindmapDocumentController: owns live node graph, progressive expansion, QUndoStack, search."""

from __future__ import annotations

import copy
import uuid

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QUndoStack

from study_map_studio.mindmap.commands import (
    AddNodeCommand,
    DeleteSubtreeCommand,
    EditNodeCommand,
    MoveNodeCommand,
    PasteSubtreeCommand,
    ReorderNodeCommand,
    ResetAutoLayoutCommand,
)
from study_map_studio.mindmap.models import NodeBox, NodeData, ViewStateData
from study_map_studio.utils.text import normalize_vi_search


class MindmapDocumentController(QObject):
    """Central state controller for an open Mindmap document."""

    structure_changed = Signal()
    selection_changed = Signal(str)  # selected_node_id
    view_state_changed = Signal()
    dirty_changed = Signal(bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.mindmap_id: str = ""
        self.title: str = ""
        self.status: str = "draft"
        self.root_id: str = ""
        self.nodes: dict[str, NodeData] = {}
        self.view_state = ViewStateData()
        self.undo_stack = QUndoStack(self)
        self.last_layout_boxes: dict[str, NodeBox] = {}
        self._clipboard_subtree: list[NodeData] = []
        self._clipboard_root_id: str | None = None
        self._dirty = False

    @property
    def is_dirty(self) -> bool:
        return self._dirty

    def mark_clean(self) -> None:
        if self._dirty:
            self._dirty = False
            self.dirty_changed.emit(False)

    def _mark_dirty(self) -> None:
        if not self._dirty:
            self._dirty = True
            self.dirty_changed.emit(True)

    def _notify_changed(self) -> None:
        self._mark_dirty()
        self.structure_changed.emit()

    def load_document(
        self,
        mindmap_id: str,
        title: str,
        status: str,
        root_id: str,
        nodes: dict[str, NodeData],
        view_state: ViewStateData,
    ) -> None:
        self.mindmap_id = mindmap_id
        self.title = title
        self.status = status
        self.root_id = root_id
        self.nodes = copy.deepcopy(nodes)
        self.view_state = copy.deepcopy(view_state)
        self.undo_stack.clear()
        self._recompute_depths_and_orders()
        self._dirty = False
        self.dirty_changed.emit(False)
        self.structure_changed.emit()
        if self.view_state.selected_node_id:
            self.selection_changed.emit(self.view_state.selected_node_id)

    def clear_document(self) -> None:
        """Reset controller to empty state when no Mindmap matches active filters."""
        self.mindmap_id = ""
        self.title = ""
        self.status = "draft"
        self.root_id = ""
        self.nodes = {}
        self.view_state = ViewStateData()
        self.last_layout_boxes = {}
        self.undo_stack.clear()
        self._dirty = False
        self.dirty_changed.emit(False)
        self.structure_changed.emit()

    # --- Tree queries ---
    def children_of(self, node_id: str) -> list[NodeData]:
        children = [nd for nd in self.nodes.values() if nd.parent_id == node_id]
        children.sort(key=lambda item: (item.sort_order, item.title))
        return children

    def child_count(self, node_id: str) -> int:
        return sum(1 for nd in self.nodes.values() if nd.parent_id == node_id)

    def descendants_of(self, node_id: str) -> list[str]:
        result: list[str] = []
        stack = [ch.id for ch in self.children_of(node_id)]
        while stack:
            cur = stack.pop(0)
            result.append(cur)
            for ch in self.children_of(cur):
                stack.append(ch.id)
        return result

    def ancestor_path(self, node_id: str | None) -> set[str]:
        path: set[str] = set()
        cur = node_id
        while cur and cur in self.nodes:
            path.add(cur)
            cur = self.nodes[cur].parent_id
        return path

    def depth_1_index_map(self) -> dict[str, int]:
        return {ch.id: idx for idx, ch in enumerate(self.children_of(self.root_id))}

    def collect_subtree_copy(self, node_id: str) -> list[NodeData]:
        if node_id not in self.nodes:
            return []
        result = [copy.deepcopy(self.nodes[node_id])]
        for desc_id in self.descendants_of(node_id):
            result.append(copy.deepcopy(self.nodes[desc_id]))
        return result

    # --- Selection & Progressive Expansion ---
    def select_node(self, node_id: str | None) -> None:
        if node_id and node_id in self.nodes:
            self.view_state.selected_node_id = node_id
            self.selection_changed.emit(node_id)

    def toggle_expand(self, node_id: str) -> None:
        if node_id not in self.nodes or self.child_count(node_id) == 0:
            return
        if node_id in self.view_state.expanded_ids:
            self.view_state.expanded_ids.discard(node_id)
        else:
            self.view_state.expanded_ids.add(node_id)
        self._mark_dirty()
        self.view_state_changed.emit()
        self.structure_changed.emit()

    def collapse_all(self) -> None:
        self.view_state.expanded_ids.clear()
        self.select_node(self.root_id)
        self._mark_dirty()
        self.view_state_changed.emit()
        self.structure_changed.emit()

    def expand_to_level(self, level: int) -> None:
        """Show all nodes with depth <= level by expanding parents with depth < level."""
        self.view_state.expanded_ids.clear()
        if level > 0:
            for nid, nd in self.nodes.items():
                if nd.depth < level and self.child_count(nid) > 0:
                    self.view_state.expanded_ids.add(nid)
        self._mark_dirty()
        self.view_state_changed.emit()
        self.structure_changed.emit()

    def expand_all(self) -> None:
        self.view_state.expanded_ids = {
            nid for nid in self.nodes if self.child_count(nid) > 0
        }
        self._mark_dirty()
        self.view_state_changed.emit()
        self.structure_changed.emit()

    def expand_next_level(self) -> None:
        """Expand all currently visible leaf-of-view nodes that have hidden children."""
        visible_front = self._visible_frontier_with_children()
        if not visible_front:
            return
        min_depth = min(self.nodes[nid].depth for nid in visible_front)
        for nid in visible_front:
            if self.nodes[nid].depth == min_depth:
                self.view_state.expanded_ids.add(nid)
        self._mark_dirty()
        self.view_state_changed.emit()
        self.structure_changed.emit()

    def _visible_frontier_with_children(self) -> list[str]:
        frontier: list[str] = []
        queue = [self.root_id] if self.root_id in self.nodes else []
        while queue:
            nid = queue.pop(0)
            has_ch = self.child_count(nid) > 0
            if nid in self.view_state.expanded_ids:
                for ch in self.children_of(nid):
                    queue.append(ch.id)
            elif has_ch:
                frontier.append(nid)
        return frontier

    def expand_branch(self, node_id: str) -> None:
        if node_id not in self.nodes:
            return
        for nid in [node_id, *self.descendants_of(node_id)]:
            if self.child_count(nid) > 0:
                self.view_state.expanded_ids.add(nid)
        self._mark_dirty()
        self.view_state_changed.emit()
        self.structure_changed.emit()

    def collapse_branch(self, node_id: str) -> None:
        if node_id not in self.nodes:
            return
        for nid in [node_id, *self.descendants_of(node_id)]:
            self.view_state.expanded_ids.discard(nid)
        self._mark_dirty()
        self.view_state_changed.emit()
        self.structure_changed.emit()

    def reveal_node(self, node_id: str) -> None:
        """Expand all ancestors of node_id and select it."""
        if node_id not in self.nodes:
            return
        cur = self.nodes[node_id].parent_id
        changed = False
        while cur and cur in self.nodes:
            if cur not in self.view_state.expanded_ids:
                self.view_state.expanded_ids.add(cur)
                changed = True
            cur = self.nodes[cur].parent_id
        if changed:
            self._mark_dirty()
            self.view_state_changed.emit()
            self.structure_changed.emit()
        self.select_node(node_id)

    # --- Search ---
    def search_nodes(self, query: str) -> list[str]:
        norm_q = normalize_vi_search(query)
        if not norm_q:
            return []
        matches: list[str] = []
        ordered = sorted(self.nodes.values(), key=lambda n: (n.depth, n.sort_order, n.title))
        for nd in ordered:
            hay = normalize_vi_search(
                f"{nd.title} {nd.summary} {nd.detail} {nd.notes} {' '.join(nd.keywords)}"
            )
            if norm_q in hay:
                matches.append(nd.id)
        return matches

    # --- Mutations via QUndoStack ---
    def add_child_node(self, parent_id: str, title: str = "Ý mới", summary: str = "") -> NodeData | None:
        if parent_id not in self.nodes:
            return None
        parent = self.nodes[parent_id]
        existing = self.children_of(parent_id)
        next_order = (existing[-1].sort_order + 1) if existing else 0
        nd = NodeData(
            id=uuid.uuid4().hex,
            parent_id=parent_id,
            title=title.strip() or "Ý mới",
            summary=summary,
            sort_order=next_order,
            depth=parent.depth + 1,
            node_type="leaf",
        )
        self.undo_stack.push(AddNodeCommand(self, nd, expand_parent=True, text="Thêm ý con"))
        return nd

    def add_sibling_node(self, node_id: str, title: str = "Ý cùng cấp") -> NodeData | None:
        if node_id not in self.nodes:
            return None
        nd = self.nodes[node_id]
        if nd.parent_id is None:
            return self.add_child_node(node_id, title=title)
        siblings = self.children_of(nd.parent_id)
        next_order = (siblings[-1].sort_order + 1) if siblings else 0
        new_nd = NodeData(
            id=uuid.uuid4().hex,
            parent_id=nd.parent_id,
            title=title.strip() or "Ý cùng cấp",
            sort_order=next_order,
            depth=nd.depth,
            node_type="leaf",
        )
        self.undo_stack.push(
            AddNodeCommand(self, new_nd, expand_parent=True, text="Thêm ý cùng cấp")
        )
        return new_nd

    def edit_node(self, node_id: str, fields: dict, text: str = "Cập nhật node") -> None:
        if node_id not in self.nodes:
            return
        cur = self.nodes[node_id]
        changed = {k: v for k, v in fields.items() if getattr(cur, k) != v}
        if not changed:
            return
        if "title" in changed and not str(changed["title"]).strip():
            return
        self.undo_stack.push(EditNodeCommand(self, node_id, changed, text=text))

    def delete_node(self, node_id: str) -> bool:
        if node_id not in self.nodes or node_id == self.root_id:
            return False
        self.undo_stack.push(DeleteSubtreeCommand(self, node_id))
        return True

    def duplicate_node(self, node_id: str) -> str | None:
        if node_id not in self.nodes or node_id == self.root_id:
            return None
        orig = self.nodes[node_id]
        if not orig.parent_id:
            return None
        subtree = self.collect_subtree_copy(node_id)
        id_map = {n.id: uuid.uuid4().hex for n in subtree}
        siblings = self.children_of(orig.parent_id)
        next_order = (siblings[-1].sort_order + 1) if siblings else 0
        cloned: list[NodeData] = []
        for n in subtree:
            c = copy.deepcopy(n)
            c.id = id_map[n.id]
            if n.id == node_id:
                c.parent_id = orig.parent_id
                c.sort_order = next_order
                c.title = f"{n.title} (Bản sao)"
            else:
                c.parent_id = id_map[n.parent_id] if n.parent_id else orig.parent_id
            c.manual_x = None
            c.manual_y = None
            cloned.append(c)
        new_root_id = id_map[node_id]
        self.undo_stack.push(
            PasteSubtreeCommand(self, cloned, new_root_id, orig.parent_id, text="Nhân bản nhánh")
        )
        return new_root_id

    def copy_node(self, node_id: str) -> bool:
        if node_id not in self.nodes:
            return False
        self._clipboard_subtree = self.collect_subtree_copy(node_id)
        self._clipboard_root_id = node_id
        return True

    def paste_as_child(self, parent_id: str) -> str | None:
        if not self._clipboard_subtree or not self._clipboard_root_id or parent_id not in self.nodes:
            return None
        id_map = {n.id: uuid.uuid4().hex for n in self._clipboard_subtree}
        siblings = self.children_of(parent_id)
        next_order = (siblings[-1].sort_order + 1) if siblings else 0
        cloned: list[NodeData] = []
        for n in self._clipboard_subtree:
            c = copy.deepcopy(n)
            c.id = id_map[n.id]
            if n.id == self._clipboard_root_id:
                c.parent_id = parent_id
                c.sort_order = next_order
            else:
                c.parent_id = id_map[n.parent_id] if n.parent_id else parent_id
            c.manual_x = None
            c.manual_y = None
            cloned.append(c)
        new_root_id = id_map[self._clipboard_root_id]
        self.undo_stack.push(
            PasteSubtreeCommand(self, cloned, new_root_id, parent_id, text="Dán nhánh")
        )
        return new_root_id

    def move_child_order(self, node_id: str, delta: int) -> None:
        nd = self.nodes.get(node_id)
        if nd is None or not nd.parent_id:
            return
        siblings = self.children_of(nd.parent_id)
        ids = [s.id for s in siblings]
        idx = ids.index(node_id)
        new_idx = max(0, min(len(ids) - 1, idx + delta))
        if new_idx == idx:
            return
        new_ids = list(ids)
        new_ids.insert(new_idx, new_ids.pop(idx))
        self.undo_stack.push(ReorderNodeCommand(self, nd.parent_id, ids, new_ids))

    def commit_manual_move(self, node_id: str, new_x: float, new_y: float) -> None:
        if node_id not in self.nodes:
            return
        old_mode = self.view_state.layout_mode
        old_pos = {nid: (n.manual_x, n.manual_y) for nid, n in self.nodes.items()}
        self.undo_stack.push(
            MoveNodeCommand(self, node_id, old_mode, old_pos, (round(new_x, 1), round(new_y, 1)))
        )

    def reset_to_auto_layout(self) -> None:
        self.undo_stack.push(ResetAutoLayoutCommand(self))

    def set_theme(self, theme_id: str) -> None:
        if self.view_state.theme_id != theme_id:
            self.view_state.theme_id = theme_id
            self._mark_dirty()
            self.view_state_changed.emit()
            self.structure_changed.emit()

    def set_connector_style(self, style: str) -> None:
        if style in ("bezier", "orthogonal") and self.view_state.connector_style != style:
            self.view_state.connector_style = style
            self._mark_dirty()
            self.view_state_changed.emit()
            self.structure_changed.emit()

    # --- Internal helpers ---
    def _insert_node_internal(self, node: NodeData, *, expand_parent: bool) -> None:
        self.nodes[node.id] = node
        if expand_parent and node.parent_id:
            self.view_state.expanded_ids.add(node.parent_id)
        self._recompute_depths_and_orders()

    def _remove_subtree_internal(self, node_id: str) -> None:
        if node_id not in self.nodes or node_id == self.root_id:
            return
        to_remove = [node_id, *self.descendants_of(node_id)]
        for nid in to_remove:
            self.nodes.pop(nid, None)
            self.view_state.expanded_ids.discard(nid)
        self._recompute_depths_and_orders()

    def _recompute_depths_and_orders(self) -> None:
        if not self.root_id or self.root_id not in self.nodes:
            return
        queue = [(self.root_id, 0)]
        visited: set[str] = set()
        while queue:
            nid, depth = queue.pop(0)
            if nid in visited:
                continue
            visited.add(nid)
            nd = self.nodes[nid]
            nd.depth = depth
            children = self.children_of(nid)
            nd.node_type = "root" if nid == self.root_id else ("branch" if children else "leaf")
            for idx, ch in enumerate(children):
                ch.sort_order = idx
                queue.append((ch.id, depth + 1))
