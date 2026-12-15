package com.studymap.android.learning

sealed class ProfessorMdBlock {
    data class Heading(val level: Int, val text: String) : ProfessorMdBlock()
    data class Blockquote(val text: String) : ProfessorMdBlock()
    data class Bullet(val text: String) : ProfessorMdBlock()
    data class Numbered(val number: String, val text: String) : ProfessorMdBlock()
    data class Table(val headers: List<String>, val rows: List<List<String>>) : ProfessorMdBlock()
    data class CodeBlock(val code: String) : ProfessorMdBlock()
    data object Divider : ProfessorMdBlock()
    data class Paragraph(val text: String) : ProfessorMdBlock()
}

object ProfessorMarkdownFormatter {

    fun professorModeLabel(mode: String): String = when (mode) {
        "deep_mechanism" -> "🧠 Giải mã bản chất & Cơ chế gốc"
        "deduce_without_rote" -> "🗝️ Tự suy luận không học vẹt"
        "feynman_analogy" -> "💡 Ẩn dụ trực quan & Feynman"
        "cause_effect_clinical" -> "🔗 Chuỗi nhân quả & Rối loạn mắt xích"
        "compare_traps" -> "⚖️ So sánh phân biệt & Bẫy thi"
        "socratic_coach" -> "🎯 Giáo sư hỏi ngược (Socratic)"
        else -> "🎓 Bài giảng Chuyên gia"
    }

    private val latexSymbols = mapOf(
        "rightarrow" to "→",
        "to" to "→",
        "leftarrow" to "←",
        "gets" to "←",
        "leftrightarrow" to "↔",
        "Rightarrow" to "⇒",
        "implies" to "⇒",
        "Leftarrow" to "⇐",
        "Leftrightarrow" to "⇔",
        "iff" to "⇔",
        "longrightarrow" to "⟶",
        "longleftarrow" to "⟵",
        "rightleftharpoons" to "⇌",
        "leftrightharpoons" to "⇋",
        "uparrow" to "↑",
        "downarrow" to "↓",
        "updownarrow" to "↕",
        "nearrow" to "↗",
        "searrow" to "↘",
        "alpha" to "α",
        "beta" to "β",
        "gamma" to "γ",
        "delta" to "δ",
        "epsilon" to "ε",
        "varepsilon" to "ε",
        "theta" to "θ",
        "lambda" to "λ",
        "mu" to "μ",
        "nu" to "ν",
        "pi" to "π",
        "rho" to "ρ",
        "sigma" to "σ",
        "tau" to "τ",
        "phi" to "φ",
        "varphi" to "φ",
        "chi" to "χ",
        "psi" to "ψ",
        "omega" to "ω",
        "Gamma" to "Γ",
        "Delta" to "Δ",
        "Theta" to "Θ",
        "Lambda" to "Λ",
        "Sigma" to "Σ",
        "Phi" to "Φ",
        "Psi" to "Ψ",
        "Omega" to "Ω",
        "le" to "≤",
        "leq" to "≤",
        "leqslant" to "≤",
        "ge" to "≥",
        "geq" to "≥",
        "geqslant" to "≥",
        "neq" to "≠",
        "ne" to "≠",
        "approx" to "≈",
        "equiv" to "≡",
        "sim" to "∼",
        "propto" to "∝",
        "pm" to "±",
        "mp" to "∓",
        "times" to "×",
        "cdot" to "·",
        "div" to "÷",
        "infty" to "∞",
        "partial" to "∂",
        "nabla" to "∇",
        "sum" to "∑",
        "prod" to "∏",
        "int" to "∫",
        "forall" to "∀",
        "exists" to "∃",
        "in" to "∈",
        "notin" to "∉",
        "subset" to "⊂",
        "subseteq" to "⊆",
        "cup" to "∪",
        "cap" to "∩",
        "emptyset" to "∅",
        "therefore" to "∴",
        "because" to "∵",
        "dots" to "…",
        "ldots" to "…",
        "cdots" to "⋯",
        "circ" to "°",
        "degree" to "°",
        "prime" to "′",
        "checkmark" to "✓",
    )

