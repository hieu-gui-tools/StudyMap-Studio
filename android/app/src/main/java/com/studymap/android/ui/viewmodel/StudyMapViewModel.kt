package com.studymap.android.ui.viewmodel

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import com.studymap.android.data.ImportConflictMode
import com.studymap.android.data.JsonMindmapParser
import com.studymap.android.data.LessonMergeEngine
import com.studymap.android.data.LessonRepository
import com.studymap.android.data.ParseImportResult
import com.studymap.android.data.SubjectImportAnalysis
import com.studymap.android.mindmap.HorizontalTreeLayoutEngine
import com.studymap.android.model.LessonRecord
import com.studymap.android.model.LessonStatus
import com.studymap.android.ui.theme.MindmapThemes
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

enum class LessonListFilter {
    ALL,
    RECENT,
    STARRED,
}

enum class ActiveLessonTab {
    MINDMAP,
    CLOZE_FILL,
    PROFESSOR,
}

data class SubjectSummary(
    val name: String,
    val lessonCount: Int,
    val totalNodes: Int,
    val isHidden: Boolean,
)

data class OutlineFilterSummary(
    val title: String,
    val lessonCount: Int,
)

data class PendingImportConflict(
    val rawJson: String,
    val sourceFileName: String,
    val explicitSubject: String?,
    val fallbackSubject: String,
    val analysis: SubjectImportAnalysis,
)

data class StudyMapUiState(
    val lessons: List<LessonRecord> = emptyList(),
    val hiddenSubjects: Set<String> = emptySet(),
    val showHiddenSubjects: Boolean = false,
    val pendingImportConflict: PendingImportConflict? = null,
    val searchQuery: String = "",
    val selectedSubject: String? = null,
    val selectedOutline: String? = null,
    val listFilter: LessonListFilter = LessonListFilter.ALL,
    val isDarkMode: Boolean = false,
    val globalThemeId: String = "ocean_blue",
    val activeLessonId: String? = null,
    val activeLessonTab: ActiveLessonTab = ActiveLessonTab.MINDMAP,
    val activePlaylistIds: List<String> = emptyList(),
    val expandedNodeIds: Set<String> = emptySet(),
    val selectedNodeId: String? = null,
    val hideRevealMode: Boolean = false,
    val maskedNodeIds: Set<String> = emptySet(),
    val inMapSearchQuery: String = "",
    val inMapSearchHits: List<String> = emptyList(),
    val inMapSearchIndex: Int = 0,
    val statusMessage: String? = null,
) {
    val activeLesson: LessonRecord?
        get() = lessons.firstOrNull { it.id == activeLessonId }

    fun isSubjectHidden(subject: String): Boolean =
        LessonMergeEngine.normalizeSubjectKey(subject) in hiddenSubjects

    val allSubjectsWithCounts: List<SubjectSummary>
        get() = lessons
            .groupBy { LessonMergeEngine.normalizeSubjectKey(it.subject) }
            .values
            .map { group ->
                val name = group.first().subject
                SubjectSummary(
                    name = name,
                    lessonCount = group.size,
                    totalNodes = group.sumOf { it.nodeCount },
                    isHidden = isSubjectHidden(name),
                )
            }
            .sortedBy { it.name.lowercase() }

    val hiddenSubjectCount: Int
        get() = allSubjectsWithCounts.count { it.isHidden }

    val visibleLessons: List<LessonRecord>
        get() = if (showHiddenSubjects) lessons else lessons.filter { !isSubjectHidden(it.subject) }

    val availableSubjects: List<String>
        get() = visibleLessons.map { it.subject }.distinct().sorted()

    val availableOutlinesForSelectedSubject: List<OutlineFilterSummary>
        get() {
            val subj = selectedSubject ?: return emptyList()
            val subjKey = LessonMergeEngine.normalizeSubjectKey(subj)
            return visibleLessons
                .filter {
                    LessonMergeEngine.normalizeSubjectKey(it.subject) == subjKey &&
                        it.outlineTitle.isNotBlank()
                }
                .groupBy { JsonMindmapParser.normalizeVietnamese(it.outlineTitle) }
                .values
                .map { grp ->
                    OutlineFilterSummary(
                        title = grp.first().outlineTitle,
                        lessonCount = grp.size,
                    )
                }
                .sortedBy { it.title.lowercase() }
        }

    val activePlaylistIndex: Int
        get() = activeLessonId?.let { activePlaylistIds.indexOf(it) } ?: -1

    val activePlaylistSize: Int
        get() = activePlaylistIds.size

    val isLastLessonInPlaylist: Boolean
        get() = activePlaylistSize > 1 && activePlaylistIndex == activePlaylistIds.lastIndex

    val hasPreviousLesson: Boolean
        get() = activePlaylistSize > 1 && activePlaylistIndex >= 0

    val hasNextLesson: Boolean
        get() = activePlaylistSize > 1 && activePlaylistIndex >= 0

    val allScopedLessons: List<LessonRecord>
        get() {
            val normQ = JsonMindmapParser.normalizeVietnamese(searchQuery)
            val normOutline = selectedOutline?.let { JsonMindmapParser.normalizeVietnamese(it) }
            return visibleLessons.filter { lesson ->
                val matchSubj = selectedSubject == null || lesson.subject == selectedSubject
                val matchOutline = normOutline == null ||
                    JsonMindmapParser.normalizeVietnamese(lesson.outlineTitle) == normOutline
                val matchText = normQ.isEmpty() ||
                    normQ in JsonMindmapParser.normalizeVietnamese(
                        "${lesson.title} ${lesson.subject} ${lesson.outlineTitle} ${lesson.description}",
                    )
                matchSubj && matchOutline && matchText
            }.sortedWith(LessonMergeEngine.naturalOrderComparator)
        }

    fun resolvePlaylistForOpen(lessonId: String): List<String> {
        val baseList = when (listFilter) {
            LessonListFilter.RECENT -> allScopedLessons.map { it.id }
            LessonListFilter.ALL, LessonListFilter.STARRED -> filteredLessons.map { it.id }
        }
        if (lessonId in baseList) return baseList
        val visibleAllIds = visibleLessons
            .sortedWith(LessonMergeEngine.naturalOrderComparator)
            .map { it.id }
        return if (lessonId in visibleAllIds) visibleAllIds else listOf(lessonId)
    }

    val filteredLessons: List<LessonRecord>
        get() {
            val matched = when (listFilter) {
                LessonListFilter.ALL -> allScopedLessons
                LessonListFilter.RECENT -> allScopedLessons.filter { it.lastViewedAtMillis > 0L }
                LessonListFilter.STARRED -> allScopedLessons.filter { it.isFavorite }
            }
            return when (listFilter) {
                LessonListFilter.RECENT -> matched.sortedByDescending { it.lastViewedAtMillis }
                LessonListFilter.ALL, LessonListFilter.STARRED -> matched
            }
        }
}

