package com.studymap.android.data

import com.studymap.android.model.LessonRecord
import com.studymap.android.model.LessonStatus
import com.studymap.android.model.MindmapDocument
import com.studymap.android.model.MindmapNode
import java.util.UUID

enum class ImportConflictMode {
    SMART_UPDATE,
    REPLACE_SUBJECT,
}

data class SubjectImportAnalysis(
    val resolvedSubject: String,
    val existingSubjectName: String?,
    val existingCount: Int,
    val incomingCount: Int,
    val newCount: Int,
    val updatedCount: Int,
    val unchangedCount: Int,
) {
    val hasSubjectConflict: Boolean get() = existingCount > 0
}

data class MergeExecutionResult(
    val toSave: List<LessonRecord>,
    val toDeleteIds: List<String>,
    val addedCount: Int,
    val updatedCount: Int,
    val unchangedCount: Int,
    val removedCount: Int,
    val resolvedSubject: String,
    val firstAffectedLessonId: String?,
)

object LessonMergeEngine {

    private val leadingOrderRegex = Regex("""^(?:cau|bai|phan|chuong)?\s*0*(\d+)(?:\s*[:.\-\)]|\s+|$)""")

    fun normalizeSubjectKey(subject: String): String =
        JsonMindmapParser.normalizeVietnamese(subject)

    private fun normalizeTitleKey(title: String): String =
        JsonMindmapParser.normalizeVietnamese(title)

    fun extractNaturalOrderNumber(title: String): Int? {
        val norm = normalizeTitleKey(title)
        val match = leadingOrderRegex.find(norm) ?: return null
        return match.groupValues.getOrNull(1)?.toIntOrNull()
    }

    val naturalOrderComparator: Comparator<LessonRecord> = Comparator { a, b ->
        val numA = extractNaturalOrderNumber(a.title)
            ?: a.orderIndex.takeIf { it > 0 }
            ?: Int.MAX_VALUE
        val numB = extractNaturalOrderNumber(b.title)
            ?: b.orderIndex.takeIf { it > 0 }
            ?: Int.MAX_VALUE
        val cmpNum = numA.compareTo(numB)
        if (cmpNum != 0) return@Comparator cmpNum

        val ordA = a.orderIndex.takeIf { it > 0 } ?: Int.MAX_VALUE
        val ordB = b.orderIndex.takeIf { it > 0 } ?: Int.MAX_VALUE
        val cmpOrd = ordA.compareTo(ordB)
        if (cmpOrd != 0) return@Comparator cmpOrd

        val cmpImported = a.importedAtMillis.compareTo(b.importedAtMillis)
        if (cmpImported != 0) return@Comparator cmpImported

        normalizeTitleKey(a.title).compareTo(normalizeTitleKey(b.title))
    }

    fun resolveSubjectName(
        parsed: ParseImportResult,
        explicitSubject: String?,
        fallbackSubject: String,
        existingLessons: List<LessonRecord>,
    ): Pair<String, String?> {
        val cleanedExplicit = explicitSubject?.trim().orEmpty()
            .takeIf { it.isNotEmpty() && !it.equals("Chưa phân môn", ignoreCase = true) }
        val docSubj = parsed.documents.firstOrNull { it.subject.isNotBlank() }?.subject?.trim().orEmpty()
        val rawTarget = listOf(
            cleanedExplicit.orEmpty(),
            parsed.defaultSubject.trim(),
            docSubj,
            fallbackSubject.trim(),
            "Chưa phân môn",
        ).first { it.isNotBlank() }

        val targetKey = normalizeSubjectKey(rawTarget)
        val matchedExisting = existingLessons
            .firstOrNull { normalizeSubjectKey(it.subject) == targetKey }
            ?.subject
        return (matchedExisting ?: rawTarget) to matchedExisting
    }

