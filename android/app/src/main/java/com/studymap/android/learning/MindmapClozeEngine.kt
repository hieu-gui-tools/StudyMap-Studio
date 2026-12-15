package com.studymap.android.learning

import com.studymap.android.data.JsonMindmapParser
import com.studymap.android.model.MindmapNode
import kotlin.math.max
import kotlin.math.min

enum class ClozeStyle(val labelVi: String) {
    BALANCED("Cân bằng"),
    KEYWORDS("Từ khóa"),
    DEEP("Chuyên sâu"),
}

data class ClozeBlank(
    val index: Int,
    val answer: String,
    val start: Int,
    val end: Int,
    val isNumeric: Boolean,
    val firstLetterHint: String,
    val mediumHint: String,
)

sealed class ClozeSegment {
    data class PlainText(val text: String) : ClozeSegment()
    data class BlankGap(val blank: ClozeBlank) : ClozeSegment()
}

data class BranchClozeSlot(
    val nodeId: String,
    val title: String,
    val summary: String,
    val detail: String,
    val keywords: List<String>,
    val depth: Int,
    val pathLabel: String,
    val sourceSentence: String,
    val segments: List<ClozeSegment>,
    val blanks: List<ClozeBlank>,
)

data class WordBankEntry(
    val term: String,
    val normTerm: String,
    val totalCount: Int,
    val remainingCount: Int,
)

data class BlankEval(
    val blankIndex: Int,
    val userText: String,
    val expectedText: String,
    val status: String, // "correct" | "partial" | "wrong"
    val scorePercent: Double,
    val feedback: String,
)

data class SlotEval(
    val nodeId: String,
    val pathLabel: String,
    val status: String,
    val scorePercent: Double,
    val blankEvals: List<BlankEval>,
)

data class ClozeCheckResult(
    val overallScore: Double,
    val correctCount: Int,
    val partialCount: Int,
    val wrongCount: Int,
    val evaluations: List<SlotEval>,
)

object MindmapClozeEngine {

    private val viStopwords = setOf(
        "la", "cua", "va", "cac", "nhung", "mot", "cho", "voi", "trong", "khi",
        "tu", "den", "qua", "tai", "ve", "bang", "do", "vi", "nen", "neu",
        "thi", "ma", "hay", "hoac", "nhu", "de", "duoc", "bi", "se", "da",
        "dang", "rat", "nhieu", "it", "hon", "nhat", "theo", "nho", "giai",
        "doan", "co", "che", "qua trinh", "chuc nang", "dac diem", "vai tro",
        "nguyen nhan", "ket qua", "bao gom", "gom", "chu yeu", "thuong", "khong",
    )

    private val numberFormulaRegex = Regex(
        """(?<![\w.,])\d+(?:[.,]\d+)?(?:\s*[-–]\s*\d+(?:[.,]\d+)?)?\s*(?:%|mmHg|kPa|ml|mL|L|cm|mm|µm|um|nm|mg|g|kg|mmol|mEq|mol|lần|giây|phút|giờ|ngày|tuần|tháng|năm|lớp|tầng|độ|°C|m²)?\b|\b(?:CO2|O2|H2O|H\+|Na\+|K\+|Ca2\+|Cl-|HCO3-|HbO2|ATP|ADP|pH|2,3-DPG)\b""",
    )

    private val phraseChunkRegex = Regex("""[^\s,.;:()\[\]—–/]+(?:\s+[^\s,.;:()\[\]—–/]+){0,3}""")

    fun buildClozeSlots(
        root: MindmapNode,
        maxDepth: Int?,
        style: ClozeStyle = ClozeStyle.BALANCED,
    ): List<BranchClozeSlot> {
        val result = mutableListOf<BranchClozeSlot>()

        fun walk(node: MindmapNode, depth: Int, trail: List<String>) {
            for (child in node.children) {
                val childDepth = depth + 1
                if (maxDepth != null && childDepth > maxDepth) continue
                val nextTrail = trail + child.title
                val pathLabel = nextTrail.joinToString(" › ")
                val sourceSentence = buildSourceSentence(child)
                val targetBlanks = when (style) {
                    ClozeStyle.KEYWORDS -> 1
                    ClozeStyle.BALANCED -> if (sourceSentence.length >= 75) 2 else 1
                    ClozeStyle.DEEP -> if (sourceSentence.length >= 90) 3 else if (sourceSentence.length >= 45) 2 else 1
                }
                val blanks = extractBlanks(sourceSentence, child.keywords, targetBlanks, style)
                val segments = buildSegments(sourceSentence, blanks)
                result.add(
                    BranchClozeSlot(
                        nodeId = child.id,
                        title = child.title,
                        summary = child.summary,
                        detail = child.detail,
                        keywords = child.keywords,
                        depth = childDepth,
                        pathLabel = pathLabel,
                        sourceSentence = sourceSentence,
                        segments = segments,
                        blanks = blanks,
                    ),
                )
                if (maxDepth == null || childDepth < maxDepth) {
                    walk(child, childDepth, nextTrail)
                }
            }
        }

        walk(root, 0, emptyList())
        return result
    }