class StudyMapViewModel(app: Application) : AndroidViewModel(app) {
    private val repo = LessonRepository(app.applicationContext)
    private val _state = MutableStateFlow(StudyMapUiState())
    val state: StateFlow<StudyMapUiState> = _state.asStateFlow()

    init {
        val loaded = repo.seedDemoLessonIfEmpty()
        val hidden = repo.loadHiddenSubjects()
        val globalTheme = repo.loadGlobalThemeId()
        val darkMode = repo.loadDarkMode()
        _state.update {
            it.copy(
                lessons = loaded,
                hiddenSubjects = hidden,
                globalThemeId = globalTheme,
                isDarkMode = darkMode,
            )
        }
    }

    fun toggleDarkMode() {
        val next = !_state.value.isDarkMode
        repo.saveDarkMode(next)
        _state.update { it.copy(isDarkMode = next) }
    }

    fun setSearchQuery(q: String) {
        _state.update { it.copy(searchQuery = q) }
    }

    fun selectSubjectFilter(subject: String?) {
        _state.update { it.copy(selectedSubject = subject, selectedOutline = null) }
    }

    fun selectOutlineFilter(outline: String?) {
        _state.update { it.copy(selectedOutline = outline) }
    }

    fun selectListFilter(filter: LessonListFilter) {
        _state.update { it.copy(listFilter = filter) }
    }

    fun setGlobalMindmapTheme(themeId: String) {
        repo.saveGlobalThemeId(themeId)
        val themeName = MindmapThemes.byId(themeId).name
        _state.update {
            it.copy(
                globalThemeId = themeId,
                statusMessage = "Đã áp dụng theme '$themeName' cho tất cả Mindmap",
            )
        }
    }

