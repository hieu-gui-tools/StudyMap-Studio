package com.studymap.android.data

import android.content.Context
import com.studymap.android.model.LessonRecord
import com.studymap.android.model.LessonStatus
import com.studymap.android.model.MindmapDocument
import com.studymap.android.model.MindmapNode
import com.studymap.android.model.ProfessorExplanationItem
import com.studymap.android.model.SourceRefItem
import java.io.File
import java.util.UUID

class LessonRepository(context: Context) {
    private val lessonsDir = File(context.filesDir, "studymap_lessons").apply { mkdirs() }
    private val prefs = context.getSharedPreferences("studymap_prefs", Context.MODE_PRIVATE)

    companion object {
        private const val KEY_HIDDEN_SUBJECTS = "hidden_subjects"
        private const val KEY_GLOBAL_THEME_ID = "global_theme_id"
        private const val KEY_DARK_MODE = "app_dark_mode"
    }

    fun loadDarkMode(): Boolean = prefs.getBoolean(KEY_DARK_MODE, false)

    fun saveDarkMode(darkMode: Boolean) {
        prefs.edit().putBoolean(KEY_DARK_MODE, darkMode).apply()
    }

    fun loadGlobalThemeId(): String =
        prefs.getString(KEY_GLOBAL_THEME_ID, "ocean_blue")?.takeIf { it.isNotBlank() } ?: "ocean_blue"

    fun saveGlobalThemeId(themeId: String) {
        prefs.edit().putString(KEY_GLOBAL_THEME_ID, themeId).apply()
    }

    fun loadHiddenSubjects(): Set<String> {
        val raw = prefs.getStringSet(KEY_HIDDEN_SUBJECTS, emptySet()).orEmpty()
        return raw.map { LessonMergeEngine.normalizeSubjectKey(it) }.filter { it.isNotEmpty() }.toSet()
    }

    fun setSubjectHidden(subject: String, hidden: Boolean): Set<String> {
        val key = LessonMergeEngine.normalizeSubjectKey(subject)
        val current = loadHiddenSubjects().toMutableSet()
        if (key.isNotEmpty()) {
            if (hidden) current.add(key) else current.remove(key)
        }
        prefs.edit().putStringSet(KEY_HIDDEN_SUBJECTS, current).apply()
        return current
    }

    fun deleteSubjectLessons(subject: String): Int {
        val targetKey = LessonMergeEngine.normalizeSubjectKey(subject)
        val matching = loadAllLessons().filter {
            LessonMergeEngine.normalizeSubjectKey(it.subject) == targetKey
        }
        matching.forEach { deleteLesson(it.id) }
        setSubjectHidden(subject, false)
        return matching.size
    }

    fun loadAllLessons(): List<LessonRecord> {
        val files = lessonsDir.listFiles { f -> f.isFile && f.extension == "json" } ?: return emptyList()
        return files.mapNotNull { file ->
            runCatching { JsonMindmapParser.decodeStoredLesson(file.readText(Charsets.UTF_8)) }.getOrNull()
        }.sortedWith(LessonMergeEngine.naturalOrderComparator)
    }

