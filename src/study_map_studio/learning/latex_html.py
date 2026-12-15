"""Pure-Python KaTeX/LaTeX-to-HTML converter for QTextBrowser and QTextDocument PDF export.

Converts inline math (`$...$`, `\\(...\\)`), display math (`$$...$$`, `\\[...\\]`),
arrows, Greek/math symbols, fractions, roots, superscripts/subscripts, environments,
and accents into clean HTML compatible with Qt rich text (`QTextBrowser`/`QTextDocument`)
without corrupting inline code spans or currency amounts like `$100 và $200`.
"""

from __future__ import annotations

import html
import re

_LATEX_SYMBOLS: dict[str, str] = {
    # Arrows
    "rightarrow": "→",
    "to": "→",
    "leftarrow": "←",
    "gets": "←",
    "leftrightarrow": "↔",
    "Rightarrow": "⇒",
    "implies": "⇒",
    "Leftarrow": "⇐",
    "Leftrightarrow": "⇔",
    "iff": "⇔",
    "longrightarrow": "⟶",
    "longleftarrow": "⟵",
    "longleftrightarrow": "⟷",
    "Longrightarrow": "⟹",
    "Longleftarrow": "⟸",
    "Longleftrightarrow": "⟺",
    "mapsto": "↦",
    "longmapsto": "⟼",
    "uparrow": "↑",
    "downarrow": "↓",
    "updownarrow": "↕",
    "Uparrow": "⇑",
    "Downarrow": "⇓",
    "nearrow": "↗",
    "searrow": "↘",
    "swarrow": "↙",
    "nwarrow": "↖",
    "rightleftharpoons": "⇌",
    "leftrightharpoons": "⇋",
    "hookrightarrow": "↪",
    "hookleftarrow": "↩",
    # Greek lowercase
    "alpha": "α",
    "beta": "β",
    "gamma": "γ",
    "delta": "δ",
    "epsilon": "ϵ",
    "varepsilon": "ε",
    "zeta": "ζ",
    "eta": "η",
    "theta": "θ",
    "vartheta": "ϑ",
    "iota": "ι",
    "kappa": "κ",
    "lambda": "λ",
    "mu": "μ",
    "nu": "ν",
    "xi": "ξ",
    "pi": "π",
    "varpi": "ϖ",
    "rho": "ρ",
    "varrho": "ϱ",
    "sigma": "σ",
    "varsigma": "ς",
    "tau": "τ",
    "upsilon": "υ",
    "phi": "ϕ",
    "varphi": "φ",
    "chi": "χ",
    "psi": "ψ",
    "omega": "ω",
    # Greek uppercase
    "Gamma": "Γ",
    "Delta": "Δ",
    "Theta": "Θ",
    "Lambda": "Λ",
    "Xi": "Ξ",
    "Pi": "Π",
    "Sigma": "Σ",
    "Upsilon": "Υ",
    "Phi": "Φ",
    "Psi": "Ψ",
    "Omega": "Ω",
    # Relations & operators
    "le": "≤",
    "leq": "≤",
    "leqslant": "≤",
    "ge": "≥",
    "geq": "≥",
    "geqslant": "≥",
    "neq": "≠",
    "ne": "≠",
    "approx": "≈",
    "equiv": "≡",
    "sim": "∼",
    "simeq": "≃",
    "cong": "≅",
    "propto": "∝",
    "ll": "≪",
    "gg": "≫",
    "pm": "±",
    "mp": "∓",
    "times": "×",
    "cdot": "·",
    "div": "÷",
    "ast": "∗",
    "star": "⋆",
    "circ": "∘",
    "bullet": "•",
    "infty": "∞",
    "partial": "∂",
    "nabla": "∇",
    "sum": "∑",
    "prod": "∏",
    "int": "∫",
    "iint": "∬",
    "oint": "∮",
    # Logic & sets
    "forall": "∀",
    "exists": "∃",
    "nexists": "∄",
    "neg": "¬",
    "lnot": "¬",
    "land": "∧",
    "wedge": "∧",
    "lor": "∨",
    "vee": "∨",
    "in": "∈",
    "notin": "∉",
    "ni": "∋",
    "subset": "⊂",
    "subseteq": "⊆",
    "supset": "⊃",
    "supseteq": "⊇",
    "cup": "∪",
    "cap": "∩",
    "emptyset": "∅",
    "varnothing": "∅",
    "therefore": "∴",
    "because": "∵",
    "perp": "⊥",
    "parallel": "∥",
    "angle": "∠",
    "triangle": "△",
    "dots": "…",
    "ldots": "…",
    "cdots": "⋯",
    "vdots": "⋮",
    "ddots": "⋱",
    "degree": "°",
    "prime": "′",
    "checkmark": "✓",
    "dagger": "†",
    "ddagger": "‡",
    "hbar": "ℏ",
    "ell": "ℓ",
    "Re": "ℜ",
    "Im": "ℑ",
    "aleph": "ℵ",
    "mid": "∣",
}