    fun clearStatusMessage() {
        _state.update { it.copy(statusMessage = null) }
    }

    fun seedDemoLesson() {
        val loaded = repo.seedDemoLesson()
        _state.update {
            it.copy(
                lessons = loaded,
                statusMessage = "Đã nạp bài học mẫu: Sinh lý hô hấp",
            )
        }
    }

    fun toggleSubjectHidden(subject: String) {
        val currentlyHidden = _state.value.isSubjectHidden(subject)
        val nextHidden = repo.setSubjectHidden(subject, !currentlyHidden)
        val subjKey = LessonMergeEngine.normalizeSubjectKey(subject)
        _state.update { st ->
            val clearFilter = !currentlyHidden &&
                !st.showHiddenSubjects &&
                st.selectedSubject != null &&
                LessonMergeEngine.normalizeSubjectKey(st.selectedSubject) == subjKey
            st.copy(
                hiddenSubjects = nextHidden,
                selectedSubject = if (clearFilter) null else st.selectedSubject,
                selectedOutline = if (clearFilter) null else st.selectedOutline,
                statusMessage = if (!currentlyHidden) "Đã tạm ẩn môn '$subject'" else "Đã hiện lại môn '$subject'",
            )
        }
    }

    fun setShowHiddenSubjects(show: Boolean) {
        _state.update { st ->
            val clearFilter = !show &&
                st.selectedSubject != null &&
                st.isSubjectHidden(st.selectedSubject)
            st.copy(
                showHiddenSubjects = show,
                selectedSubject = if (clearFilter) null else st.selectedSubject,
                selectedOutline = if (clearFilter) null else st.selectedOutline,
            )
        }
    }

    fun deleteSubject(subject: String) {
        val targetKey = LessonMergeEngine.normalizeSubjectKey(subject)
        val deletedCount = repo.deleteSubjectLessons(subject)
        val hidden = repo.loadHiddenSubjects()
        _state.update { st ->
            val all = repo.loadAllLessons()
            val activeStillExists = st.activeLessonId != null && all.any { it.id == st.activeLessonId }
            val clearFilter = st.selectedSubject != null &&
                LessonMergeEngine.normalizeSubjectKey(st.selectedSubject) == targetKey
            st.copy(
                lessons = all,
                hiddenSubjects = hidden,
                selectedSubject = if (clearFilter) null else st.selectedSubject,
                selectedOutline = if (clearFilter) null else st.selectedOutline,
                activeLessonId = if (activeStillExists) st.activeLessonId else null,
                statusMessage = "Đã xóa môn '$subject' ($deletedCount bài học)",
            )
        }
    }

    fun analyzeImportPreview(
        rawJson: String,
        explicitSubject: String? = null,
        fallbackSubject: String = "",
    ): Result<Pair<ParseImportResult, SubjectImportAnalysis>> =
        runCatching { repo.analyzeImport(rawJson, explicitSubject, fallbackSubject) }

    fun requestImportJson(
        rawJson: String,
        explicitSubject: String? = null,
        fallbackSubject: String = "",
        sourceFileName: String = "",
    ): Boolean {
        return try {
            val (_, analysis) = repo.analyzeImport(rawJson, explicitSubject, fallbackSubject)
            if (analysis.hasSubjectConflict) {
                _state.update {
                    it.copy(
                        pendingImportConflict = PendingImportConflict(
                            rawJson = rawJson,
                            sourceFileName = sourceFileName,
                            explicitSubject = explicitSubject,
                            fallbackSubject = fallbackSubject,
                            analysis = analysis,
                        ),
                    )
                }
                true
            } else {
                executeImportJson(
                    rawJson = rawJson,
                    explicitSubject = explicitSubject,
                    fallbackSubject = fallbackSubject,
                    sourceFileName = sourceFileName,
                    mode = ImportConflictMode.SMART_UPDATE,
                    openFirstAfterImport = true,
                )
            }
        } catch (ex: Exception) {
            _state.update {
                it.copy(statusMessage = "Lỗi import JSON: ${ex.message ?: "Không hợp lệ"}")
            }
            false
        }
    }