    fun analyze(
        existingLessons: List<LessonRecord>,
        parsed: ParseImportResult,
        explicitSubject: String? = null,
        fallbackSubject: String = "",
    ): SubjectImportAnalysis {
        val (resolvedSubject, existingSubjectName) = resolveSubjectName(
            parsed = parsed,
            explicitSubject = explicitSubject,
            fallbackSubject = fallbackSubject,
            existingLessons = existingLessons,
        )
        val targetKey = normalizeSubjectKey(resolvedSubject)
        val subjectLessons = existingLessons.filter { normalizeSubjectKey(it.subject) == targetKey }
        val byTitle = subjectLessons.associateBy { normalizeTitleKey(it.title) }
        val byRoot = subjectLessons.associateBy { normalizeTitleKey(it.document.root.title) }

        var newCount = 0
        var updatedCount = 0
        var unchangedCount = 0

        for (doc in parsed.documents) {
            val match = findMatch(doc, byTitle, byRoot)
            if (match == null) {
                newCount++
            } else if (isDocumentContentSame(match.document, doc)) {
                unchangedCount++
            } else {
                updatedCount++
            }
        }

        return SubjectImportAnalysis(
            resolvedSubject = resolvedSubject,
            existingSubjectName = existingSubjectName,
            existingCount = subjectLessons.size,
            incomingCount = parsed.documents.size,
            newCount = newCount,
            updatedCount = updatedCount,
            unchangedCount = unchangedCount,
        )
    }

