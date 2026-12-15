package com.studymap.android.data

import com.studymap.android.model.LessonRecord
import com.studymap.android.model.LessonStatus
import com.studymap.android.model.MindmapDocument
import com.studymap.android.model.MindmapNode
import com.studymap.android.model.ProfessorExplanationItem
import com.studymap.android.model.SourceRefItem
import com.studymap.android.model.StoredLessonFile
import com.studymap.android.model.StoredMindmapNode
import com.studymap.android.model.StoredSourceRef
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import java.text.Normalizer
import java.util.UUID

data class ParseImportResult(
    val documents: List<MindmapDocument>,
    val warnings: List<String>,
    val defaultSubject: String = "",
    val defaultOutlineTitle: String = "",
)

object JsonMindmapParser {
    private val json = Json {
        ignoreUnknownKeys = true
        prettyPrint = true
        isLenient = true
    }

    private val combiningMarksRegex = Regex("\\p{InCombiningDiacriticalMarks}+")
    private val fenceStartRegex = Regex("^\\s*```(?:json)?\\s*", RegexOption.IGNORE_CASE)
    private val fenceEndRegex = Regex("\\s*```\\s*$")
    private val trailingCommaRegex = Regex(",\\s*([}\\]])")

    fun normalizeVietnamese(text: String?): String {
        if (text.isNullOrBlank()) return ""
        val replaced = text.replace('đ', 'd').replace('Đ', 'D')
        val decomposed = Normalizer.normalize(replaced, Normalizer.Form.NFD)
        val stripped = combiningMarksRegex.replace(decomposed, "")
        return stripped.lowercase().trim().replace(Regex("\\s+"), " ")
    }

    fun cleanRawJson(raw: String): String {
        var cleaned = raw.trim()
            .replace("\u201c", "\"")
            .replace("\u201d", "\"")
        cleaned = fenceStartRegex.replace(cleaned, "")
        cleaned = fenceEndRegex.replace(cleaned, "").trim()

        val firstObj = cleaned.indexOf('{')
        val firstArr = cleaned.indexOf('[')
        val start = when {
            firstObj == -1 -> firstArr
            firstArr == -1 -> firstObj
            else -> minOf(firstObj, firstArr)
        }
        if (start > 0) {
            cleaned = cleaned.substring(start)
        }
        val lastObj = cleaned.lastIndexOf('}')
        val lastArr = cleaned.lastIndexOf(']')
        val end = maxOf(lastObj, lastArr)
        if (end >= 0 && end < cleaned.length - 1) {
            cleaned = cleaned.substring(0, end + 1)
        }
        cleaned = trailingCommaRegex.replace(cleaned, "$1")
        return cleaned
    }