_BLACKBOARD_MAP: dict[str, str] = {
    "R": "ℝ",
    "N": "ℕ",
    "Z": "ℤ",
    "Q": "ℚ",
    "C": "ℂ",
    "H": "ℍ",
    "P": "ℙ",
}

_ACCENTS: dict[str, str] = {
    "hat": "\u0302",
    "vec": "\u20d7",
    "dot": "\u0307",
    "ddot": "\u0308",
    "tilde": "\u0303",
    "acute": "\u0301",
    "grave": "\u0300",
}

_KNOWN_FUNCTIONS: set[str] = {
    "sin",
    "cos",
    "tan",
    "cot",
    "sec",
    "csc",
    "arcsin",
    "arccos",
    "arctan",
    "sinh",
    "cosh",
    "tanh",
    "log",
    "ln",
    "lg",
    "exp",
    "lim",
    "max",
    "min",
    "sup",
    "inf",
    "arg",
    "det",
    "dim",
    "gcd",
    "deg",
    "Pr",
    "pH",
    "pOH",
}

_SIZE_COMMANDS: set[str] = {
    "left",
    "right",
    "big",
    "Big",
    "bigg",
    "Bigg",
    "bigl",
    "bigr",
    "Bigl",
    "Bigr",
    "biggl",
    "biggr",
    "displaystyle",
    "textstyle",
    "scriptstyle",
    "limits",
    "nolimits",
}

_STRAY_ARROW_CMDS: tuple[str, ...] = (
    "Longrightarrow",
    "Longleftarrow",
    "Longleftrightarrow",
    "longrightarrow",
    "longleftarrow",
    "longleftrightarrow",
    "rightleftharpoons",
    "leftrightharpoons",
    "Leftrightarrow",
    "leftrightarrow",
    "hookrightarrow",
    "hookleftarrow",
    "rightarrow",
    "leftarrow",
    "Rightarrow",
    "Leftarrow",
    "longmapsto",
    "updownarrow",
    "downarrow",
    "Uparrow",
    "Downarrow",
    "implies",
    "uparrow",
    "nearrow",
    "searrow",
    "swarrow",
    "nwarrow",
    "mapsto",
    "iff",
)
_STRAY_ARROW_RE = re.compile(
    r"(?<![\\A-Za-z])\\(" + "|".join(_STRAY_ARROW_CMDS) + r")(?![A-Za-z])"
)


def _skip_ws(s: str, i: int) -> int:
    while i < len(s) and s[i].isspace():
        i += 1
    return i


def _read_group_or_token(s: str, i: int) -> tuple[str, int]:
    """Read a braced `{...}` group or a single token (`\\cmd` or single char)."""
    i = _skip_ws(s, i)
    n = len(s)
    if i >= n:
        return "", i
    if s[i] == "{":
        depth = 1
        j = i + 1
        while j < n and depth > 0:
            if s[j] == "\\" and j + 1 < n:
                j += 2
                continue
            if s[j] == "{":
                depth += 1
            elif s[j] == "}":
                depth -= 1
            j += 1
        return s[i + 1 : max(i + 1, j - 1)], j
    if s[i] == "\\":
        j = i + 1
        if j < n and s[j].isalpha():
            while j < n and s[j].isalpha():
                j += 1
            return s[i:j], j
        return s[i : min(n, j + 1)], min(n, j + 1)
    return s[i], i + 1