    fun planMerge(
        existingLessons: List<LessonRecord>,
        parsed: ParseImportResult,
        explicitSubject: String? = null,
        fallbackSubject: String = "",
        sourceFileName: String = "",
        mode: ImportConflictMode = ImportConflictMode.SMART_UPDATE,
        nowMillis: Long = System.currentTimeMillis(),
    ): MergeExecutionResult {
        val (resolvedSubject, _) = resolveSubjectName(
            parsed = parsed,
            explicitSubject = explicitSubject,
            fallbackSubject = fallbackSubject,
            existingLessons = existingLessons,
        )
        val targetKey = normalizeSubjectKey(resolvedSubject)
        val subjectLessons = existingLessons.filter { normalizeSubjectKey(it.subject) == targetKey }
        val total = parsed.documents.size

        if (mode == ImportConflictMode.REPLACE_SUBJECT) {
            val toSave = parsed.documents.mapIndexed { idx, rawDoc ->
                val resolvedOrder = rawDoc.orderIndex.takeIf { it > 0 } ?: (idx + 1)
                val doc = rawDoc.copy(subject = resolvedSubject, orderIndex = resolvedOrder)
                buildFreshRecord(
                    doc = doc,
                    subject = resolvedSubject,
                    sourceFileName = sourceFileName,
                    orderIndex = resolvedOrder,
                    importedAtMillis = nowMillis + idx,
                    updatedAtMillis = nowMillis + (total - idx),
                )
            }
            return MergeExecutionResult(
                toSave = toSave,
                toDeleteIds = subjectLessons.map { it.id },
                addedCount = toSave.size,
                updatedCount = 0,
                unchangedCount = 0,
                removedCount = subjectLessons.size,
                resolvedSubject = resolvedSubject,
                firstAffectedLessonId = toSave.firstOrNull()?.id,
            )
        }

        // SMART_UPDATE: preserve existing notes/favorites/order & skip unchanged lessons
        val byTitle = subjectLessons.associateBy { normalizeTitleKey(it.title) }.toMutableMap()
        val byRoot = subjectLessons.associateBy { normalizeTitleKey(it.document.root.title) }.toMutableMap()

        val toSave = mutableListOf<LessonRecord>()
        var addedCount = 0
        var updatedCount = 0
        var unchangedCount = 0
        var firstAffectedId: String? = null

        parsed.documents.forEachIndexed { idx, rawDoc ->
            val resolvedOrder = rawDoc.orderIndex.takeIf { it > 0 } ?: (idx + 1)
            val incomingDoc = rawDoc.copy(subject = resolvedSubject, orderIndex = resolvedOrder)
            val existing = findMatch(incomingDoc, byTitle, byRoot)
            val stamp = nowMillis + (total - idx)

            if (existing == null) {
                val created = buildFreshRecord(
                    doc = incomingDoc,
                    subject = resolvedSubject,
                    sourceFileName = sourceFileName,
                    orderIndex = resolvedOrder,
                    importedAtMillis = nowMillis + idx,
                    updatedAtMillis = stamp,
                )
                toSave.add(created)
                byTitle[normalizeTitleKey(created.title)] = created
                byRoot[normalizeTitleKey(created.document.root.title)] = created
                if (firstAffectedId == null) firstAffectedId = created.id
                addedCount++
            } else if (isDocumentContentSame(existing.document, incomingDoc)) {
                val explicitOrder = rawDoc.orderIndex
                val needsMetaSync = (incomingDoc.isFavorite && !existing.isFavorite) ||
                    (explicitOrder > 0 && explicitOrder != existing.orderIndex)
                if (needsMetaSync) {
                    val syncedOrder = explicitOrder.takeIf { it > 0 } ?: existing.orderIndex
                    val syncedFav = existing.isFavorite || incomingDoc.isFavorite
                    val synced = existing.copy(
                        isFavorite = syncedFav,
                        orderIndex = syncedOrder,
                        document = existing.document.copy(
                            isFavorite = syncedFav,
                            orderIndex = syncedOrder,
                        ),
                    )
                    toSave.add(synced)
                    byTitle[normalizeTitleKey(synced.title)] = synced
                    byRoot[normalizeTitleKey(synced.document.root.title)] = synced
                }
                unchangedCount++
            } else {
                val preservedRoot = mergePreservingUserNotes(existing.document.root, incomingDoc.root)
                val resolvedOutline = incomingDoc.outlineTitle.ifBlank { existing.outlineTitle }
                val mergedFav = existing.isFavorite || incomingDoc.isFavorite
                val updatedOrder = rawDoc.orderIndex.takeIf { it > 0 }
                    ?: existing.orderIndex.takeIf { it > 0 }
                    ?: resolvedOrder
                val mergedWordBank = incomingDoc.wordBank.ifEmpty { existing.document.wordBank }
                val mergedExplanations = incomingDoc.explanations.ifEmpty { existing.document.explanations }
                val updatedDoc = incomingDoc.copy(
                    root = preservedRoot,
                    outlineTitle = resolvedOutline,
                    orderIndex = updatedOrder,
                    isFavorite = mergedFav,
                    wordBank = mergedWordBank,
                    explanations = mergedExplanations,
                )
                val updatedRec = existing.copy(
                    title = updatedDoc.title,
                    subject = resolvedSubject,
                    outlineTitle = resolvedOutline,
                    description = updatedDoc.description,
                    isFavorite = mergedFav,
                    orderIndex = updatedOrder,
                    lastViewedAtMillis = existing.lastViewedAtMillis,
                    expandedNodeIds = validExpandedIds(existing.expandedNodeIds, preservedRoot),
                    sourceFileName = sourceFileName.ifBlank { existing.sourceFileName },
                    updatedAtMillis = stamp,
                    document = updatedDoc,
                )
                toSave.add(updatedRec)
                byTitle[normalizeTitleKey(updatedRec.title)] = updatedRec
                byRoot[normalizeTitleKey(updatedRec.document.root.title)] = updatedRec
                if (firstAffectedId == null) firstAffectedId = updatedRec.id
                updatedCount++
            }
        }

        return MergeExecutionResult(
            toSave = toSave,
            toDeleteIds = emptyList(),
            addedCount = addedCount,
            updatedCount = updatedCount,
            unchangedCount = unchangedCount,
            removedCount = 0,
            resolvedSubject = resolvedSubject,
            firstAffectedLessonId = firstAffectedId ?: subjectLessons.firstOrNull()?.id,
        )
    }

    private fun findMatch(
        doc: MindmapDocument,
        byTitle: Map<String, LessonRecord>,
        byRoot: Map<String, LessonRecord>,
    ): LessonRecord? =
        byTitle[normalizeTitleKey(doc.title)]
            ?: byRoot[normalizeTitleKey(doc.root.title)]