    private val subMap = mapOf(
        '0' to '₀', '1' to '₁', '2' to '₂', '3' to '₃', '4' to '₄',
        '5' to '₅', '6' to '₆', '7' to '₇', '8' to '₈', '9' to '₉',
        '+' to '₊', '-' to '₋', '=' to '₌', '(' to '₍', ')' to '₎',
        'a' to 'ₐ', 'e' to 'ₑ', 'h' to 'ₕ', 'i' to 'ᵢ', 'j' to 'ⱼ',
        'k' to 'ₖ', 'l' to 'ₗ', 'm' to 'ₘ', 'n' to 'ₙ', 'o' to 'ₒ',
        'p' to 'ₚ', 'r' to 'ᵣ', 's' to 'ₛ', 't' to 'ₜ', 'u' to 'ᵤ',
        'v' to 'ᵥ', 'x' to 'ₓ',
    )

    private val supMap = mapOf(
        '0' to '⁰', '1' to '¹', '2' to '²', '3' to '³', '4' to '⁴',
        '5' to '⁵', '6' to '⁶', '7' to '⁷', '8' to '⁸', '9' to '⁹',
        '+' to '⁺', '-' to '⁻', '=' to '⁼', '(' to '⁽', ')' to '⁾',
        'n' to 'ⁿ', 'i' to 'ⁱ',
    )

    private val strayArrowRegex = Regex(
        """(?<![\\A-Za-z])\\(longrightarrow|longleftarrow|rightleftharpoons|leftrightharpoons|Leftrightarrow|leftrightarrow|rightarrow|leftarrow|Rightarrow|Leftarrow|implies|iff|uparrow|downarrow)(?![A-Za-z])""",
    )

    private val tableSepRegex = Regex("""^\s*\|?[\s:\-|]+\|[\s:\-|]*$""")
    private val orderedListRegex = Regex("""^(\d+)[.)]\s+(.+)$""")
    private val unorderedListRegex = Regex("""^[-*•●▸➤]\s+(.+)$""")
    private val headingRegex = Regex("""^(#{1,4})\s+(.+)$""")
    private val hrRegex = Regex("""^(-{3,}|\*{3,}|_{3,})$""")

    fun convertLatexToUnicode(input: String): String {
        val n = input.length
        val sb = StringBuilder()
        var i = 0
        while (i < n) {
            val ch = input[i]
            if (ch == '`') {
                var ticks = 1
                while (i + ticks < n && input[i + ticks] == '`') ticks++
                val fence = "`".repeat(ticks)
                val close = input.indexOf(fence, i + ticks)
                if (close >= 0) {
                    sb.append(input.substring(i, close + ticks))
                    i = close + ticks
                    continue
                }
                sb.append(fence)
                i += ticks
                continue
            }
            if (ch == '\\' && i + 1 < n && input[i + 1] == '$') {
                sb.append('$')
                i += 2
                continue
            }
            if (input.startsWith("\\(", i)) {
                val close = input.indexOf("\\)", i + 2)
                if (close >= 0) {
                    sb.append(renderFormulaToUnicode(input.substring(i + 2, close)))
                    i = close + 2
                    continue
                }
            }
            if (input.startsWith("\\[", i)) {
                val close = input.indexOf("\\]", i + 2)
                if (close >= 0) {
                    sb.append(renderFormulaToUnicode(input.substring(i + 2, close)))
                    i = close + 2
                    continue
                }
            }
            if (input.startsWith("$$", i)) {
                val close = input.indexOf("$$", i + 2)
                if (close >= 0) {
                    sb.append(renderFormulaToUnicode(input.substring(i + 2, close)))
                    i = close + 2
                    continue
                }
            }
            if (ch == '$') {
                var j = i + 1
                var found = -1
                while (j < n) {
                    if (input[j] == '\\' && j + 1 < n) {
                        j += 2
                        continue
                    }
                    if (input[j] == '\n' || input[j] == '`') break
                    if (input[j] == '$') {
                        found = j
                        break
                    }
                    j++
                }
                if (found > i + 1) {
                    val inner = input.substring(i + 1, found)
                    if (!looksLikeCurrency(inner)) {
                        sb.append(renderFormulaToUnicode(inner))
                        i = found + 1
                        continue
                    }
                }
                sb.append('$')
                i++
                continue
            }
            sb.append(ch)
            i++
        }

        // Convert any un-delimited LaTeX arrow commands outside backticks
        val stage1 = sb.toString()
        val out = StringBuilder()
        var p = 0
        while (p < stage1.length) {
            if (stage1[p] == '`') {
                var ticks = 1
                while (p + ticks < stage1.length && stage1[p + ticks] == '`') ticks++
                val fence = "`".repeat(ticks)
                val close = stage1.indexOf(fence, p + ticks)
                if (close >= 0) {
                    out.append(stage1.substring(p, close + ticks))
                    p = close + ticks
                    continue
                }
            }
            val nextTick = stage1.indexOf('`', p)
            val chunk = if (nextTick < 0) stage1.substring(p) else stage1.substring(p, nextTick)
            out.append(
                strayArrowRegex.replace(chunk) { m ->
                    latexSymbols[m.groupValues[1]] ?: m.value
                },
            )
            if (nextTick < 0) break
            p = nextTick
        }
        return out.toString()
    }

