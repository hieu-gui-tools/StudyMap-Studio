package com.studymap.android.mindmap

import com.studymap.android.data.JsonMindmapParser
import com.studymap.android.model.MindmapNode
import kotlin.math.ceil
import kotlin.math.max
import kotlin.math.min

data class AndroidNodeBox(
    val nodeId: String,
    val x: Float,
    val y: Float,
    val width: Float,
    val height: Float,
    val depth: Int,
    val childCount: Int,
    val isExpanded: Boolean,
    val branchIndex: Int,
) {
    val right: Float get() = x + width
    val bottom: Float get() = y + height
    val centerY: Float get() = y + height / 2f
}

data class AndroidEdge(
    val parentId: String,
    val childId: String,
    val branchIndex: Int,
)

data class AndroidLayoutResult(
    val boxes: Map<String, AndroidNodeBox>,
    val visibleNodes: List<MindmapNode>,
    val edges: List<AndroidEdge>,
    val minX: Float,
    val minY: Float,
    val maxX: Float,
    val maxY: Float,
) {
    val totalWidth: Float get() = max(120f, maxX - minX)
    val totalHeight: Float get() = max(120f, maxY - minY)
}

data class AndroidLayoutConfig(
    val levelGap: Float = 76f,
    val siblingGap: Float = 18f,
    val branchGap: Float = 32f,
    val minWidth: Float = 185f,
    val maxWidth: Float = 270f,
    val rootMinWidth: Float = 220f,
    val rootMaxWidth: Float = 295f,
)

object HorizontalTreeLayoutEngine {

