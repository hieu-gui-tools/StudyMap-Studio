"""Knowledge Comparison Service: compare two Mindmaps structurally & semantically."""

from __future__ import annotations

from dataclasses import dataclass, field

from study_map_studio.services.mindmap_service import MindmapService
from study_map_studio.utils.text import normalize_vi_search


@dataclass(slots=True)
class MindmapComparisonReport:
    title_a: str
    title_b: str
    count_a: int
    count_b: int
    similarity_percent: float
    common_nodes: list[tuple[str, str, str]] = field(default_factory=list)  # (title, sum_a, sum_b)
    only_in_a: list[str] = field(default_factory=list)
    only_in_b: list[str] = field(default_factory=list)


class CompareService:
    def __init__(self, mindmap_service: MindmapService) -> None:
        self._mm_svc = mindmap_service

    def compare_mindmaps(self, mindmap_id_a: str, mindmap_id_b: str) -> MindmapComparisonReport:
        agg_a = self._mm_svc.load_mindmap(mindmap_id_a)
        agg_b = self._mm_svc.load_mindmap(mindmap_id_b)

        map_a = {normalize_vi_search(n.title): n for n in agg_a.nodes.values()}
        map_b = {normalize_vi_search(n.title): n for n in agg_b.nodes.values()}

        common_keys = [k for k in map_a if k in map_b]
        only_a_keys = [k for k in map_a if k not in map_b]
        only_b_keys = [k for k in map_b if k not in map_a]

        union_len = len(set(map_a.keys()) | set(map_b.keys()))
        sim = round((len(common_keys) / max(1, union_len)) * 100.0, 1)

        return MindmapComparisonReport(
            title_a=agg_a.title,
            title_b=agg_b.title,
            count_a=len(agg_a.nodes),
            count_b=len(agg_b.nodes),
            similarity_percent=sim,
            common_nodes=[
                (map_a[k].title, map_a[k].summary, map_b[k].summary) for k in common_keys
            ],
            only_in_a=[map_a[k].title for k in only_a_keys],
            only_in_b=[map_b[k].title for k in only_b_keys],
        )
