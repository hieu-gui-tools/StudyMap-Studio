package com.studymap.android.data

import android.content.Context
import com.studymap.android.model.LessonRecord
import com.studymap.android.model.LessonStatus
import com.studymap.android.model.MindmapDocument
import com.studymap.android.model.MindmapNode
import com.studymap.android.model.SourceRefItem
import java.io.File
import java.util.UUID

class LessonRepository(context: Context) {
    private val lessonsDir = File(context.filesDir, "studymap_lessons").apply { mkdirs() }

    fun loadAllLessons(): List<LessonRecord> {
        val files = lessonsDir.listFiles { f -> f.isFile && f.extension == "json" } ?: return emptyList()
        return files.mapNotNull { file ->
            runCatching { JsonMindmapParser.decodeStoredLesson(file.readText(Charsets.UTF_8)) }.getOrNull()
        }.sortedWith(
            compareByDescending<LessonRecord> { it.isFavorite }
                .thenByDescending { it.updatedAtMillis },
        )
    }

    fun saveLesson(record: LessonRecord) {
        lessonsDir.mkdirs()
        val target = File(lessonsDir, "${record.id}.json")
        val tmp = File(lessonsDir, ".${record.id}.${UUID.randomUUID()}.tmp")
        tmp.writeText(JsonMindmapParser.encodeStoredLesson(record), Charsets.UTF_8)
        if (!tmp.renameTo(target)) {
            target.writeText(tmp.readText(Charsets.UTF_8), Charsets.UTF_8)
            tmp.delete()
        }
    }

    fun importLessonsFromJson(
        rawJson: String,
        subject: String,
        sourceFileName: String = "",
    ): Pair<List<LessonRecord>, List<String>> {
        val parsed = JsonMindmapParser.parseImportPayload(rawJson)
        val now = System.currentTimeMillis()
        val userSubject = subject.trim()
        val total = parsed.documents.size
        val created = parsed.documents.mapIndexed { idx, doc ->
            val defaultExpanded = buildSet {
                add(doc.root.id)
                doc.root.children.take(3).forEach { if (it.children.isNotEmpty()) add(it.id) }
            }
            val resolvedSubject = when {
                userSubject.isNotEmpty() && userSubject != "Chưa phân môn" -> userSubject
                doc.subject.isNotBlank() -> doc.subject
                parsed.defaultSubject.isNotBlank() -> parsed.defaultSubject
                else -> "Chưa phân môn"
            }
            val rec = LessonRecord(
                id = UUID.randomUUID().toString().replace("-", ""),
                title = doc.title,
                subject = resolvedSubject,
                description = doc.description,
                status = LessonStatus.NOT_STARTED,
                isFavorite = false,
                themeId = "ocean_blue",
                expandedNodeIds = defaultExpanded,
                sourceFileName = sourceFileName,
                importedAtMillis = now + idx,
                updatedAtMillis = now + (total - idx),
                document = doc,
            )
            saveLesson(rec)
            rec
        }
        return created to parsed.warnings
    }

    fun updateExpandedAndTheme(
        lessonId: String,
        expandedIds: Set<String>,
        themeId: String,
    ): LessonRecord? {
        val cur = loadAllLessons().firstOrNull { it.id == lessonId } ?: return null
        val updated = cur.copy(
            expandedNodeIds = expandedIds,
            themeId = themeId,
            updatedAtMillis = System.currentTimeMillis(),
        )
        saveLesson(updated)
        return updated
    }

    fun updateLessonMeta(
        lessonId: String,
        title: String? = null,
        subject: String? = null,
        status: LessonStatus? = null,
        isFavorite: Boolean? = null,
    ): LessonRecord? {
        val cur = loadAllLessons().firstOrNull { it.id == lessonId } ?: return null
        val newTitle = title?.trim()?.takeIf { it.isNotEmpty() } ?: cur.title
        val updated = cur.copy(
            title = newTitle,
            subject = subject?.trim()?.takeIf { it.isNotEmpty() } ?: cur.subject,
            status = status ?: cur.status,
            isFavorite = isFavorite ?: cur.isFavorite,
            updatedAtMillis = System.currentTimeMillis(),
            document = cur.document.copy(title = newTitle),
        )
        saveLesson(updated)
        return updated
    }

    fun updateNodeNote(lessonId: String, nodeId: String, newNote: String): LessonRecord? {
        val cur = loadAllLessons().firstOrNull { it.id == lessonId } ?: return null
        fun patchNode(n: MindmapNode): MindmapNode =
            if (n.id == nodeId) n.copy(notes = newNote)
            else n.copy(children = n.children.map { patchNode(it) })

        val updated = cur.copy(
            updatedAtMillis = System.currentTimeMillis(),
            document = cur.document.copy(root = patchNode(cur.document.root)),
        )
        saveLesson(updated)
        return updated
    }

    fun deleteLesson(lessonId: String) {
        val file = File(lessonsDir, "$lessonId.json")
        if (file.exists()) file.delete()
    }

    fun seedDemoLessonIfEmpty(): List<LessonRecord> {
        val existing = loadAllLessons()
        if (existing.isNotEmpty()) return existing
        return seedDemoLesson()
    }