    fun compute(
        root: MindmapNode,
        expandedIds: Set<String>,
        config: AndroidLayoutConfig = AndroidLayoutConfig(),
    ): AndroidLayoutResult {
        val visibleNodes = mutableListOf<MindmapNode>()
        val visibleIds = mutableListOf<String>()
        val depths = mutableMapOf<String, Int>()
        val branchMap = mutableMapOf<String, Int>()
        val visibleChildren = mutableMapOf<String, List<String>>()
        val edges = mutableListOf<AndroidEdge>()
        val nodeLookup = mutableMapOf<String, MindmapNode>()

        fun visitVisible(node: MindmapNode, depth: Int, branchIdx: Int) {
            nodeLookup[node.id] = node
            visibleNodes.add(node)
            visibleIds.add(node.id)
            depths[node.id] = depth
            branchMap[node.id] = branchIdx

            val visChildren = mutableListOf<String>()
            if (node.id in expandedIds && node.children.isNotEmpty()) {
                node.children.forEachIndexed { idx, ch ->
                    val chBranch = if (depth == 0) idx else branchIdx
                    visChildren.add(ch.id)
                    edges.add(AndroidEdge(parentId = node.id, childId = ch.id, branchIndex = chBranch))
                    visitVisible(ch, depth + 1, chBranch)
                }
            }
            visibleChildren[node.id] = visChildren
        }

        visitVisible(root, 0, 0)

        val sizes = mutableMapOf<String, Pair<Float, Float>>()
        for (node in visibleNodes) {
            val isRoot = node.id == root.id
            val isExp = node.id in expandedIds && node.children.isNotEmpty()
            sizes[node.id] = measureNodeCard(node, isRoot, isExp, config)
        }

        val maxWidthByDepth = mutableMapOf<Int, Float>()
        for (nid in visibleIds) {
            val d = depths[nid] ?: 0
            val w = sizes[nid]?.first ?: config.minWidth
            if (w > (maxWidthByDepth[d] ?: 0f)) {
                maxWidthByDepth[d] = w
            }
        }

        val maxDepth = depths.values.maxOrNull() ?: 0
        val colX = mutableMapOf(0 to 0f)
        for (d in 1..maxDepth) {
            val prevX = colX[d - 1] ?: 0f
            val prevW = maxWidthByDepth[d - 1] ?: config.minWidth
            colX[d] = prevX + prevW + config.levelGap
        }

        val subtreeHeights = mutableMapOf<String, Float>()
        fun calcSubtreeHeight(nid: String): Float {
            val nodeH = sizes[nid]?.second ?: 64f
            val children = visibleChildren[nid].orEmpty()
            if (children.isEmpty()) {
                subtreeHeights[nid] = nodeH
                return nodeH
            }
            val gap = if ((depths[nid] ?: 0) == 0) config.branchGap else config.siblingGap
            val childrenTotal = children.sumOf { calcSubtreeHeight(it).toDouble() }.toFloat() +
                gap * (children.size - 1)
            val total = max(nodeH, childrenTotal)
            subtreeHeights[nid] = total
            return total
        }
        calcSubtreeHeight(root.id)

        val rawY = mutableMapOf<String, Float>()
        fun placeY(nid: String, topY: Float) {
            val nodeH = sizes[nid]?.second ?: 64f
            val subH = subtreeHeights[nid] ?: nodeH
            val children = visibleChildren[nid].orEmpty()
            if (children.isEmpty()) {
                rawY[nid] = topY + (subH - nodeH) / 2f
                return
            }
            val gap = if ((depths[nid] ?: 0) == 0) config.branchGap else config.siblingGap
            val childrenTotal = children.sumOf { (subtreeHeights[it] ?: 0f).toDouble() }.toFloat() +
                gap * (children.size - 1)
            var cursor = topY + max(0f, (subH - childrenTotal) / 2f)
            for (cid in children) {
                placeY(cid, cursor)
                cursor += (subtreeHeights[cid] ?: 64f) + gap
            }
            val firstCenter = (rawY[children.first()] ?: 0f) + (sizes[children.first()]?.second ?: 64f) / 2f
            val lastCenter = (rawY[children.last()] ?: 0f) + (sizes[children.last()]?.second ?: 64f) / 2f
            rawY[nid] = (firstCenter + lastCenter) / 2f - nodeH / 2f
        }
        placeY(root.id, 0f)

        val rootCenterY = (rawY[root.id] ?: 0f) + (sizes[root.id]?.second ?: 72f) / 2f
        val boxes = mutableMapOf<String, AndroidNodeBox>()
        for (nid in visibleIds) {
            val node = nodeLookup.getValue(nid)
            val d = depths[nid] ?: 0
            val (w, h) = sizes.getValue(nid)
            val x = colX[d] ?: 0f
            val y = (rawY[nid] ?: 0f) - rootCenterY
            boxes[nid] = AndroidNodeBox(
                nodeId = nid,
                x = x,
                y = y,
                width = w,
                height = h,
                depth = d,
                childCount = node.children.size,
                isExpanded = nid in expandedIds && node.children.isNotEmpty(),
                branchIndex = branchMap[nid] ?: 0,
            )
        }

        val minX = boxes.values.minOfOrNull { it.x } ?: 0f
        val minY = boxes.values.minOfOrNull { it.y } ?: 0f
        val maxX = boxes.values.maxOfOrNull { it.right } ?: 240f
        val maxY = boxes.values.maxOfOrNull { it.bottom } ?: 120f

        return AndroidLayoutResult(
            boxes = boxes,
            visibleNodes = visibleNodes,
            edges = edges,
            minX = minX,
            minY = minY,
            maxX = maxX,
            maxY = maxY,
        )
    }

