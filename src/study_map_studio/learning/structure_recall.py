"""Two-stage Mindmap Structure Recall & Branch Cloze Practice Engine (Offline + AI Review).

Stage 1: Build branch skeleton from memory and check structural accuracy by depth (1, 2, 3, All).
Stage 2: Fill words/meanings into sentence-template branch cards, grade offline, and generate
         structured Vietnamese AI grading + key-point + explanation prompts (or direct AI API).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import permutations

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
        "co che",
        "qua trinh",
        "phan",
        "loai",
        "cau",
        "bai",
    }
)

_GENERIC_BRANCH_RE = re.compile(r"^(?:nhanh|y|node|muc|branch)\s*[\d.\-_]*$", re.IGNORECASE)
_LEADING_NUM_PREFIX_RE = re.compile(r"^(\s*(?:cau|bai|phan|chuong)?\s*\d+\s*[:.)\-]\s*)", re.IGNORECASE)
_WORD_RE = re.compile(r"[0-9A-Za-zÀ-ỹ]+")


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


def build_sentence_template(
    title: str,
    summary: str = "",
    keywords: list[str] | None = None,
    *,
    blank_mode: str = "cloze",
) -> tuple[str, list[str]]:
    """Build a Vietnamese sentence-template prompt ('mẫu câu') with ______ blanks."""
    cleaned_title = title.strip()
    cleaned_summary = summary.strip()
    kw_list = [k.strip() for k in (keywords or []) if k.strip()]

    if blank_mode == "blank":
        terms = kw_list if kw_list else ([cleaned_title] if cleaned_title else [])
        return "Tự nhớ và điền tên nhánh / nội dung trọng tâm...", terms

    source_sentence = (
        f"{cleaned_title}: {cleaned_summary}"
        if cleaned_summary and normalize_vi_search(cleaned_summary) != normalize_vi_search(cleaned_title)
        else cleaned_title
    )
    if not source_sentence:
        return "______", []

    # Preserve leading question/branch numbering like "1. " or "2) "
    prefix = ""
    body = source_sentence
    m_pre = _LEADING_NUM_PREFIX_RE.match(source_sentence)
    if m_pre:
        prefix = m_pre.group(1)
        body = source_sentence[len(prefix) :]

    template_body = body
    blanks: list[str] = []

    # Step 1: Mask explicit keywords (longest first)
    for kw in sorted(kw_list, key=len, reverse=True):
        if len(kw) < 2:
            continue
        pat = re.compile(re.escape(kw), re.IGNORECASE)
        if pat.search(template_body):
            template_body = pat.sub("______", template_body, count=1)
            blanks.append(kw)
        if len(blanks) >= 4:
            break

    # Step 2: If fewer than 2 blanks (or none), mask key content words while keeping cue words
    words = list(_WORD_RE.finditer(template_body))
    if len(blanks) < 2 and words:
        candidates = [
            m
            for m in words
            if m.group(0) != "______"
            and len(m.group(0)) >= 2
            and normalize_vi_search(m.group(0)) not in _VI_STOPWORDS
        ]
        if not candidates:
            candidates = [m for m in words if m.group(0) != "______"]

        # Pick roughly 45%-55% of content words (at least 1, at most 4 additional)
        target_new = max(1, min(4 - len(blanks), max(1, round(len(candidates) * 0.5))))
        if candidates and target_new > 0:
            # Spread picks evenly across the sentence so user sees natural sentence structure
            step = max(1, len(candidates) // target_new)
            chosen_matches: list[re.Match[str]] = []
            # Prefer masking words near the middle/end while keeping first cue word if >= 3 words
            start_idx = 1 if len(candidates) >= 3 else 0
            idx = start_idx
            while idx < len(candidates) and len(chosen_matches) < target_new:
                chosen_matches.append(candidates[idx])
                idx += step
            if not chosen_matches:
                chosen_matches.append(candidates[-1])

            # Replace spans from right to left so offsets stay valid
            for m in sorted(chosen_matches, key=lambda x: x.start(), reverse=True):
                blanks.append(m.group(0))
                template_body = template_body[: m.start()] + "______" + template_body[m.end() :]

    # Collapse adjacent blanks cleanly ("______ ______" -> "______")
    template_body = re.sub(r"(?:______\s+){2,}", "______ ", template_body).strip()
    if "______" not in template_body:
        blanks.append(cleaned_title)
        template_body = "______"

    # Deduplicate blanks preserving order
    seen_b: set[str] = set()
    unique_blanks: list[str] = []
    for b in blanks:
        nb = normalize_vi_search(b)
        if nb and nb not in seen_b:
            seen_b.add(nb)
            unique_blanks.append(b)

    return f"{prefix}{template_body}".strip(), unique_blanks


def build_fill_slots(
    nodes: dict[str, NodeData],
    root_id: str,
    max_depth: int = 0,
    *,
    blank_mode: str = "cloze",
) -> list[BranchFillSlot]:
    """Generate ordered Stage 2 fill-in-the-blank slots for all branches within max_depth."""
    sub_nodes, sub_children = extract_target_subtree(nodes, root_id, max_depth)
    if not sub_nodes:
        return []

    slots: list[BranchFillSlot] = []

    def walk(nid: str, depth: int, path_nums: list[int], parent_label: str) -> None:
        if depth > 0:
            nd = sub_nodes[nid]
            path_label = "Nhánh " + ".".join(str(x) for x in path_nums)
            tpl, blank_terms = build_sentence_template(
                nd.title, nd.summary, nd.keywords, blank_mode=blank_mode
            )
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
                )
            )
            next_parent_hint = f"{path_label} ({nd.title[:28]})"
        else:
            next_parent_hint = sub_nodes[nid].title[:36]

        for idx, cid in enumerate(sub_children.get(nid, []), start=1):
            walk(cid, depth + 1, [*path_nums, idx], next_parent_hint)

    walk(root_id, 0, [], "")
    return slots


def evaluate_fill_answers(
    slots: list[BranchFillSlot],
    user_answers: dict[str, str],
) -> FillCheckResult:
    """Grade Stage 2 user branch answers offline with keyword coverage + fuzzy match."""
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
        raw_ans = user_answers.get(slot.node_id, "").strip()
        norm_ans = normalize_vi_search(raw_ans)
        ref_full = f"{slot.expected_title} {slot.expected_summary}".strip()
        norm_title = normalize_vi_search(slot.expected_title)
        norm_ref = normalize_vi_search(ref_full)

        # Target terms to recall: explicit keywords + masked blank terms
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
            matched_kw: list[str] = []
            missing_kw = list(check_terms)
        else:
            matched_kw = []
            missing_kw = []
            ans_tokens = set(_WORD_RE.findall(norm_ans))
            for term in check_terms:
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

            # Direct strong match on title or blanks gives high credit
            if norm_title and (norm_title in norm_ans or seq_title >= 0.86):
                score = round(max(85.0, (0.6 * kw_ratio + 0.4 * best_text_sim) * 100.0), 1)
            else:
                score = round(min(100.0, (0.62 * kw_ratio + 0.38 * best_text_sim) * 100.0), 1)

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
            f"Từ khóa trọng tâm: {', '.join(missing_kw[:5])}"
            if missing_kw
            else "Bạn đã nắm đủ các từ khóa chính của nhánh này!"
        )
        explanation = slot.expected_detail or slot.expected_summary or slot.expected_title
        if status != "correct":
            takeaways.append(
                f"{slot.path_label} — **{slot.expected_title}**: "
                + (
                    f"nhớ từ khóa {', '.join(missing_kw[:4])}"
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
        lines.append(f"- **Đáp án chuẩn:** **{ev.expected_title}**" + (f" — {ev.expected_summary}" if ev.expected_summary else ""))
        if ev.missing_keywords:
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
        ans = user_answers.get(slot.node_id, "").strip() or "(Bỏ trống)"
        lines.append(f"\n[{slot.path_label}] (Cấp {slot.depth}, thuộc: {slot.parent_title_hint})")
        lines.append(f"- Mẫu câu gợi ý: {slot.sentence_template}")
        lines.append(f"- Người học điền: {ans}")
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


def _inline_md_to_html(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", escaped)
    escaped = re.sub(r"_([^_]+)_", r"<em>\1</em>", escaped)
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
            out.append(f"<h4 style='margin:10px 0 4px 0;color:{h3_c};'>{_inline_md_to_html(line[5:])}</h4>")
            continue
        if line.startswith("### "):
            close_lists()
            out.append(f"<h3 style='margin:12px 0 6px 0;color:{h3_c};'>{_inline_md_to_html(line[4:])}</h3>")
            continue
        if line.startswith("## "):
            close_lists()
            out.append(
                f"<h2 style='margin:10px 0 6px 0;color:{h2_c};border-left:3px solid {h2_c};padding-left:8px;'>"
                f"{_inline_md_to_html(line[3:])}</h2>"
            )
            continue
        if line.startswith("# "):
            close_lists()
            out.append(
                f"<h1 style='margin:8px 0 8px 0;color:{h1_c};border-bottom:1px solid {border};padding-bottom:4px;'>"
                f"{_inline_md_to_html(line[2:])}</h1>"
            )
            continue
        if line.startswith(("- ", "* ", "• ")):
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append("<ul style='margin:4px 0 8px 0;padding-left:20px;'>")
                in_ul = True
            out.append(f"<li style='margin-bottom:4px;'>{_inline_md_to_html(line[2:])}</li>")
            continue
        m_ol = re.match(r"^\d+[.)]\s+(.*)$", line)
        if m_ol:
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append("<ol style='margin:4px 0 8px 0;padding-left:22px;'>")
                in_ol = True
            out.append(f"<li style='margin-bottom:4px;'>{_inline_md_to_html(m_ol.group(1))}</li>")
            continue

        close_lists()
        out.append(f"<p style='margin:4px 0 8px 0;'>{_inline_md_to_html(line)}</p>")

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
