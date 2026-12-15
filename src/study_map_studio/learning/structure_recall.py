"""Two-stage Mindmap Structure Recall & Branch Cloze Practice Engine (Offline + AI Review).

Stage 1: Build branch skeleton from memory and check structural accuracy by depth (1, 2, 3, All).
Stage 2: Fill words/meanings into sentence-template branch cards, grade offline, and generate
         structured Vietnamese AI grading + key-point + explanation prompts (or direct AI API).
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from itertools import permutations

from study_map_studio.learning.latex_html import replace_inline_math_with_placeholders
from study_map_studio.mindmap.models import NodeData
from study_map_studio.utils.text import normalize_vi_search

_VI_STOPWORDS: frozenset[str] = frozenset(
    {
        "la",
        "cua",
        "va",
        "cac",
        "nhung",
        "mot",
        "cho",
        "voi",
        "trong",
        "ngoai",
        "tai",
        "tu",
        "den",
        "toi",
        "qua",
        "do",
        "nho",
        "gom",
        "bao",
        "theo",
        "khi",
        "ve",
        "de",
        "hay",
        "hoac",
        "nhu",
        "duoc",
        "bi",
        "se",
        "da",
        "dang",
        "co",
        "khong",
        "vao",
        "ra",
        "len",
        "xuong",
        "tren",
        "duoi",
        "giua",
        "bang",
        "neu",
        "thi",
        "ma",
        "vi",
        "nen",
        "giup",
        "lam",
        "tao",
        "su",
        "viec",
        "nhieu",
        "moi",
        "tung",
        "co che",
        "qua trinh",
        "phan",
        "loai",
        "cau",
        "bai",
    }
)

_VI_FUNCTION_WORDS: frozenset[str] = _VI_STOPWORDS | frozenset(
    {
        "qua",
        "trinh",
        "che",
        "chinh",
        "phu",
        "muc",
        "y",
        "nhanh",
        "chi",
        "tiet",
        "dac",
        "diem",
        "vai",
        "tro",
        "nguyen",
        "tac",
        "hien",
        "tuong",
        "hoat",
        "dong",
        "chuc",
        "nang",
        "khai",
        "niem",
        "dinh",
        "nghia",
    }
)

_GENERIC_BRANCH_RE = re.compile(r"^(?:nhanh|y|node|muc|branch)\s*[\d.\-_]*$", re.IGNORECASE)
_LEADING_NUM_PREFIX_RE = re.compile(
    r"^(\s*(?:(?:cau|câu|bai|bài|phan|phần|chuong|chương|muc|mục)\s*\d+\s*[:.)\-]?|\d+(?:\.\d+)*\s*[:.)\-])\s*)",
    re.IGNORECASE,
)
_WORD_RE = re.compile(r"[0-9A-Za-zÀ-ỹ]+")
_NUM_TOKEN_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?")
_FORMULA_RE = re.compile(
    r"(?:"
    r"[A-Za-zÀ-ỹ0-9.,]+\s*(?:[=<>≤≥≈±]|->|→|↔)\s*[A-Za-zÀ-ỹ0-9.,/\-+]+"
    r"|\b[CTLS]\d+\s*[-–]\s*[CTLS]?\d+\b"
    r"|\b\d+[,\.]\d+-[A-Za-z]{2,}\b"
    r"|\b[A-Z][A-Za-z]{0,4}\d+(?:[A-Za-z0-9/+]*[+-]?)(?![A-Za-zÀ-ỹ0-9\-])"
    r"|\b[A-Z]{2,5}(?:\d|[+-])+\b"
    r")"
)
_UNIT_PATTERN = (
    r"(?:%|mmHg|cmH2O|kPa|Pa|mm|cm|dm|km|µm|um|nm|mL|ml|dL|g|kg|mg|µg|ug|mol|mmol|mEq|"
    r"Hz|kHz|MHz|mV|V|mA|A|W|J|cal|kcal|°C|K|lít|lit|lớp|lop|tầng|tang|lần|lan|"
    r"giây|giay|phút|phut|giờ|gio|ngày|ngay|tuần|tuan|tháng|thang|năm|nam|nhánh|nhanh|ý|y)"
)
_NUMBER_UNIT_RE = re.compile(
    rf"(?<![A-Za-zÀ-ỹ0-9])"
    rf"[-+]?\d+(?:[.,]\d+)?"
    rf"(?:\s*(?:-|–|đến|den|tới|toi)\s*[-+]?\d+(?:[.,]\d+)?)?"
    rf"\s*{_UNIT_PATTERN}"
    rf"(?![A-Za-zÀ-ỹ0-9])",
    re.IGNORECASE,
)
_STANDALONE_PERCENT_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?\s*%")
_CAP_ENTITY_RE = re.compile(
    r"\b(?:[A-Z][a-zÀ-ỹ]{2,}(?:[-–][A-Z][a-zÀ-ỹ]{1,})*|[A-Z]{2,6})\b"
)


@dataclass(slots=True)
class ClozeBlankItem:
    index: int
    answer: str
    kind: str  # "keyword" | "formula" | "number_unit" | "entity" | "phrase" | "title"
    placeholder: str
    first_letter_hint: str
    medium_hint: str


@dataclass(slots=True)
class ClozeSegment:
    is_blank: bool
    text: str = ""
    blank_index: int = -1


@dataclass(slots=True)
class BlankCheckItem:
    blank_index: int
    expected_answer: str
    user_answer: str
    score_percent: float
    status: str  # "correct" | "partial" | "wrong"
    feedback: str


@dataclass(slots=True)
class LevelStructureSummary:
    depth: int
    expected_count: int
    user_count: int
    status: str  # "ok" | "missing" | "extra"


@dataclass(slots=True)
class StructureCheckResult:
    is_exact_match: bool
    accuracy_percent: float
    expected_total_branches: int
    user_total_branches: int
    max_depth: int
    level_summaries: list[LevelStructureSummary]
    issues: list[str]
    matched_branch_notes: list[str]
    node_statuses: dict[str, str]  # user_node_id -> "ok" | "missing" | "extra"


@dataclass(slots=True)
class BranchFillSlot:
    node_id: str
    parent_id: str | None
    depth: int
    path_label: str
    parent_title_hint: str
    expected_title: str
    expected_summary: str
    expected_detail: str
    keywords: list[str]
    sentence_template: str
    blank_terms: list[str]
    cloze_segments: list[ClozeSegment] = field(default_factory=list)
    cloze_blanks: list[ClozeBlankItem] = field(default_factory=list)
    cloze_mode: str = "cloze_smart"


@dataclass(slots=True)
class NodeFillEvaluation:
    node_id: str
    path_label: str
    expected_title: str
    expected_summary: str
    user_answer: str
    score_percent: float
    status: str  # "correct" | "partial" | "wrong"
    matched_keywords: list[str]
    missing_keywords: list[str]
    hint_text: str
    explanation: str
    blank_results: list[BlankCheckItem] = field(default_factory=list)


@dataclass(slots=True)
class FillCheckResult:
    overall_score: float
    correct_count: int
    partial_count: int
    wrong_count: int
    total_slots: int
    evaluations: list[NodeFillEvaluation]
    key_takeaways: list[str]


def depth_level_label(max_depth: int) -> str:
    if max_depth <= 0:
        return "Tất cả các cấp"
    return f"Cấp {max_depth}"


def extract_target_subtree(
    nodes: dict[str, NodeData],
    root_id: str,
    max_depth: int = 0,
) -> tuple[dict[str, NodeData], dict[str, list[str]]]:
    """Return filtered nodes and ordered children map for depth <= max_depth (0 = All)."""
    if not root_id or root_id not in nodes:
        return {}, {}

    raw_children: dict[str, list[NodeData]] = {}
    for nd in nodes.values():
        if nd.parent_id is not None and nd.parent_id in nodes:
            raw_children.setdefault(nd.parent_id, []).append(nd)
    for lst in raw_children.values():
        lst.sort(key=lambda x: (x.sort_order, x.title))

    filtered: dict[str, NodeData] = {}
    children_map: dict[str, list[str]] = {}

    def walk(nid: str, depth: int) -> None:
        nd = nodes[nid]
        filtered[nid] = nd
        if max_depth > 0 and depth >= max_depth:
            children_map[nid] = []
            return
        chs = raw_children.get(nid, [])
        children_map[nid] = [c.id for c in chs]
        for ch in chs:
            walk(ch.id, depth + 1)

    walk(root_id, 0)
    return filtered, children_map


def _is_generic_label(text: str) -> bool:
    norm = normalize_vi_search(text)
    if not norm:
        return True
    return bool(_GENERIC_BRANCH_RE.match(norm))


def _label_similarity(user_title: str, target_title: str) -> float:
    if _is_generic_label(user_title):
        return 0.0
    u_norm = normalize_vi_search(user_title)
    t_norm = normalize_vi_search(target_title)
    if not u_norm or not t_norm:
        return 0.0
    if u_norm in t_norm or t_norm in u_norm:
        return 0.92
    u_toks = {t for t in _WORD_RE.findall(u_norm) if t not in _VI_STOPWORDS}
    t_toks = {t for t in _WORD_RE.findall(t_norm) if t not in _VI_STOPWORDS}
    overlap = len(u_toks & t_toks) / max(1, len(u_toks | t_toks)) if (u_toks or t_toks) else 0.0
    seq = SequenceMatcher(None, u_norm, t_norm).ratio()
    return max(overlap, seq)


def _subtree_signature(nid: str, children_map: dict[str, list[str]]) -> tuple[int, int]:
    """Return (direct_child_count, total_descendants) for structural pairing."""
    direct = children_map.get(nid, [])
    total = len(direct)
    for cid in direct:
        total += _subtree_signature(cid, children_map)[1]
    return len(direct), total


def _pair_children(
    expected_ids: list[str],
    user_ids: list[str],
    target_nodes: dict[str, NodeData],
    target_children: dict[str, list[str]],
    user_nodes: dict[str, NodeData],
    user_children: dict[str, list[str]],
) -> list[tuple[str, str]]:
    """Pair user child branches to expected child branches maximizing structural + label fit."""
    if not expected_ids or not user_ids:
        return []

    def pair_score(eid: str, uid: str, e_idx: int, u_idx: int) -> float:
        e_dir, e_tot = _subtree_signature(eid, target_children)
        u_dir, u_tot = _subtree_signature(uid, user_children)
        dir_penalty = abs(e_dir - u_dir) * 2.5
        tot_penalty = abs(e_tot - u_tot) * 0.6
        sim = _label_similarity(user_nodes[uid].title, target_nodes[eid].title)
        order_bonus = 0.25 if e_idx == u_idx else 0.0
        return 10.0 - dir_penalty - tot_penalty + (sim * 4.5) + order_bonus

    # Exact optimal pairing when branching factor <= 7 (typical Mindmap level)
    k = min(len(expected_ids), len(user_ids))
    if len(expected_ids) <= 7 and len(user_ids) <= 7:
        best_score = -1e9
        best_pairs: list[tuple[str, str]] = []
        if len(expected_ids) >= len(user_ids):
            for exp_perm in permutations(range(len(expected_ids)), k):
                sc = sum(
                    pair_score(expected_ids[ei], user_ids[ui], ei, ui)
                    for ui, ei in enumerate(exp_perm)
                )
                if sc > best_score:
                    best_score = sc
                    best_pairs = [(expected_ids[ei], user_ids[ui]) for ui, ei in enumerate(exp_perm)]
        else:
            for usr_perm in permutations(range(len(user_ids)), k):
                sc = sum(
                    pair_score(expected_ids[ei], user_ids[ui], ei, ui)
                    for ei, ui in enumerate(usr_perm)
                )
                if sc > best_score:
                    best_score = sc
                    best_pairs = [(expected_ids[ei], user_ids[ui]) for ei, ui in enumerate(usr_perm)]
        return best_pairs

    # Greedy fallback for very wide trees
    used_u: set[int] = set()
    pairs: list[tuple[str, str]] = []
    for ei, eid in enumerate(expected_ids):
        best_ui = -1
        best_sc = -1e9
        for ui, uid in enumerate(user_ids):
            if ui in used_u:
                continue
            sc = pair_score(eid, uid, ei, ui)
            if sc > best_sc:
                best_sc = sc
                best_ui = ui
        if best_ui >= 0:
            used_u.add(best_ui)
            pairs.append((eid, user_ids[best_ui]))
    return pairs


def evaluate_structure(
    target_nodes: dict[str, NodeData],
    target_root_id: str,
    user_nodes: dict[str, NodeData],
    user_root_id: str,
    max_depth: int = 0,
) -> StructureCheckResult:
    """Compare user's constructed skeleton against target Mindmap within max_depth (0 = All)."""
    t_nodes, t_children = extract_target_subtree(target_nodes, target_root_id, max_depth)
    u_nodes, u_children = extract_target_subtree(user_nodes, user_root_id, max_depth)

    if not t_nodes:
        return StructureCheckResult(
            is_exact_match=True,
            accuracy_percent=100.0,
            expected_total_branches=0,
            user_total_branches=0,
            max_depth=max_depth,
            level_summaries=[],
            issues=["Mindmap hiện tại chưa có nhánh con để luyện tập."],
            matched_branch_notes=[],
            node_statuses={},
        )

    # Count nodes per depth
    def depth_counts(
        sub_nodes: dict[str, NodeData], sub_children: dict[str, list[str]], rid: str
    ) -> dict[int, int]:
        counts: dict[int, int] = {}

        def _walk(nid: str, d: int) -> None:
            if d > 0:
                counts[d] = counts.get(d, 0) + 1
            for cid in sub_children.get(nid, []):
                _walk(cid, d + 1)

        if rid in sub_nodes:
            _walk(rid, 0)
        return counts

    exp_by_depth = depth_counts(t_nodes, t_children, target_root_id)
    usr_by_depth = depth_counts(u_nodes, u_children, user_root_id)
    all_depths = sorted(set(exp_by_depth) | set(usr_by_depth))

    level_summaries: list[LevelStructureSummary] = []
    for d in all_depths:
        ec = exp_by_depth.get(d, 0)
        uc = usr_by_depth.get(d, 0)
        st = "ok" if ec == uc else ("missing" if uc < ec else "extra")
        level_summaries.append(LevelStructureSummary(depth=d, expected_count=ec, user_count=uc, status=st))

    issues: list[str] = []
    matched_notes: list[str] = []
    node_statuses: dict[str, str] = {}

    matched_slots = 0
    total_expected_slots = max(0, len(t_nodes) - 1)
    extra_slots = 0

    def compare_pair(exp_id: str, usr_id: str, depth: int, path_prefix: str) -> bool:
        nonlocal matched_slots, extra_slots
        exp_kids = t_children.get(exp_id, [])
        usr_kids = u_children.get(usr_id, [])

        # Check optional label hint match on non-root nodes
        if depth > 0:
            u_title = u_nodes[usr_id].title
            t_title = t_nodes[exp_id].title
            sim = _label_similarity(u_title, t_title)
            if not _is_generic_label(u_title) and sim >= 0.45:
                matched_notes.append(f"✅ {path_prefix}: '{u_title}' khớp ý với '{t_title}'")

        pairs = _pair_children(exp_kids, usr_kids, t_nodes, t_children, u_nodes, u_children)
        paired_u = {uid for _, uid in pairs}
        paired_e = {eid for eid, _ in pairs}

        local_ok = len(exp_kids) == len(usr_kids)
        if len(usr_kids) < len(exp_kids):
            diff = len(exp_kids) - len(usr_kids)
            if depth == 0:
                issues.append(
                    f"Cấp 1: Cần {len(exp_kids)} nhánh chính (bạn đang dựng {len(usr_kids)} nhánh, còn thiếu {diff} nhánh)."
                )
            else:
                issues.append(
                    f"{path_prefix}: Cần {len(exp_kids)} nhánh con cấp {depth + 1} (bạn dựng {len(usr_kids)}, thiếu {diff})."
                )
        elif len(usr_kids) > len(exp_kids):
            diff = len(usr_kids) - len(exp_kids)
            if depth == 0:
                issues.append(
                    f"Cấp 1: Chỉ có {len(exp_kids)} nhánh chính (bạn đang dựng dư {diff} nhánh)."
                )
            else:
                issues.append(
                    f"{path_prefix}: Chỉ có {len(exp_kids)} nhánh con cấp {depth + 1} (bạn đang dựng dư {diff} nhánh)."
                )

        # Mark extra user children (and all their descendants) as extra
        def mark_extra_subtree(uid: str) -> None:
            nonlocal extra_slots
            node_statuses[uid] = "extra"
            extra_slots += 1
            for ch in u_children.get(uid, []):
                mark_extra_subtree(ch)

        for uid in usr_kids:
            if uid not in paired_u:
                mark_extra_subtree(uid)

        # Recurse on paired children
        all_children_ok = local_ok
        for idx_p, (eid, uid) in enumerate(pairs, start=1):
            matched_slots += 1
            child_label = (
                f"Nhánh {idx_p}" if depth == 0 else f"{path_prefix}.{idx_p}"
            )
            sub_ok = compare_pair(eid, uid, depth + 1, child_label)
            if not sub_ok:
                all_children_ok = False

        # Set status on current user node
        if depth == 0:
            node_statuses[usr_id] = "ok" if all_children_ok else ("missing" if len(usr_kids) < len(exp_kids) else "extra")
        else:
            if not local_ok:
                node_statuses[usr_id] = "missing" if len(usr_kids) < len(exp_kids) else "extra"
            elif not all_children_ok:
                node_statuses[usr_id] = "missing"
            else:
                node_statuses[usr_id] = "ok"

        # Account for unmatched expected descendants
        if len(paired_e) < len(exp_kids):
            all_children_ok = False
        return all_children_ok

    exact = compare_pair(target_root_id, user_root_id, 0, "Root")

    # Compute overall structural accuracy (0..100)
    denom = max(1, total_expected_slots + extra_slots)
    if total_expected_slots == 0:
        acc = 100.0 if extra_slots == 0 else 0.0
    else:
        acc = round(max(0.0, min(100.0, (matched_slots / denom) * 100.0)), 1)
    if exact and not issues:
        acc = 100.0

    # Also warn if user built nodes deeper than selected max_depth
    if max_depth > 0:
        deeper_count = sum(
            1 for nid, nd in user_nodes.items() if nid != user_root_id and nd.depth > max_depth
        )
        if deeper_count > 0:
            exact = False
            issues.append(
                f"Bạn có {deeper_count} nhánh vượt quá {depth_level_label(max_depth)} đang chọn."
            )

    return StructureCheckResult(
        is_exact_match=exact and not issues,
        accuracy_percent=acc,
        expected_total_branches=total_expected_slots,
        user_total_branches=max(0, len(u_nodes) - 1),
        max_depth=max_depth,
        level_summaries=level_summaries,
        issues=issues,
        matched_branch_notes=matched_notes,
        node_statuses=node_statuses,
    )