    private fun measureNodeCard(
        node: MindmapNode,
        isRoot: Boolean,
        isExpanded: Boolean,
        cfg: AndroidLayoutConfig,
    ): Pair<Float, Float> {
        val minW = if (isRoot) cfg.rootMinWidth else cfg.minWidth
        val maxW = if (isRoot) cfg.rootMaxWidth else cfg.maxWidth

        val titleText = if (!node.icon.isNullOrBlank()) "${node.icon} ${node.title}" else node.title
        val charPx = if (isRoot) 9.4f else 8.6f
        val extraRight = if (node.children.isNotEmpty()) 42f else 16f
        val estW = titleText.length * charPx + 34f + extraRight
        val width = max(minW, min(maxW, estW))

        val innerW = max(95f, width - 36f - if (node.children.isNotEmpty()) 16f else 0f)
        val charsPerLine = max(13, (innerW / charPx).toInt())
        val titleLines = min(3, max(1, ceil(titleText.length / charsPerLine.toDouble()).toInt()))
        val lineH = if (isRoot) 22f else 20f
        var height = 24f + titleLines * lineH

        val showSummary = node.summary.isNotBlank() && (isExpanded || node.children.isEmpty() || isRoot)
        if (showSummary) {
            val sumCharsPerLine = max(15, (innerW / 7.6f).toInt())
            val sumLines = min(3, max(1, ceil(node.summary.length / sumCharsPerLine.toDouble()).toInt()))
            height += 6f + sumLines * 17f
        }

        if (node.children.isNotEmpty()) {
            height += 32f
        }

        val minH = when {
            isRoot -> 84f
            node.children.isNotEmpty() -> 76f
            else -> 54f
        }
        return width to max(minH, height)
    }

    fun computeExpandToLevel(root: MindmapNode, maxLevel: Int): Set<String> {
        if (maxLevel <= 0) return emptySet()
        val result = mutableSetOf<String>()
        fun walk(node: MindmapNode, depth: Int) {
            if (depth < maxLevel && node.children.isNotEmpty()) {
                result.add(node.id)
                node.children.forEach { walk(it, depth + 1) }
            }
        }
        walk(root, 0)
        return result
    }

    fun computeExpandAll(root: MindmapNode): Set<String> {
        val result = mutableSetOf<String>()
        fun walk(node: MindmapNode) {
            if (node.children.isNotEmpty()) {
                result.add(node.id)
                node.children.forEach { walk(it) }
            }
        }
        walk(root)
        return result
    }

    fun computeExpandNextLevel(root: MindmapNode, currentExpanded: Set<String>): Set<String> {
        val frontier = mutableListOf<Pair<String, Int>>()
        fun walk(node: MindmapNode, depth: Int) {
            if (node.id in currentExpanded && node.children.isNotEmpty()) {
                node.children.forEach { walk(it, depth + 1) }
            } else if (node.children.isNotEmpty()) {
                frontier.add(node.id to depth)
            }
        }
        walk(root, 0)
        if (frontier.isEmpty()) return currentExpanded
        val minDepth = frontier.minOf { it.second }
        return currentExpanded + frontier.filter { it.second == minDepth }.map { it.first }
    }

    fun computeAncestorPath(root: MindmapNode, targetId: String?): Set<String> {
        if (targetId == null) return emptySet()
        val path = mutableListOf<String>()
        fun dfs(node: MindmapNode): Boolean {
            path.add(node.id)
            if (node.id == targetId) return true
            for (ch in node.children) {
                if (dfs(ch)) return true
            }
            path.removeAt(path.lastIndex)
            return false
        }
        return if (dfs(root)) path.toSet() else emptySet()
    }

    fun computeAncestorsToExpand(root: MindmapNode, targetId: String): Set<String> {
        val path = computeAncestorPath(root, targetId)
        return path - targetId
    }

    fun searchNodes(root: MindmapNode, query: String): List<String> {
        val normQ = JsonMindmapParser.normalizeVietnamese(query)
        if (normQ.isEmpty()) return emptyList()
        val hits = mutableListOf<String>()
        fun walk(node: MindmapNode) {
            val hay = JsonMindmapParser.normalizeVietnamese(
                "${node.title} ${node.summary} ${node.detail} ${node.notes} ${node.keywords.joinToString(" ")}",
            )
            if (normQ in hay) hits.add(node.id)
            node.children.forEach { walk(it) }
        }
        walk(root)
        return hits
    }
}