    private fun looksLikeCurrency(inner: String): Boolean {
        if (inner.isEmpty()) return true
        if ('\\' in inner || '^' in inner || '_' in inner || '=' in inner) return false
        if (inner.first().isWhitespace() || inner.last().isWhitespace()) return true
        if (Regex("""^\d[\d.,]*(?:[,;.)\]!?\s]|$)""").containsMatchIn(inner) &&
            inner.none { it in "+-*/<>=" }
        ) {
            return true
        }
        return false
    }

    private fun readGroupOrToken(s: String, start: Int): Pair<String, Int> {
        var i = start
        while (i < s.length && s[i].isWhitespace()) i++
        if (i >= s.length) return "" to i
        if (s[i] == '{') {
            var depth = 1
            var j = i + 1
            while (j < s.length && depth > 0) {
                if (s[j] == '\\' && j + 1 < s.length) {
                    j += 2
                    continue
                }
                if (s[j] == '{') depth++ else if (s[j] == '}') depth--
                j++
            }
            return s.substring(i + 1, maxOf(i + 1, j - 1)) to j
        }
        if (s[i] == '\\') {
            var j = i + 1
            if (j < s.length && s[j].isLetter()) {
                while (j < s.length && s[j].isLetter()) j++
                return s.substring(i, j) to j
            }
            val end = minOf(s.length, j + 1)
            return s.substring(i, end) to end
        }
        return s[i].toString() to (i + 1)
    }

    private fun renderFormulaToUnicode(raw: String): String {
        val s = raw.trim()
        val out = StringBuilder()
        var i = 0
        while (i < s.length) {
            val ch = s[i]
            if (ch.isWhitespace()) {
                if (out.isNotEmpty() && out.last() != ' ') out.append(' ')
                i++
                continue
            }
            if (ch == '{') {
                val (inner, nextI) = readGroupOrToken(s, i)
                out.append(renderFormulaToUnicode(inner))
                i = nextI
                continue
            }
            if (ch == '}') {
                i++
                continue
            }
            if (ch == '_' || ch == '^') {
                val (arg, nextI) = readGroupOrToken(s, i + 1)
                val rendered = renderFormulaToUnicode(arg)
                val table = if (ch == '_') subMap else supMap
                val converted = rendered.map { table[it] ?: it }.joinToString("")
                out.append(converted)
                i = nextI
                continue
            }
            if (ch == '\\') {
                if (i + 1 >= s.length) {
                    i++
                    continue
                }
                val nxt = s[i + 1]
                if (nxt == '\\') {
                    out.append("; ")
                    i += 2
                    continue
                }
                if (nxt in charArrayOf(',', ':', ';', ' ')) {
                    out.append(' ')
                    i += 2
                    continue
                }
                if (nxt == '!') {
                    i += 2
                    continue
                }
                if (!nxt.isLetter()) {
                    out.append(nxt)
                    i += 2
                    continue
                }
                var j = i + 1
                while (j < s.length && s[j].isLetter()) j++
                val cmd = s.substring(i + 1, j)
                i = j
                when (cmd) {
                    "left", "right", "big", "Big", "bigg", "Bigg" -> {
                        if (i < s.length && s[i] == '.') i++
                    }
                    "quad", "qquad" -> out.append("  ")
                    "frac", "dfrac", "tfrac" -> {
                        val (numRaw, i1) = readGroupOrToken(s, i)
                        val (denRaw, i2) = readGroupOrToken(s, i1)
                        i = i2
                        val num = renderFormulaToUnicode(numRaw)
                        val den = renderFormulaToUnicode(denRaw)
                        out.append(if (' ' in num || ' ' in den) "($num)/($den)" else "$num/$den")
                    }
                    "sqrt" -> {
                        val (arg, i1) = readGroupOrToken(s, i)
                        i = i1
                        val inner = renderFormulaToUnicode(arg)
                        out.append(if (inner.length <= 2) "√$inner" else "√($inner)")
                    }
                    "text", "textrm", "mathrm", "operatorname", "mbox", "mathbf", "textbf", "mathit", "boxed" -> {
                        val (arg, i1) = readGroupOrToken(s, i)
                        i = i1
                        out.append(if (cmd in setOf("text", "textrm", "mathrm", "operatorname", "mbox")) arg else renderFormulaToUnicode(arg))
                    }
                    "vec" -> {
                        val (arg, i1) = readGroupOrToken(s, i)
                        i = i1
                        out.append("${renderFormulaToUnicode(arg)}\u20D7")
                    }
                    "bar", "overline" -> {
                        val (arg, i1) = readGroupOrToken(s, i)
                        i = i1
                        out.append("${renderFormulaToUnicode(arg)}\u0304")
                    }
                    else -> out.append(latexSymbols[cmd] ?: cmd)
                }
                continue
            }
            out.append(ch)
            i++
        }
        return out.toString().trim()
    }

