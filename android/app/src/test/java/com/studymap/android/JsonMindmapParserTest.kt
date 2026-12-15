package com.studymap.android

import com.studymap.android.data.JsonMindmapParser
import com.studymap.android.model.LessonRecord
import com.studymap.android.model.LessonStatus
import com.studymap.android.model.MindmapDocument
import com.studymap.android.model.MindmapNode
import com.studymap.android.model.SourceRefItem
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class JsonMindmapParserTest {

    @Test
    fun parseSchemaV1_withVietnameseCodeFencesAndMixedSourceRefs() {
        val raw = """
            ```json
            {
              "schema_version": "1.0",
              "title": "Sinh lý hô hấp",
              "description": "Đề cương ôn tập cuối kỳ",
              "root": {
                "id": "root",
                "title": "Sinh lý hô hấp",
                "summary": "Quá trình trao đổi khí",
                "detail": "Bao gồm thông khí và khuếch tán.",
                "keywords": ["hô hấp", "thông khí"],
                "source_refs": [
                  "Giáo trình Sinh lý học tr. 42",
                  {"file": "sinh_ly.pdf", "page": 43, "title": "Thông khí phổi"}
                ],
                "children": [
                  {
                    "id": "n1",
                    "title": "Thông khí phổi",
                    "summary": "Hít vào và thở ra",
                    "children": []
                  }
                ]
              }
            }
            ```
        """.trimIndent()

        val result = JsonMindmapParser.parseImportPayload(raw)
        assertEquals(1, result.documents.size)
        val doc = result.documents.first()
        assertEquals("Sinh lý hô hấp", doc.title)
        assertEquals("Đề cương ôn tập cuối kỳ", doc.description)
        assertEquals(2, doc.root.sourceRefs.size)
        assertEquals("Giáo trình Sinh lý học tr. 42", doc.root.sourceRefs[0].title)
        assertEquals("43", doc.root.sourceRefs[1].page)
        assertEquals(1, doc.root.children.size)
        assertEquals("Thông khí phổi", doc.root.children[0].title)
    }

    @Test
    fun parseImportPayload_repairsDuplicateIdsAndHandlesArrays() {
        val raw = """
            [
              {
                "title": "Bài 1",
                "root": {
                  "id": "dup",
                  "title": "Chủ đề 1",
                  "children": [
                    {"id": "dup", "title": "Nhánh A", "children": []},
                    {"id": "", "title": "Nhánh B", "children": []}
                  ]
                }
              },
              {
                "title": "Bài 2",
                "root": {
                  "id": "root2",
                  "title": "Chủ đề 2",
                  "children": []
                }
              }
            ]
        """.trimIndent()

        val result = JsonMindmapParser.parseImportPayload(raw)
        assertEquals(2, result.documents.size)
        val firstRoot = result.documents[0].root
        val ids = listOf(firstRoot.id) + firstRoot.children.map { it.id }
        assertEquals(3, ids.toSet().size)
        assertTrue(ids.all { it.isNotBlank() })
    }

    @Test
    fun serializeToSchemaJson_roundTripsCleanly() {
        val original = MindmapDocument(
            schemaVersion = "1.0",
            title = "Giải phẫu tim",
            description = "Cấu tạo buồng tim",
            root = MindmapNode(
                id = "root",
                title = "Giải phẫu tim",
                summary = "4 buồng tim",
                detail = "Tâm nhĩ và tâm thất",
                keywords = listOf("tim", "van tim"),
                sourceRefs = listOf(SourceRefItem(title = "Giải phẫu học", page = "12", chapter = "Tim")),
                notes = "Chú ý van hai lá",
                children = listOf(
                    MindmapNode(id = "c1", title = "Tâm nhĩ phải"),
                    MindmapNode(id = "c2", title = "Tâm thất trái"),
                ),
            ),
        )

        val json = JsonMindmapParser.serializeToSchemaJson(original)
        val reparsed = JsonMindmapParser.parseImportPayload(json).documents.single()
        assertEquals(original.title, reparsed.title)
        assertEquals(2, reparsed.root.children.size)
        assertEquals("Chú ý van hai lá", reparsed.root.notes)
        assertEquals("Giải phẫu học", reparsed.root.sourceRefs.single().title)
        assertEquals("12", reparsed.root.sourceRefs.single().page)
    }

    @Test
    fun normalizeVietnamese_foldsDiacriticsForSearch() {
        assertEquals("sinh ly ho hap", JsonMindmapParser.normalizeVietnamese("Sinh lý Hô Hấp"))
        assertEquals("de cuong on tap", JsonMindmapParser.normalizeVietnamese("Đề cương ôn tập"))
    }

    @Test
    fun parseOutlineSetBundle_preservesSubjectAndMultipleLessons() {
        val bundle = """
            {
              "schema_version": "1.0",
              "bundle_type": "outline_set",
              "outline_title": "Đề cương ôn tập cuối kỳ",
              "subject": "Sinh lý học",
              "total_questions": 2,
              "mindmap_count": 2,
              "lessons": [
                {
                  "schema_version": "1.0",
                  "title": "Câu 01. Thông khí phổi",
                  "subject": "Sinh lý học",
                  "root": {
                    "id": "r1",
                    "title": "Câu 01. Thông khí phổi",
                    "children": [{"id": "c1", "title": "Hít vào", "children": []}]
                  }
                },
                {
                  "schema_version": "1.0",
                  "title": "Câu 02. Trao đổi khí",
                  "root": {
                    "id": "r2",
                    "title": "Câu 02. Trao đổi khí",
                    "children": []
                  }
                }
              ]
            }
        """.trimIndent()

        val result = JsonMindmapParser.parseImportPayload(bundle)
        assertEquals("Sinh lý học", result.defaultSubject)
        assertEquals("Đề cương ôn tập cuối kỳ", result.defaultOutlineTitle)
        assertEquals(2, result.documents.size)
        assertEquals("Câu 01. Thông khí phổi", result.documents[0].title)
        assertEquals("Sinh lý học", result.documents[0].subject)
        assertEquals("Đề cương ôn tập cuối kỳ", result.documents[0].outlineTitle)
        assertEquals("Sinh lý học", result.documents[1].subject)
        assertEquals("Đề cương ôn tập cuối kỳ", result.documents[1].outlineTitle)

        // Verify stored lesson round-trip preserves subject & outlineTitle
        val doc0 = result.documents[0]
        val rec = LessonRecord(
            id = "id_1",
            title = doc0.title,
            subject = doc0.subject,
            outlineTitle = doc0.outlineTitle,
            description = doc0.description,
            status = LessonStatus.NOT_STARTED,
            isFavorite = false,
            themeId = "ocean_blue",
            expandedNodeIds = setOf(doc0.root.id),
            sourceFileName = "bundle.json",
            importedAtMillis = 100L,
            updatedAtMillis = 200L,
            document = doc0,
        )
        val decoded = JsonMindmapParser.decodeStoredLesson(JsonMindmapParser.encodeStoredLesson(rec))
        assertEquals("Đề cương ôn tập cuối kỳ", decoded.outlineTitle)
        assertEquals("Đề cương ôn tập cuối kỳ", decoded.document.outlineTitle)
        assertEquals("Sinh lý học", decoded.document.subject)
    }

    @Test
    fun parseAndSerialize_preservesFavoriteAndOrderIndex() {
        val raw = """
            {
              "schema_version": "1.0",
              "title": "Câu 05. Điều hòa hô hấp",
              "subject": "Sinh lý học",
              "order_index": 5,
              "is_favorite": true,
              "root": {
                "id": "r5",
                "title": "Câu 05. Điều hòa hô hấp",
                "children": []
              }
            }
        """.trimIndent()
        val parsed = JsonMindmapParser.parseImportPayload(raw).documents.single()
        assertEquals(5, parsed.orderIndex)
        assertTrue(parsed.isFavorite)

        val reSerialized = JsonMindmapParser.serializeToSchemaJson(parsed)
        val roundTripped = JsonMindmapParser.parseImportPayload(reSerialized).documents.single()
        assertEquals(5, roundTripped.orderIndex)
        assertTrue(roundTripped.isFavorite)
    }

    @Test
    fun parseAndStore_preservesWordBankAndProfessorExplanations() {
        val raw = """
            {
              "schema_version": "1.0",
              "title": "Sinh lý hô hấp",
              "subject": "Sinh lý học",
              "word_bank": ["cơ hoành", "áp suất âm", "Cơ hoành"],
              "ai_explanations": {
                "deep_mechanism:all": {
                  "mode": "deep_mechanism",
                  "focus_node_id": "",
                  "focus_title": "Toàn bài",
                  "content_md": "## Cơ chế\nKhông khí đi theo chiều gradient áp suất.",
                  "source": "pasted",
                  "updated_at": "15/12/2026"
                }
              },
              "root": {
                "id": "r1",
                "title": "Sinh lý hô hấp",
                "children": []
              }
            }
        """.trimIndent()

        val doc = JsonMindmapParser.parseImportPayload(raw).documents.single()
        assertEquals(listOf("cơ hoành", "áp suất âm"), doc.wordBank)
        assertEquals(1, doc.explanations.size)
        assertEquals("deep_mechanism", doc.explanations[0].mode)
        assertTrue(doc.explanations[0].contentMd.contains("gradient áp suất"))

        val rec = LessonRecord(
            id = "id_prof",
            title = doc.title,
            subject = "Sinh lý học",
            description = "",
            status = LessonStatus.NOT_STARTED,
            isFavorite = false,
            themeId = "ocean_blue",
            expandedNodeIds = emptySet(),
            sourceFileName = "test.json",
            importedAtMillis = 1L,
            updatedAtMillis = 2L,
            document = doc,
        )
        val decoded = JsonMindmapParser.decodeStoredLesson(JsonMindmapParser.encodeStoredLesson(rec))
        assertEquals(listOf("cơ hoành", "áp suất âm"), decoded.document.wordBank)
        assertEquals(1, decoded.document.explanations.size)
        assertEquals("Toàn bài", decoded.document.explanations[0].focusTitle)
    }
}
