package com.studymap.android.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class SourceRefItem(
    val title: String,
    val page: String? = null,
    val chapter: String? = null,
    val excerpt: String? = null,
) {
    fun formatted(): String {
        val parts = mutableListOf(title)
        if (!page.isNullOrBlank()) parts.add("Trang $page")
        if (!chapter.isNullOrBlank()) parts.add(chapter)
        return parts.joinToString(" • ")
    }
}

data class MindmapNode(
    val id: String,
    val title: String,
    val summary: String = "",
    val detail: String = "",
    val keywords: List<String> = emptyList(),
    val sourceRefs: List<SourceRefItem> = emptyList(),
    val notes: String = "",
    val color: String? = null,
    val icon: String? = null,
    val children: List<MindmapNode> = emptyList(),
) {
    fun totalNodeCount(): Int = 1 + children.sumOf { it.totalNodeCount() }

    fun maxDepth(currentDepth: Int = 0): Int =
        if (children.isEmpty()) currentDepth
        else children.maxOf { it.maxDepth(currentDepth + 1) }

    fun findNode(targetId: String): MindmapNode? {
        if (id == targetId) return this
        for (ch in children) {
            val found = ch.findNode(targetId)
            if (found != null) return found
        }
        return null
    }
}

@Serializable
data class ProfessorExplanationItem(
    val key: String,
    val mode: String = "deep_mechanism",
    val focusNodeId: String = "",
    val focusTitle: String = "",
    val contentMd: String = "",
    val source: String = "ai",
    val updatedAt: String = "",
)

data class MindmapDocument(
    val schemaVersion: String = "1.0",
    val title: String,
    val description: String = "",
    val root: MindmapNode,
    val subject: String = "",
    val outlineTitle: String = "",
    val orderIndex: Int = 0,
    val isFavorite: Boolean = false,
    val wordBank: List<String> = emptyList(),
    val explanations: List<ProfessorExplanationItem> = emptyList(),
)

@Serializable
enum class LessonStatus(val labelVi: String) {
    NOT_STARTED("Chưa học"),
    STUDYING("Đang học"),
    NEEDS_REVIEW("Cần ôn lại"),
    MASTERED("Đã thuộc"),
}

@Serializable
data class StoredSourceRef(
    val title: String,
    val page: String? = null,
    val chapter: String? = null,
    val excerpt: String? = null,
)

@Serializable
data class StoredMindmapNode(
    val id: String,
    val title: String,
    val summary: String = "",
    val detail: String = "",
    val keywords: List<String> = emptyList(),
    @SerialName("source_refs")
    val sourceRefs: List<StoredSourceRef> = emptyList(),
    val notes: String = "",
    val color: String? = null,
    val icon: String? = null,
    val children: List<StoredMindmapNode> = emptyList(),
)

@Serializable
data class StoredLessonFile(
    val id: String,
    val title: String,
    val subject: String = "Chung",
    val outlineTitle: String = "",
    val description: String = "",
    val status: LessonStatus = LessonStatus.NOT_STARTED,
    val isFavorite: Boolean = false,
    val themeId: String = "ocean_blue",
    val expandedNodeIds: List<String> = emptyList(),
    val sourceFileName: String = "",
    val orderIndex: Int = 0,
    val lastViewedAtMillis: Long = 0L,
    val importedAtMillis: Long = System.currentTimeMillis(),
    val updatedAtMillis: Long = System.currentTimeMillis(),
    val root: StoredMindmapNode,
    val wordBank: List<String> = emptyList(),
    val explanations: List<ProfessorExplanationItem> = emptyList(),
)

data class LessonRecord(
    val id: String,
    val title: String,
    val subject: String,
    val outlineTitle: String = "",
    val description: String,
    val status: LessonStatus,
    val isFavorite: Boolean,
    val themeId: String,
    val expandedNodeIds: Set<String>,
    val sourceFileName: String,
    val orderIndex: Int = 0,
    val lastViewedAtMillis: Long = 0L,
    val importedAtMillis: Long,
    val updatedAtMillis: Long,
    val document: MindmapDocument,
) {
    val nodeCount: Int get() = document.root.totalNodeCount()
    val maxDepth: Int get() = document.root.maxDepth()
}