    fun confirmPendingImport(mode: ImportConflictMode) {
        val pending = _state.value.pendingImportConflict ?: return
        _state.update { it.copy(pendingImportConflict = null) }
        executeImportJson(
            rawJson = pending.rawJson,
            explicitSubject = pending.explicitSubject,
            fallbackSubject = pending.fallbackSubject,
            sourceFileName = pending.sourceFileName,
            mode = mode,
            openFirstAfterImport = true,
        )
    }

    fun dismissPendingImport() {
        _state.update { it.copy(pendingImportConflict = null) }
    }

    fun executeImportJson(
        rawJson: String,
        explicitSubject: String? = null,
        fallbackSubject: String = "",
        sourceFileName: String = "",
        mode: ImportConflictMode = ImportConflictMode.SMART_UPDATE,
        openFirstAfterImport: Boolean = true,
    ): Boolean {
        return try {
            val (res, warnings) = repo.importLessonsWithMode(
                rawJson = rawJson,
                explicitSubject = explicitSubject,
                fallbackSubject = fallbackSubject,
                sourceFileName = sourceFileName,
                mode = mode,
            )
            val all = repo.loadAllLessons()
            val hidden = repo.loadHiddenSubjects()
            val warnNote = if (warnings.isNotEmpty()) " (${warnings.size} tự động chuẩn hóa)" else ""
            val summary = if (mode == ImportConflictMode.REPLACE_SUBJECT && res.removedCount > 0) {
                "Đã thay thế môn '${res.resolvedSubject}': xóa ${res.removedCount} cũ → nạp ${res.addedCount} mới$warnNote"
            } else if (res.updatedCount > 0 || res.unchangedCount > 0) {
                "Môn '${res.resolvedSubject}': +${res.addedCount} mới, ↻${res.updatedCount} cập nhật, =${res.unchangedCount} giữ nguyên$warnNote"
            } else {
                "Đã import ${res.addedCount} bài vào môn '${res.resolvedSubject}'$warnNote"
            }
            _state.update {
                it.copy(
                    lessons = all,
                    hiddenSubjects = hidden,
                    selectedSubject = res.resolvedSubject,
                    selectedOutline = null,
                    statusMessage = summary,
                )
            }
            if (openFirstAfterImport && res.firstAffectedLessonId != null) {
                openLesson(res.firstAffectedLessonId)
            }
            true
        } catch (ex: Exception) {
            _state.update {
                it.copy(statusMessage = "Lỗi import JSON: ${ex.message ?: "Không hợp lệ"}")
            }
            false
        }
    }

    fun importJsonLessons(
        rawJson: String,
        subject: String,
        sourceFileName: String = "",
        openFirstAfterImport: Boolean = true,
    ): Boolean = executeImportJson(
        rawJson = rawJson,
        explicitSubject = subject,
        sourceFileName = sourceFileName,
        mode = ImportConflictMode.SMART_UPDATE,
        openFirstAfterImport = openFirstAfterImport,
    )

    fun openLesson(lessonId: String, preservePlaylist: Boolean = false) {
        val currentState = _state.value
        val existing = currentState.lessons.firstOrNull { it.id == lessonId } ?: return
        val playlist = if (preservePlaylist && lessonId in currentState.activePlaylistIds) {
            currentState.activePlaylistIds
        } else {
            currentState.resolvePlaylistForOpen(lessonId)
        }
        val lesson = repo.markLessonViewed(lessonId) ?: existing
        // Always open mindmaps starting cleanly at Level 1 (Root + Level 1 children only)
        val level1Exp = HorizontalTreeLayoutEngine.computeExpandToLevel(lesson.document.root, 1)
        _state.update { st ->
            val preservedTab = when {
                !preservePlaylist -> ActiveLessonTab.MINDMAP
                st.activeLessonTab == ActiveLessonTab.PROFESSOR && lesson.document.explanations.isEmpty() ->
                    ActiveLessonTab.MINDMAP
                else -> st.activeLessonTab
            }
            st.copy(
                lessons = st.lessons.map { if (it.id == lesson.id) lesson else it },
                activeLessonId = lessonId,
                activeLessonTab = preservedTab,
                activePlaylistIds = playlist,
                expandedNodeIds = level1Exp,
                selectedNodeId = lesson.document.root.id,
                hideRevealMode = false,
                maskedNodeIds = emptySet(),
                inMapSearchQuery = "",
                inMapSearchHits = emptyList(),
                inMapSearchIndex = 0,
            )
        }
    }

