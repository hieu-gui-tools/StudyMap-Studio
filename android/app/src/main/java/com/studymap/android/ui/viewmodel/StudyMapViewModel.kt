package com.studymap.android.ui.viewmodel

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import com.studymap.android.data.JsonMindmapParser
import com.studymap.android.data.LessonRepository
import com.studymap.android.mindmap.HorizontalTreeLayoutEngine
import com.studymap.android.model.LessonRecord
import com.studymap.android.model.LessonStatus
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

data class StudyMapUiState(
    val lessons: List<LessonRecord> = emptyList(),
    val searchQuery: String = "",
    val selectedSubject: String? = null,
    val selectedStatus: LessonStatus? = null,
    val isDarkMode: Boolean = false,
    val activeLessonId: String? = null,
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

    val availableSubjects: List<String>
        get() = lessons.map { it.subject }.distinct().sorted()

    val filteredLessons: List<LessonRecord>
        get() {
            val normQ = JsonMindmapParser.normalizeVietnamese(searchQuery)
            return lessons.filter { lesson ->
                val matchSubj = selectedSubject == null || lesson.subject == selectedSubject
                val matchStatus = selectedStatus == null || lesson.status == selectedStatus
                val matchText = normQ.isEmpty() ||
                    normQ in JsonMindmapParser.normalizeVietnamese(
                        "${lesson.title} ${lesson.subject} ${lesson.description}",
                    )
                matchSubj && matchStatus && matchText
            }
        }
}

class StudyMapViewModel(app: Application) : AndroidViewModel(app) {
    private val repo = LessonRepository(app.applicationContext)
    private val _state = MutableStateFlow(StudyMapUiState())
    val state: StateFlow<StudyMapUiState> = _state.asStateFlow()

    init {
        val loaded = repo.seedDemoLessonIfEmpty()
        _state.update { it.copy(lessons = loaded) }
    }

    fun toggleDarkMode() {
        _state.update { it.copy(isDarkMode = !it.isDarkMode) }
    }

    fun setSearchQuery(q: String) {
        _state.update { it.copy(searchQuery = q) }
    }

    fun selectSubjectFilter(subject: String?) {
        _state.update { it.copy(selectedSubject = subject) }
    }

    fun selectStatusFilter(status: LessonStatus?) {
        _state.update { it.copy(selectedStatus = status) }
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

    fun importJsonLessons(
        rawJson: String,
        subject: String,
        sourceFileName: String = "",
        openFirstAfterImport: Boolean = true,
    ): Boolean {
        return try {
            val (created, warnings) = repo.importLessonsFromJson(rawJson, subject, sourceFileName)
            val all = repo.loadAllLessons()
            val warnNote = if (warnings.isNotEmpty()) " (${warnings.size} tự động chuẩn hóa)" else ""
            _state.update {
                it.copy(
                    lessons = all,
                    statusMessage = "Đã import ${created.size} bài học thành công$warnNote",
                )
            }
            if (openFirstAfterImport && created.isNotEmpty()) {
                openLesson(created.first().id)
            }
            true
        } catch (ex: Exception) {
            _state.update {
                it.copy(statusMessage = "Lỗi import JSON: ${ex.message ?: "Không hợp lệ"}")
            }
            false
        }
    }

    fun openLesson(lessonId: String) {
        val lesson = _state.value.lessons.firstOrNull { it.id == lessonId } ?: return
        val exp = lesson.expandedNodeIds.ifEmpty { setOf(lesson.document.root.id) }
        _state.update {
            it.copy(
                activeLessonId = lessonId,
                expandedNodeIds = exp,
                selectedNodeId = lesson.document.root.id,
                hideRevealMode = false,
                maskedNodeIds = emptySet(),
                inMapSearchQuery = "",
                inMapSearchHits = emptyList(),
                inMapSearchIndex = 0,
            )
        }
    }

    fun closeMindmap() {
        persistActiveExpansion()
        _state.update {
            it.copy(
                activeLessonId = null,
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
            val allExp = HorizontalTreeLayoutEngine.computeExpandAll(lesson.document.root)
            _state.update {
                it.copy(
                    hideRevealMode = true,
                    expandedNodeIds = allExp,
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
        status: LessonStatus? = null,
        isFavorite: Boolean? = null,
    ) {
        val updated = repo.updateLessonMeta(lessonId, title, subject, status, isFavorite) ?: return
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
        return JsonMindmapParser.serializeToSchemaJson(lesson.document)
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