    fun parseProfessorMarkdown(markdown: String): List<ProfessorMdBlock> {
        val rawLines = markdown.replace("\r\n", "\n").trim().split('\n')
        val blocks = mutableListOf<ProfessorMdBlock>()
        var i = 0
        while (i < rawLines.size) {
            val trimmed = rawLines[i].trim()
            if (trimmed.isEmpty()) {
                i++
                continue
            }
            if (trimmed.startsWith("```")) {
                val codeLines = mutableListOf<String>()
                i++
                while (i < rawLines.size && !rawLines[i].trim().startsWith("```")) {
                    codeLines.add(rawLines[i])
                    i++
                }
                blocks.add(ProfessorMdBlock.CodeBlock(codeLines.joinToString("\n")))
                i++
                continue
            }
            if (hrRegex.matches(trimmed)) {
                blocks.add(ProfessorMdBlock.Divider)
                i++
                continue
            }
            if ('|' in trimmed && i + 1 < rawLines.size && tableSepRegex.matches(rawLines[i + 1])) {
                val headers = trimmed.trim('|').split('|').map { convertLatexToUnicode(it.trim()) }
                i += 2
                val rows = mutableListOf<List<String>>()
                while (i < rawLines.size && '|' in rawLines[i] && rawLines[i].isNotBlank()) {
                    val cells = rawLines[i].trim().trim('|').split('|').map { convertLatexToUnicode(it.trim()) }
                    rows.add(cells)
                    i++
                }
                blocks.add(ProfessorMdBlock.Table(headers, rows))
                continue
            }
            val hm = headingRegex.matchEntire(trimmed)
            if (hm != null) {
                blocks.add(
                    ProfessorMdBlock.Heading(
                        level = hm.groupValues[1].length,
                        text = convertLatexToUnicode(hm.groupValues[2].trim()),
                    ),
                )
                i++
                continue
            }
            if (trimmed.startsWith('>')) {
                val qLines = mutableListOf<String>()
                while (i < rawLines.size && rawLines[i].trim().startsWith('>')) {
                    qLines.add(convertLatexToUnicode(rawLines[i].trim().removePrefix(">").trim()))
                    i++
                }
                blocks.add(ProfessorMdBlock.Blockquote(qLines.joinToString("\n")))
                continue
            }
            val om = orderedListRegex.matchEntire(trimmed)
            if (om != null) {
                blocks.add(
                    ProfessorMdBlock.Numbered(
                        number = om.groupValues[1],
                        text = convertLatexToUnicode(om.groupValues[2].trim()),
                    ),
                )
                i++
                continue
            }
            val um = unorderedListRegex.matchEntire(trimmed)
            if (um != null) {
                blocks.add(ProfessorMdBlock.Bullet(convertLatexToUnicode(um.groupValues[1].trim())))
                i++
                continue
            }
            val pLines = mutableListOf(convertLatexToUnicode(trimmed))
            i++
            while (i < rawLines.size) {
                val nxt = rawLines[i].trim()
                if (nxt.isEmpty() ||
                    nxt.startsWith('#') ||
                    nxt.startsWith('>') ||
                    nxt.startsWith("```") ||
                    hrRegex.matches(nxt) ||
                    orderedListRegex.matches(nxt) ||
                    unorderedListRegex.matches(nxt) ||
                    ('|' in nxt && i + 1 < rawLines.size && tableSepRegex.matches(rawLines[i + 1]))
                ) {
                    break
                }
                pLines.add(convertLatexToUnicode(nxt))
                i++
            }
            blocks.add(ProfessorMdBlock.Paragraph(pLines.joinToString(" ")))
        }
        return blocks
    }
}
