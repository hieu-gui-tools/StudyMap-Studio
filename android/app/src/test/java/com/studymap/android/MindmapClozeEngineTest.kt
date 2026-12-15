package com.studymap.android

import com.studymap.android.learning.ClozeStyle
import com.studymap.android.learning.MindmapClozeEngine
import com.studymap.android.model.MindmapNode
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class MindmapClozeEngineTest {

    private fun sampleTree(): MindmapNode = MindmapNode(
        id = "root",
        title = "Sinh lý hô hấp",
        children = listOf(
            MindmapNode(
                id = "b1",
                title = "Thông khí phổi",
                summary = "Cơ hoành hạ 1.5 cm chiếm 70% thể tích hít vào",
                keywords = listOf("1.5 cm", "70%"),
                children = listOf(
                    MindmapNode(
                        id = "c1",
                        title = "Áp suất khoang màng phổi",
                        summary = "Dao động -4 mmHg đến -7 mmHg",
                        keywords = listOf("áp suất âm"),
                    ),
                ),
            ),
            MindmapNode(
                id = "b2",
                title = "Trao đổi khí",
                summary = "Khuếch tán O2 và CO2 qua màng hô hấp",
                keywords = listOf("O2", "CO2"),
            ),
        ),
    )

    @Test
    fun buildClozeSlots_respectsDepthFilterAndExtractsNumbers() {
        val lvl1 = MindmapClozeEngine.buildClozeSlots(sampleTree(), maxDepth = 1)
        assertEquals(2, lvl1.size)
        assertTrue(lvl1.all { it.depth == 1 })

        val all = MindmapClozeEngine.buildClozeSlots(sampleTree(), maxDepth = null, style = ClozeStyle.DEEP)
        assertEquals(3, all.size)
        assertTrue(all.any { it.blanks.any { b -> "70%" in b.answer || "1.5" in b.answer } })
    }

    @Test
    fun wordBank_tracksRepeatCounts_andFiltersAccentInsensitively() {
        val tree = MindmapNode(
            id = "root",
            title = "Gốc",
            children = listOf(
                MindmapNode(id = "n1", title = "Ý 1", summary = "Cần cơ hoành", keywords = listOf("cơ hoành")),
                MindmapNode(id = "n2", title = "Ý 2", summary = "Co cơ hoành mạnh", keywords = listOf("cơ hoành")),
            ),
        )
        val slots = MindmapClozeEngine.buildClozeSlots(tree, maxDepth = 1, style = ClozeStyle.KEYWORDS)
        val wbInitial = MindmapClozeEngine.buildWordBankEntries(slots, listOf("surfactant"), emptyMap())
        val coHoanh = wbInitial.first { it.term.equals("cơ hoành", ignoreCase = true) }
        assertEquals(2, coHoanh.totalCount)
        assertEquals(2, coHoanh.remainingCount)

        // Accent-insensitive typed fill auto-decrements remaining count
        val filled = mapOf("n1" to listOf("co hoanh"))
        val wbAfterOne = MindmapClozeEngine.buildWordBankEntries(slots, listOf("surfactant"), filled)
        val after = wbAfterOne.first { it.term.equals("cơ hoành", ignoreCase = true) }
        assertEquals(1, after.remainingCount)

        val sug = MindmapClozeEngine.filterWordBankSuggestions(wbAfterOne, "hoanh", limit = 5)
        assertEquals(1, sug.size)
        assertEquals("cơ hoành", sug.first().term)
    }

    @Test
    fun evaluateClozeAnswers_gradesAccentInsensitivelyAndChecksNumbersStrictly() {
        val slots = MindmapClozeEngine.buildClozeSlots(sampleTree(), maxDepth = 1, style = ClozeStyle.KEYWORDS)
        val b1Answers = slots[0].blanks.map { it.answer }
        val b2Wrong = listOf("sai hoàn toàn")

        val res = MindmapClozeEngine.evaluateClozeAnswers(
            slots,
            mapOf(
                "b1" to b1Answers.map { it.replace('ă', 'a') },
                "b2" to b2Wrong,
            ),
        )
        assertEquals(1, res.correctCount)
        assertEquals(1, res.wrongCount)
        assertEquals("correct", res.evaluations[0].status)
        assertEquals("wrong", res.evaluations[1].status)
    }
}
