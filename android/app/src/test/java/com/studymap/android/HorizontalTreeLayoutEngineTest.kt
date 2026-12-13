package com.studymap.android

import com.studymap.android.mindmap.AndroidLayoutConfig
import com.studymap.android.mindmap.HorizontalTreeLayoutEngine
import com.studymap.android.model.MindmapNode
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class HorizontalTreeLayoutEngineTest {

    private fun buildSampleTree(branchCount: Int = 5, childrenPerBranch: Int = 5, grandchildren: Int = 4): MindmapNode {
        val level1 = (1..branchCount).map { b ->
            val level2 = (1..childrenPerBranch).map { c ->
                val level3 = (1..grandchildren).map { g ->
                    MindmapNode(
                        id = "n_${b}_${c}_${g}",
                        title = "Ý chi tiết $b.$c.$g",
                        summary = "Mô tả ngắn cho ý $b.$c.$g giúp kiểm tra kích thước biến thiên.",
                    )
                }
                MindmapNode(
                    id = "n_${b}_${c}",
                    title = "Ý phụ $b.$c",
                    summary = "Tóm tắt nhánh $b.$c",
                    children = level3,
                )
            }
            MindmapNode(
                id = "n_${b}",
                title = "Nhánh chính $b",
                summary = "Nội dung trọng tâm của nhánh $b",
                children = level2,
            )
        }
        return MindmapNode(
            id = "root",
            title = "Chủ đề lớn",
            summary = "Cây kiểm thử hơn 100 node",
            children = level1,
        )
    }

    @Test
    fun largeTreeLayout_hasZeroBoundingBoxOverlapsAndLeftToRightOrder() {
        val root = buildSampleTree(branchCount = 5, childrenPerBranch = 5, grandchildren = 4)
        // 1 + 5 + 25 + 100 = 131 nodes
        val expanded = HorizontalTreeLayoutEngine.computeExpandAll(root)
        val result = HorizontalTreeLayoutEngine.compute(root, expanded, AndroidLayoutConfig())

        assertEquals(131, result.boxes.size)

        val boxList = result.boxes.values.toList()
        for (i in boxList.indices) {
            for (j in i + 1 until boxList.size) {
                val a = boxList[i]
                val b = boxList[j]
                val overlapsX = a.x < b.right && a.right > b.x
                val overlapsY = a.y < b.bottom && a.bottom > b.y
                assertFalse(
                    "Nodes ${a.nodeId} and ${b.nodeId} overlap!",
                    overlapsX && overlapsY,
                )
            }
        }

        for (edge in result.edges) {
            val parentBox = result.boxes.getValue(edge.parentId)
            val childBox = result.boxes.getValue(edge.childId)
            assertTrue(
                "Child ${edge.childId} must lie to the right of parent ${edge.parentId}",
                childBox.x > parentBox.right,
            )
        }
    }

    @Test
    fun progressiveExpandHelpers_workByDepthAndNextLevel() {
        val root = buildSampleTree(branchCount = 2, childrenPerBranch = 2, grandchildren = 2)

        val lvl0 = HorizontalTreeLayoutEngine.computeExpandToLevel(root, 0)
        assertTrue(lvl0.isEmpty())
        assertEquals(1, HorizontalTreeLayoutEngine.compute(root, lvl0).boxes.size)

        val lvl1 = HorizontalTreeLayoutEngine.computeExpandToLevel(root, 1)
        assertEquals(setOf("root"), lvl1)
        assertEquals(3, HorizontalTreeLayoutEngine.compute(root, lvl1).boxes.size)

        val lvl2 = HorizontalTreeLayoutEngine.computeExpandNextLevel(root, lvl1)
        assertEquals(setOf("root", "n_1", "n_2"), lvl2)
        assertEquals(7, HorizontalTreeLayoutEngine.compute(root, lvl2).boxes.size)
    }

    @Test
    fun ancestorPathAndSearch_supportVietnameseNoDiacritics() {
        val root = MindmapNode(
            id = "root",
            title = "Sinh lý hô hấp",
            children = listOf(
                MindmapNode(
                    id = "a",
                    title = "Thông khí phổi",
                    children = listOf(
                        MindmapNode(id = "a1", title = "Cơ chế hít vào gắng sức"),
                    ),
                ),
            ),
        )

        val matches = HorizontalTreeLayoutEngine.searchNodes(root, "hit vao")
        assertEquals(listOf("a1"), matches)

        val path = HorizontalTreeLayoutEngine.computeAncestorPath(root, "a1")
        assertEquals(setOf("root", "a", "a1"), path)
    }

    @Test
    fun parentNodes_exposeChildCountAndReserveExtraHeightForBadge() {
        val leafOnly = MindmapNode(id = "leaf", title = "Khái niệm ngắn")
        val parentSameTitle = MindmapNode(
            id = "parent",
            title = "Khái niệm ngắn",
            children = listOf(MindmapNode(id = "c1", title = "Ý nhỏ 1")),
        )
        val root = MindmapNode(
            id = "root",
            title = "Chủ đề",
            children = listOf(leafOnly, parentSameTitle),
        )

        val layout = HorizontalTreeLayoutEngine.compute(root, expandedIds = setOf("root"))
        val rootBox = layout.boxes.getValue("root")
        val leafBox = layout.boxes.getValue("leaf")
        val parentBox = layout.boxes.getValue("parent")

        assertEquals(2, rootBox.childCount)
        assertEquals(0, leafBox.childCount)
        assertEquals(1, parentBox.childCount)
        assertTrue(rootBox.height >= 84f)
        assertTrue(parentBox.height >= 76f)
        assertTrue(parentBox.height > leafBox.height)
    }

    @Test
    fun hideRevealDefault_expandsOnlyLevel1AndKeepsDeeperBranchesCollapsed() {
        val root = buildSampleTree(branchCount = 3, childrenPerBranch = 3, grandchildren = 2)
        val level1Exp = HorizontalTreeLayoutEngine.computeExpandToLevel(root, 1)
        val layout = HorizontalTreeLayoutEngine.compute(root, level1Exp)

        assertEquals(setOf("root"), level1Exp)
        // Only root + 3 direct level-1 children visible (depth 2 and 3 remain collapsed)
        assertEquals(4, layout.visibleNodes.size)
        assertEquals(listOf("root", "n_1", "n_2", "n_3"), layout.visibleNodes.map { it.id })
    }
}