    fun setActiveLessonTab(tab: ActiveLessonTab) {
        val active = _state.value.activeLesson ?: return
        if (tab == ActiveLessonTab.PROFESSOR && active.document.explanations.isEmpty()) return
        _state.update { it.copy(activeLessonTab = tab) }
    }

    fun openAdjacentLesson(delta: Int) {
        val st = _state.value
        val size = st.activePlaylistIds.size
        val curIdx = st.activePlaylistIndex
        if (size <= 1 || curIdx < 0) return
        val targetIdx = Math.floorMod(curIdx + delta, size)
        val targetId = st.activePlaylistIds[targetIdx]
        persistActiveExpansion()
        openLesson(targetId, preservePlaylist = true)
    }

    fun toggleActiveLessonFavorite() {
        val lesson = _state.value.activeLesson ?: return
        val nextFav = !lesson.isFavorite
        updateLessonMeta(lesson.id, isFavorite = nextFav)
        _state.update {
            it.copy(
                statusMessage = if (nextFav) "Đã đánh dấu ★ Câu khó" else "Đã bỏ đánh dấu ★",
            )
        }
    }

    fun closeMindmap() {
        persistActiveExpansion()
        _state.update {
            it.copy(
                activeLessonId = null,
                activeLessonTab = ActiveLessonTab.MINDMAP,
                activePlaylistIds = emptyList(),
                hideRevealMode = false,
                maskedNodeIds = emptySet(),
                inMapSearchQuery = "",
                inMapSearchHits = emptyList(),
            )
        }
    }

    fun toggleNodeExpand(nodeId: String) {
        val lesson = _state.value.activeLesson ?: return
        val next = _state.value.expandedNodeIds.toMutableSet()
        if (nodeId in next) next.remove(nodeId) else next.add(nodeId)
        _state.update { it.copy(expandedNodeIds = next) }
        persistActiveExpansion(next, lesson.themeId)
    }

    fun collapseAll() {
        val lesson = _state.value.activeLesson ?: return
        val empty = emptySet<String>()
        _state.update {
            it.copy(expandedNodeIds = empty, selectedNodeId = lesson.document.root.id)
        }
        persistActiveExpansion(empty, lesson.themeId)
    }

    fun expandToLevel(level: Int) {
        val lesson = _state.value.activeLesson ?: return
        val exp = HorizontalTreeLayoutEngine.computeExpandToLevel(lesson.document.root, level)
        _state.update { it.copy(expandedNodeIds = exp) }
        persistActiveExpansion(exp, lesson.themeId)
    }

    fun expandAll() {
        val lesson = _state.value.activeLesson ?: return
        val exp = HorizontalTreeLayoutEngine.computeExpandAll(lesson.document.root)
        _state.update { it.copy(expandedNodeIds = exp) }
        persistActiveExpansion(exp, lesson.themeId)
    }

    fun expandNextLevel() {
        val lesson = _state.value.activeLesson ?: return
        val exp = HorizontalTreeLayoutEngine.computeExpandNextLevel(
            lesson.document.root,
            _state.value.expandedNodeIds,
        )
        _state.update { it.copy(expandedNodeIds = exp) }
        persistActiveExpansion(exp, lesson.themeId)
    }

    fun selectNode(nodeId: String) {
        _state.update { st ->
            val unmasked = if (st.hideRevealMode) st.maskedNodeIds - nodeId else st.maskedNodeIds
            st.copy(selectedNodeId = nodeId, maskedNodeIds = unmasked)
        }
    }

    fun toggleHideRevealMode() {
        val lesson = _state.value.activeLesson ?: return
        val enable = !_state.value.hideRevealMode
        if (enable) {
            val allNonRoot = mutableSetOf<String>()
            fun collect(n: com.studymap.android.model.MindmapNode) {
                if (n.id != lesson.document.root.id) allNonRoot.add(n.id)
                n.children.forEach { collect(it) }
            }
            collect(lesson.document.root)
            val level1Exp = HorizontalTreeLayoutEngine.computeExpandToLevel(lesson.document.root, 1)
            _state.update {
                it.copy(
                    hideRevealMode = true,
                    expandedNodeIds = level1Exp,
                    selectedNodeId = lesson.document.root.id,
                    maskedNodeIds = allNonRoot,
                )
            }
        } else {
            _state.update { it.copy(hideRevealMode = false, maskedNodeIds = emptySet()) }
        }
    }