    fun parseImportPayload(rawText: String): ParseImportResult {
        val cleaned = cleanRawJson(rawText)
        require(cleaned.isNotBlank()) { "Nội dung JSON đang trống." }

        val warnings = mutableListOf<String>()
        if (cleaned != rawText.trim()) {
            warnings.add("Đã tự động làm sạch ký tự dư thừa / code fence.")
        }

        val rootElement = try {
            json.parseToJsonElement(cleaned)
        } catch (ex: Exception) {
            throw IllegalArgumentException("JSON không hợp lệ: ${ex.message}", ex)
        }

        var bundleSubject = ""
        var bundleOutlineTitle = ""
        val docs = when (rootElement) {
            is JsonArray -> {
                require(rootElement.isNotEmpty()) { "Danh sách bài học JSON đang trống." }
                rootElement.map { parseSingleDocumentElement(it.jsonObject, warnings) }
            }
            is JsonObject -> {
                bundleSubject = rootElement["subject"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty()
                bundleOutlineTitle = rootElement["outline_title"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty()
                val bundleArr = rootElement["lessons"] ?: rootElement["mindmaps"]
                if (bundleArr is JsonArray) {
                    require(bundleArr.isNotEmpty()) { "Danh sách bài học trong JSON đang trống." }
                    bundleArr.map {
                        parseSingleDocumentElement(
                            it.jsonObject,
                            warnings,
                            fallbackSubject = bundleSubject,
                            fallbackOutlineTitle = bundleOutlineTitle,
                        )
                    }
                } else {
                    listOf(
                        parseSingleDocumentElement(
                            rootElement,
                            warnings,
                            fallbackSubject = bundleSubject,
                            fallbackOutlineTitle = bundleOutlineTitle,
                        ),
                    )
                }
            }
            else -> throw IllegalArgumentException("JSON gốc phải là Object hoặc Array.")
        }
        return ParseImportResult(
            documents = docs,
            warnings = warnings,
            defaultSubject = bundleSubject,
            defaultOutlineTitle = bundleOutlineTitle,
        )
    }

    private fun extractOutlineFromDescription(desc: String): String {
        val marker = "Bộ đề cương:"
        val idx = desc.indexOf(marker)
        if (idx < 0) return ""
        return desc.substring(idx + marker.length).trim()
    }

    private fun parseSingleDocumentElement(
        obj: JsonObject,
        warnings: MutableList<String>,
        fallbackSubject: String = "",
        fallbackOutlineTitle: String = "",
    ): MindmapDocument {
        val schemaVer = obj["schema_version"]?.jsonPrimitive?.contentOrNull ?: "1.0"
        val rootObj = obj["root"]?.jsonObject
            ?: throw IllegalArgumentException("Thiếu đối tượng 'root' trong dữ liệu Mindmap.")

        val seenIds = mutableSetOf<String>()
        val rootNode = parseNode(rootObj, seenIds, warnings)

        val docTitle = obj["title"]?.jsonPrimitive?.contentOrNull?.trim()
            ?.takeIf { it.isNotEmpty() } ?: rootNode.title
        val desc = obj["description"]?.jsonPrimitive?.contentOrNull?.trim() ?: ""
        val docSubject = obj["subject"]?.jsonPrimitive?.contentOrNull?.trim()
            ?.takeIf { it.isNotEmpty() } ?: fallbackSubject
        val docOutline = obj["outline_title"]?.jsonPrimitive?.contentOrNull?.trim()
            ?.takeIf { it.isNotEmpty() }
            ?: fallbackOutlineTitle.ifBlank { extractOutlineFromDescription(desc) }
        val orderIndex = (obj["order_index"] as? JsonPrimitive)?.intOrNull ?: 0
        val isFavorite = (obj["is_favorite"] as? JsonPrimitive)?.booleanOrNull ?: false
        val wordBank = parseWordBank(obj["word_bank"])
        val explanations = parseExplanations(obj["ai_explanations"])

        return MindmapDocument(
            schemaVersion = schemaVer,
            title = docTitle,
            description = desc,
            root = rootNode,
            subject = docSubject,
            outlineTitle = docOutline,
            orderIndex = orderIndex,
            isFavorite = isFavorite,
            wordBank = wordBank,
            explanations = explanations,
        )
    }

    private fun parseWordBank(el: JsonElement?): List<String> {
        val arr = el as? JsonArray ?: return emptyList()
        val seen = mutableSetOf<String>()
        val result = mutableListOf<String>()
        for (item in arr) {
            val s = (item as? JsonPrimitive)?.contentOrNull?.trim().orEmpty()
            val key = s.lowercase()
            if (s.isNotEmpty() && seen.add(key)) {
                result.add(s)
            }
        }
        return result
    }

    private fun parseExplanations(el: JsonElement?): List<ProfessorExplanationItem> {
        val out = mutableListOf<ProfessorExplanationItem>()
        when (el) {
            is JsonObject -> {
                for ((key, v) in el) {
                    val itemObj = v as? JsonObject ?: continue
                    val contentMd = itemObj["content_md"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty()
                    if (contentMd.isEmpty()) continue
                    out.add(
                        ProfessorExplanationItem(
                            key = key.trim().ifEmpty { "lecture_${out.size + 1}" },
                            mode = itemObj["mode"]?.jsonPrimitive?.contentOrNull?.trim()
                                ?.ifBlank { null } ?: "deep_mechanism",
                            focusNodeId = itemObj["focus_node_id"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty(),
                            focusTitle = itemObj["focus_title"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty(),
                            contentMd = contentMd,
                            source = itemObj["source"]?.jsonPrimitive?.contentOrNull?.trim()
                                ?.ifBlank { null } ?: "ai",
                            updatedAt = itemObj["updated_at"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty(),
                        ),
                    )
                }
            }
            is JsonArray -> {
                el.forEachIndexed { idx, v ->
                    val itemObj = v as? JsonObject ?: return@forEachIndexed
                    val contentMd = itemObj["content_md"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty()
                    if (contentMd.isEmpty()) return@forEachIndexed
                    val mode = itemObj["mode"]?.jsonPrimitive?.contentOrNull?.trim()
                        ?.ifBlank { null } ?: "deep_mechanism"
                    val focusId = itemObj["focus_node_id"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty()
                    val key = itemObj["key"]?.jsonPrimitive?.contentOrNull?.trim()
                        ?.ifBlank { null } ?: "$mode:${focusId.ifBlank { "all_${idx + 1}" }}"
                    out.add(
                        ProfessorExplanationItem(
                            key = key,
                            mode = mode,
                            focusNodeId = focusId,
                            focusTitle = itemObj["focus_title"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty(),
                            contentMd = contentMd,
                            source = itemObj["source"]?.jsonPrimitive?.contentOrNull?.trim()
                                ?.ifBlank { null } ?: "ai",
                            updatedAt = itemObj["updated_at"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty(),
                        ),
                    )
                }
            }
            else -> Unit
        }
        return out
    }

    private fun parseNode(
        obj: JsonObject,
        seenIds: MutableSet<String>,
        warnings: MutableList<String>,
    ): MindmapNode {
        val title = obj["title"]?.jsonPrimitive?.contentOrNull?.trim()
            ?.takeIf { it.isNotEmpty() }
            ?: throw IllegalArgumentException("Phát hiện node thiếu trường 'title' hợp lệ.")

        var nodeId = obj["id"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty()
        if (nodeId.isEmpty() || nodeId in seenIds) {
            val repaired = "node_${UUID.randomUUID().toString().take(8)}"
            warnings.add("Đã cấp lại ID '$repaired' cho node '$title'.")
            nodeId = repaired
        }
        seenIds.add(nodeId)

        val summary = obj["summary"]?.jsonPrimitive?.contentOrNull?.trim() ?: ""
        val detail = obj["detail"]?.jsonPrimitive?.contentOrNull?.trim() ?: ""
        val notes = obj["notes"]?.jsonPrimitive?.contentOrNull?.trim() ?: ""
        val color = obj["color"]?.jsonPrimitive?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }
        val icon = obj["icon"]?.jsonPrimitive?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

        val keywords = (obj["keywords"] as? JsonArray)
            ?.mapNotNull { it.jsonPrimitive.contentOrNull?.trim()?.takeIf { k -> k.isNotEmpty() } }
            ?: emptyList()

        val sourceRefs = (obj["source_refs"] as? JsonArray)?.mapNotNull { el ->
            when (el) {
                is JsonPrimitive -> el.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }
                    ?.let { SourceRefItem(title = it) }
                is JsonObject -> {
                    val refTitle = el["title"]?.jsonPrimitive?.contentOrNull?.trim()
                    if (!refTitle.isNullOrEmpty()) {
                        SourceRefItem(
                            title = refTitle,
                            page = el["page"]?.jsonPrimitive?.contentOrNull?.trim(),
                            chapter = el["chapter"]?.jsonPrimitive?.contentOrNull?.trim(),
                            excerpt = el["excerpt"]?.jsonPrimitive?.contentOrNull?.trim(),
                        )
                    } else null
                }
                else -> null
            }
        } ?: emptyList()

        val children = (obj["children"] as? JsonArray)?.map { childEl ->
            parseNode(childEl.jsonObject, seenIds, warnings)
        } ?: emptyList()

        return MindmapNode(
            id = nodeId,
            title = title,
            summary = summary,
            detail = detail,
            keywords = keywords,
            sourceRefs = sourceRefs,
            notes = notes,
            color = color,
            icon = icon,
            children = children,
        )
    }

    fun serializeToSchemaJson(doc: MindmapDocument): String {
        val rootJson = buildJsonObject {
            put("schema_version", doc.schemaVersion.ifBlank { "1.0" })
            put("title", doc.title)
            put("description", doc.description)
            if (doc.subject.isNotBlank()) put("subject", doc.subject)
            if (doc.outlineTitle.isNotBlank()) put("outline_title", doc.outlineTitle)
            if (doc.orderIndex > 0) put("order_index", doc.orderIndex)
            if (doc.isFavorite) put("is_favorite", true)
            if (doc.wordBank.isNotEmpty()) {
                put("word_bank", buildJsonArray { doc.wordBank.forEach { add(JsonPrimitive(it)) } })
            }
            if (doc.explanations.isNotEmpty()) {
                put(
                    "ai_explanations",
                    buildJsonObject {
                        doc.explanations.forEach { exp ->
                            put(
                                exp.key,
                                buildJsonObject {
                                    put("mode", exp.mode)
                                    put("focus_node_id", exp.focusNodeId)
                                    put("focus_title", exp.focusTitle)
                                    put("content_md", exp.contentMd)
                                    put("source", exp.source)
                                    put("updated_at", exp.updatedAt)
                                },
                            )
                        }
                    },
                )
            }
            put("root", nodeToJson(doc.root))
        }
        return json.encodeToString(JsonElement.serializer(), rootJson)
    }

    private fun nodeToJson(node: MindmapNode): JsonObject = buildJsonObject {
        put("id", node.id)
        put("title", node.title)
        put("summary", node.summary)
        put("detail", node.detail)
        put("keywords", buildJsonArray { node.keywords.forEach { add(JsonPrimitive(it)) } })
        put(
            "source_refs",
            buildJsonArray {
                node.sourceRefs.forEach { ref ->
                    if (ref.page.isNullOrBlank() && ref.chapter.isNullOrBlank() && ref.excerpt.isNullOrBlank()) {
                        add(JsonPrimitive(ref.title))
                    } else {
                        add(
                            buildJsonObject {
                                put("title", ref.title)
                                if (!ref.page.isNullOrBlank()) put("page", ref.page)
                                if (!ref.chapter.isNullOrBlank()) put("chapter", ref.chapter)
                                if (!ref.excerpt.isNullOrBlank()) put("excerpt", ref.excerpt)
                            },
                        )
                    }
                }
            },
        )
        put("notes", node.notes)
        if (!node.color.isNullOrBlank()) put("color", node.color)
        if (!node.icon.isNullOrBlank()) put("icon", node.icon)
        put("children", buildJsonArray { node.children.forEach { add(nodeToJson(it)) } })
    }

    fun encodeStoredLesson(record: LessonRecord): String {
        val stored = StoredLessonFile(
            id = record.id,
            title = record.title,
            subject = record.subject,
            outlineTitle = record.outlineTitle,
            description = record.description,
            status = record.status,
            isFavorite = record.isFavorite,
            themeId = record.themeId,
            expandedNodeIds = record.expandedNodeIds.toList(),
            sourceFileName = record.sourceFileName,
            orderIndex = record.orderIndex,
            lastViewedAtMillis = record.lastViewedAtMillis,
            importedAtMillis = record.importedAtMillis,
            updatedAtMillis = record.updatedAtMillis,
            root = toStoredNode(record.document.root),
            wordBank = record.document.wordBank,
            explanations = record.document.explanations,
        )
        return json.encodeToString(StoredLessonFile.serializer(), stored)
    }

    fun decodeStoredLesson(raw: String): LessonRecord {
        val stored = json.decodeFromString(StoredLessonFile.serializer(), raw)
        val root = fromStoredNode(stored.root)
        val resolvedOutline = stored.outlineTitle.ifBlank {
            extractOutlineFromDescription(stored.description)
        }
        return LessonRecord(
            id = stored.id,
            title = stored.title,
            subject = stored.subject,
            outlineTitle = resolvedOutline,
            description = stored.description,
            status = stored.status,
            isFavorite = stored.isFavorite,
            themeId = stored.themeId,
            expandedNodeIds = stored.expandedNodeIds.toSet(),
            sourceFileName = stored.sourceFileName,
            orderIndex = stored.orderIndex,
            lastViewedAtMillis = stored.lastViewedAtMillis,
            importedAtMillis = stored.importedAtMillis,
            updatedAtMillis = stored.updatedAtMillis,
            document = MindmapDocument(
                schemaVersion = "1.0",
                title = stored.title,
                description = stored.description,
                root = root,
                subject = stored.subject,
                outlineTitle = resolvedOutline,
                orderIndex = stored.orderIndex,
                isFavorite = stored.isFavorite,
                wordBank = stored.wordBank,
                explanations = stored.explanations,
            ),
        )
    }

    private fun toStoredNode(n: MindmapNode): StoredMindmapNode = StoredMindmapNode(
        id = n.id,
        title = n.title,
        summary = n.summary,
        detail = n.detail,
        keywords = n.keywords,
        sourceRefs = n.sourceRefs.map {
            StoredSourceRef(title = it.title, page = it.page, chapter = it.chapter, excerpt = it.excerpt)
        },
        notes = n.notes,
        color = n.color,
        icon = n.icon,
        children = n.children.map { toStoredNode(it) },
    )

    private fun fromStoredNode(n: StoredMindmapNode): MindmapNode = MindmapNode(
        id = n.id,
        title = n.title,
        summary = n.summary,
        detail = n.detail,
        keywords = n.keywords,
        sourceRefs = n.sourceRefs.map {
            SourceRefItem(title = it.title, page = it.page, chapter = it.chapter, excerpt = it.excerpt)
        },
        notes = n.notes,
        color = n.color,
        icon = n.icon,
        children = n.children.map { fromStoredNode(it) },
    )
}
