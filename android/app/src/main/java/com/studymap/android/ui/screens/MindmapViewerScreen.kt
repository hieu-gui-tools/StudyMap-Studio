package com.studymap.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Fullscreen
import androidx.compose.material.icons.filled.FullscreenExit
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Palette
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material.icons.outlined.StarOutline
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.studymap.android.mindmap.AndroidNodeBox
import com.studymap.android.mindmap.HorizontalTreeLayoutEngine
import com.studymap.android.model.LessonRecord
import com.studymap.android.model.MindmapNode
import com.studymap.android.ui.theme.MindmapThemeSpec
import com.studymap.android.ui.theme.MindmapThemes
import com.studymap.android.ui.viewmodel.ActiveLessonTab
import com.studymap.android.ui.viewmodel.StudyMapUiState
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MindmapViewerScreen(
    lesson: LessonRecord,
    state: StudyMapUiState,
    onBack: () -> Unit,
    onSelectTab: (ActiveLessonTab) -> Unit,
    onToggleExpand: (String) -> Unit,
    onCollapseAll: () -> Unit,
    onExpandLevel: (Int) -> Unit,
    onExpandAll: () -> Unit,
    onExpandNextLevel: () -> Unit,
    onSelectNode: (String) -> Unit,
    onToggleHideReveal: () -> Unit,
    onRevealAll: () -> Unit,
    onSelectTheme: (String) -> Unit,
    onToggleFavorite: () -> Unit,
    onNavigateLesson: (Int) -> Unit,
    onSearchQueryChange: (String) -> Unit,
    onStepSearch: (Int) -> Unit,
    onSaveNodeNote: (nodeId: String, note: String) -> Unit,
    onShareJson: () -> Unit,
) {
    val theme = MindmapThemes.byId(state.globalThemeId)
    val layout = remember(lesson.id, lesson.document.root, state.expandedNodeIds) {
        HorizontalTreeLayoutEngine.compute(lesson.document.root, state.expandedNodeIds)
    }
    val ancestorPath = remember(lesson.document.root, state.selectedNodeId) {
        HorizontalTreeLayoutEngine.computeAncestorPath(lesson.document.root, state.selectedNodeId)
    }

    var showSearchBar by remember { mutableStateOf(false) }
    var showThemeMenu by remember { mutableStateOf(false) }
    var showMoreMenu by remember { mutableStateOf(false) }
    var isFocusMode by remember { mutableStateOf(false) }
    var inspectorNode by remember { mutableStateOf<MindmapNode?>(null) }

    var zoom by remember { mutableFloatStateOf(0.95f) }
    var panOffset by remember { mutableStateOf(Offset.Zero) }
    var viewportWidthPx by remember { mutableFloatStateOf(900f) }
    var viewportHeightPx by remember { mutableFloatStateOf(1200f) }
    val density = LocalDensity.current

    fun fitToScreen() {
        val wPx = with(density) { layout.totalWidth.dp.toPx() }
        val hPx = with(density) { layout.totalHeight.dp.toPx() }
        val fitZ = min(
            1.15f,
            max(0.28f, min((viewportWidthPx - 64f) / max(1f, wPx), (viewportHeightPx - 80f) / max(1f, hPx))),
        )
        zoom = fitZ
        val centerX = with(density) { ((layout.minX + layout.maxX) / 2f).dp.toPx() }
        val centerY = with(density) { ((layout.minY + layout.maxY) / 2f).dp.toPx() }
        panOffset = Offset(viewportWidthPx / 2f - centerX * fitZ, viewportHeightPx / 2f - centerY * fitZ)
    }

    fun centerOnNode(nodeId: String) {
        val box = layout.boxes[nodeId] ?: return
        val cx = with(density) { (box.x + box.width / 2f).dp.toPx() }
        val cy = with(density) { (box.y + box.height / 2f).dp.toPx() }
        panOffset = Offset(viewportWidthPx / 2f - cx * zoom, viewportHeightPx / 2f - cy * zoom)
    }

    LaunchedEffect(lesson.id) {
        inspectorNode = null
        fitToScreen()
    }

    LaunchedEffect(state.hideRevealMode, isFocusMode) {
        if (state.hideRevealMode || isFocusMode) {
            fitToScreen()
        }
    }

    Scaffold(
        topBar = {
            if (!isFocusMode) {
                Surface(
                    tonalElevation = 2.dp,
                    shadowElevation = 2.dp,
                    color = MaterialTheme.colorScheme.surface,
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(44.dp)
                            .padding(horizontal = 4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        IconButton(onClick = onBack, modifier = Modifier.size(36.dp)) {
                            Icon(
                                Icons.AutoMirrored.Filled.ArrowBack,
                                contentDescription = "Quay lại",
                                modifier = Modifier.size(20.dp),
                            )
                        }
                        Text(
                            lesson.title,
                            modifier = Modifier
                                .weight(1f)
                                .padding(horizontal = 4.dp),
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.Bold,
                        )
                        IconButton(onClick = onToggleFavorite, modifier = Modifier.size(34.dp)) {
                            Icon(
                                if (lesson.isFavorite) Icons.Filled.Star else Icons.Outlined.StarOutline,
                                contentDescription = "Đánh dấu câu khó",
                                tint = if (lesson.isFavorite) Color(0xFFF59E0B) else MaterialTheme.colorScheme.onSurface,
                                modifier = Modifier.size(20.dp),
                            )
                        }
                        if (state.activeLessonTab == ActiveLessonTab.MINDMAP) {
                            IconButton(
                                onClick = { showSearchBar = !showSearchBar },
                                modifier = Modifier.size(34.dp),
                            ) {
                                Icon(
                                    Icons.Default.Search,
                                    contentDescription = "Tìm node",
                                    modifier = Modifier.size(20.dp),
                                )
                            }
                            IconButton(onClick = onToggleHideReveal, modifier = Modifier.size(34.dp)) {
                                Icon(
                                    if (state.hideRevealMode) Icons.Default.VisibilityOff else Icons.Default.Visibility,
                                    contentDescription = "Chế độ Ẩn/Lộ ý",
                                    tint = if (state.hideRevealMode) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface,
                                    modifier = Modifier.size(20.dp),
                                )
                            }
                        }
                        IconButton(onClick = { isFocusMode = true }, modifier = Modifier.size(34.dp)) {
                            Icon(
                                Icons.Default.Fullscreen,
                                contentDescription = "Toàn màn hình",
                                modifier = Modifier.size(20.dp),
                            )
                        }
                        Box {
                            IconButton(onClick = { showMoreMenu = true }, modifier = Modifier.size(34.dp)) {
                                Icon(
                                    Icons.Default.MoreVert,
                                    contentDescription = "Tùy chọn thêm",
                                    modifier = Modifier.size(20.dp),
                                )
                            }
                            DropdownMenu(expanded = showMoreMenu, onDismissRequest = { showMoreMenu = false }) {
                                if (state.activeLessonTab == ActiveLessonTab.MINDMAP) {
                                    DropdownMenuItem(
                                        leadingIcon = { Icon(Icons.Default.Palette, null, modifier = Modifier.size(18.dp)) },
                                        text = { Text("Theme Mindmap toàn cục") },
                                        onClick = {
                                            showMoreMenu = false
                                            showThemeMenu = true
                                        },
                                    )
                                }
                                DropdownMenuItem(
                                    leadingIcon = { Icon(Icons.Default.Share, null, modifier = Modifier.size(18.dp)) },
                                    text = { Text("Chia sẻ JSON") },
                                    onClick = {
                                        showMoreMenu = false
                                        onShareJson()
                                    },
                                )
                            }
                            DropdownMenu(expanded = showThemeMenu, onDismissRequest = { showThemeMenu = false }) {
                                MindmapThemes.all.forEach { th ->
                                    val active = th.id == state.globalThemeId
                                    DropdownMenuItem(
                                        text = {
                                            Text(
                                                if (active) "✓ ${th.name}" else th.name,
                                                fontWeight = if (active) FontWeight.Bold else FontWeight.Normal,
                                            )
                                        },
                                        onClick = {
                                            showThemeMenu = false
                                            onSelectTheme(th.id)
                                        },
                                    )
                                }
                            }
                        }
                    }
                }
            }
        },
        bottomBar = {
            if (!isFocusMode && state.activePlaylistSize > 1) {
                Surface(
                    tonalElevation = 4.dp,
                    shadowElevation = 6.dp,
                    color = MaterialTheme.colorScheme.surface,
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(38.dp)
                            .padding(horizontal = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        TextButton(
                            enabled = state.hasPreviousLesson,
                            onClick = { onNavigateLesson(-1) },
                            contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp),
                        ) {
                            Icon(
                                Icons.AutoMirrored.Filled.KeyboardArrowLeft,
                                contentDescription = null,
                                modifier = Modifier.size(16.dp),
                            )
                            Text("Trước", fontSize = 12.sp)
                        }
                        Surface(
                            shape = RoundedCornerShape(10.dp),
                            color = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.7f),
                        ) {
                            Text(
                                "Câu ${state.activePlaylistIndex + 1}/${state.activePlaylistSize}",
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 3.dp),
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = FontWeight.Bold,
                                color = MaterialTheme.colorScheme.onPrimaryContainer,
                            )
                        }
                        TextButton(
                            enabled = state.hasNextLesson,
                            onClick = { onNavigateLesson(1) },
                            contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp),
                        ) {
                            Text(
                                if (state.isLastLessonInPlaylist) "Về 1" else "Tiếp",
                                fontSize = 12.sp,
                            )
                            Icon(
                                Icons.AutoMirrored.Filled.KeyboardArrowRight,
                                contentDescription = null,
                                modifier = Modifier.size(16.dp),
                            )
                        }
                    }
                }
            }
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
        ) {
            if (!isFocusMode) {
                // Unified ultra-compact pill bar: Mode Switcher + Mindmap Level Controls
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(MaterialTheme.colorScheme.surface)
                        .horizontalScroll(rememberScrollState())
                        .padding(horizontal = 8.dp, vertical = 4.dp),
                    horizontalArrangement = Arrangement.spacedBy(5.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    LevelChip(
                        "Sơ đồ",
                        highlighted = state.activeLessonTab == ActiveLessonTab.MINDMAP,
                    ) { onSelectTab(ActiveLessonTab.MINDMAP) }
                    LevelChip(
                        "Điền ý",
                        highlighted = state.activeLessonTab == ActiveLessonTab.CLOZE_FILL,
                    ) { onSelectTab(ActiveLessonTab.CLOZE_FILL) }
                    if (lesson.document.explanations.isNotEmpty()) {
                        LevelChip(
                            "🎓 Giải thích",
                            highlighted = state.activeLessonTab == ActiveLessonTab.PROFESSOR,
                        ) { onSelectTab(ActiveLessonTab.PROFESSOR) }
                    }

                    if (state.activeLessonTab == ActiveLessonTab.MINDMAP) {
                        Box(
                            modifier = Modifier
                                .padding(horizontal = 2.dp)
                                .width(1.dp)
                                .height(18.dp)
                                .background(MaterialTheme.colorScheme.outlineVariant),
                        )
                        LevelChip("Thu gọn") { onCollapseAll() }
                        LevelChip("C1") { onExpandLevel(1) }
                        LevelChip("C2") { onExpandLevel(2) }
                        LevelChip("C3") { onExpandLevel(3) }
                        LevelChip("Mở hết") { onExpandAll() }
                        LevelChip("Tầng +", highlighted = true) { onExpandNextLevel() }
                        LevelChip("Vừa") { fitToScreen() }
                        LevelChip("Gốc") { centerOnNode(lesson.document.root.id) }
                        if (state.hideRevealMode) {
                            LevelChip("Lộ hết", highlighted = true) { onRevealAll() }
                        }
                        state.selectedNodeId?.let { selId ->
                            lesson.document.root.findNode(selId)?.let { selNode ->
                                LevelChip("Chi tiết") { inspectorNode = selNode }
                            }
                        }
                    }
                }
            }

            if (state.activeLessonTab == ActiveLessonTab.CLOZE_FILL) {
                Box(modifier = Modifier.weight(1f).fillMaxWidth()) {
                    ClozePracticeContent(
                        lesson = lesson,
                        isDarkMode = state.isDarkMode,
                        modifier = Modifier.fillMaxSize(),
                    )
                    if (isFocusMode) {
                        FocusExitOverlayButton(
                            onClick = { isFocusMode = false },
                            modifier = Modifier
                                .align(Alignment.TopEnd)
                                .padding(8.dp),
                        )
                    }
                }
            } else if (state.activeLessonTab == ActiveLessonTab.PROFESSOR && lesson.document.explanations.isNotEmpty()) {
                Box(modifier = Modifier.weight(1f).fillMaxWidth()) {
                    ProfessorExplanationContent(
                        explanations = lesson.document.explanations,
                        isDarkMode = state.isDarkMode,
                        modifier = Modifier.fillMaxSize(),
                    )
                    if (isFocusMode) {
                        FocusExitOverlayButton(
                            onClick = { isFocusMode = false },
                            modifier = Modifier
                                .align(Alignment.TopEnd)
                                .padding(8.dp),
                        )
                    }
                }
            } else {
            if (showSearchBar && !isFocusMode) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(MaterialTheme.colorScheme.surfaceVariant)
                        .padding(horizontal = 10.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    OutlinedTextField(
                        value = state.inMapSearchQuery,
                        onValueChange = {
                            onSearchQueryChange(it)
                            state.selectedNodeId?.let { sid -> centerOnNode(sid) }
                        },
                        modifier = Modifier.weight(1f),
                        singleLine = true,
                        placeholder = { Text("Tìm node (tiếng Việt không dấu)...") },
                    )
                    val hits = state.inMapSearchHits
                    Text(
                        if (hits.isEmpty()) "0/0" else "${state.inMapSearchIndex + 1}/${hits.size}",
                        style = MaterialTheme.typography.labelMedium,
                    )
                    IconButton(
                        onClick = {
                            onStepSearch(-1)
                            state.inMapSearchHits.getOrNull(
                                Math.floorMod(state.inMapSearchIndex - 1, max(1, state.inMapSearchHits.size)),
                            )?.let { centerOnNode(it) }
                        },
                    ) {
                        Icon(Icons.AutoMirrored.Filled.KeyboardArrowLeft, contentDescription = "Trước")
                    }
                    IconButton(
                        onClick = {
                            onStepSearch(1)
                            state.inMapSearchHits.getOrNull(
                                Math.floorMod(state.inMapSearchIndex + 1, max(1, state.inMapSearchHits.size)),
                            )?.let { centerOnNode(it) }
                        },
                    ) {
                        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = "Tiếp")
                    }
                    IconButton(onClick = {
                        showSearchBar = false
                        onSearchQueryChange("")
                    }) {
                        Icon(Icons.Default.Close, contentDescription = "Đóng")
                    }
                }
            }

            // Mindmap Interactive Canvas Viewport
            BoxWithConstraints(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth()
                    .background(theme.canvasBg)
                    .pointerInput(Unit) {
                        detectTransformGestures { centroid, pan, gestureZoom, _ ->
                            val oldZoom = zoom
                            val newZoom = (oldZoom * gestureZoom).coerceIn(0.25f, 2.3f)
                            val zoomFactor = newZoom / oldZoom
                            panOffset = (panOffset - centroid) * zoomFactor + centroid + pan
                            zoom = newZoom
                        }
                    },
            ) {
                viewportWidthPx = with(density) { maxWidth.toPx() }
                viewportHeightPx = with(density) { maxHeight.toPx() }

                // Subtle background dot grid
                Canvas(modifier = Modifier.fillMaxSize()) {
                    val step = 28.dp.toPx()
                    var y = 0f
                    while (y < size.height) {
                        var x = 0f
                        while (x < size.width) {
                            drawCircle(color = theme.dotColor, radius = 1.3f, center = Offset(x, y))
                            x += step
                        }
                        y += step
                    }
                }

                // Transformed World Layer
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .graphicsLayer {
                            translationX = panOffset.x
                            translationY = panOffset.y
                            scaleX = zoom
                            scaleY = zoom
                            transformOrigin = androidx.compose.ui.graphics.TransformOrigin(0f, 0f)
                        },
                ) {
                    // Edges Canvas
                    Canvas(modifier = Modifier.fillMaxSize()) {
                        for (edge in layout.edges) {
                            val pBox = layout.boxes[edge.parentId] ?: continue
                            val cBox = layout.boxes[edge.childId] ?: continue
                            val startX = pBox.right.dp.toPx() + 10.dp.toPx()
                            val startY = pBox.centerY.dp.toPx()
                            val endX = cBox.x.dp.toPx()
                            val endY = cBox.centerY.dp.toPx()
                            val dx = max(24.dp.toPx(), (endX - startX) * 0.52f)
                            val branchColor = theme.branchPalette[edge.branchIndex % theme.branchPalette.size]
                            val highlighted = edge.parentId in ancestorPath && edge.childId in ancestorPath

                            val path = Path().apply {
                                moveTo(startX, startY)
                                cubicTo(startX + dx, startY, endX - dx, endY, endX, endY)
                            }
                            drawPath(
                                path = path,
                                color = branchColor.copy(alpha = if (highlighted) 0.96f else 0.72f),
                                style = Stroke(
                                    width = if (highlighted) 3.2.dp.toPx() else 2.1.dp.toPx(),
                                    cap = StrokeCap.Round,
                                ),
                            )
                        }
                    }

                    // Positioned Node Cards
                    val hitSet = state.inMapSearchHits.toSet()
                    val activeHit = state.inMapSearchHits.getOrNull(state.inMapSearchIndex)
                    for (node in layout.visibleNodes) {
                        val box = layout.boxes[node.id] ?: continue
                        val isRoot = node.id == lesson.document.root.id
                        val branchColor = if (isRoot) {
                            theme.rootBorder
                        } else {
                            theme.branchPalette[box.branchIndex % theme.branchPalette.size]
                        }
                        MindmapNodeCard(
                            node = node,
                            box = box,
                            isRoot = isRoot,
                            isSelected = node.id == state.selectedNodeId,
                            isSearchHit = node.id in hitSet,
                            isActiveHit = node.id == activeHit,
                            isMasked = node.id in state.maskedNodeIds,
                            theme = theme,
                            branchColor = branchColor,
                            onTapCard = {
                                val wasMasked = node.id in state.maskedNodeIds
                                val alreadySelected = state.selectedNodeId == node.id
                                onSelectNode(node.id)
                                if (!wasMasked && alreadySelected) {
                                    inspectorNode = node
                                }
                            },
                            onToggleExpand = { onToggleExpand(node.id) },
                        )
                    }
                }

                if (isFocusMode) {
                    FocusExitOverlayButton(
                        onClick = { isFocusMode = false },
                        modifier = Modifier
                            .align(Alignment.TopEnd)
                            .padding(8.dp),
                    )
                }
            }
            }
        }
    }

    inspectorNode?.let { node ->
        val freshNode = lesson.document.root.findNode(node.id) ?: node
        NodeInspectorSheet(
            node = freshNode,
            onDismiss = { inspectorNode = null },
            onSaveNote = { newNote -> onSaveNodeNote(freshNode.id, newNote) },
            onJumpChild = { child ->
                if (freshNode.id !in state.expandedNodeIds) {
                    onToggleExpand(freshNode.id)
                }
                onSelectNode(child.id)
                inspectorNode = child
            },
        )
    }
}