    private fun buildSourceSentence(node: MindmapNode): String {
        val title = node.title.trim()
        val summary = node.summary.trim()
        if (summary.isEmpty()) return title
        val normT = JsonMindmapParser.normalizeVietnamese(title)
        val normS = JsonMindmapParser.normalizeVietnamese(summary)
        if (normS == normT || normS in normT) return title
        return if (title.endsWith(".") || title.endsWith(":")) {
            "$title $summary"
        } else {
            "$title — $summary"
        }
    }

    private fun extractBlanks(
        sentence: String,
        keywords: List<String>,
        maxBlanks: Int,
        style: ClozeStyle,
    ): List<ClozeBlank> {
        val candidates = mutableListOf<Triple<Int, Int, Int>>() // start, end, score

        // 1. High-priority intact numeric quantities / medical-science symbols
        for (m in numberFormulaRegex.findAll(sentence)) {
            val txt = m.value.trim()
            if (txt.length >= 2) {
                candidates.add(Triple(m.range.first, m.range.last + 1, 100 + txt.length))
            }
        }

        // 2. Node keywords verbatim in sentence
        for (kw in keywords) {
            val cleaned = kw.trim()
            if (cleaned.length < 2) continue
            val idx = sentence.indexOf(cleaned, ignoreCase = true)
            if (idx >= 0) {
                candidates.add(Triple(idx, idx + cleaned.length, 92 + cleaned.length))
            }
        }

        // 3. Meaningful Vietnamese phrases outside stopwords
        val clauseStart = sentence.indexOf(" — ").let { if (it >= 0) it + 3 else 0 }
        val searchTail = if (style == ClozeStyle.KEYWORDS) 0 else clauseStart
        for (m in phraseChunkRegex.findAll(sentence, searchTail)) {
            val raw = m.value.trim()
            if (raw.length < 4) continue
            val words = raw.split(Regex("\\s+")).filter { it.isNotBlank() }
            if (words.isEmpty() || words.size > 4) continue
            val norm = JsonMindmapParser.normalizeVietnamese(raw)
            if (norm in viStopwords) continue
            val meaningfulWords = words.count { JsonMindmapParser.normalizeVietnamese(it) !in viStopwords }
            if (meaningfulWords == 0) continue
            val posBonus = if (m.range.first >= clauseStart) 18 else 6
            val lenScore = min(30, raw.length) + meaningfulWords * 8 + posBonus
            candidates.add(Triple(m.range.first, m.range.last + 1, lenScore))
        }

        // Greedily pick non-overlapping highest-scoring spans
        val picked = mutableListOf<Pair<Int, Int>>()
        for ((s, e, _score) in candidates.sortedByDescending { it.third }) {
            if (picked.size >= maxBlanks) break
            val overlaps = picked.any { (ps, pe) -> s < pe + 2 && e > ps - 2 }
            if (!overlaps && e > s && sentence.substring(s, e).isNotBlank()) {
                picked.add(s to e)
            }
        }

        // Fallback: blank the latter half / last meaningful word if nothing matched
        if (picked.isEmpty() && sentence.isNotBlank()) {
            val words = Regex("""\S+""").findAll(sentence).toList()
            if (words.size >= 2) {
                val tail = words.takeLast(min(2, words.size))
                picked.add(tail.first().range.first to tail.last().range.last + 1)
            } else {
                picked.add(0 to sentence.length)
            }
        }

        val sortedSpans = picked.sortedBy { it.first }
        return sortedSpans.mapIndexed { idx, (s, e) ->
            val ans = sentence.substring(s, e).trim()
            ClozeBlank(
                index = idx,
                answer = ans,
                start = s,
                end = e,
                isNumeric = ans.any { it.isDigit() },
                firstLetterHint = buildFirstLetterHint(ans),
                mediumHint = buildMediumHint(ans),
            )
        }
    }

