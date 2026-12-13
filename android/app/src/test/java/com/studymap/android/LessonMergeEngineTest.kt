package com.studymap.android

import com.studymap.android.data.ImportConflictMode
import com.studymap.android.data.JsonMindmapParser
import com.studymap.android.data.LessonMergeEngine
import com.studymap.android.model.LessonRecord
import com.studymap.android.model.LessonStatus
import com.studymap.android.model.MindmapDocument
import com.studymap.android.model.MindmapNode
import com.studymap.android.ui.viewmodel.LessonListFilter
import com.studymap.android.ui.viewmodel.StudyMapUiState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LessonMergeEngineTest {

    private fun makeExistingLesson(
        id: String,
        title: String,
        subject: String,
        summary: String,
        note: String = "",
        status: LessonStatus = LessonStatus.STUDYING,
        isFavorite: Boolean = true,
        outlineTitle: String = "Đề cương Tim - Hô hấp",
    ): LessonRecord {
        val doc = MindmapDocument(
            schemaVersion = "1.0",
            title = title,
            description = "Mô tả",
            subject = subject,
            outlineTitle = outlineTitle,
            root = MindmapNode(
                id = "r_$id",
                title = title,
                summary = summary,
                notes = note,
                children = listOf(
                    MindmapNode(id = "c1_$id", title = "Ý chính 1", summary = summary, notes = note),
                ),
            ),
        )
        return LessonRecord(
            id = id,
            title = title,
            subject = subject,
            outlineTitle = outlineTitle,
            description = "Mô tả",
            status = status,
            isFavorite = isFavorite,
            themeId = "medical_teal",
            expandedNodeIds = setOf("r_$id", "c1_$id"),
            sourceFileName = "existing.json",
            importedAtMillis = 1000L,
            updatedAtMillis = 1000L,
            document = doc,
        )
    }

    @Test
    fun analyzeAndSmartUpdate_detectsConflictAddsNewAndUpdatesChangedPreservingNotes() {
        val existing = listOf(
            makeExistingLesson(
                id = "lesson_1",
                title = "Câu 01. Thông khí phổi",
                subject = "Sinh lý học",
                summary = "Nội dung cũ câu 1",
                note = "Ghi chú cá nhân quý giá",
                status = LessonStatus.MASTERED,
                isFavorite = true,
            ),
            makeExistingLesson(
                id = "lesson_2",
                title = "Câu 02. Trao đổi khí",
                subject = "Sinh lý học",
                summary = "Nội dung giữ nguyên",
                status = LessonStatus.STUDYING,
            ),
        )

        val incomingJson = """
            {
              "schema_version": "1.0",
              "bundle_type": "outline_set",
              "outline_title": "Đề cương Tim - Hô hấp",
              "subject": "sinh ly hoc",
              "lessons": [
                {
                  "schema_version": "1.0",
                  "title": "Câu 01. Thông khí phổi",
                  "description": "Mô tả",
                  "root": {
                    "id": "r_lesson_1",
                    "title": "Câu 01. Thông khí phổi",
                    "summary": "Nội dung MỚI ĐÃ CẬP NHẬT",
                    "children": [
                      {"id": "c1_lesson_1", "title": "Ý chính 1", "summary": "Nội dung MỚI ĐÃ CẬP NHẬT", "children": []}
                    ]
                  }
                },
                {
                  "schema_version": "1.0",
                  "title": "Câu 02. Trao đổi khí",
                  "description": "Mô tả",
                  "root": {
                    "id": "r_lesson_2",
                    "title": "Câu 02. Trao đổi khí",
                    "summary": "Nội dung giữ nguyên",
                    "children": [
                      {"id": "c1_lesson_2", "title": "Ý chính 1", "summary": "Nội dung giữ nguyên", "children": []}
                    ]
                  }
                },
                {
                  "schema_version": "1.0",
                  "title": "Câu 03. Vận chuyển oxy",
                  "description": "Mô tả",
                  "root": {
                    "id": "r_lesson_3",
                    "title": "Câu 03. Vận chuyển oxy",
                    "summary": "Gắn với Hemoglobin",
                    "children": []
                  }
                }
              ]
            }
        """.trimIndent()

        val parsed = JsonMindmapParser.parseImportPayload(incomingJson)
        val analysis = LessonMergeEngine.analyze(existing, parsed)

        assertTrue(analysis.hasSubjectConflict)
        assertEquals("Sinh lý học", analysis.resolvedSubject)
        assertEquals(2, analysis.existingCount)
        assertEquals(1, analysis.newCount)
        assertEquals(1, analysis.updatedCount)
        assertEquals(1, analysis.unchangedCount)

        val mergeResult = LessonMergeEngine.planMerge(
            existingLessons = existing,
            parsed = parsed,
            mode = ImportConflictMode.SMART_UPDATE,
            nowMillis = 5000L,
        )

        assertTrue(mergeResult.toDeleteIds.isEmpty())
        assertEquals(1, mergeResult.addedCount)
        assertEquals(1, mergeResult.updatedCount)
        assertEquals(1, mergeResult.unchangedCount)
        // Only changed (lesson_1) and new (Câu 03) should be written; unchanged Câu 02 skipped
        assertEquals(2, mergeResult.toSave.size)

        val updatedLesson1 = mergeResult.toSave.first { it.id == "lesson_1" }
        assertEquals(LessonStatus.MASTERED, updatedLesson1.status)
        assertTrue(updatedLesson1.isFavorite)
        assertEquals("medical_teal", updatedLesson1.themeId)
        assertEquals("Nội dung MỚI ĐÃ CẬP NHẬT", updatedLesson1.document.root.summary)
        assertEquals("Ghi chú cá nhân quý giá", updatedLesson1.document.root.notes)
        assertEquals("Ghi chú cá nhân quý giá", updatedLesson1.document.root.children.single().notes)
        assertEquals("Đề cương Tim - Hô hấp", updatedLesson1.outlineTitle)
        val addedLesson3 = mergeResult.toSave.first { it.title == "Câu 03. Vận chuyển oxy" }
        assertEquals("Đề cương Tim - Hô hấp", addedLesson3.outlineTitle)
    }

    @Test
    fun replaceSubjectMode_deletesOnlyMatchedSubjectAndKeepsOthersUntouched() {
        val existing = listOf(
            makeExistingLesson("sl_1", "Câu 01 cũ", "Sinh lý học", "Cũ 1"),
            makeExistingLesson("sl_2", "Câu 02 cũ", "Sinh lý học", "Cũ 2"),
            makeExistingLesson("gp_1", "Giải phẫu tim", "Giải phẫu học", "Không được xóa"),
        )

        val incomingJson = """
            {
              "schema_version": "1.0",
              "subject": "Sinh lý học",
              "lessons": [
                {
                  "title": "Câu 01 mới",
                  "root": {"id": "nr1", "title": "Câu 01 mới", "children": []}
                },
                {
                  "title": "Câu 02 mới",
                  "root": {"id": "nr2", "title": "Câu 02 mới", "children": []}
                }
              ]
            }
        """.trimIndent()

        val parsed = JsonMindmapParser.parseImportPayload(incomingJson)
        val mergeResult = LessonMergeEngine.planMerge(
            existingLessons = existing,
            parsed = parsed,
            mode = ImportConflictMode.REPLACE_SUBJECT,
            nowMillis = 9000L,
        )

        assertEquals(listOf("sl_1", "sl_2"), mergeResult.toDeleteIds)
        assertEquals(2, mergeResult.removedCount)
        assertEquals(2, mergeResult.addedCount)
        assertEquals(2, mergeResult.toSave.size)
        assertEquals("Câu 01 mới", mergeResult.toSave[0].title)
        assertTrue(mergeResult.toSave[0].updatedAtMillis > mergeResult.toSave[1].updatedAtMillis)
        assertNull(mergeResult.toDeleteIds.firstOrNull { it == "gp_1" })
    }

    @Test
    fun naturalOrderComparator_sortsCau1To20EvenWhenCau4UpdatedOrFavorited() {
        val l10 = makeExistingLesson("id10", "Câu 10. Điều hòa", "Sinh lý", "s10", isFavorite = false)
            .copy(orderIndex = 10, updatedAtMillis = 100L)
        val l4 = makeExistingLesson("id4", "Câu 04. Vận chuyển CO2", "Sinh lý", "s4", isFavorite = true)
            .copy(orderIndex = 4, updatedAtMillis = 999999L)
        val l1 = makeExistingLesson("id1", "Câu 01. Thông khí", "Sinh lý", "s1", isFavorite = false)
            .copy(orderIndex = 1, updatedAtMillis = 50L)
        val l2 = makeExistingLesson("id2", "Câu 2. Trao đổi khí", "Sinh lý", "s2", isFavorite = false)
            .copy(orderIndex = 2, updatedAtMillis = 60L)
        val l20 = makeExistingLesson("id20", "Câu 20. Hô hấp tế bào", "Sinh lý", "s20", isFavorite = true)
            .copy(orderIndex = 20, updatedAtMillis = 888888L)

        val sorted = listOf(l10, l4, l1, l20, l2).sortedWith(LessonMergeEngine.naturalOrderComparator)
        assertEquals(listOf("id1", "id2", "id4", "id10", "id20"), sorted.map { it.id })
    }

    @Test
    fun recentAndStarredSorting_worksIndependentlyOfNaturalListOrder() {
        val a = makeExistingLesson("a", "Câu 01. A", "Sinh lý", "A", isFavorite = false)
            .copy(orderIndex = 1, lastViewedAtMillis = 1000L)
        val b = makeExistingLesson("b", "Câu 04. B", "Sinh lý", "B", isFavorite = true)
            .copy(orderIndex = 4, lastViewedAtMillis = 5000L)
        val c = makeExistingLesson("c", "Câu 02. C", "Sinh lý", "C", isFavorite = true)
            .copy(orderIndex = 2, lastViewedAtMillis = 0L)

        val recentList = listOf(a, b, c)
            .filter { it.lastViewedAtMillis > 0L }
            .sortedByDescending { it.lastViewedAtMillis }
        assertEquals(listOf("b", "a"), recentList.map { it.id })

        val starredList = listOf(a, b, c)
            .filter { it.isFavorite }
            .sortedWith(LessonMergeEngine.naturalOrderComparator)
        assertEquals(listOf("c", "b"), starredList.map { it.id })
    }

    @Test
    fun recentFilterOpensInsideAllPlaylist_andWrapAroundNavigatesCircularly() {
        val l1 = makeExistingLesson("q1", "Câu 01. A", "Sinh lý", "A", isFavorite = false)
            .copy(orderIndex = 1, lastViewedAtMillis = 0L)
        val l2 = makeExistingLesson("q2", "Câu 02. B", "Sinh lý", "B", isFavorite = true)
            .copy(orderIndex = 2, lastViewedAtMillis = 5000L)
        val l3 = makeExistingLesson("q3", "Câu 03. C", "Sinh lý", "C", isFavorite = false)
            .copy(orderIndex = 3, lastViewedAtMillis = 2000L)

        val recentState = StudyMapUiState(
            lessons = listOf(l3, l1, l2),
            listFilter = LessonListFilter.RECENT,
            activeLessonId = "q2",
            activePlaylistIds = emptyList(),
        )
        // Recent list itself shows only recently viewed items
        assertEquals(listOf("q2", "q3"), recentState.filteredLessons.map { it.id })
        // Clicking an item in Recent resolves its playlist inside the full "All" natural-order list
        val resolvedFromRecent = recentState.resolvePlaylistForOpen("q2")
        assertEquals(listOf("q1", "q2", "q3"), resolvedFromRecent)

        // Wrap-around on last item keeps Previous/Next enabled and marks isLastLessonInPlaylist
        val atLast = recentState.copy(activeLessonId = "q3", activePlaylistIds = resolvedFromRecent)
        assertTrue(atLast.isLastLessonInPlaylist)
        assertTrue(atLast.hasNextLesson)
        assertTrue(atLast.hasPreviousLesson)
        assertEquals(0, Math.floorMod(atLast.activePlaylistIndex + 1, atLast.activePlaylistSize))

        val atFirst = atLast.copy(activeLessonId = "q1")
        assertTrue(atFirst.hasPreviousLesson)
        assertEquals(2, Math.floorMod(atFirst.activePlaylistIndex - 1, atFirst.activePlaylistSize))
    }

    @Test
    fun newlyImportedMindmapDefaultsToLevel1ExpansionOnly() {
        val deepJson = """
            {
              "schema_version": "1.0",
              "title": "Câu 01. Thử nghiệm cấp 1",
              "subject": "Sinh lý học",
              "root": {
                "id": "r1",
                "title": "Câu 01. Thử nghiệm cấp 1",
                "children": [
                  {
                    "id": "c1",
                    "title": "Nhánh 1",
                    "children": [{"id": "g1", "title": "Cháu 1", "children": []}]
                  }
                ]
              }
            }
        """.trimIndent()
        val parsed = JsonMindmapParser.parseImportPayload(deepJson)
        val merged = LessonMergeEngine.planMerge(emptyList(), parsed)
        assertEquals(setOf("r1"), merged.toSave.single().expandedNodeIds)
    }
}