    fun markLessonViewed(lessonId: String, viewedAtMillis: Long = System.currentTimeMillis()): LessonRecord? {
        val cur = loadAllLessons().firstOrNull { it.id == lessonId } ?: return null
        val updated = cur.copy(lastViewedAtMillis = viewedAtMillis)
        saveLesson(updated)
        return updated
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

    fun analyzeImport(
        rawJson: String,
        explicitSubject: String? = null,
        fallbackSubject: String = "",
    ): Pair<ParseImportResult, SubjectImportAnalysis> {
        val parsed = JsonMindmapParser.parseImportPayload(rawJson)
        val analysis = LessonMergeEngine.analyze(
            existingLessons = loadAllLessons(),
            parsed = parsed,
            explicitSubject = explicitSubject,
            fallbackSubject = fallbackSubject,
        )
        return parsed to analysis
    }

    fun importLessonsWithMode(
        rawJson: String,
        explicitSubject: String? = null,
        fallbackSubject: String = "",
        sourceFileName: String = "",
        mode: ImportConflictMode = ImportConflictMode.SMART_UPDATE,
    ): Pair<MergeExecutionResult, List<String>> {
        val parsed = JsonMindmapParser.parseImportPayload(rawJson)
        val result = LessonMergeEngine.planMerge(
            existingLessons = loadAllLessons(),
            parsed = parsed,
            explicitSubject = explicitSubject,
            fallbackSubject = fallbackSubject,
            sourceFileName = sourceFileName,
            mode = mode,
        )
        result.toDeleteIds.forEach { deleteLesson(it) }
        result.toSave.forEach { saveLesson(it) }
        if (result.resolvedSubject.isNotBlank()) {
            setSubjectHidden(result.resolvedSubject, false)
        }
        return result to parsed.warnings
    }

    fun importLessonsFromJson(
        rawJson: String,
        subject: String,
        sourceFileName: String = "",
    ): Pair<List<LessonRecord>, List<String>> {
        val (mergeRes, warnings) = importLessonsWithMode(
            rawJson = rawJson,
            explicitSubject = subject,
            sourceFileName = sourceFileName,
            mode = ImportConflictMode.SMART_UPDATE,
        )
        return mergeRes.toSave to warnings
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
        outlineTitle: String? = null,
        status: LessonStatus? = null,
        isFavorite: Boolean? = null,
    ): LessonRecord? {
        val cur = loadAllLessons().firstOrNull { it.id == lessonId } ?: return null
        val newTitle = title?.trim()?.takeIf { it.isNotEmpty() } ?: cur.title
        val newSubj = subject?.trim()?.takeIf { it.isNotEmpty() } ?: cur.subject
        val newOutline = outlineTitle?.trim() ?: cur.outlineTitle
        val updated = cur.copy(
            title = newTitle,
            subject = newSubj,
            outlineTitle = newOutline,
            status = status ?: cur.status,
            isFavorite = isFavorite ?: cur.isFavorite,
            updatedAtMillis = System.currentTimeMillis(),
            document = cur.document.copy(
                title = newTitle,
                subject = newSubj,
                outlineTitle = newOutline,
                isFavorite = isFavorite ?: cur.isFavorite,
            ),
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
            subject = "Sinh lý học",
            outlineTitle = "Đề cương ôn tập cuối kỳ — Sinh lý hô hấp",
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
            explanations = listOf(
                ProfessorExplanationItem(
                    key = "deep_mechanism:all",
                    mode = "deep_mechanism",
                    focusNodeId = "",
                    focusTitle = "Sinh lý hô hấp — Toàn bài",
                    contentMd = listOf(
                        "# Bản chất gốc của Sinh lý hô hấp",
                        "",
                        "> **Quy luật xuyên suốt:** Mọi bước của hô hấp đều vận hành theo **bậc thang áp suất** (" + "$" + "P_1 \\rightarrow P_2$ hoặc $\\Delta P$) để giải bài toán: *đưa $" + "O_2$ vào tế bào và thải $" + "CO_2$ ra ngoài với năng lượng tối thiểu*.",
                        "",
                        "## 1. Thông khí phổi tuân theo Định luật Boyle ($" + "P \\cdot V = \\text{hằng số}$)",
                        "- Khi cơ hoành hạ xuống ($1.5\\text{ cm}$ chiếm $70\\%$ thể tích) và cơ liên sườn ngoài nâng sườn lên → thể tích lồng ngực tăng → áp suất phế nang giảm thấp hơn khí quyển → khí tự tràn vào phổi.",
                        "- **Mẹo không học vẹt:** Hít vào bình thường *tốn công* (co cơ chủ động); thở ra bình thường chỉ cần thả lỏng (thụ động nhờ lực đàn hồi phổi).",
                        "",
                        "## 2. Trao đổi khí qua màng tuân theo Định luật Fick",
                        "- Khí chỉ khuếch tán thụ động từ nơi phân áp cao sang nơi phân áp thấp ($" + "O_2$: phế nang $\\rightarrow$ máu; $" + "CO_2$: máu $\\rightarrow$ phế nang).",
                        "- Surfactant giảm sức căng bề mặt để các phế nang nhỏ không bị xẹp.",
                        "",
                        "## 3. Vận chuyển khí trong máu ($" + "O_2$ & $" + "CO_2$)",
                        "| Khí | Dạng vận chuyển chính | Tỷ lệ | Cơ chế suy luận |",
                        "|---|---|---|---|",
                        "| $" + "O_2$ | Gắn Hemoglobin ($" + "HbO_2$) | $98.5\\%$ | Đường cong Barcroft lệch phải khi mô hoạt động mạnh ($\\uparrow CO_2$, $\\uparrow H^+$, $\\uparrow t^\\circ$) |",
                        "| $" + "CO_2$ | Ion bicarbonat ($" + "HCO_3^-$) | $70\\%$ | $" + "CO_2 + H_2O \\rightleftharpoons H_2CO_3 \\rightleftharpoons H^+ + HCO_3^-$ |",
                    ).joinToString("\n"),
                    source = "pasted",
                    updatedAt = "Bài giảng mẫu",
                ),
            ),
        )
        val now = System.currentTimeMillis()
        val rec = LessonRecord(
            id = "demo_respiration_01",
            title = demoDoc.title,
            subject = "Sinh lý học",
            outlineTitle = demoDoc.outlineTitle,
            description = demoDoc.description,
            status = LessonStatus.STUDYING,
            isFavorite = true,
            themeId = "ocean_blue",
            expandedNodeIds = setOf("root"),
            sourceFileName = "demo_respiration.json",
            orderIndex = 1,
            lastViewedAtMillis = 0L,
            importedAtMillis = now,
            updatedAtMillis = now,
            document = demoDoc,
        )
        saveLesson(rec)
        return loadAllLessons()
    }
}
