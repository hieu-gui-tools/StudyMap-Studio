"""Mindmap JSON Import Service: Create New, Diff Preview, Replace (with snapshot), and Merge."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from study_map_studio.ai_prompt.schemas import MindmapDocumentSchema, MindmapNodeSchema
from study_map_studio.database.base import new_uuid
from study_map_studio.mindmap.models import NodeData, ViewStateData
from study_map_studio.services.mindmap_service import MindmapService
from study_map_studio.utils.text import normalize_vi_search


@dataclass(slots=True)
class ImportDiffSummary:
    existing_count: int
    incoming_count: int
    matched_titles: list[str] = field(default_factory=list)
    added_titles: list[str] = field(default_factory=list)
    removed_titles: list[str] = field(default_factory=list)


def _flatten_schema_to_nodes(
    doc: MindmapDocumentSchema,
    *,
    regenerate_ids: bool = False,
) -> tuple[str, dict[str, NodeData], set[str]]:
    nodes: dict[str, NodeData] = {}
    expanded: set[str] = set()
    root_id = new_uuid() if regenerate_ids else doc.root.id

    def walk(
        s_node: MindmapNodeSchema,
        node_id: str,
        parent_id: str | None,
        depth: int,
        order: int,
    ) -> None:
        has_children = bool(s_node.children)
        if depth <= 1 and has_children:
            expanded.add(node_id)
        nodes[node_id] = NodeData(
            id=node_id,
            parent_id=parent_id,
            title=s_node.title,
            summary=s_node.summary,
            detail=s_node.detail,
            keywords=list(s_node.keywords),
            notes=s_node.notes,
            sort_order=order,
            depth=depth,
            node_type="root" if parent_id is None else ("branch" if has_children else "leaf"),
            color=s_node.color,
            icon=s_node.icon,
        )
        for idx, ch in enumerate(s_node.children):
            ch_id = new_uuid() if regenerate_ids else ch.id
            walk(ch, ch_id, node_id, depth + 1, idx)

    walk(doc.root, root_id, None, 0, 0)
    return root_id, nodes, expanded


class MindmapImportService:
    def __init__(self, mindmap_service: MindmapService) -> None:
        self._mm_svc = mindmap_service

    def preview_diff(
        self, target_mindmap_id: str, incoming: MindmapDocumentSchema
    ) -> ImportDiffSummary:
        agg = self._mm_svc.load_mindmap(target_mindmap_id)
        existing_titles = {
            normalize_vi_search(n.title): n.title for n in agg.nodes.values()
        }
        incoming_titles: dict[str, str] = {}

        def collect(s_node: MindmapNodeSchema) -> None:
            incoming_titles[normalize_vi_search(s_node.title)] = s_node.title
            for ch in s_node.children:
                collect(ch)

        collect(incoming.root)
        matched = [
            title for norm, title in incoming_titles.items() if norm in existing_titles
        ]
        added = [
            title for norm, title in incoming_titles.items() if norm not in existing_titles
        ]
        removed = [
            title for norm, title in existing_titles.items() if norm not in incoming_titles
        ]
        return ImportDiffSummary(
            existing_count=len(agg.nodes),
            incoming_count=len(incoming_titles),
            matched_titles=matched,
            added_titles=added,
            removed_titles=removed,
        )

    def import_as_new(
        self,
        workspace_id: str,
        doc: MindmapDocumentSchema,
        *,
        subject_id: str | None = None,
        topic_id: str | None = None,
        question_id: str | None = None,
        theme_id: str = "ocean_blue",
    ) -> str:
        mm = self._mm_svc.create_mindmap(
            workspace_id,
            doc.title,
            subject_id=subject_id,
            topic_id=topic_id,
            question_id=question_id,
            description=doc.description,
            theme_id=theme_id,
            root_summary=doc.root.summary,
        )
        root_id, nodes, expanded = _flatten_schema_to_nodes(doc, regenerate_ids=True)
        # Keep newly created root_node_id or update cleanly
        vs = ViewStateData(
            expanded_ids=expanded,
            selected_node_id=root_id,
            theme_id=theme_id,
        )
        self._mm_svc.save_mindmap_state(
            mm.id, nodes, root_id, vs, title=doc.title, word_bank=doc.word_bank
        )
        self._mm_svc.create_version_snapshot(mm.id, label="Import từ AI JSON")
        return mm.id

    def import_replace(self, target_mindmap_id: str, doc: MindmapDocumentSchema) -> str:
        """Create automatic backup snapshot before replacing existing Mindmap."""
        self._mm_svc.create_version_snapshot(
            target_mindmap_id, label="Tự động lưu trước khi Replace từ JSON"
        )
        agg = self._mm_svc.load_mindmap(target_mindmap_id)
        root_id, nodes, expanded = _flatten_schema_to_nodes(doc, regenerate_ids=True)
        vs = ViewStateData(
            expanded_ids=expanded,
            selected_node_id=root_id,
            theme_id=agg.view_state.theme_id,
            connector_style=agg.view_state.connector_style,
        )
        self._mm_svc.save_mindmap_state(
            target_mindmap_id,
            nodes,
            root_id,
            vs,
            title=doc.title,
            word_bank=doc.word_bank,
        )
        self._mm_svc.create_version_snapshot(target_mindmap_id, label="Replace từ AI JSON")
        return target_mindmap_id

    def import_merge(
        self,
        target_mindmap_id: str,
        doc: MindmapDocumentSchema,
        *,
        attach_to_node_id: str | None = None,
    ) -> str:
        """Merge incoming Level-1 branches (or full tree) into an existing Mindmap cleanly."""
        self._mm_svc.create_version_snapshot(
            target_mindmap_id, label="Tự động lưu trước khi Merge từ JSON"
        )
        agg = self._mm_svc.load_mindmap(target_mindmap_id)
        nodes = dict(agg.nodes)
        parent_id = (
            attach_to_node_id
            if attach_to_node_id and attach_to_node_id in nodes
            else agg.root_node_id
        )
        existing_children = [n for n in nodes.values() if n.parent_id == parent_id]
        existing_norm_map = {
            normalize_vi_search(n.title): n for n in existing_children
        }
        next_order = (max((n.sort_order for n in existing_children), default=-1)) + 1

        def add_subtree(
            s_node: MindmapNodeSchema,
            p_id: str,
            depth: int,
            order: int,
        ) -> None:
            new_id = uuid.uuid4().hex
            nodes[new_id] = NodeData(
                id=new_id,
                parent_id=p_id,
                title=s_node.title,
                summary=s_node.summary,
                detail=s_node.detail,
                keywords=list(s_node.keywords),
                notes=s_node.notes,
                sort_order=order,
                depth=depth,
                node_type="branch" if s_node.children else "leaf",
                color=s_node.color,
                icon=s_node.icon,
            )
            for idx, ch in enumerate(s_node.children):
                add_subtree(ch, new_id, depth + 1, idx)

        base_depth = nodes[parent_id].depth + 1
        branches_to_merge = doc.root.children or [doc.root]
        for s_branch in branches_to_merge:
            norm_t = normalize_vi_search(s_branch.title)
            if norm_t in existing_norm_map:
                # Merge children under existing matching branch
                target_branch = existing_norm_map[norm_t]
                cur_sub = [n for n in nodes.values() if n.parent_id == target_branch.id]
                sub_norm = {normalize_vi_search(n.title) for n in cur_sub}
                sub_order = (max((n.sort_order for n in cur_sub), default=-1)) + 1
                for ch in s_branch.children:
                    if normalize_vi_search(ch.title) not in sub_norm:
                        add_subtree(ch, target_branch.id, target_branch.depth + 1, sub_order)
                        sub_order += 1
            else:
                add_subtree(s_branch, parent_id, base_depth, next_order)
                next_order += 1

        agg.view_state.expanded_ids.add(parent_id)
        merged_wb = (list(agg.word_bank) + list(doc.word_bank)) if doc.word_bank else None
        self._mm_svc.save_mindmap_state(
            target_mindmap_id, nodes, agg.root_node_id, agg.view_state, word_bank=merged_wb
        )
        return target_mindmap_id