    fun seedDemoLesson(): List<LessonRecord> {
        val demoDoc = MindmapDocument(
            schemaVersion = "1.0",
            title = "Sinh lý hô hấp — Cơ chế thông khí phổi",
            description = "Bài học mẫu 4 tầng chuẩn ôn thi Y khoa / Sau đại học",
            root = MindmapNode(
                id = "root",
                title = "Sinh lý hô hấp",
                summary = "Quá trình đưa O2 từ khí quyển đến tế bào và thải CO2 ra ngoài.",
                detail = "Gồm 4 giai đoạn liên hoàn: Thông khí phổi, Trao đổi khí qua màng, Vận chuyển khí trong máu và Điều hòa hô hấp.",
                keywords = listOf("hô hấp", "thông khí", "trao đổi khí"),
                icon = "🫁",
                children = listOf(
                    MindmapNode(
                        id = "b1",
                        title = "1. Thông khí phổi",
                        summary = "Đưa khí ra vào phế nang nhờ chênh lệch áp suất.",
                        detail = "Tuân theo định luật Boyle (P1.V1 = P2.V2). Áp suất âm khoang màng phổi giữ phổi bám sát thành ngực.",
                        keywords = listOf("hít vào", "thở ra", "Boyle"),
                        sourceRefs = listOf(SourceRefItem("Giáo trình Sinh lý học", page = "112")),
                        icon = "📌",
                        children = listOf(
                            MindmapNode(
                                id = "b1_1",
                                title = "Cơ chế hít vào",
                                summary = "Quá trình chủ động do co cơ hoành và cơ liên sườn ngoài.",
                                detail = "Hít vào bình thường: cơ hoành hạ 1.5 cm (chiếm 70% thể tích). Hít vào gắng sức huy động thêm cơ ức đòn chũm, cơ bậc thang.",
                                keywords = listOf("cơ hoành", "chủ động"),
                                children = listOf(
                                    MindmapNode(
                                        id = "b1_1_1",
                                        title = "Cơ hoành",
                                        summary = "Tăng đường kính dọc lồng ngực.",
                                        detail = "Chi phối bởi dây thần kinh hoành (C3–C5).",
                                    ),
                                    MindmapNode(
                                        id = "b1_1_2",
                                        title = "Cơ liên sườn ngoài",
                                        summary = "Nâng xương sườn lên trên và ra ngoài.",
                                    ),
                                ),
                            ),
                            MindmapNode(
                                id = "b1_2",
                                title = "Cơ chế thở ra",
                                summary = "Bình thường là thụ động; gắng sức là chủ động.",
                                detail = "Thở ra gắng sức co cơ thành bụng và cơ liên sườn trong.",
                            ),
                            MindmapNode(
                                id = "b1_3",
                                title = "Áp lực lồng ngực",
                                summary = "Áp suất phế nang & áp suất âm màng phổi (-4 đến -7 mmHg).",
                            ),
                        ),
                    ),
                    MindmapNode(
                        id = "b2",
                        title = "2. Trao đổi khí tại phổi",
                        summary = "Khuếch tán thụ động O2 và CO2 theo gradient phân áp.",
                        detail = "Định luật Fick: V ~ (D × A × ΔP) / d.",
                        icon = "⚙️",
                        children = listOf(
                            MindmapNode(
                                id = "b2_1",
                                title = "Màng phế nang - mao mạch",
                                summary = "6 lớp rất mỏng (~0.5 µm), diện tích ~70 m².",
                            ),
                            MindmapNode(
                                id = "b2_2",
                                title = "Chất hoạt diện Surfactant",
                                summary = "Do tế bào phế nang typ II tiết, giảm sức căng bề mặt.",
                            ),
                        ),
                    ),
                    MindmapNode(
                        id = "b3",
                        title = "3. Vận chuyển khí trong máu",
                        summary = "O2 gắn HbO2 (98.5%); CO2 chủ yếu dạng HCO3- (70%).",
                        icon = "🩸",
                        children = listOf(
                            MindmapNode(
                                id = "b3_1",
                                title = "Đường cong Barcroft",
                                summary = "Lệch phải khi tăng CO2, tăng H+, tăng nhiệt độ, tăng 2,3-DPG.",
                            ),
                            MindmapNode(
                                id = "b3_2",
                                title = "Vận chuyển CO2",
                                summary = "HCO3- (70%), Carbamin (23%), hòa tan (7%).",
                            ),
                        ),
                    ),
                ),
            ),
        )
        val now = System.currentTimeMillis()
        val rec = LessonRecord(
            id = "demo_respiration_01",
            title = demoDoc.title,
            subject = "Sinh lý học",
            description = demoDoc.description,
            status = LessonStatus.STUDYING,
            isFavorite = true,
            themeId = "ocean_blue",
            expandedNodeIds = setOf("root", "b1"),
            sourceFileName = "demo_respiration.json",
            importedAtMillis = now,
            updatedAtMillis = now,
            document = demoDoc,
        )
        saveLesson(rec)
        return loadAllLessons()
    }
}