def _mask_digits_in_text(token: str) -> str:
    return re.sub(r"\d", "_", token)


def make_first_letter_hint(answer: str) -> str:
    """Create a progressive level-1 hint (first letters + word count, hiding exact numbers)."""
    cleaned = answer.strip()
    if not cleaned:
        return "___"
    words = cleaned.split()
    if len(words) == 1:
        tok = words[0]
        if any(ch.isdigit() for ch in tok):
            masked = _mask_digits_in_text(tok)
            return f"{masked} (số/công thức)"
        if len(tok) <= 2:
            return f"{tok[0]}… ({len(tok)} ký tự)"
        return f"{tok[0]}… ({len(tok)} ký tự)"

    parts: list[str] = []
    for w in words[:5]:
        if any(ch.isdigit() for ch in w):
            parts.append(_mask_digits_in_text(w))
        elif w.isalnum() or any(ch.isalpha() for ch in w):
            first_alpha = next((ch for ch in w if ch.isalpha()), w[0])
            parts.append(f"{first_alpha}…")
        else:
            parts.append(w)
    suffix = "…" if len(words) > 5 else ""
    return f"{' '.join(parts)}{suffix} ({len(words)} từ)"


def make_medium_hint(answer: str) -> str:
    """Create a progressive level-2 hint revealing roughly 45%-55% of each word/unit."""
    cleaned = answer.strip()
    if not cleaned:
        return "___"
    words = cleaned.split()
    out: list[str] = []
    for w in words[:6]:
        if len(w) <= 2:
            out.append(w[0] + "_")
        elif any(ch.isdigit() for ch in w):
            # Reveal first char & trailing non-digit unit, mask inner digits
            first_c = w[0]
            tail_m = re.search(r"([%A-Za-zÀ-ỹ°]+)$", w)
            unit = tail_m.group(1) if tail_m and not tail_m.group(1)[0].isdigit() else ""
            out.append(f"{first_c}…{unit}")
        else:
            keep = max(1, (len(w) + 1) // 2)
            out.append(f"{w[:keep]}…")
    if len(words) > 6:
        out.append("…")
    return " ".join(out)


def _canonicalize_num_token(raw: str) -> str:
    s = raw.replace(",", ".").strip()
    try:
        val = float(s)
        if val.is_integer():
            return str(int(val))
        return f"{val:g}"
    except ValueError:
        return s


def _extract_numeric_tokens(text: str) -> list[str]:
    return [_canonicalize_num_token(m.group(0)) for m in _NUM_TOKEN_RE.finditer(text)]


def _numbers_incompatible(expected: str, actual: str) -> tuple[bool, list[str], list[str]]:
    """Return (has_mismatch, expected_nums, actual_nums) guarding numbers/formulas."""
    exp_nums = _extract_numeric_tokens(expected)
    if not exp_nums:
        return False, [], []
    act_nums = _extract_numeric_tokens(actual)
    if not act_nums:
        return True, exp_nums, []
    return exp_nums != act_nums, exp_nums, act_nums


@dataclass(slots=True)
class _CandidateSpan:
    start: int
    end: int
    text: str
    kind: str
    priority: int


def _spans_overlap(a_start: int, a_end: int, taken: list[tuple[int, int]]) -> bool:
    return any(not (a_end <= t0 or a_start >= t1) for t0, t1 in taken)


def _extract_smart_candidates(
    text: str,
    keywords: list[str],
    *,
    is_sentence_start: bool = True,
) -> list[_CandidateSpan]:
    """Identify semantically intact Cloze spans (keywords, formulas, numbers+units, entities, phrases)."""
    candidates: list[_CandidateSpan] = []
    taken: list[tuple[int, int]] = []

    def try_add(start: int, end: int, kind: str, priority: int) -> None:
        raw = text[start:end].strip(" ,.;:!?\"'()[]{}")
        if not raw:
            return
        real_start = text.find(raw, start, end)
        if real_start < 0:
            return
        real_end = real_start + len(raw)
        if real_end <= real_start or _spans_overlap(real_start, real_end, taken):
            return
        taken.append((real_start, real_end))
        candidates.append(_CandidateSpan(real_start, real_end, raw, kind, priority))

    # Tier 1: Explicit keywords (longest first, word-boundary safe)
    for kw in sorted({k.strip() for k in keywords if len(k.strip()) >= 2}, key=len, reverse=True):
        pat = re.compile(
            rf"(?<![0-9A-Za-zÀ-ỹ]){re.escape(kw)}(?![0-9A-Za-zÀ-ỹ])",
            re.IGNORECASE,
        )
        m = pat.search(text)
        if m:
            try_add(m.start(), m.end(), "keyword", 100)

    # Tier 2: Formulas, equations, anatomical/chemical symbols
    for m in _FORMULA_RE.finditer(text):
        try_add(m.start(), m.end(), "formula", 95)

    # Tier 3: Numbers with units & percentages
    for m in _NUMBER_UNIT_RE.finditer(text):
        try_add(m.start(), m.end(), "number_unit", 90)
    for m in _STANDALONE_PERCENT_RE.finditer(text):
        try_add(m.start(), m.end(), "number_unit", 88)

    # Tier 4: Proper nouns / acronyms / biomedical terms not solely lowercase stopword at pos 0
    for m in _CAP_ENTITY_RE.finditer(text):
        word_raw = m.group(0)
        norm_w = normalize_vi_search(word_raw)
        if norm_w in _VI_FUNCTION_WORDS:
            continue
        if is_sentence_start and m.start() == 0 and not word_raw.isupper() and len(word_raw) < 7:
            continue
        try_add(m.start(), m.end(), "entity", 78)

    # Tier 5: Cohesive 2-3 word Vietnamese content phrases between delimiters / function words
    tokens = list(_WORD_RE.finditer(text))
    chunk: list[re.Match[str]] = []

    def flush_chunk() -> None:
        if not chunk:
            return
        # Break chunk into clean 2-3 word phrases without stranding a weak 1-syllable piece
        n = len(chunk)
        i = 0
        while i < n:
            rem = n - i
            if rem == 1:
                m0 = chunk[i]
                if len(m0.group(0)) >= 4 and normalize_vi_search(m0.group(0)) not in _VI_FUNCTION_WORDS:
                    # Slight boost near end of chunk/sentence
                    prio = 62 if i > 0 else 56
                    try_add(m0.start(), m0.end(), "phrase", prio)
                i += 1
            elif rem == 3:
                try_add(chunk[i].start(), chunk[i + 2].end(), "phrase", 73)
                i += 3
            else:
                prio = 73 if i + 2 >= n else 70
                try_add(chunk[i].start(), chunk[i + 1].end(), "phrase", prio)
                i += 2
        chunk.clear()

    prev_end = 0
    for tok in tokens:
        gap = text[prev_end : tok.start()]
        if any(p in gap for p in (",", ";", ":", "-", "–", "(", ")", "/", "\n")):
            flush_chunk()
        norm_tok = normalize_vi_search(tok.group(0))
        in_taken = _spans_overlap(tok.start(), tok.end(), taken)
        if in_taken or len(tok.group(0)) < 2 or norm_tok in _VI_FUNCTION_WORDS:
            flush_chunk()
        else:
            chunk.append(tok)
        prev_end = tok.end()
    flush_chunk()

    return candidates


def build_smart_cloze(
    title: str,
    summary: str = "",
    keywords: list[str] | None = None,
    *,
    blank_mode: str = "cloze_smart",
) -> tuple[str, list[ClozeSegment], list[ClozeBlankItem]]:
    """Build structured phrase-aware Cloze segments and blank definitions for a Mindmap node."""
    mode = "cloze_smart" if blank_mode in ("cloze", "") else blank_mode
    cleaned_title = title.strip()
    cleaned_summary = summary.strip()
    kw_list = [k.strip() for k in (keywords or []) if k.strip()]

    if mode == "blank":
        answer = cleaned_title or (kw_list[0] if kw_list else "Nội dung nhánh")
        b_item = ClozeBlankItem(
            index=0,
            answer=answer,
            kind="title",
            placeholder="Tự nhớ tên nhánh & ý chính...",
            first_letter_hint=make_first_letter_hint(answer),
            medium_hint=make_medium_hint(answer),
        )
        segs = [ClozeSegment(is_blank=True, text="", blank_index=0)]
        return "Tự nhớ và điền tên nhánh / nội dung trọng tâm...", segs, [b_item]

    has_distinct_summary = bool(
        cleaned_summary
        and normalize_vi_search(cleaned_summary) != normalize_vi_search(cleaned_title)
    )
    source_sentence = (
        f"{cleaned_title}: {cleaned_summary}" if has_distinct_summary else cleaned_title
    )
    if not source_sentence:
        b_item = ClozeBlankItem(
            index=0,
            answer="",
            kind="title",
            placeholder="[1] ____",
            first_letter_hint="___",
            medium_hint="___",
        )
        return "______", [ClozeSegment(is_blank=True, blank_index=0)], [b_item]

    prefix = ""
    body = source_sentence
    m_pre = _LEADING_NUM_PREFIX_RE.match(source_sentence)
    if m_pre:
        prefix = m_pre.group(1)
        body = source_sentence[len(prefix) :]

    chosen_spans: list[_CandidateSpan] = []

    if mode == "cloze_hard" and cleaned_title:
        # Mask entire title (excluding leading numbering prefix) as Blank #1
        title_body = cleaned_title[len(prefix) :] if prefix and cleaned_title.startswith(prefix) else cleaned_title
        title_body = title_body.strip()
        if title_body:
            t_start = body.find(title_body)
            if t_start >= 0:
                chosen_spans.append(
                    _CandidateSpan(t_start, t_start + len(title_body), title_body, "title", 110)
                )
        if has_distinct_summary:
            colon_idx = body.find(": ")
            sum_offset = (colon_idx + 2) if colon_idx >= 0 else 0
            sum_text = body[sum_offset:]
            sum_cands = _extract_smart_candidates(sum_text, kw_list, is_sentence_start=True)
            sum_cands.sort(key=lambda c: (-c.priority, -len(c.text)))
            for sc in sum_cands:
                abs_s = sum_offset + sc.start
                abs_e = sum_offset + sc.end
                if not _spans_overlap(abs_s, abs_e, [(x.start, x.end) for x in chosen_spans]):
                    chosen_spans.append(_CandidateSpan(abs_s, abs_e, sc.text, sc.kind, sc.priority))
                if len(chosen_spans) >= 3:
                    break
    else:
        all_words = _WORD_RE.findall(body)
        if mode == "cloze_easy":
            max_blanks = 2
        else:
            max_blanks = 3 if len(all_words) <= 13 else (4 if len(all_words) <= 26 else 5)
        cands = _extract_smart_candidates(body, kw_list, is_sentence_start=True)
        # Keep context ratio readable (never wipe out nearly all words if multiple choices exist)
        max_masked_words = max(1, int(round(len(all_words) * (0.45 if mode == "cloze_easy" else 0.65))))

        # Prefer covering title (at least 1 span) and summary (at least 1 span) when both exist
        colon_idx = body.find(": ") if has_distinct_summary else -1
        cands_sorted = sorted(cands, key=lambda c: (-c.priority, -len(c.text), c.start))

        selected_taken: list[tuple[int, int]] = []
        masked_words_count = 0

        def try_pick(sp: _CandidateSpan) -> bool:
            nonlocal masked_words_count
            if _spans_overlap(sp.start, sp.end, selected_taken):
                return False
            sp_words = max(1, len(_WORD_RE.findall(sp.text)))
            if chosen_spans and (masked_words_count + sp_words > max_masked_words):
                return False
            selected_taken.append((sp.start, sp.end))
            chosen_spans.append(sp)
            masked_words_count += sp_words
            return True

        if colon_idx > 0:
            title_cands = [c for c in cands_sorted if c.end <= colon_idx]
            sum_cands = [c for c in cands_sorted if c.start >= colon_idx + 2]
            if title_cands:
                try_pick(title_cands[0])
            if sum_cands and len(chosen_spans) < max_blanks:
                try_pick(sum_cands[0])

        for cand in cands_sorted:
            if len(chosen_spans) >= max_blanks:
                break
            try_pick(cand)

    # Fallback: if nothing picked, mask title body after numbering prefix
    if not chosen_spans:
        fallback_txt = body.strip()
        if fallback_txt:
            chosen_spans.append(_CandidateSpan(0, len(body), fallback_txt, "title", 100))

    # Order spans left-to-right for sequential segments and numbering
    chosen_spans.sort(key=lambda s: s.start)

    segments: list[ClozeSegment] = []
    blanks: list[ClozeBlankItem] = []
    template_parts: list[str] = []

    if prefix:
        segments.append(ClozeSegment(is_blank=False, text=prefix))
        template_parts.append(prefix)

    cursor = 0
    for idx, sp in enumerate(chosen_spans):
        if sp.start > cursor:
            seg_txt = body[cursor : sp.start]
            segments.append(ClozeSegment(is_blank=False, text=seg_txt))
            template_parts.append(seg_txt)

        first_h = make_first_letter_hint(sp.text)
        med_h = make_medium_hint(sp.text)
        if mode == "cloze_easy":
            placeholder = f"[{idx + 1}] {first_h}"
        else:
            placeholder = f"[{idx + 1}] ____"

        blanks.append(
            ClozeBlankItem(
                index=idx,
                answer=sp.text,
                kind=sp.kind,
                placeholder=placeholder,
                first_letter_hint=first_h,
                medium_hint=med_h,
            )
        )
        segments.append(ClozeSegment(is_blank=True, text="", blank_index=idx))
        template_parts.append(f"[{idx + 1}] ______")
        cursor = sp.end

    if cursor < len(body):
        tail_txt = body[cursor:]
        segments.append(ClozeSegment(is_blank=False, text=tail_txt))
        template_parts.append(tail_txt)

    template_str = "".join(template_parts).strip()
    return template_str, segments, blanks


def render_filled_sentence(slot: BranchFillSlot, blank_answers: list[str] | None) -> str:
    """Reconstruct the node sentence substituting filled blanks and '____' for empty ones."""
    answers = blank_answers or []
    if slot.cloze_mode == "blank" or not slot.cloze_segments:
        raw = " ".join(a.strip() for a in answers if a.strip()).strip()
        return raw if raw else slot.path_label

    parts: list[str] = []
    for seg in slot.cloze_segments:
        if not seg.is_blank:
            parts.append(seg.text)
        else:
            val = answers[seg.blank_index].strip() if 0 <= seg.blank_index < len(answers) else ""
            parts.append(val if val else "____")
    return "".join(parts).strip()


def build_sentence_template(
    title: str,
    summary: str = "",
    keywords: list[str] | None = None,
    *,
    blank_mode: str = "cloze_smart",
) -> tuple[str, list[str]]:
    """Build a Vietnamese smart Cloze sentence-template prompt ('mẫu câu') with blank terms."""
    template_str, _segs, blanks = build_smart_cloze(
        title, summary, keywords, blank_mode=blank_mode
    )
    if blank_mode == "blank":
        kw_list = [k.strip() for k in (keywords or []) if k.strip()]
        terms = kw_list if kw_list else ([title.strip()] if title.strip() else [])
        return template_str, terms

    seen_b: set[str] = set()
    unique_blanks: list[str] = []
    for b in blanks:
        nb = normalize_vi_search(b.answer)
        if nb and nb not in seen_b:
            seen_b.add(nb)
            unique_blanks.append(b.answer)
    return template_str, unique_blanks


def build_fill_slots(
    nodes: dict[str, NodeData],
    root_id: str,
    max_depth: int = 0,
    *,
    blank_mode: str = "cloze_smart",
) -> list[BranchFillSlot]:
    """Generate ordered Stage 2 fill-in-the-blank slots for all branches within max_depth."""
    sub_nodes, sub_children = extract_target_subtree(nodes, root_id, max_depth)
    if not sub_nodes:
        return []

    norm_mode = "cloze_smart" if blank_mode in ("cloze", "") else blank_mode
    slots: list[BranchFillSlot] = []

    def walk(nid: str, depth: int, path_nums: list[int], parent_label: str) -> None:
        if depth > 0:
            nd = sub_nodes[nid]
            path_label = "Nhánh " + ".".join(str(x) for x in path_nums)
            tpl, segments, c_blanks = build_smart_cloze(
                nd.title, nd.summary, nd.keywords, blank_mode=norm_mode
            )
            if norm_mode == "blank":
                blank_terms = list(nd.keywords) if nd.keywords else ([nd.title] if nd.title else [])
            else:
                blank_terms = [b.answer for b in c_blanks]
            slots.append(
                BranchFillSlot(
                    node_id=nd.id,
                    parent_id=nd.parent_id,
                    depth=depth,
                    path_label=path_label,
                    parent_title_hint=parent_label,
                    expected_title=nd.title,
                    expected_summary=nd.summary,
                    expected_detail=nd.detail or nd.notes,
                    keywords=list(nd.keywords),
                    sentence_template=tpl,
                    blank_terms=blank_terms,
                    cloze_segments=segments,
                    cloze_blanks=c_blanks,
                    cloze_mode=norm_mode,
                )
            )
            next_parent_hint = f"{path_label} ({nd.title[:28]})"
        else:
            next_parent_hint = sub_nodes[nid].title[:36]

        for idx, cid in enumerate(sub_children.get(nid, []), start=1):
            walk(cid, depth + 1, [*path_nums, idx], next_parent_hint)

    walk(root_id, 0, [], "")
    return slots


def _grade_single_blank(blank: ClozeBlankItem, user_text: str) -> BlankCheckItem:
    """Grade one individual Cloze blank with strict numeric guard + diacritic/typo tolerance."""
    raw_u = user_text.strip()
    if not raw_u:
        return BlankCheckItem(
            blank_index=blank.index,
            expected_answer=blank.answer,
            user_answer="",
            score_percent=0.0,
            status="wrong",
            feedback="Chưa điền",
        )

    num_mismatch, exp_nums, act_nums = _numbers_incompatible(blank.answer, raw_u)
    norm_exp = normalize_vi_search(blank.answer)
    norm_u = normalize_vi_search(raw_u)

    if num_mismatch:
        if not act_nums:
            return BlankCheckItem(
                blank_index=blank.index,
                expected_answer=blank.answer,
                user_answer=raw_u,
                score_percent=35.0,
                status="partial",
                feedback=f"Thiếu số liệu ({', '.join(exp_nums)}) — đáp án: {blank.answer}",
            )
        return BlankCheckItem(
            blank_index=blank.index,
            expected_answer=blank.answer,
            user_answer=raw_u,
            score_percent=15.0,
            status="wrong",
            feedback=f"Sai số liệu (bạn điền {', '.join(act_nums)}, cần {', '.join(exp_nums)}) — đáp án: {blank.answer}",
        )

    compact_exp = re.sub(r"[\s\-–]+", "", norm_exp)
    compact_u = re.sub(r"[\s\-–]+", "", norm_u)

    if norm_u == norm_exp or (compact_exp and compact_u == compact_exp):
        return BlankCheckItem(
            blank_index=blank.index,
            expected_answer=blank.answer,
            user_answer=raw_u,
            score_percent=100.0,
            status="correct",
            feedback="Chính xác!",
        )

    exp_toks = set(_WORD_RE.findall(norm_exp))
    u_toks = set(_WORD_RE.findall(norm_u))
    exp_content = {w for w in exp_toks if w not in _VI_STOPWORDS} or exp_toks
    u_content = {w for w in u_toks if w not in _VI_STOPWORDS} or u_toks

    tok_recall = len(exp_content & u_content) / max(1, len(exp_content))
    seq_sim = SequenceMatcher(None, norm_u, norm_exp).ratio()
    best_sim = max(seq_sim, tok_recall * 0.92 + seq_sim * 0.08)

    if seq_sim >= 0.80 or tok_recall >= 0.99:
        score = round(min(96.0, max(82.0, best_sim * 100.0)), 1)
        return BlankCheckItem(
            blank_index=blank.index,
            expected_answer=blank.answer,
            user_answer=raw_u,
            score_percent=score,
            status="correct",
            feedback=f"Đúng ý (gần khớp với '{blank.answer}')",
        )
    if best_sim >= 0.45 or tok_recall >= 0.50:
        score = round(min(72.0, max(42.0, best_sim * 95.0)), 1)
        return BlankCheckItem(
            blank_index=blank.index,
            expected_answer=blank.answer,
            user_answer=raw_u,
            score_percent=score,
            status="partial",
            feedback=f"Gần đúng — đáp án chuẩn: {blank.answer}",
        )
    return BlankCheckItem(
        blank_index=blank.index,
        expected_answer=blank.answer,
        user_answer=raw_u,
        score_percent=round(best_sim * 40.0, 1),
        status="wrong",
        feedback=f"Chưa khớp — đáp án: {blank.answer}",
    )


def evaluate_fill_answers(
    slots: list[BranchFillSlot],
    user_answers: dict[str, str],
    *,
    blank_answers: dict[str, list[str]] | None = None,
) -> FillCheckResult:
    """Grade Stage 2 user branch answers offline (per-blank Cloze or whole-branch fallback)."""
    if not slots:
        return FillCheckResult(
            overall_score=0.0,
            correct_count=0,
            partial_count=0,
            wrong_count=0,
            total_slots=0,
            evaluations=[],
            key_takeaways=[],
        )

    evaluations: list[NodeFillEvaluation] = []
    correct_cnt = 0
    partial_cnt = 0
    wrong_cnt = 0
    total_score = 0.0
    takeaways: list[str] = []

    for slot in slots:
        slot_blanks_input = (blank_answers or {}).get(slot.node_id)
        use_per_blank = (
            slot_blanks_input is not None
            and slot.cloze_mode != "blank"
            and len(slot.cloze_blanks) >= 1
        )

        # Compatibility shortcut: if caller put the full expected_title into box 0 only
        norm_title = normalize_vi_search(slot.expected_title)
        title_body_norm = normalize_vi_search(
            _LEADING_NUM_PREFIX_RE.sub("", slot.expected_title).strip()
        )
        non_empty_boxes = [x.strip() for x in (slot_blanks_input or []) if x.strip()]
        whole_title_typed_in_box0 = (
            use_per_blank
            and len(non_empty_boxes) == 1
            and slot_blanks_input is not None
            and bool(slot_blanks_input[0].strip())
            and (
                (norm_title and norm_title in normalize_vi_search(slot_blanks_input[0]))
                or (
                    title_body_norm
                    and len(slot.cloze_blanks) == 1
                    and title_body_norm in normalize_vi_search(slot_blanks_input[0])
                )
            )
            and not slot.expected_summary
        )

        blank_results: list[BlankCheckItem] = []

        if use_per_blank and not whole_title_typed_in_box0:
            assert slot_blanks_input is not None
            for b in slot.cloze_blanks:
                u_val = slot_blanks_input[b.index] if b.index < len(slot_blanks_input) else ""
                blank_results.append(_grade_single_blank(b, u_val))

            score = round(
                sum(br.score_percent for br in blank_results) / max(1, len(blank_results)), 1
            )
            matched_kw = [br.expected_answer for br in blank_results if br.status == "correct"]
            missing_kw = [br.expected_answer for br in blank_results if br.status != "correct"]
            any_filled = any(x.strip() for x in slot_blanks_input)
            raw_ans = render_filled_sentence(slot, slot_blanks_input) if any_filled else ""
        else:
            if whole_title_typed_in_box0 and slot_blanks_input is not None:
                raw_ans = slot_blanks_input[0].strip()
            else:
                raw_ans = user_answers.get(slot.node_id, "").strip()

            norm_ans = normalize_vi_search(raw_ans)
            title_no_num = _LEADING_NUM_PREFIX_RE.sub("", slot.expected_title).strip()
            ref_full = f"{title_no_num} {slot.expected_summary}".strip()
            norm_ref = normalize_vi_search(ref_full)

            check_terms: list[str] = []
            seen_t: set[str] = set()
            for t in (*slot.keywords, *slot.blank_terms):
                nt = normalize_vi_search(t)
                if nt and nt not in seen_t and nt not in _VI_STOPWORDS:
                    seen_t.add(nt)
                    check_terms.append(t)
            if not check_terms and slot.expected_title:
                check_terms = [slot.expected_title]

            if not norm_ans:
                score = 0.0
                matched_kw = []
                missing_kw = list(check_terms)
            else:
                matched_kw = []
                missing_kw = []
                ans_tokens = set(_WORD_RE.findall(norm_ans))
                for term in check_terms:
                    term_mismatch, _en, _an = _numbers_incompatible(term, raw_ans)
                    if term_mismatch:
                        missing_kw.append(term)
                        continue
                    nt = normalize_vi_search(term)
                    term_toks = set(_WORD_RE.findall(nt))
                    hit = (
                        nt in norm_ans
                        or (term_toks and term_toks.issubset(ans_tokens))
                        or SequenceMatcher(None, nt, norm_ans).ratio() >= 0.78
                    )
                    if hit:
                        matched_kw.append(term)
                    else:
                        missing_kw.append(term)

                kw_ratio = len(matched_kw) / max(1, len(check_terms))
                ref_tokens = {w for w in _WORD_RE.findall(norm_ref) if w not in _VI_STOPWORDS}
                ans_content = {w for w in ans_tokens if w not in _VI_STOPWORDS}
                tok_recall = (
                    len(ref_tokens & ans_content) / max(1, len(ref_tokens)) if ref_tokens else 0.0
                )
                seq_title = SequenceMatcher(None, norm_ans, norm_title).ratio()
                seq_full = SequenceMatcher(None, norm_ans, norm_ref).ratio()
                best_text_sim = max(tok_recall, seq_title, seq_full)

                title_num_mismatch, exp_nums, act_nums = _numbers_incompatible(ref_full, raw_ans)
                if title_num_mismatch and act_nums and not set(act_nums).issubset(set(exp_nums)):
                    score = round(min(28.0, (0.5 * kw_ratio + 0.5 * best_text_sim) * 45.0), 1)
                elif (norm_title and (norm_title in norm_ans or seq_title >= 0.86)) or (
                    title_body_norm and title_body_norm in norm_ans
                ):
                    score = round(max(85.0, (0.6 * kw_ratio + 0.4 * best_text_sim) * 100.0), 1)
                else:
                    score = round(min(100.0, (0.62 * kw_ratio + 0.38 * best_text_sim) * 100.0), 1)

            if slot.cloze_blanks:
                # Mirror overall slot score onto single/virtual blank item(s) for UI coloring
                for b in slot.cloze_blanks:
                    b_st = "correct" if score >= 75.0 else ("partial" if score >= 35.0 else "wrong")
                    blank_results.append(
                        BlankCheckItem(
                            blank_index=b.index,
                            expected_answer=b.answer,
                            user_answer=raw_ans,
                            score_percent=score,
                            status=b_st,
                            feedback="Chính xác!" if b_st == "correct" else f"Đáp án: {b.answer}",
                        )
                    )

        if score >= 75.0:
            status = "correct"
            correct_cnt += 1
        elif score >= 35.0:
            status = "partial"
            partial_cnt += 1
        else:
            status = "wrong"
            wrong_cnt += 1

        total_score += score
        hint_text = (
            f"Cần bổ sung: {', '.join(missing_kw[:5])}"
            if missing_kw
            else "Bạn đã điền đầy đủ các ý trọng tâm của nhánh này!"
        )
        explanation = slot.expected_detail or slot.expected_summary or slot.expected_title
        if status != "correct":
            takeaways.append(
                f"{slot.path_label} — **{slot.expected_title}**: "
                + (
                    f"cần nhớ {', '.join(missing_kw[:4])}"
                    if missing_kw
                    else slot.expected_summary[:120]
                )
            )

        evaluations.append(
            NodeFillEvaluation(
                node_id=slot.node_id,
                path_label=slot.path_label,
                expected_title=slot.expected_title,
                expected_summary=slot.expected_summary,
                user_answer=raw_ans,
                score_percent=score,
                status=status,
                matched_keywords=matched_kw,
                missing_keywords=missing_kw,
                hint_text=hint_text,
                explanation=explanation,
                blank_results=blank_results,
            )
        )

    overall = round(total_score / max(1, len(slots)), 1)
    return FillCheckResult(
        overall_score=overall,
        correct_count=correct_cnt,
        partial_count=partial_cnt,
        wrong_count=wrong_cnt,
        total_slots=len(slots),
        evaluations=evaluations,
        key_takeaways=takeaways[:8],
    )


def format_offline_report_markdown(
    mindmap_title: str,
    max_depth: int,
    result: FillCheckResult,
) -> str:
    """Format offline evaluation into structured Markdown for the themed reader."""
    lines = [
        f"## Kết quả chấm bài Offline — {mindmap_title}",
        f"- **Phạm vi ôn tập:** {depth_level_label(max_depth)} ({result.total_slots} nhánh)",
        f"- **Điểm ước lượng:** **{result.overall_score:.0f}%** "
        f"(✅ Đúng: {result.correct_count} | 🟡 Đúng một phần: {result.partial_count} | ❌ Cần ôn: {result.wrong_count})",
        "",
    ]

    if result.key_takeaways:
        lines.append("### ⭐ Điểm quan trọng cần lưu ý")
        for tk in result.key_takeaways:
            lines.append(f"- {tk}")
        lines.append("")

    lines.append("### 📋 Chi tiết từng nhánh")
    for ev in result.evaluations:
        badge = "✅" if ev.status == "correct" else ("🟡" if ev.status == "partial" else "❌")
        ans_disp = ev.user_answer if ev.user_answer else "_(Chưa điền)_"
        lines.append(f"#### {badge} {ev.path_label} — {ev.score_percent:.0f}%")
        lines.append(f"- **Bạn điền:** {ans_disp}")
        lines.append(
            f"- **Đáp án chuẩn:** **{ev.expected_title}**"
            + (f" — {ev.expected_summary}" if ev.expected_summary else "")
        )
        if len(ev.blank_results) > 1 or (
            len(ev.blank_results) == 1 and ev.blank_results[0].status != "correct"
        ):
            blank_notes = []
            for br in ev.blank_results:
                b_ico = "✅" if br.status == "correct" else ("🟡" if br.status == "partial" else "❌")
                u_s = br.user_answer or "trống"
                blank_notes.append(f"[{br.blank_index + 1}] {b_ico} `{u_s}` ({br.feedback})")
            lines.append(f"- **Từng ô trống:** {'  •  '.join(blank_notes)}")
        elif ev.missing_keywords:
            lines.append(f"- **Từ khóa còn thiếu:** `{', '.join(ev.missing_keywords[:6])}`")
        if ev.explanation and ev.explanation != ev.expected_title and ev.explanation != ev.expected_summary:
            lines.append(f"- **Giải thích:** {ev.explanation}")
        lines.append("")

    return "\n".join(lines).strip()


def build_ai_review_prompt(
    mindmap_title: str,
    max_depth: int,
    slots: list[BranchFillSlot],
    user_answers: dict[str, str],
    *,
    blank_answers: dict[str, list[str]] | None = None,
    offline_result: FillCheckResult | None = None,
    structure_result: StructureCheckResult | None = None,
) -> str:
    """Build a complete Vietnamese AI tutor grading & explanation prompt."""
    lines = [
        "Bạn là giảng viên hướng dẫn học tập chuyên sâu. Hãy chấm bài luyện nhớ Mindmap theo nghĩa học thuật (không bắt bẻ câu chữ máy móc nếu người học diễn đạt đúng bản chất), gợi ý những điểm quan trọng dễ ra thi và giải thích ngắn gọn, dễ hiểu bằng tiếng Việt.",
        "",
        f"CHỦ ĐỀ / CÂU HỎI: {mindmap_title}",
        f"PHẠM VI ÔN TẬP: {depth_level_label(max_depth)} ({len(slots)} nhánh)",
    ]

    if structure_result is not None:
        lines.append("")
        lines.append("KẾT QUẢ BƯỚC 1 (DỰNG CẤU TRÚC NHÁNH):")
        lines.append(
            f"- Độ chính xác cấu trúc: {structure_result.accuracy_percent:.0f}% "
            f"(dựng {structure_result.user_total_branches}/{structure_result.expected_total_branches} nhánh)."
        )
        for iss in structure_result.issues:
            lines.append(f"- Ghi nhận cấu trúc: {iss}")

    lines.append("")
    lines.append("BÀI LÀM BƯỚC 2 (ĐIỀN TỪ / NỘI DUNG VÀO CÁC NHÁNH) SO VỚI ĐÁP ÁN CHUẨN:")
    for slot in slots:
        b_list = (blank_answers or {}).get(slot.node_id)
        if b_list and slot.cloze_mode != "blank":
            any_b = any(x.strip() for x in b_list)
            ans = render_filled_sentence(slot, b_list) if any_b else "(Bỏ trống)"
        else:
            ans = user_answers.get(slot.node_id, "").strip() or "(Bỏ trống)"
        lines.append(f"\n[{slot.path_label}] (Cấp {slot.depth}, thuộc: {slot.parent_title_hint})")
        lines.append(f"- Mẫu câu gợi ý: {slot.sentence_template}")
        lines.append(f"- Người học điền: {ans}")
        if b_list and len(slot.cloze_blanks) > 1:
            pairs = [
                f"[{b.index + 1}] bạn điền: '{b_list[b.index].strip() if b.index < len(b_list) else ''}' / chuẩn: '{b.answer}'"
                for b in slot.cloze_blanks
            ]
            lines.append(f"- Chi tiết ô trống: {' | '.join(pairs)}")
        lines.append(f"- Đáp án chuẩn: {slot.expected_title}")
        if slot.expected_summary:
            lines.append(f"- Tóm tắt chuẩn: {slot.expected_summary}")
        if slot.keywords:
            lines.append(f"- Từ khóa gốc: {', '.join(slot.keywords)}")
        if slot.expected_detail:
            lines.append(f"- Giải thích gốc trong bài: {slot.expected_detail}")

    if offline_result is not None:
        lines.append("")
        lines.append(
            f"ĐIỂM CHẤM SƠ BỘ OFFLINE: {offline_result.overall_score:.0f}% "
            f"(Đúng: {offline_result.correct_count}, Một phần: {offline_result.partial_count}, Cần ôn: {offline_result.wrong_count})"
        )

    lines.extend(
        [
            "",
            "YÊU CẦU TRẢ LỜI (trình bày bằng Markdown rõ ràng):",
            "1. **Đánh giá tổng quan & Điểm số (thang 10)** theo mức độ hiểu bản chất.",
            "2. **Nhận xét từng nhánh**: chỉ rõ nhánh nào làm đúng, nhánh nào thiếu ý hoặc hiểu nhầm (không chép lại dài dòng nhánh đã hoàn hảo).",
            "3. **Những điểm quan trọng nhất cần nhớ** (từ khóa chốt, cơ chế/số liệu dễ bị nhầm khi thi).",
            "4. **Giải thích bản chất dễ hiểu & Mẹo ghi nhớ nhanh** (liên hệ logic giữa các nhánh) cho các phần còn yếu.",
            "5. **2 câu hỏi gợi mở nhanh** để kiểm tra lại phần người học vừa bị thiếu.",
        ]
    )
    return "\n".join(lines).strip()


def _inline_md_to_html(text: str, *, is_dark: bool = False) -> str:
    masked, math_htmls = replace_inline_math_with_placeholders(text, dark=is_dark)
    escaped = html.escape(masked)
    code_tokens: list[str] = []

    def _sub_code(m: re.Match[str]) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>{m.group(1)}</code>")
        return f"@@CODE{idx}@@"

    escaped = re.sub(r"`([^`]+)`", _sub_code, escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", escaped)
    escaped = re.sub(r"_([^_]+)_", r"<em>\1</em>", escaped)
    for idx, replacement in enumerate(math_htmls):
        escaped = escaped.replace(f"@@MATH{idx}@@", replacement)
    for idx, replacement in enumerate(code_tokens):
        escaped = escaped.replace(f"@@CODE{idx}@@", replacement)
    return escaped


def render_feedback_html(markdown_text: str, *, is_dark: bool) -> str:
    """Render Markdown grading/AI feedback into clean Light/Dark themed HTML for QTextBrowser."""
    if is_dark:
        bg = "#14181F"
        fg = "#E6EDF5"
        muted = "#9AA8BC"
        h1_c = "#7DD3FC"
        h2_c = "#34D399"
        h3_c = "#C4B5FD"
        strong_c = "#FDE68A"
        code_bg = "#242B37"
        code_fg = "#7DD3FC"
        border = "#2F3947"
    else:
        bg = "#FFFFFF"
        fg = "#1A2433"
        muted = "#526074"
        h1_c = "#0B6E8C"
        h2_c = "#15803D"
        h3_c = "#6D28D9"
        strong_c = "#0F172A"
        code_bg = "#E0F2FE"
        code_fg = "#075068"
        border = "#D8E1EC"

    out: list[str] = []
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

    for raw_line in markdown_text.splitlines():
        line = raw_line.strip()
        if not line:
            close_lists()
            continue
        if line in ("---", "***", "___"):
            close_lists()
            out.append(f"<hr style='border:none;border-top:1px solid {border};margin:10px 0;'/>")
            continue
        if line.startswith("#### "):
            close_lists()
            out.append(f"<h4 style='margin:10px 0 4px 0;color:{h3_c};'>{_inline_md_to_html(line[5:], is_dark=is_dark)}</h4>")
            continue
        if line.startswith("### "):
            close_lists()
            out.append(f"<h3 style='margin:12px 0 6px 0;color:{h3_c};'>{_inline_md_to_html(line[4:], is_dark=is_dark)}</h3>")
            continue
        if line.startswith("## "):
            close_lists()
            out.append(
                f"<h2 style='margin:10px 0 6px 0;color:{h2_c};border-left:3px solid {h2_c};padding-left:8px;'>"
                f"{_inline_md_to_html(line[3:], is_dark=is_dark)}</h2>"
            )
            continue
        if line.startswith("# "):
            close_lists()
            out.append(
                f"<h1 style='margin:8px 0 8px 0;color:{h1_c};border-bottom:1px solid {border};padding-bottom:4px;'>"
                f"{_inline_md_to_html(line[2:], is_dark=is_dark)}</h1>"
            )
            continue
        if line.startswith(("- ", "* ", "• ")):
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append("<ul style='margin:4px 0 8px 0;padding-left:20px;'>")
                in_ul = True
            out.append(f"<li style='margin-bottom:4px;'>{_inline_md_to_html(line[2:], is_dark=is_dark)}</li>")
            continue
        m_ol = re.match(r"^\d+[.)]\s+(.*)$", line)
        if m_ol:
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append("<ol style='margin:4px 0 8px 0;padding-left:22px;'>")
                in_ol = True
            out.append(f"<li style='margin-bottom:4px;'>{_inline_md_to_html(m_ol.group(1), is_dark=is_dark)}</li>")
            continue

        close_lists()
        out.append(f"<p style='margin:4px 0 8px 0;'>{_inline_md_to_html(line, is_dark=is_dark)}</p>")

    close_lists()
    body = "\n".join(out)
    return (
        f"<html><head><style>"
        f"body {{ background-color:{bg}; color:{fg}; font-family:'Segoe UI','Aptos',Arial,sans-serif; "
        f"font-size:13.5px; line-height:1.6; margin:4px 6px; }}"
        f"strong {{ color:{strong_c}; }}"
        f"code {{ background-color:{code_bg}; color:{code_fg}; padding:1px 5px; border-radius:4px; "
        f"font-family:Consolas,'Cascadia Mono',monospace; font-size:12.5px; }}"
        f"em {{ color:{muted}; }}"
        f"</style></head><body>{body}</body></html>"
    )


def build_ai_wordbank_prompt(
    mindmap_title: str,
    max_depth: int,
    slots: list[BranchFillSlot],
    *,
    existing_terms: list[str] | None = None,
) -> str:
    """Build a specialized Vietnamese AI prompt to generate core Cloze terms + realistic distractors."""
    lines = [
        "Bạn là chuyên gia thiết kế bài luyện tập điền khuyết (Cloze) cho sơ đồ tư duy học thuật.",
        "Hãy tạo danh sách Ngân hàng từ gồm CÁC CỤM TỪ ĐÚNG TRỌNG TÂM và CÁC TỪ GÂY NHIỄU HỢP LÝ (cùng chuyên ngành, dễ nhầm khi thi) để người học luyện tập phân biệt.",
        "",
        f"CHỦ ĐỀ MINDMAP: {mindmap_title}",
        f"PHẠM VI: {depth_level_label(max_depth)} ({len(slots)} nhánh)",
        "",
        "NỘI DUNG CÁC NHÁNH:",
    ]
    for slot in slots[:30]:
        blanks_str = ", ".join(b.answer for b in slot.cloze_blanks) if slot.cloze_blanks else slot.expected_title
        sum_part = f" — {slot.expected_summary}" if slot.expected_summary else ""
        lines.append(f"- [{slot.path_label}] {slot.expected_title}{sum_part} (Đang che: {blanks_str})")

    if existing_terms:
        lines.append("")
        lines.append(f"CỤM TỪ ĐÃ CÓ TỰ ĐỘNG: {', '.join(existing_terms[:25])}")

    lines.extend(
        [
            "",
            "YÊU CẦU OUTPUT (BẮT BUỘC CHỈ TRẢ VỀ JSON HỢP LỆ, KHÔNG GIẢI THÍCH THÊM):",
            "{",
            '  "word_bank": ["cụm từ khóa / số liệu / công thức trọng tâm ngắn gọn (1-5 từ)"],',
            '  "distractors": ["6 đến 10 cụm từ gây nhiễu cùng chuyên ngành hoặc số liệu dễ nhầm"]',
            "}",
        ]
    )
    return "\n".join(lines)


def _extract_cleaned_wordbank_items(raw_items: list[object]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        text = str(item).strip()
        text = re.sub(r"^(?:[\-*•●◦▸➤➢]+\s*|\d+\s*[.)]\s+)", "", text).strip().strip("\"'")
        if not text or len(text) > 65:
            continue
        k = text.casefold()
        if k not in seen:
            seen.add(k)
            cleaned.append(text)
    return cleaned


def parse_ai_wordbank_response(raw_text: str) -> list[str]:
    """Parse AI response (JSON object, fenced JSON, JSON list, or bulleted lines) into Word Bank terms."""
    text = raw_text.strip()
    if not text:
        return []

    # Strip optional markdown code fences ```json ... ```
    fence_m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence_m:
        text = fence_m.group(1).strip()

    # Try parsing as JSON object or list directly (or inner {...} / [...])
    json_candidates = [text]
    obj_m = re.search(r"\{[\s\S]*\}", text)
    if obj_m:
        json_candidates.append(obj_m.group(0))
    arr_m = re.search(r"\[[\s\S]*\]", text)
    if arr_m:
        json_candidates.append(arr_m.group(0))

    for cand in json_candidates:
        try:
            data = json.loads(cand)
        except Exception:
            continue
        if isinstance(data, list):
            return _extract_cleaned_wordbank_items(data)
        if isinstance(data, dict):
            collected: list[object] = []
            for key in ("word_bank", "terms", "words", "keywords", "distractors"):
                val = data.get(key)
                if isinstance(val, list):
                    collected.extend(val)
            if collected:
                return _extract_cleaned_wordbank_items(collected)

    # Plain-text fallback: split by newlines / bullets / commas
    raw_lines: list[object] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if "," in stripped and len(stripped) > 40:
            raw_lines.extend(stripped.split(","))
        else:
            raw_lines.append(stripped)
    return _extract_cleaned_wordbank_items(raw_lines)