def _read_optional_bracket(s: str, i: int) -> tuple[str | None, int]:
    i = _skip_ws(s, i)
    if i >= len(s) or s[i] != "[":
        return None, i
    j = i + 1
    depth = 1
    while j < len(s) and depth > 0:
        if s[j] == "\\":
            j += 2
            continue
        if s[j] == "[":
            depth += 1
        elif s[j] == "]":
            depth -= 1
        j += 1
    return s[i + 1 : max(i + 1, j - 1)], j


def _strip_tags(html_str: str) -> str:
    return re.sub(r"<[^>]+>", "", html_str)


def _render_latex_nodes(s: str, *, display: bool, dark: bool) -> str:
    """Recursively convert balanced-brace LaTeX body into HTML fragment."""
    n = len(s)
    i = 0
    out: list[str] = []
    fg_line = "#CBD5E1" if dark else "#1E293B"

    while i < n:
        ch = s[i]

        # Whitespace normalization
        if ch.isspace():
            if out and not out[-1].endswith((" ", "&nbsp;", "<br/>", "<td>", "<span>", "<sub>", "<sup>")):
                out.append(" ")
            i += 1
            continue

        # Grouping braces {...}
        if ch == "{":
            inner, i = _read_group_or_token(s, i)
            out.append(_render_latex_nodes(inner, display=display, dark=dark))
            continue
        if ch == "}":
            i += 1
            continue

        # Superscripts & Subscripts
        if ch in ("^", "_"):
            tag = "sup" if ch == "^" else "sub"
            arg, i = _read_group_or_token(s, i + 1)
            rendered_arg = _render_latex_nodes(arg, display=False, dark=dark).strip()
            if rendered_arg:
                out.append(f"<{tag} style=\"font-size:0.78em;\">{rendered_arg}</{tag}>")
            continue

        # Backslash commands
        if ch == "\\":
            if i + 1 >= n:
                i += 1
                continue
            nxt = s[i + 1]
            if nxt == "\\":
                out.append("<br/>")
                i += 2
                continue
            if nxt in (",", ":", ";"):
                out.append("&thinsp;")
                i += 2
                continue
            if nxt == "!":
                i += 2
                continue
            if nxt == " ":
                out.append(" ")
                i += 2
                continue
            if nxt in ("{", "}", "%", "_", "&", "$", "#"):
                out.append(html.escape(nxt))
                i += 2
                continue
            if not nxt.isalpha():
                out.append(html.escape(nxt))
                i += 2
                continue

            j = i + 1
            while j < n and s[j].isalpha():
                j += 1
            cmd = s[i + 1 : j]
            i = j

            # Skip optional `*` suffix on commands like \operatorname*
            if i < n and s[i] == "*" and cmd in ("operatorname",):
                i += 1

            # Environments: \begin{...} ... \end{...}
            if cmd == "begin":
                env_name, i = _read_group_or_token(s, i)
                env_name = env_name.strip()
                end_marker = f"\\end{{{env_name}}}"
                end_idx = s.find(end_marker, i)
                if end_idx >= 0:
                    body = s[i:end_idx]
                    i = end_idx + len(end_marker)
                else:
                    body = s[i:]
                    i = n

                rows = [r.strip() for r in re.split(r"\\\\", body) if r.strip()]
                rendered_rows: list[str] = []
                for row in rows:
                    cols = [_render_latex_nodes(c.strip(), display=display, dark=dark) for c in row.split("&")]
                    rendered_rows.append(" &nbsp; ".join(c for c in cols if c))
                joined = "<br/>".join(rendered_rows)
                if env_name == "cases":
                    out.append(f'<span style="font-size:1.15em;">&#x7B;</span> {joined}')
                elif env_name in ("pmatrix", "matrix"):
                    out.append(f"({joined})")
                elif env_name == "bmatrix":
                    out.append(f"[{joined}]")
                else:
                    out.append(joined)
                continue

            if cmd == "end":
                _env, i = _read_group_or_token(s, i)
                continue

            # Sizing commands (\left, \right, \big, ...)
            if cmd in _SIZE_COMMANDS:
                if cmd in ("left", "right"):
                    peek = _skip_ws(s, i)
                    if peek < n and s[peek] == ".":
                        i = peek + 1
                continue

            if cmd in ("quad", "qquad"):
                out.append("&nbsp;&nbsp;" if cmd == "quad" else "&nbsp;&nbsp;&nbsp;&nbsp;")
                continue

            # Fractions: \frac, \dfrac, \tfrac, \cfrac
            if cmd in ("frac", "dfrac", "tfrac", "cfrac"):
                num_raw, i = _read_group_or_token(s, i)
                den_raw, i = _read_group_or_token(s, i)
                num_html = _render_latex_nodes(num_raw, display=False, dark=dark).strip()
                den_html = _render_latex_nodes(den_raw, display=False, dark=dark).strip()
                num_plain = _strip_tags(num_html)
                den_plain = _strip_tags(den_html)
                if display:
                    out.append(
                        '<table style="display:inline-table;vertical-align:middle;border-collapse:collapse;'
                        'margin:0 3px;">'
                        f'<tr><td style="border-bottom:1.5px solid {fg_line};padding:0 5px 1px 5px;'
                        f'text-align:center;">{num_html}</td></tr>'
                        f'<tr><td style="padding:1px 5px 0 5px;text-align:center;">{den_html}</td></tr>'
                        "</table>"
                    )
                elif len(num_plain) <= 4 and len(den_plain) <= 4 and "table" not in num_html and "table" not in den_html:
                    out.append(
                        f'<sup style="font-size:0.8em;">{num_html}</sup>&#8260;'
                        f'<sub style="font-size:0.8em;">{den_html}</sub>'
                    )
                else:
                    out.append(f"({num_html})/({den_html})")
                continue

            # Square / nth root
            if cmd == "sqrt":
                deg_raw, i = _read_optional_bracket(s, i)
                inner_raw, i = _read_group_or_token(s, i)
                inner_html = _render_latex_nodes(inner_raw, display=False, dark=dark).strip()
                deg_prefix = ""
                if deg_raw is not None:
                    deg_html = _render_latex_nodes(deg_raw, display=False, dark=dark).strip()
                    deg_prefix = f'<sup style="font-size:0.75em;">{deg_html}</sup>'
                plain_len = len(_strip_tags(inner_html))
                body_wrap = inner_html if plain_len <= 2 else f"({inner_html})"
                out.append(f"{deg_prefix}√{body_wrap}")
                continue

            # Extensible arrows: \xrightarrow[sub]{sup} / \xleftarrow[sub]{sup}
            if cmd in ("xrightarrow", "xleftarrow"):
                sub_raw, i = _read_optional_bracket(s, i)
                sup_raw, i = _read_group_or_token(s, i)
                sup_html = _render_latex_nodes(sup_raw, display=False, dark=dark).strip()
                sub_html = _render_latex_nodes(sub_raw, display=False, dark=dark).strip() if sub_raw else ""
                note = sup_html
                if sub_html:
                    note = f"{sup_html}, {sub_html}" if sup_html else sub_html
                if cmd == "xrightarrow":
                    out.append(f" —({note})→ " if note else " → ")
                else:
                    out.append(f" ←({note})— " if note else " ← ")
                continue

            # Plain text / roman wrappers
            if cmd in ("text", "textrm", "textup", "mathrm", "operatorname", "mbox", "mathsf", "mathtt"):
                arg, i = _read_group_or_token(s, i)
                out.append(html.escape(arg))
                continue

            if cmd in ("mathbf", "textbf", "boldsymbol", "bm"):
                arg, i = _read_group_or_token(s, i)
                out.append(f"<b>{_render_latex_nodes(arg, display=False, dark=dark)}</b>")
                continue

            if cmd in ("mathit", "textit", "emph"):
                arg, i = _read_group_or_token(s, i)
                out.append(f"<i>{_render_latex_nodes(arg, display=False, dark=dark)}</i>")
                continue

            if cmd == "underline":
                arg, i = _read_group_or_token(s, i)
                out.append(f"<u>{_render_latex_nodes(arg, display=False, dark=dark)}</u>")
                continue

            if cmd in ("overline", "bar"):
                arg, i = _read_group_or_token(s, i)
                out.append(
                    f'<span style="text-decoration:overline;">{_render_latex_nodes(arg, display=False, dark=dark)}</span>'
                )
                continue

            if cmd == "boxed":
                arg, i = _read_group_or_token(s, i)
                border_col = "#A6E3A1" if dark else "#16A34A"
                out.append(
                    f'<span style="border:1.5px solid {border_col};border-radius:4px;'
                    f'padding:1px 6px;font-weight:700;">'
                    f"{_render_latex_nodes(arg, display=False, dark=dark)}</span>"
                )
                continue

            if cmd == "textcolor":
                col, i = _read_group_or_token(s, i)
                arg, i = _read_group_or_token(s, i)
                safe_col = re.sub(r"[^#A-Za-z0-9_]", "", col) or "inherit"
                out.append(
                    f'<span style="color:{safe_col};">{_render_latex_nodes(arg, display=False, dark=dark)}</span>'
                )
                continue

            if cmd == "color":
                _col, i = _read_group_or_token(s, i)
                continue

            if cmd == "mathbb":
                arg, i = _read_group_or_token(s, i)
                out.append("".join(_BLACKBOARD_MAP.get(c, html.escape(c)) for c in arg))
                continue

            if cmd in _ACCENTS:
                arg, i = _read_group_or_token(s, i)
                rendered = _render_latex_nodes(arg, display=False, dark=dark).strip()
                comb = _ACCENTS[cmd]
                if len(_strip_tags(rendered)) == 1:
                    out.append(f"{rendered}{comb}")
                else:
                    out.append(f"{rendered}{comb}")
                continue

            if cmd in _LATEX_SYMBOLS:
                out.append(_LATEX_SYMBOLS[cmd])
                continue

            if cmd in _KNOWN_FUNCTIONS:
                out.append(html.escape(cmd))
                continue

            # Unknown command: emit clean name without backslash so raw `\cmd` noise never leaks
            out.append(html.escape(cmd))
            continue

        # Standard ASCII / Unicode characters
        if ch == "-":
            out.append("−" if (i + 1 < n and s[i + 1].isdigit() and (i == 0 or s[i - 1] in "=(<[,{ ")) else "-")
        elif ch in ("=", "+", "<", ">"):
            out.append(html.escape(ch))
        else:
            out.append(html.escape(ch))
        i += 1

    return "".join(out).strip()


