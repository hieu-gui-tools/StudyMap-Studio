package com.studymap.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.studymap.android.learning.ProfessorMarkdownFormatter
import com.studymap.android.learning.ProfessorMdBlock
import com.studymap.android.model.ProfessorExplanationItem

@Composable
fun ProfessorExplanationContent(
    explanations: List<ProfessorExplanationItem>,
    isDarkMode: Boolean,
    modifier: Modifier = Modifier,
) {
    if (explanations.isEmpty()) {
        Box(modifier = modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            Text(
                "Chưa có bài giảng Giáo sư AI cho bài học này.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        return
    }

    var selectedIdx by remember(explanations) { mutableIntStateOf(0) }
    LaunchedEffect(explanations) {
        if (selectedIdx >= explanations.size) selectedIdx = 0
    }

    val active = explanations.getOrElse(selectedIdx) { explanations.first() }
    val blocks = remember(active.key, active.contentMd) {
        ProfessorMarkdownFormatter.parseProfessorMarkdown(active.contentMd)
    }

    val h1Color = if (isDarkMode) Color(0xFF89B4FA) else Color(0xFF1D4ED8)
    val h2Color = if (isDarkMode) Color(0xFFA6E3A1) else Color(0xFF0F766E)
    val h3Color = if (isDarkMode) Color(0xFFCBA6F7) else Color(0xFF4338CA)
    val quoteBg = if (isDarkMode) Color(0xFF1F2433) else Color(0xFFF0F9FF)
    val quoteAccent = if (isDarkMode) Color(0xFF60A5FA) else Color(0xFF0284C7)
    val codeBg = if (isDarkMode) Color(0xFF1E222E) else Color(0xFFE2E8F0)
    val codeFg = if (isDarkMode) Color(0xFFF9E2AF) else Color(0xFF0F172A)
    val boldColor = if (isDarkMode) Color(0xFFF9E2AF) else Color(0xFF0F172A)
    val emColor = if (isDarkMode) Color(0xFFCBA6F7) else Color(0xFF4338CA)

    Column(
        modifier = modifier
            .fillMaxSize()
            .padding(horizontal = 12.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        if (explanations.size > 1) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                explanations.forEachIndexed { idx, item ->
                    val modeShort = ProfessorMarkdownFormatter.professorModeLabel(item.mode)
                    val label = if (item.focusTitle.isNotBlank()) {
                        "$modeShort • ${item.focusTitle}"
                    } else {
                        modeShort
                    }
                    FilterChip(
                        selected = idx == selectedIdx,
                        onClick = { selectedIdx = idx },
                        label = { Text(label, maxLines = 1) },
                    )
                }
            }
        }

        // Metadata Header Card (Read-only display)
        Surface(
            shape = RoundedCornerShape(12.dp),
            color = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.45f),
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.35f)),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(
                modifier = Modifier.padding(horizontal = 12.dp, vertical = 9.dp),
                verticalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                Text(
                    ProfessorMarkdownFormatter.professorModeLabel(active.mode),
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.Bold,
                    color = MaterialTheme.colorScheme.primary,
                )
                val metaParts = buildList {
                    if (active.focusTitle.isNotBlank()) add("Trọng tâm: ${active.focusTitle}")
                    if (active.updatedAt.isNotBlank()) add(active.updatedAt)
                }
                if (metaParts.isNotEmpty()) {
                    Text(
                        metaParts.joinToString("  •  "),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }

        // Read-only lecture body
        LazyColumn(
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f),
            verticalArrangement = Arrangement.spacedBy(8.dp),
            contentPadding = PaddingValues(bottom = 24.dp),
        ) {
            items(blocks) { block ->
                when (block) {
                    is ProfessorMdBlock.Heading -> {
                        when (block.level) {
                            1 -> Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text(
                                    renderInlineStyled(block.text, boldColor, emColor, codeBg, codeFg),
                                    style = MaterialTheme.typography.titleLarge,
                                    fontWeight = FontWeight.Bold,
                                    color = h1Color,
                                )
                                HorizontalDivider(color = h1Color.copy(alpha = 0.35f))
                            }
                            2 -> Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(IntrinsicSize.Min)
                                    .padding(top = 4.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Box(
                                    modifier = Modifier
                                        .width(4.dp)
                                        .fillMaxHeight()
                                        .background(h2Color, RoundedCornerShape(2.dp)),
                                )
                                Spacer(Modifier.width(8.dp))
                                Text(
                                    renderInlineStyled(block.text, boldColor, emColor, codeBg, codeFg),
                                    style = MaterialTheme.typography.titleMedium,
                                    fontWeight = FontWeight.Bold,
                                    color = h2Color,
                                )
                            }
                            else -> Text(
                                renderInlineStyled(block.text, boldColor, emColor, codeBg, codeFg),
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.Bold,
                                color = h3Color,
                            )
                        }
                    }

                    is ProfessorMdBlock.Blockquote -> {
                        Surface(
                            shape = RoundedCornerShape(10.dp),
                            color = quoteBg,
                            border = BorderStroke(1.dp, quoteAccent.copy(alpha = 0.45f)),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Row(modifier = Modifier.height(IntrinsicSize.Min)) {
                                Box(
                                    modifier = Modifier
                                        .width(4.dp)
                                        .fillMaxHeight()
                                        .background(quoteAccent),
                                )
                                Text(
                                    renderInlineStyled(block.text, boldColor, emColor, codeBg, codeFg),
                                    modifier = Modifier.padding(10.dp),
                                    style = MaterialTheme.typography.bodyMedium,
                                    lineHeight = 22.sp,
                                )
                            }
                        }
                    }

                    is ProfessorMdBlock.Bullet -> {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(start = 4.dp),
                            verticalAlignment = Alignment.Top,
                        ) {
                            Text(
                                "•",
                                modifier = Modifier.padding(end = 8.dp),
                                style = MaterialTheme.typography.bodyMedium,
                                fontWeight = FontWeight.Bold,
                                color = h2Color,
                            )
                            Text(
                                renderInlineStyled(block.text, boldColor, emColor, codeBg, codeFg),
                                style = MaterialTheme.typography.bodyMedium,
                                lineHeight = 22.sp,
                                modifier = Modifier.weight(1f),
                            )
                        }
                    }

                    is ProfessorMdBlock.Numbered -> {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(start = 4.dp),
                            verticalAlignment = Alignment.Top,
                        ) {
                            Text(
                                "${block.number}.",
                                modifier = Modifier.padding(end = 8.dp),
                                style = MaterialTheme.typography.bodyMedium,
                                fontWeight = FontWeight.Bold,
                                color = h1Color,
                            )
                            Text(
                                renderInlineStyled(block.text, boldColor, emColor, codeBg, codeFg),
                                style = MaterialTheme.typography.bodyMedium,
                                lineHeight = 22.sp,
                                modifier = Modifier.weight(1f),
                            )
                        }
                    }

                    is ProfessorMdBlock.Table -> {
                        Surface(
                            shape = RoundedCornerShape(10.dp),
                            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Column(
                                modifier = Modifier
                                    .horizontalScroll(rememberScrollState())
                                    .padding(4.dp),
                            ) {
                                Row(
                                    modifier = Modifier.background(MaterialTheme.colorScheme.surfaceVariant),
                                ) {
                                    block.headers.forEach { h ->
                                        Text(
                                            renderInlineStyled(h, boldColor, emColor, codeBg, codeFg),
                                            modifier = Modifier
                                                .width(148.dp)
                                                .padding(8.dp),
                                            style = MaterialTheme.typography.labelLarge,
                                            fontWeight = FontWeight.Bold,
                                        )
                                    }
                                }
                                block.rows.forEachIndexed { rIdx, row ->
                                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                                    Row(
                                        modifier = Modifier.background(
                                            if (rIdx % 2 == 1) {
                                                MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.32f)
                                            } else {
                                                Color.Transparent
                                            },
                                        ),
                                    ) {
                                        for (cIdx in block.headers.indices) {
                                            val cell = row.getOrNull(cIdx).orEmpty()
                                            Text(
                                                renderInlineStyled(cell, boldColor, emColor, codeBg, codeFg),
                                                modifier = Modifier
                                                    .width(148.dp)
                                                    .padding(8.dp),
                                                style = MaterialTheme.typography.bodySmall,
                                                lineHeight = 19.sp,
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    }

                    is ProfessorMdBlock.CodeBlock -> {
                        Surface(
                            shape = RoundedCornerShape(8.dp),
                            color = codeBg,
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Text(
                                block.code,
                                modifier = Modifier
                                    .horizontalScroll(rememberScrollState())
                                    .padding(10.dp),
                                fontFamily = FontFamily.Monospace,
                                fontSize = 12.sp,
                                color = codeFg,
                            )
                        }
                    }

                    ProfessorMdBlock.Divider -> {
                        HorizontalDivider(
                            modifier = Modifier.padding(vertical = 4.dp),
                            color = MaterialTheme.colorScheme.outlineVariant,
                        )
                    }

                    is ProfessorMdBlock.Paragraph -> {
                        Text(
                            renderInlineStyled(block.text, boldColor, emColor, codeBg, codeFg),
                            style = MaterialTheme.typography.bodyMedium,
                            lineHeight = 23.sp,
                        )
                    }
                }
            }
        }
    }
}

private val inlineTokenRegex = Regex("""(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)""")

private fun renderInlineStyled(
    text: String,
    boldColor: Color,
    emColor: Color,
    codeBg: Color,
    codeFg: Color,
): AnnotatedString = buildAnnotatedString {
    var cursor = 0
    for (m in inlineTokenRegex.findAll(text)) {
        if (m.range.first > cursor) {
            append(text.substring(cursor, m.range.first))
        }
        val tok = m.value
        when {
            tok.startsWith("`") && tok.endsWith("`") && tok.length >= 2 -> {
                withStyle(
                    SpanStyle(
                        fontFamily = FontFamily.Monospace,
                        background = codeBg,
                        color = codeFg,
                    ),
                ) {
                    append(tok.substring(1, tok.length - 1))
                }
            }
            tok.startsWith("**") && tok.endsWith("**") && tok.length >= 4 -> {
                withStyle(SpanStyle(fontWeight = FontWeight.Bold, color = boldColor)) {
                    append(tok.substring(2, tok.length - 2))
                }
            }
            tok.startsWith("*") && tok.endsWith("*") && tok.length >= 2 -> {
                withStyle(SpanStyle(fontStyle = FontStyle.Italic, color = emColor)) {
                    append(tok.substring(1, tok.length - 1))
                }
            }
            else -> append(tok)
        }
        cursor = m.range.last + 1
    }
    if (cursor < text.length) {
        append(text.substring(cursor))
    }
}