    fun revealAllMasked() {
        _state.update { it.copy(maskedNodeIds = emptySet()) }
    }

    fun setMindmapTheme(themeId: String) {
        val lesson = _state.value.activeLesson ?: return
        val updated = repo.updateExpandedAndTheme(lesson.id, _state.value.expandedNodeIds, themeId)
        if (updated != null) {
            _state.update { st ->
                st.copy(lessons = st.lessons.map { if (it.id == updated.id) updated else it })
            }
        }
    }

    fun setInMapSearch(query: String) {
        val lesson = _state.value.activeLesson ?: return
        val hits = HorizontalTreeLayoutEngine.searchNodes(lesson.document.root, query)
        if (hits.isEmpty()) {
            _state.update {
                it.copy(inMapSearchQuery = query, inMapSearchHits = emptyList(), inMapSearchIndex = 0)
            }
            return
        }
        val firstHit = hits.first()
        val extraExpand = HorizontalTreeLayoutEngine.computeAncestorsToExpand(lesson.document.root, firstHit)
        _state.update {
            it.copy(
                inMapSearchQuery = query,
                inMapSearchHits = hits,
                inMapSearchIndex = 0,
                expandedNodeIds = it.expandedNodeIds + extraExpand,
                selectedNodeId = firstHit,
                maskedNodeIds = it.maskedNodeIds - firstHit,
            )
        }
    }

    fun stepInMapSearch(delta: Int) {
        val lesson = _state.value.activeLesson ?: return
        val hits = _state.value.inMapSearchHits
        if (hits.isEmpty()) return
        val nextIdx = Math.floorMod(_state.value.inMapSearchIndex + delta, hits.size)
        val target = hits[nextIdx]
        val extraExpand = HorizontalTreeLayoutEngine.computeAncestorsToExpand(lesson.document.root, target)
        _state.update {
            it.copy(
                inMapSearchIndex = nextIdx,
                expandedNodeIds = it.expandedNodeIds + extraExpand,
                selectedNodeId = target,
                maskedNodeIds = it.maskedNodeIds - target,
            )
        }
    }

    fun updateLessonMeta(
        lessonId: String,
        title: String? = null,
        subject: String? = null,
        outlineTitle: String? = null,
        status: LessonStatus? = null,
        isFavorite: Boolean? = null,
    ) {
        repo.updateLessonMeta(lessonId, title, subject, outlineTitle, status, isFavorite) ?: return
        _state.update { st ->
            st.copy(lessons = repo.loadAllLessons())
        }
    }

    fun saveNodeNote(nodeId: String, newNote: String) {
        val lessonId = _state.value.activeLessonId ?: return
        val updated = repo.updateNodeNote(lessonId, nodeId, newNote) ?: return
        _state.update { st ->
            st.copy(
                lessons = st.lessons.map { if (it.id == updated.id) updated else it },
                statusMessage = "Đã lưu ghi chú cho node",
            )
        }
    }

    fun deleteLesson(lessonId: String) {
        repo.deleteLesson(lessonId)
        _state.update {
            it.copy(
                lessons = repo.loadAllLessons(),
                activeLessonId = if (it.activeLessonId == lessonId) null else it.activeLessonId,
                statusMessage = "Đã xóa bài học",
            )
        }
    }

    fun exportLessonJson(lessonId: String): String? {
        val lesson = _state.value.lessons.firstOrNull { it.id == lessonId } ?: return null
        return JsonMindmapParser.serializeToSchemaJson(
            lesson.document.copy(
                isFavorite = lesson.isFavorite,
                orderIndex = lesson.orderIndex,
            ),
        )
    }

    private fun persistActiveExpansion(
        expanded: Set<String> = _state.value.expandedNodeIds,
        themeId: String? = _state.value.activeLesson?.themeId,
    ) {
        val lesson = _state.value.activeLesson ?: return
        val updated = repo.updateExpandedAndTheme(lesson.id, expanded, themeId ?: lesson.themeId)
        if (updated != null) {
            _state.update { st ->
                st.copy(lessons = st.lessons.map { if (it.id == updated.id) updated else it })
            }
        }
    }
}