def latex_expr_to_html(expr: str, *, display: bool = False, dark: bool = False) -> str:
    """Convert a single LaTeX/KaTeX formula into crisp Light/Dark HTML."""
    inner = _render_latex_nodes(expr.strip(), display=display, dark=dark)
    if not inner:
        return ""

    if display:
        box_bg = "#1F2433" if dark else "#F8FAFC"
        box_border = "#2E3440" if dark else "#CBD5E1"
        math_fg = "#93C5FD" if dark else "#1E3A8A"
        return (
            f'<div style="margin:10px 0;padding:10px 14px;background:{box_bg};'
            f'border:1px solid {box_border};border-radius:8px;text-align:center;'
            f"font-family:'Cambria Math','Segoe UI Symbol','Segoe UI',serif;"
            f'font-size:15.5px;color:{math_fg};">{inner}</div>'
        )

    # Standalone simple arrow/operator/symbol renders natively inside prose
    plain = html.unescape(_strip_tags(inner)).strip()
    if "<" not in inner and len(plain) <= 3:
        return inner

    inline_fg = "#93C5FD" if dark else "#1D4ED8"
    return (
        f"<span style=\"font-family:'Cambria Math','Segoe UI Symbol','Segoe UI',serif;"
        f'color:{inline_fg};font-weight:500;">{inner}</span>'
    )