@Composable
private fun FocusExitOverlayButton(
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        modifier = modifier.clickable(onClick = onClick),
        shape = RoundedCornerShape(16.dp),
        color = MaterialTheme.colorScheme.surface.copy(alpha = 0.88f),
        shadowElevation = 4.dp,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Icon(
                Icons.Default.FullscreenExit,
                contentDescription = "Hiện thanh công cụ",
                modifier = Modifier.size(16.dp),
                tint = MaterialTheme.colorScheme.primary,
            )
            Text(
                "Hiện thanh",
                fontSize = 11.sp,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onSurface,
            )
        }
    }
}

@Composable
private fun LevelChip(
    label: String,
    highlighted: Boolean = false,
    onClick: () -> Unit,
) {
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = if (highlighted) {
            MaterialTheme.colorScheme.primaryContainer
        } else {
            MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.72f)
        },
        border = BorderStroke(
            1.dp,
            if (highlighted) MaterialTheme.colorScheme.primary.copy(alpha = 0.6f)
            else MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.75f),
        ),
        modifier = Modifier.clickable(onClick = onClick),
    ) {
        Text(
            text = label,
            fontSize = 11.5.sp,
            maxLines = 1,
            fontWeight = if (highlighted) FontWeight.SemiBold else FontWeight.Medium,
            color = if (highlighted) {
                MaterialTheme.colorScheme.onPrimaryContainer
            } else {
                MaterialTheme.colorScheme.onSurfaceVariant
            },
            modifier = Modifier.padding(horizontal = 9.dp, vertical = 4.dp),
        )
    }
}

