package com.studymap.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.Lightbulb
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.studymap.android.learning.BranchClozeSlot
import com.studymap.android.learning.ClozeCheckResult
import com.studymap.android.learning.ClozeSegment
import com.studymap.android.learning.ClozeStyle
import com.studymap.android.learning.MindmapClozeEngine
import com.studymap.android.learning.SlotEval
import com.studymap.android.model.LessonRecord

private data class DepthPalette(
    val bg: Color,
    val border: Color,
    val badgeBg: Color,
    val badgeFg: Color,
)

private fun depthCardPalette(depth: Int, isDark: Boolean): DepthPalette = when (depth) {
    1 -> if (isDark) {
        DepthPalette(Color(0xFF172536), Color(0xFF2B4C73), Color(0xFF1E3A5F), Color(0xFF93C5FD))
    } else {
        DepthPalette(Color(0xFFEFF6FF), Color(0xFF93C5FD), Color(0xFFDBEAFE), Color(0xFF1D4ED8))
    }
    2 -> if (isDark) {
        DepthPalette(Color(0xFF132A24), Color(0xFF275D4E), Color(0xFF164E3F), Color(0xFF6EE7B7))
    } else {
        DepthPalette(Color(0xFFECFDF5), Color(0xFF6EE7B7), Color(0xFFD1FAE5), Color(0xFF047857))
    }
    3 -> if (isDark) {
        DepthPalette(Color(0xFF231C35), Color(0xFF4C3A7A), Color(0xFF352659), Color(0xFFC4B5FD))
    } else {
        DepthPalette(Color(0xFFF5F3FF), Color(0xFFC4B5FD), Color(0xFFEDE9FE), Color(0xFF6D28D9))
    }
    else -> if (isDark) {
        DepthPalette(Color(0xFF2B2114), Color(0xFF6B4C1D), Color(0xFF452E10), Color(0xFFFCD34D))
    } else {
        DepthPalette(Color(0xFFFFFBEB), Color(0xFFFCD34D), Color(0xFFFEF3C7), Color(0xFFB45309))
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ClozePracticeContent(
    lesson: LessonRecord,
    isDarkMode: Boolean,
    modifier: Modifier = Modifier,
) {
    var maxDepth by remember(lesson.id) { mutableStateOf<Int?>(2) }
    var style by remember(lesson.id) { mutableStateOf(ClozeStyle.BALANCED) }
    var showWordBank by remember(lesson.id) { mutableStateOf(true) }
    var lastResult by remember(lesson.id) { mutableStateOf<ClozeCheckResult?>(null) }

    val answersMap = remember(lesson.id) { mutableStateMapOf<String, List<String>>() }
    val hintLevels = remember(lesson.id) { mutableStateMapOf<String, Int>() }
    var activeBlankKey by remember(lesson.id) { mutableStateOf<Pair<String, Int>?>(null) }

    val slots = remember(lesson.id, lesson.document.root, maxDepth, style) {
        MindmapClozeEngine.buildClozeSlots(lesson.document.root, maxDepth = maxDepth, style = style)
    }

    LaunchedEffect(slots) {
        lastResult = null
        activeBlankKey = slots.firstOrNull { it.blanks.isNotEmpty() }?.let { it.nodeId to 0 }
    }

    val wordBankEntries = remember(slots, lesson.document.wordBank, answersMap.toMap()) {
        MindmapClozeEngine.buildWordBankEntries(
            slots = slots,
            extraTerms = lesson.document.wordBank,
            filledAnswers = answersMap.toMap(),
        )
    }
    val remainingTotal = wordBankEntries.sumOf { it.remainingCount }

    val evalByNode = remember(lastResult) {
        lastResult?.evaluations?.associateBy { it.nodeId }.orEmpty()
    }

    fun updateBlank(nodeId: String, blankIdx: Int, newValue: String, blankCount: Int) {
        val current = answersMap[nodeId]?.toMutableList() ?: MutableList(blankCount) { "" }
        while (current.size <= blankIdx) current.add("")
        current[blankIdx] = newValue
        answersMap[nodeId] = current
    }

    fun fillFromWordBank(term: String) {
        val target = activeBlankKey ?: run {
            for (slot in slots) {
                val vals = answersMap[slot.nodeId].orEmpty()
                for (b in slot.blanks) {
                    if (vals.getOrNull(b.index).isNullOrBlank()) {
                        activeBlankKey = slot.nodeId to b.index
                        break
                    }
                }
                if (activeBlankKey != null) break
            }
            activeBlankKey ?: slots.firstOrNull { it.blanks.isNotEmpty() }?.let { it.nodeId to 0 }
        } ?: return

        val (nid, bIdx) = target
        val slot = slots.firstOrNull { it.nodeId == nid } ?: return
        updateBlank(nid, bIdx, term, slot.blanks.size)

        // Advance active blank to next empty blank
        val flatBlanks = slots.flatMap { s -> s.blanks.map { s.nodeId to it.index } }
        val curPos = flatBlanks.indexOf(target)
        val nextEmpty = flatBlanks.drop((curPos + 1).coerceAtLeast(0)).firstOrNull { (id, idx) ->
            answersMap[id]?.getOrNull(idx).isNullOrBlank()
        }
        if (nextEmpty != null) {
            activeBlankKey = nextEmpty
        }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .padding(horizontal = 10.dp, vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        // Compact Depth & Style Filter Strip
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(5.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            val depthOptions = listOf(1 to "C1", 2 to "C2", 3 to "C3", null to "Tất cả")
            depthOptions.forEach { (dVal, label) ->
                ClozeCompactPill(
                    label = label,
                    selected = maxDepth == dVal,
                    onClick = { maxDepth = dVal },
                )
            }
            Spacer(Modifier.width(4.dp))
            ClozeStyle.entries.forEach { st ->
                ClozeCompactPill(
                    label = st.labelVi,
                    selected = style == st,
                    onClick = { style = st },
                )
            }
        }

        // Action Bar
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Button(
                onClick = {
                    lastResult = MindmapClozeEngine.evaluateClozeAnswers(slots, answersMap.toMap())
                },
                enabled = slots.isNotEmpty(),
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp),
            ) {
                Icon(Icons.Default.Check, null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(5.dp))
                Text("Kiểm tra (${slots.size})")
            }

            FilledTonalButton(
                onClick = {
                    val curMax = slots.maxOfOrNull { hintLevels[it.nodeId] ?: 0 } ?: 0
                    val nextLvl = (curMax + 1) % 4
                    slots.forEach { hintLevels[it.nodeId] = nextLvl }
                },
                enabled = slots.isNotEmpty(),
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
            ) {
                Icon(Icons.Default.Lightbulb, null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(4.dp))
                Text("Gợi ý")
            }

            OutlinedButton(
                onClick = {
                    answersMap.clear()
                    hintLevels.clear()
                    lastResult = null
                    activeBlankKey = slots.firstOrNull { it.blanks.isNotEmpty() }?.let { it.nodeId to 0 }
                },
                enabled = slots.isNotEmpty(),
                contentPadding = PaddingValues(horizontal = 10.dp, vertical = 8.dp),
            ) {
                Icon(Icons.Default.Refresh, null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(4.dp))
                Text("Làm lại")
            }
        }

        // Score Summary Banner (after checking)
        lastResult?.let { res ->
            val pct = res.overallScore.toInt()
            Surface(
                shape = RoundedCornerShape(12.dp),
                color = MaterialTheme.colorScheme.secondaryContainer.copy(alpha = 0.7f),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column(modifier = Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            "Kết quả: $pct%",
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.Bold,
                            color = MaterialTheme.colorScheme.onSecondaryContainer,
                        )
                        Text(
                            "✅ ${res.correctCount}  •  🟡 ${res.partialCount}  •  ❌ ${res.wrongCount}",
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.SemiBold,
                            color = MaterialTheme.colorScheme.onSecondaryContainer,
                        )
                    }
                    LinearProgressIndicator(
                        progress = { (res.overallScore / 100.0).toFloat().coerceIn(0f, 1f) },
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(6.dp),
                    )
                }
            }
        }

        // Collapsible Smart Word Bank Card
        if (wordBankEntries.isNotEmpty()) {
            Surface(
                shape = RoundedCornerShape(12.dp),
                color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column(modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable { showWordBank = !showWordBank },
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Text(
                            "📚 Ngân hàng từ ($remainingTotal lượt còn lại)",
                            style = MaterialTheme.typography.labelLarge,
                            fontWeight = FontWeight.SemiBold,
                        )
                        Icon(
                            if (showWordBank) Icons.Default.KeyboardArrowUp else Icons.Default.KeyboardArrowDown,
                            contentDescription = null,
                        )
                    }

                    if (showWordBank) {
                        Spacer(Modifier.height(6.dp))
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                            verticalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            wordBankEntries.forEach { entry ->
                                val enabled = entry.remainingCount > 0
                                val label = if (entry.remainingCount >= 2) {
                                    "${entry.term} (${entry.remainingCount})"
                                } else {
                                    entry.term
                                }
                                Surface(
                                    shape = RoundedCornerShape(16.dp),
                                    color = if (enabled) {
                                        MaterialTheme.colorScheme.primaryContainer
                                    } else {
                                        MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f)
                                    },
                                    border = BorderStroke(
                                        1.dp,
                                        if (enabled) MaterialTheme.colorScheme.primary.copy(alpha = 0.5f)
                                        else MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.4f),
                                    ),
                                    modifier = Modifier.clickable(enabled = enabled) {
                                        fillFromWordBank(entry.term)
                                    },
                                ) {
                                    Text(
                                        text = label,
                                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                                        style = MaterialTheme.typography.labelMedium,
                                        color = if (enabled) {
                                            MaterialTheme.colorScheme.onPrimaryContainer
                                        } else {
                                            MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.45f)
                                        },
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }

        if (slots.isEmpty()) {
            Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Text(
                    "Mindmap này chưa có nhánh con để tạo bài điền ý.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        } else {
            LazyColumn(
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f),
                verticalArrangement = Arrangement.spacedBy(10.dp),
                contentPadding = PaddingValues(bottom = 18.dp),
            ) {
                items(slots, key = { it.nodeId }) { slot ->
                    ClozeBranchCard(
                        slot = slot,
                        isDarkMode = isDarkMode,
                        userAnswers = answersMap[slot.nodeId].orEmpty(),
                        hintLevel = hintLevels[slot.nodeId] ?: 0,
                        eval = evalByNode[slot.nodeId],
                        activeBlankKey = activeBlankKey,
                        allWordBankEntries = wordBankEntries,
                        onBlankFocus = { bIdx -> activeBlankKey = slot.nodeId to bIdx },
                        onBlankChange = { bIdx, value ->
                            updateBlank(slot.nodeId, bIdx, value, slot.blanks.size)
                        },
                        onCycleHint = {
                            val cur = hintLevels[slot.nodeId] ?: 0
                            hintLevels[slot.nodeId] = (cur + 1) % 4
                        },
                    )
                }
            }
        }
    }
}

@Composable
private fun ClozeBranchCard(
    slot: BranchClozeSlot,
    isDarkMode: Boolean,
    userAnswers: List<String>,
    hintLevel: Int,
    eval: SlotEval?,
    activeBlankKey: Pair<String, Int>?,
    allWordBankEntries: List<com.studymap.android.learning.WordBankEntry>,
    onBlankFocus: (Int) -> Unit,
    onBlankChange: (Int, String) -> Unit,
    onCycleHint: () -> Unit,
) {
    val palette = depthCardPalette(slot.depth, isDarkMode)

    Surface(
        shape = RoundedCornerShape(14.dp),
        color = palette.bg,
        border = BorderStroke(1.2.dp, palette.border),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            // Card Header: Depth badge + breadcrumb path + Score/Hint
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Row(
                    modifier = Modifier.weight(1f),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Surface(
                        shape = RoundedCornerShape(8.dp),
                        color = palette.badgeBg,
                    ) {
                        Text(
                            "Cấp ${slot.depth}",
                            modifier = Modifier.padding(horizontal = 7.dp, vertical = 2.dp),
                            style = MaterialTheme.typography.labelSmall,
                            fontWeight = FontWeight.Bold,
                            color = palette.badgeFg,
                        )
                    }
                    Text(
                        slot.pathLabel,
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.SemiBold,
                        color = palette.badgeFg,
                    )
                }

                Row(verticalAlignment = Alignment.CenterVertically) {
                    eval?.let { ev ->
                        val badge = when (ev.status) {
                            "correct" -> "✅ ${ev.scorePercent.toInt()}%"
                            "partial" -> "🟡 ${ev.scorePercent.toInt()}%"
                            else -> "❌ ${ev.scorePercent.toInt()}%"
                        }
                        Text(
                            badge,
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.Bold,
                        )
                    }
                    IconButton(onClick = onCycleHint, modifier = Modifier.size(30.dp)) {
                        Icon(
                            Icons.Default.Lightbulb,
                            contentDescription = "Gợi ý",
                            tint = if (hintLevel > 0) Color(0xFFF59E0B) else MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.size(18.dp),
                        )
                    }
                }
            }

            // Cloze sentence template with live filled indicators
            val sentenceAnnotated = buildAnnotatedString {
                slot.segments.forEach { seg ->
                    when (seg) {
                        is ClozeSegment.PlainText -> append(seg.text)
                        is ClozeSegment.BlankGap -> {
                            val valText = userAnswers.getOrNull(seg.blank.index)?.trim().orEmpty()
                            val display = if (valText.isEmpty()) "[${seg.blank.index + 1}: ______]" else "[${seg.blank.index + 1}: $valText]"
                            withStyle(
                                SpanStyle(
                                    fontWeight = FontWeight.Bold,
                                    color = palette.badgeFg,
                                    background = palette.badgeBg.copy(alpha = 0.7f),
                                ),
                            ) {
                                append(display)
                            }
                        }
                    }
                }
            }
            Text(
                text = sentenceAnnotated,
                style = MaterialTheme.typography.bodyMedium,
                lineHeight = 22.sp,
            )

            // Inputs per blank + inline Word Bank autocomplete strip
            slot.blanks.forEach { blank ->
                val curVal = userAnswers.getOrNull(blank.index).orEmpty()
                val blankEval = eval?.blankEvals?.firstOrNull { it.blankIndex == blank.index }
                val isFocused = activeBlankKey == (slot.nodeId to blank.index)
                val borderColor = when (blankEval?.status) {
                    "correct" -> Color(0xFF16A34A)
                    "partial" -> Color(0xFFD97706)
                    "wrong" -> Color(0xFFDC2626)
                    else -> palette.border
                }

                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    OutlinedTextField(
                        value = curVal,
                        onValueChange = { onBlankChange(blank.index, it) },
                        modifier = Modifier
                            .fillMaxWidth()
                            .onFocusChanged { st ->
                                if (st.isFocused) onBlankFocus(blank.index)
                            },
                        singleLine = true,
                        label = { Text("Ô [${blank.index + 1}] — Điền từ/cụm từ khóa") },
                        supportingText = blankEval?.let { { Text(it.feedback) } },
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = borderColor,
                            unfocusedBorderColor = borderColor.copy(alpha = 0.75f),
                        ),
                    )

                    if (isFocused && curVal.isNotBlank()) {
                        val suggestions = MindmapClozeEngine.filterWordBankSuggestions(
                            allWordBankEntries,
                            curVal,
                            limit = 5,
                        )
                        if (suggestions.isNotEmpty()) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .horizontalScroll(rememberScrollState()),
                                horizontalArrangement = Arrangement.spacedBy(6.dp),
                            ) {
                                suggestions.forEach { sug ->
                                    Surface(
                                        shape = RoundedCornerShape(14.dp),
                                        color = MaterialTheme.colorScheme.secondaryContainer,
                                        modifier = Modifier.clickable { onBlankChange(blank.index, sug.term) },
                                    ) {
                                        val txt = if (sug.remainingCount >= 2) {
                                            "${sug.term} (${sug.remainingCount})"
                                        } else {
                                            sug.term
                                        }
                                        Text(
                                            txt,
                                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                                            style = MaterialTheme.typography.labelMedium,
                                            color = MaterialTheme.colorScheme.onSecondaryContainer,
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // Progressive 3-level Hint display
            if (hintLevel > 0 && slot.blanks.isNotEmpty()) {
                val hintText = when (hintLevel) {
                    1 -> "💡 Gợi ý mức 1 (Chữ đầu): " + slot.blanks.joinToString(" • ") {
                        "[${it.index + 1}] ${it.firstLetterHint}"
                    }
                    2 -> "💡 Gợi ý mức 2 (Mở rộng): " + slot.blanks.joinToString(" • ") {
                        "[${it.index + 1}] ${it.mediumHint}"
                    }
                    else -> "🔓 Đáp án: " + slot.blanks.joinToString(" • ") {
                        "[${it.index + 1}] ${it.answer}"
                    }
                }
                Text(
                    text = hintText,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontWeight = FontWeight.Medium,
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(
                            MaterialTheme.colorScheme.surface.copy(alpha = 0.65f),
                            RoundedCornerShape(8.dp),
                        )
                        .padding(horizontal = 8.dp, vertical = 6.dp),
                )
            }
        }
    }
}

@Composable
private fun ClozeCompactPill(
    label: String,
    selected: Boolean,
    onClick: () -> Unit,
) {
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = if (selected) {
            MaterialTheme.colorScheme.primaryContainer
        } else {
            MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.7f)
        },
        border = BorderStroke(
            1.dp,
            if (selected) MaterialTheme.colorScheme.primary.copy(alpha = 0.65f)
            else MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.75f),
        ),
        modifier = Modifier.clickable(onClick = onClick),
    ) {
        Text(
            text = label,
            maxLines = 1,
            fontSize = 11.5.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
            color = if (selected) {
                MaterialTheme.colorScheme.onPrimaryContainer
            } else {
                MaterialTheme.colorScheme.onSurfaceVariant
            },
            modifier = Modifier.padding(horizontal = 9.dp, vertical = 4.dp),
        )
    }
}