def _looks_like_currency_span(inner: str) -> bool:
    """Detect currency spans like '$100 và $200' where `$` is monetary, not LaTeX."""
    if not inner:
        return True
    if "\\" in inner or "^" in inner or "_" in inner or "=" in inner:
        return False
    # Ends/starts with whitespace before closing '$' (e.g. "$100 và $200")
    if inner[-1].isspace() or inner[0].isspace():
        return True
    # Starts with number followed by punctuation/space/prose and no math operators
    if re.match(r"^\d[\d.,]*(?:[,;.)\]!?\s]|$)", inner) and not any(op in inner for op in "+-*/<>="):
        return True
    return False


def replace_inline_math_with_placeholders(
    raw_text: str,
    *,
    dark: bool = False,
) -> tuple[str, list[str]]:
    """Extract inline/display KaTeX spans outside code backticks into `@@MATH{i}@@` tokens.

    Also repairs stray bare LaTeX arrows (like `\\rightarrow`) outside code spans.
    Caller must apply `html.escape()` ONLY to non-placeholder prose and then replace
    `@@MATH{i}@@` with the returned HTML strings.
    """
    n = len(raw_text)
    i = 0
    buf: list[str] = []
    math_htmls: list[str] = []

    def _emit_math(formula: str, is_display: bool) -> None:
        idx = len(math_htmls)
        rendered = latex_expr_to_html(formula, display=is_display, dark=dark)
        math_htmls.append(rendered)
        buf.append(f"@@MATH{idx}@@")

    while i < n:
        ch = raw_text[i]

        # Skip inline code backticks verbatim so literal KaTeX examples aren't altered
        if ch == "`":
            ticks = 1
            while i + ticks < n and raw_text[i + ticks] == "`":
                ticks += 1
            fence = "`" * ticks
            close = raw_text.find(fence, i + ticks)
            if close >= 0:
                buf.append(raw_text[i : close + ticks])
                i = close + ticks
                continue
            buf.append(fence)
            i += ticks
            continue

        # Escaped dollar sign `\$` -> literal `$`
        if ch == "\\" and i + 1 < n and raw_text[i + 1] == "$":
            buf.append("$")
            i += 2
            continue

        # Inline `\( ... \)`
        if raw_text.startswith("\\(", i):
            close = raw_text.find("\\)", i + 2)
            if close >= 0:
                _emit_math(raw_text[i + 2 : close], False)
                i = close + 2
                continue

        # Display `\[ ... \]`
        if raw_text.startswith("\\[", i):
            close = raw_text.find("\\]", i + 2)
            if close >= 0:
                _emit_math(raw_text[i + 2 : close], True)
                i = close + 2
                continue

        # Display `$$ ... $$`
        if raw_text.startswith("$$", i):
            close = raw_text.find("$$", i + 2)
            if close >= 0:
                _emit_math(raw_text[i + 2 : close], True)
                i = close + 2
                continue

        # Inline `$ ... $`
        if ch == "$":
            j = i + 1
            found = -1
            while j < n:
                if raw_text[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if raw_text[j] == "\n" or raw_text[j] == "`":
                    break
                if raw_text[j] == "$":
                    found = j
                    break
                j += 1
            if found > i + 1:
                inner = raw_text[i + 1 : found]
                if not _looks_like_currency_span(inner):
                    _emit_math(inner, False)
                    i = found + 1
                    continue
            buf.append("$")
            i += 1
            continue

        buf.append(ch)
        i += 1

    # Convert any stray un-delimited LaTeX arrow commands outside backticks
    joined = "".join(buf)
    res_parts: list[str] = []
    pos = 0
    while pos < len(joined):
        if joined[pos] == "`":
            ticks = 1
            while pos + ticks < len(joined) and joined[pos + ticks] == "`":
                ticks += 1
            fence = "`" * ticks
            close = joined.find(fence, pos + ticks)
            if close >= 0:
                res_parts.append(joined[pos : close + ticks])
                pos = close + ticks
                continue
        next_tick = joined.find("`", pos)
        chunk = joined[pos:] if next_tick < 0 else joined[pos:next_tick]
        chunk = _STRAY_ARROW_RE.sub(lambda m: _LATEX_SYMBOLS.get(m.group(1), m.group(0)), chunk)
        res_parts.append(chunk)
        if next_tick < 0:
            break
        pos = next_tick

    return "".join(res_parts), math_htmls