    private fun buildSegments(sentence: String, blanks: List<ClozeBlank>): List<ClozeSegment> {
        if (blanks.isEmpty()) return listOf(ClozeSegment.PlainText(sentence))
        val out = mutableListOf<ClozeSegment>()
        var cursor = 0
        for (b in blanks) {
            if (b.start > cursor) {
                out.add(ClozeSegment.PlainText(sentence.substring(cursor, b.start)))
            }
            out.add(ClozeSegment.BlankGap(b))
            cursor = b.end
        }
        if (cursor < sentence.length) {
            out.add(ClozeSegment.PlainText(sentence.substring(cursor)))
        }
        return out
    }

    fun buildFirstLetterHint(answer: String): String {
        val tokens = answer.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }
        if (tokens.isEmpty()) return "?"
        return tokens.joinToString(" ") { tok ->
            if (tok.length <= 1) tok else "${tok.first()}${"_".repeat(min(5, tok.length - 1))}"
        }
    }

    fun buildMediumHint(answer: String): String {
        val tokens = answer.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }
        if (tokens.isEmpty()) return "?"
        return tokens.joinToString(" ") { tok ->
            when {
                tok.length <= 2 -> tok
                tok.length <= 4 -> "${tok.take(2)}…"
                else -> "${tok.take(2)}…${tok.last()}"
            }
        }
    }

    fun buildWordBankEntries(
        slots: List<BranchClozeSlot>,
        extraTerms: List<String>,
        filledAnswers: Map<String, List<String>>,
    ): List<WordBankEntry> {
        val counts = LinkedHashMap<String, Pair<String, Int>>() // lowercase key -> (display, count)
        for (slot in slots) {
            for (b in slot.blanks) {
                val clean = b.answer.trim()
                if (clean.isEmpty()) continue
                val k = clean.lowercase()
                val cur = counts[k]
                if (cur == null) {
                    counts[k] = clean to 1
                } else {
                    counts[k] = cur.first to (cur.second + 1)
                }
            }
        }
        for (rawExtra in extraTerms) {
            val clean = rawExtra.trim()
            val k = clean.lowercase()
            if (clean.isNotEmpty() && k !in counts) {
                counts[k] = clean to 1
            }
        }

        // Map unique normalized forms for accent-insensitive match when user types without accents
        val normBuckets = mutableMapOf<String, MutableList<String>>()
        for ((k, pair) in counts) {
            val norm = JsonMindmapParser.normalizeVietnamese(pair.first)
            if (norm.isNotEmpty()) {
                normBuckets.getOrPut(norm) { mutableListOf() }.add(k)
            }
        }
        val uniqueNormToKey = normBuckets
            .filterValues { it.size == 1 }
            .mapValues { it.value.first() }

        val used = mutableMapOf<String, Int>()
        for (ansList in filledAnswers.values) {
            for (raw in ansList) {
                val clean = raw.trim()
                if (clean.isEmpty()) continue
                val k = clean.lowercase()
                val resolvedKey = when {
                    k in counts -> k
                    else -> uniqueNormToKey[JsonMindmapParser.normalizeVietnamese(clean)]
                }
                if (resolvedKey != null) {
                    used[resolvedKey] = (used[resolvedKey] ?: 0) + 1
                }
            }
        }

        return counts.entries
            .map { (k, pair) ->
                val total = pair.second
                val remaining = max(0, total - (used[k] ?: 0))
                WordBankEntry(
                    term = pair.first,
                    normTerm = JsonMindmapParser.normalizeVietnamese(pair.first),
                    totalCount = total,
                    remainingCount = remaining,
                )
            }
            .sortedWith(compareBy<WordBankEntry> { it.normTerm }.thenBy { it.term })
    }

    fun filterWordBankSuggestions(
        entries: List<WordBankEntry>,
        query: String,
        limit: Int = 5,
    ): List<WordBankEntry> {
        val normQ = JsonMindmapParser.normalizeVietnamese(query)
        val avail = entries.filter { it.remainingCount > 0 }
        if (normQ.isEmpty()) return emptyList()
        val exactOrPrefix = avail.filter { it.normTerm.startsWith(normQ) }
        val contains = avail.filter { !it.normTerm.startsWith(normQ) && normQ in it.normTerm }
        return (exactOrPrefix + contains).take(limit)
    }

    fun evaluateClozeAnswers(
        slots: List<BranchClozeSlot>,
        answers: Map<String, List<String>>,
    ): ClozeCheckResult {
        if (slots.isEmpty()) {
            return ClozeCheckResult(
                overallScore = 0.0,
                correctCount = 0,
                partialCount = 0,
                wrongCount = 0,
                evaluations = emptyList(),
            )
        }

        var correct = 0
        var partial = 0
        var wrong = 0
        var sumScore = 0.0
        val evals = mutableListOf<SlotEval>()

        for (slot in slots) {
            val userBlanks = answers[slot.nodeId].orEmpty()
            val blankEvals = slot.blanks.map { b ->
                val userRaw = userBlanks.getOrNull(b.index)?.trim().orEmpty()
                gradeSingleBlank(b, userRaw)
            }
            val slotScore = if (blankEvals.isEmpty()) 0.0 else blankEvals.map { it.scorePercent }.average()
            val slotStatus = when {
                slotScore >= 85.0 -> "correct"
                slotScore >= 45.0 -> "partial"
                else -> "wrong"
            }
            when (slotStatus) {
                "correct" -> correct++
                "partial" -> partial++
                else -> wrong++
            }
            sumScore += slotScore
            evals.add(
                SlotEval(
                    nodeId = slot.nodeId,
                    pathLabel = slot.pathLabel,
                    status = slotStatus,
                    scorePercent = slotScore,
                    blankEvals = blankEvals,
                ),
            )
        }

        return ClozeCheckResult(
            overallScore = sumScore / slots.size,
            correctCount = correct,
            partialCount = partial,
            wrongCount = wrong,
            evaluations = evals,
        )
    }

    private fun gradeSingleBlank(blank: ClozeBlank, userRaw: String): BlankEval {
        if (userRaw.isBlank()) {
            return BlankEval(
                blankIndex = blank.index,
                userText = "",
                expectedText = blank.answer,
                status = "wrong",
                scorePercent = 0.0,
                feedback = "Chưa điền (Đáp án: ${blank.answer})",
            )
        }

        val normExp = JsonMindmapParser.normalizeVietnamese(blank.answer)
        val normUsr = JsonMindmapParser.normalizeVietnamese(userRaw)

        if (normUsr == normExp) {
            return BlankEval(
                blankIndex = blank.index,
                userText = userRaw,
                expectedText = blank.answer,
                status = "correct",
                scorePercent = 100.0,
                feedback = "Chính xác!",
            )
        }

        if (blank.isNumeric) {
            val expNums = Regex("""\d+(?:[.,]\d+)?""").findAll(blank.answer).map {
                it.value.replace(',', '.')
            }.toList()
            val usrNums = Regex("""\d+(?:[.,]\d+)?""").findAll(userRaw).map {
                it.value.replace(',', '.')
            }.toList()
            if (expNums.isNotEmpty() && expNums != usrNums) {
                val overlap = expNums.count { it in usrNums }
                val score = if (overlap > 0) 50.0 else 0.0
                val st = if (score >= 45.0) "partial" else "wrong"
                return BlankEval(
                    blankIndex = blank.index,
                    userText = userRaw,
                    expectedText = blank.answer,
                    status = st,
                    scorePercent = score,
                    feedback = "Số liệu chưa khớp (Đáp án: ${blank.answer})",
                )
            }
        }

        val expTokens = normExp.split(Regex("\\s+")).filter { it.isNotEmpty() }.toSet()
        val usrTokens = normUsr.split(Regex("\\s+")).filter { it.isNotEmpty() }.toSet()
        val tokenRatio = if (expTokens.isEmpty()) 0.0
        else expTokens.intersect(usrTokens).size.toDouble() / expTokens.size.toDouble()
        val charRatio = levenshteinSimilarity(normUsr, normExp)
        val combined = max(tokenRatio, charRatio) * 100.0

        val status = when {
            combined >= 85.0 -> "correct"
            combined >= 45.0 -> "partial"
            else -> "wrong"
        }
        val msg = when (status) {
            "correct" -> "Chính xác!"
            "partial" -> "Gần đúng (Gợi ý: ${blank.answer})"
            else -> "Chưa đúng (Đáp án: ${blank.answer})"
        }
        return BlankEval(
            blankIndex = blank.index,
            userText = userRaw,
            expectedText = blank.answer,
            status = status,
            scorePercent = combined,
            feedback = msg,
        )
    }

    private fun levenshteinSimilarity(a: String, b: String): Double {
        if (a == b) return 1.0
        if (a.isEmpty() || b.isEmpty()) return 0.0
        val dp = IntArray(b.length + 1) { it }
        for (i in 1..a.length) {
            var prev = i - 1
            dp[0] = i
            for (j in 1..b.length) {
                val cur = dp[j]
                val cost = if (a[i - 1] == b[j - 1]) 0 else 1
                dp[j] = minOf(dp[j] + 1, dp[j - 1] + 1, prev + cost)
                prev = cur
            }
        }
        return 1.0 - (dp[b.length].toDouble() / max(a.length, b.length).toDouble())
    }
}