    fun isDocumentContentSame(oldDoc: MindmapDocument, newDoc: MindmapDocument): Boolean {
        if (oldDoc.title.trim() != newDoc.title.trim()) return false
        if (oldDoc.description.trim() != newDoc.description.trim()) return false
        if (newDoc.outlineTitle.isNotBlank() &&
            newDoc.outlineTitle.trim() != oldDoc.outlineTitle.trim()
        ) {
            return false
        }
        if (newDoc.wordBank.isNotEmpty() && newDoc.wordBank != oldDoc.wordBank) {
            return false
        }
        if (newDoc.explanations.isNotEmpty() && newDoc.explanations != oldDoc.explanations) {
            return false
        }
        return isNodeContentSame(oldDoc.root, newDoc.root)
    }

    private fun isNodeContentSame(oldNode: MindmapNode, newNode: MindmapNode): Boolean {
        if (oldNode.title.trim() != newNode.title.trim()) return false
        if (oldNode.summary.trim() != newNode.summary.trim()) return false
        if (oldNode.detail.trim() != newNode.detail.trim()) return false
        if (oldNode.keywords != newNode.keywords) return false
        if (oldNode.sourceRefs != newNode.sourceRefs) return false
        if (oldNode.color != newNode.color) return false
        if (oldNode.icon != newNode.icon) return false
        if (newNode.notes.isNotBlank() && newNode.notes.trim() != oldNode.notes.trim()) return false
        if (oldNode.children.size != newNode.children.size) return false
        return oldNode.children.indices.all { idx ->
            isNodeContentSame(oldNode.children[idx], newNode.children[idx])
        }
    }

    private fun mergePreservingUserNotes(oldRoot: MindmapNode, newRoot: MindmapNode): MindmapNode {
        val notesById = mutableMapOf<String, String>()
        val notesByTitle = mutableMapOf<String, String>()

        fun indexOld(n: MindmapNode) {
            if (n.notes.isNotBlank()) {
                notesById[n.id] = n.notes
                notesByTitle[normalizeTitleKey(n.title)] = n.notes
            }
            n.children.forEach { indexOld(it) }
        }
        indexOld(oldRoot)

        fun applyNotes(n: MindmapNode): MindmapNode {
            val resolvedNote = n.notes.ifBlank {
                notesById[n.id] ?: notesByTitle[normalizeTitleKey(n.title)].orEmpty()
            }
            return n.copy(
                notes = resolvedNote,
                children = n.children.map { applyNotes(it) },
            )
        }
        return applyNotes(newRoot)
    }

    private fun validExpandedIds(oldExpanded: Set<String>, newRoot: MindmapNode): Set<String> {
        val validIds = mutableSetOf<String>()
        fun collect(n: MindmapNode) {
            validIds.add(n.id)
            n.children.forEach { collect(it) }
        }
        collect(newRoot)
        val kept = oldExpanded.intersect(validIds)
        return kept.ifEmpty { defaultExpandedIds(newRoot) }
    }

    private fun defaultExpandedIds(root: MindmapNode): Set<String> =
        if (root.children.isNotEmpty()) setOf(root.id) else emptySet()

    private fun buildFreshRecord(
        doc: MindmapDocument,
        subject: String,
        sourceFileName: String,
        orderIndex: Int,
        importedAtMillis: Long,
        updatedAtMillis: Long,
    ): LessonRecord = LessonRecord(
        id = UUID.randomUUID().toString().replace("-", ""),
        title = doc.title,
        subject = subject,
        outlineTitle = doc.outlineTitle,
        description = doc.description,
        status = LessonStatus.NOT_STARTED,
        isFavorite = doc.isFavorite,
        themeId = "ocean_blue",
        expandedNodeIds = defaultExpandedIds(doc.root),
        sourceFileName = sourceFileName,
        orderIndex = orderIndex,
        lastViewedAtMillis = 0L,
        importedAtMillis = importedAtMillis,
        updatedAtMillis = updatedAtMillis,
        document = doc,
    )
}