@Composable
private fun MindmapNodeCard(
    node: MindmapNode,
    box: AndroidNodeBox,
    isRoot: Boolean,
    isSelected: Boolean,
    isSearchHit: Boolean,
    isActiveHit: Boolean,
    isMasked: Boolean,
    theme: MindmapThemeSpec,
    branchColor: Color,
    onTapCard: () -> Unit,
    onToggleExpand: () -> Unit,
) {
    val density = LocalDensity.current
    val xPx = with(density) { box.x.dp.toPx().roundToInt() }
    val yPx = with(density) { box.y.dp.toPx().roundToInt() }

    val borderStroke = when {
        isActiveHit -> BorderStroke(2.6.dp, theme.searchRing)
        isSearchHit -> BorderStroke(1.8.dp, theme.searchRing)
        isSelected -> BorderStroke(2.2.dp, theme.selectedRing)
        else -> BorderStroke(1.2.dp, if (isRoot) theme.rootBorder else theme.nodeBorder)
    }

    Box(
        modifier = Modifier
            .offset { IntOffset(xPx, yPx) }
            .width(box.width.dp + if (box.childCount > 0) 12.dp else 0.dp)
            .height(box.height.dp),
    ) {
        Surface(
            modifier = Modifier
                .width(box.width.dp)
                .height(box.height.dp)
                .clickable(onClick = onTapCard),
            shape = RoundedCornerShape(if (isRoot) 12.dp else 10.dp),
            color = if (isRoot) theme.rootBg else theme.nodeBg,
            border = borderStroke,
            shadowElevation = if (isRoot) 4.dp else 2.dp,
        ) {
            Row(modifier = Modifier.fillMaxSize()) {
                if (!isRoot) {
                    Box(
                        modifier = Modifier
                            .width(5.dp)
                            .fillMaxHeight()
                            .background(branchColor),
                    )
                }
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxHeight()
                        .padding(
                            start = 12.dp,
                            end = if (box.childCount > 0) 16.dp else 12.dp,
                            top = 8.dp,
                            bottom = 7.dp,
                        ),
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        if (isMasked && !isRoot) {
                            Text(
                                "🔒 Nhấn để tự nhớ / Lộ ý",
                                color = theme.nodeMutedText,
                                fontSize = 12.sp,
                                lineHeight = 16.sp,
                                fontWeight = FontWeight.Medium,
                            )
                        } else {
                            val titleStr =
                                if (!node.icon.isNullOrBlank()) "${node.icon} ${node.title}" else node.title
                            Text(
                                titleStr,
                                color = if (isRoot) theme.rootText else theme.nodeText,
                                fontSize = if (isRoot) 14.sp else 13.sp,
                                lineHeight = if (isRoot) 19.sp else 17.5.sp,
                                fontWeight = FontWeight.SemiBold,
                                maxLines = 3,
                                overflow = TextOverflow.Ellipsis,
                            )
                            val showSum = node.summary.isNotBlank() &&
                                (box.isExpanded || box.childCount == 0 || isRoot)
                            if (showSum) {
                                Spacer(Modifier.height(3.dp))
                                Text(
                                    node.summary,
                                    color = if (isRoot) theme.rootText.copy(alpha = 0.88f) else theme.nodeMutedText,
                                    fontSize = 11.5.sp,
                                    lineHeight = 14.5.sp,
                                    maxLines = 3,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                        }
                    }

                    if (box.childCount > 0) {
                        Spacer(Modifier.height(4.dp))
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.Start,
                        ) {
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = if (isRoot) Color.White.copy(alpha = 0.24f) else theme.badgeBg,
                            ) {
                                Text(
                                    text = if (isRoot) "${box.childCount} ý chính" else "${box.childCount} ý nhỏ",
                                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp),
                                    color = if (isRoot) Color.White else theme.badgeText,
                                    fontSize = 11.sp,
                                    lineHeight = 14.sp,
                                    fontWeight = FontWeight.SemiBold,
                                    maxLines = 1,
                                    softWrap = false,
                                )
                            }
                        }
                    }
                }
            }
        }

        if (box.childCount > 0) {
            Surface(
                modifier = Modifier
                    .align(Alignment.CenterEnd)
                    .size(22.dp)
                    .clickable(onClick = onToggleExpand),
                shape = CircleShape,
                color = if (box.isExpanded) branchColor else theme.nodeBg,
                border = BorderStroke(1.5.dp, branchColor),
                shadowElevation = 2.dp,
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Text(
                        if (box.isExpanded) "−" else "+",
                        color = if (box.isExpanded) Color.White else branchColor,
                        fontWeight = FontWeight.Bold,
                        fontSize = 13.sp,
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
private fun NodeInspectorSheet(
    node: MindmapNode,
    onDismiss: () -> Unit,
    onSaveNote: (String) -> Unit,
    onJumpChild: (MindmapNode) -> Unit,
) {
    var noteDraft by remember(node.id) { mutableStateOf(node.notes) }

    ModalBottomSheet(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 18.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Text(
                if (!node.icon.isNullOrBlank()) "${node.icon} ${node.title}" else node.title,
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.Bold,
            )

            if (node.summary.isNotBlank()) {
                Text(
                    node.summary,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.primary,
                    fontWeight = FontWeight.Medium,
                )
            }

            if (node.detail.isNotBlank()) {
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = MaterialTheme.colorScheme.surfaceVariant,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text(
                        node.detail,
                        modifier = Modifier.padding(12.dp),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
            }

            if (node.keywords.isNotEmpty()) {
                Text("Từ khóa:", style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold)
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    node.keywords.forEach { kw ->
                        Surface(
                            shape = RoundedCornerShape(8.dp),
                            color = MaterialTheme.colorScheme.primaryContainer,
                        ) {
                            Text(
                                kw,
                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                                style = MaterialTheme.typography.labelMedium,
                                color = MaterialTheme.colorScheme.onPrimaryContainer,
                            )
                        }
                    }
                }
            }

            if (node.sourceRefs.isNotEmpty()) {
                Text("Nguồn tham khảo:", style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold)
                node.sourceRefs.forEach { src ->
                    Text(
                        "• ${src.formatted()}",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            if (node.children.isNotEmpty()) {
                Text("Ý con (${node.children.size}):", style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold)
                node.children.forEach { ch ->
                    TextButton(
                        onClick = { onJumpChild(ch) },
                        contentPadding = PaddingValues(horizontal = 4.dp, vertical = 2.dp),
                    ) {
                        Text("↳ ${ch.title}")
                    }
                }
            }

            OutlinedTextField(
                value = noteDraft,
                onValueChange = { noteDraft = it },
                modifier = Modifier.fillMaxWidth(),
                label = { Text("Ghi chú cá nhân cho node này") },
                minLines = 2,
                maxLines = 4,
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.End,
            ) {
                TextButton(onClick = onDismiss) { Text("Đóng") }
                Spacer(Modifier.width(8.dp))
                Button(onClick = { onSaveNote(noteDraft) }) { Text("Lưu ghi chú") }
            }
            Spacer(Modifier.height(16.dp))
        }
    }
}
