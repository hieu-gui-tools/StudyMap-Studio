package com.studymap.android

import com.studymap.android.learning.ProfessorMarkdownFormatter
import com.studymap.android.learning.ProfessorMdBlock
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ProfessorMarkdownFormatterTest {

    @Test
    fun convertLatexToUnicode_rendersArrowsSubscriptsCurrencyAndPreservesCode() {
        val input =
            "Mạch: \$\\rightarrow\$ Thân bài 1 (Phạm vi - 3đ) \$\\rightarrow\$ T; " +
                "\$CO_2 + H_2O \\rightleftharpoons H^+ + HCO_3^-\$ ; " +
                "giá \$100 và \$200; code `\$\\rightarrow\$`"
        val out = ProfessorMarkdownFormatter.convertLatexToUnicode(input)

        assertTrue(out.contains("→ Thân bài 1 (Phạm vi - 3đ) → T"))
        assertTrue(out.contains("CO₂ + H₂O ⇌ H⁺ + HCO₃⁻"))
        assertTrue(out.contains("giá $100 và $200"))
        assertTrue(out.contains("`\$\\rightarrow\$`"))
    }

    @Test
    fun parseProfessorMarkdown_extractsHeadingsQuotesTablesAndLists() {
        val md = """
            # Bản chất gốc
            > **Quy tắc:** $\Delta P \ge 2$

            | Khâu | Cơ chế |
            |---|---|
            | Hít vào | Cơ hoành hạ $\rightarrow$ V tăng |

            1. Bước đầu tiên
            - Ghi chú thêm
            ```text
            P1 * V1 = P2 * V2
            ```
        """.trimIndent()

        val blocks = ProfessorMarkdownFormatter.parseProfessorMarkdown(md)
        assertTrue(blocks.any { it is ProfessorMdBlock.Heading && it.level == 1 && it.text == "Bản chất gốc" })
        val quote = blocks.filterIsInstance<ProfessorMdBlock.Blockquote>().single()
        assertTrue(quote.text.contains("Δ") && quote.text.contains("P ≥ 2"))
        val table = blocks.filterIsInstance<ProfessorMdBlock.Table>().single()
        assertEquals(listOf("Khâu", "Cơ chế"), table.headers)
        assertTrue(table.rows[0][1].contains("→"))
        assertTrue(blocks.any { it is ProfessorMdBlock.Numbered && it.number == "1" })
        assertTrue(blocks.any { it is ProfessorMdBlock.Bullet && it.text == "Ghi chú thêm" })
        assertTrue(blocks.any { it is ProfessorMdBlock.CodeBlock && it.code.contains("P1 * V1") })
    }
}
