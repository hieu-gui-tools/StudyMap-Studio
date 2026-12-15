package com.studymap.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.DarkMode
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.FolderOpen
import androidx.compose.material.icons.filled.LightMode
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Palette
import androidx.compose.material.icons.filled.Science
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material.icons.outlined.StarOutline
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.studymap.android.data.ImportConflictMode
import com.studymap.android.data.ParseImportResult
import com.studymap.android.data.SubjectImportAnalysis
import com.studymap.android.model.LessonRecord
import com.studymap.android.ui.theme.MindmapThemes
import com.studymap.android.ui.viewmodel.LessonListFilter
import com.studymap.android.ui.viewmodel.StudyMapUiState
import com.studymap.android.ui.viewmodel.SubjectSummary

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LessonListScreen(
    state: StudyMapUiState,
    onSearchChange: (String) -> Unit,
    onSelectSubject: (String?) -> Unit,
    onSelectOutline: (String?) -> Unit,
    onSelectListFilter: (LessonListFilter) -> Unit,
    onSelectGlobalTheme: (String) -> Unit,
    onToggleTheme: () -> Unit,
    onSeedDemo: () -> Unit,
    onPickJsonFile: () -> Unit,
    onImportPasteJson: (rawJson: String, subject: String?, mode: ImportConflictMode) -> Boolean,
    onAnalyzeImport: (rawJson: String, explicitSubject: String?) -> Result<Pair<ParseImportResult, SubjectImportAnalysis>>,
    onToggleSubjectHidden: (String) -> Unit,
    onDeleteSubject: (String) -> Unit,
    onToggleShowHidden: (Boolean) -> Unit,
    onOpenLesson: (String) -> Unit,
    onToggleFavorite: (LessonRecord) -> Unit,
    onUpdateLessonMeta: (String, String, String, String) -> Unit,
    onShareLessonJson: (LessonRecord) -> Unit,
    onDeleteLesson: (String) -> Unit,
) {
    var showImportSheet by remember { mutableStateOf(false) }
    var showManageSubjects by remember { mutableStateOf(false) }
    var showGlobalThemeMenu by remember { mutableStateOf(false) }
    var editingLesson by remember { mutableStateOf<LessonRecord?>(null) }
    var deletingLesson by remember { mutableStateOf<LessonRecord?>(null) }
    var deletingSubject by remember { mutableStateOf<SubjectSummary?>(null) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text("StudyMap Studio", fontWeight = FontWeight.Bold)
                        Text(
                            "Quản lý bài học & Sơ đồ tư duy",
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                },
                actions = {
                    Box {
                        IconButton(onClick = { showGlobalThemeMenu = true }) {
                            Icon(Icons.Default.Palette, contentDescription = "Theme Mindmap (toàn cục)")
                        }
                        DropdownMenu(
                            expanded = showGlobalThemeMenu,
                            onDismissRequest = { showGlobalThemeMenu = false },
                        ) {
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
                                        showGlobalThemeMenu = false
                                        onSelectGlobalTheme(th.id)
                                    },
                                )
                            }
                        }
                    }
                    IconButton(onClick = { showManageSubjects = true }) {
                        Icon(Icons.Default.Tune, contentDescription = "Quản lý môn học")
                    }
                    IconButton(onClick = onSeedDemo) {
                        Icon(Icons.Default.Science, contentDescription = "Nạp bài mẫu")
                    }
                    IconButton(onClick = onToggleTheme) {
                        Icon(
                            if (state.isDarkMode) Icons.Default.LightMode else Icons.Default.DarkMode,
                            contentDescription = "Đổi Sáng / Tối",
                        )
                    }
                },
            )
        },
        floatingActionButton = {
            ExtendedFloatingActionButton(
                onClick = { showImportSheet = true },
                icon = { Icon(Icons.Default.Add, contentDescription = null) },
                text = { Text("Import JSON") },
            )
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(horizontal = 14.dp),
        ) {
            // KPI strip (reflects visible subjects)
            val visible = state.visibleLessons
            val total = visible.size
            val starredCount = visible.count { it.isFavorite }
            val recentCount = visible.count { it.lastViewedAtMillis > 0L }
            val totalNodes = visible.sumOf { it.nodeCount }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                KpiPill("Bài học", total.toString(), Modifier.weight(1f))
                KpiPill("Câu khó ★", starredCount.toString(), Modifier.weight(1f))
                KpiPill("Gần đây", recentCount.toString(), Modifier.weight(1f))
                KpiPill("Tổng node", totalNodes.toString(), Modifier.weight(1f))
            }

            Spacer(Modifier.height(8.dp))

            // Compact Search box
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(42.dp),
                shape = RoundedCornerShape(10.dp),
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(horizontal = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        Icons.Default.Search,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp),
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Spacer(Modifier.width(8.dp))
                    Box(modifier = Modifier.weight(1f), contentAlignment = Alignment.CenterStart) {
                        if (state.searchQuery.isEmpty()) {
                            Text(
                                "Tìm kiếm",
                                style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                        BasicTextField(
                            value = state.searchQuery,
                            onValueChange = onSearchChange,
                            singleLine = true,
                            textStyle = MaterialTheme.typography.bodyMedium.copy(
                                color = MaterialTheme.colorScheme.onSurface,
                            ),
                            cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
                            modifier = Modifier.fillMaxWidth(),
                        )
                    }
                    if (state.searchQuery.isNotEmpty()) {
                        IconButton(
                            onClick = { onSearchChange("") },
                            modifier = Modifier.size(28.dp),
                        ) {
                            Icon(
                                Icons.Default.Close,
                                contentDescription = "Xóa",
                                modifier = Modifier.size(16.dp),
                            )
                        }
                    }
                }
            }

            Spacer(Modifier.height(8.dp))

            // Subject Filter Chips + Manage Subjects pill
            if (state.allSubjectsWithCounts.isNotEmpty()) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    FilterChip(
                        selected = state.selectedSubject == null,
                        onClick = { onSelectSubject(null) },
                        label = { Text("Tất cả môn") },
                    )
                    state.availableSubjects.forEach { subj ->
                        val isHidden = state.isSubjectHidden(subj)
                        FilterChip(
                            selected = state.selectedSubject == subj,
                            onClick = {
                                onSelectSubject(if (state.selectedSubject == subj) null else subj)
                            },
                            label = { Text(if (isHidden) "$subj (ẩn)" else subj) },
                        )
                    }
                    AssistChip(
                        onClick = { showManageSubjects = true },
                        label = {
                            Text(
                                if (state.hiddenSubjectCount > 0) {
                                    "⚙ Môn (ẩn ${state.hiddenSubjectCount})"
                                } else {
                                    "⚙ Quản lý môn"
                                },
                            )
                        },
                    )
                }
            }

            // Outline Sets inside the selected Subject ("Ôn tất cả" + each Outline Set)
            val subjectOutlines = state.availableOutlinesForSelectedSubject
            if (state.selectedSubject != null && subjectOutlines.isNotEmpty()) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    FilterChip(
                        selected = state.selectedOutline == null,
                        onClick = { onSelectOutline(null) },
                        label = { Text("Ôn tất cả") },
                    )
                    subjectOutlines.forEach { outline ->
                        FilterChip(
                            selected = state.selectedOutline == outline.title,
                            onClick = {
                                onSelectOutline(
                                    if (state.selectedOutline == outline.title) null else outline.title,
                                )
                            },
                            label = { Text("📑 ${outline.title} (${outline.lessonCount})") },
                        )
                    }
                }
            }

            // View Mode Filter Chips (Tất cả / Gần đây / Câu khó ★)
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                FilterChip(
                    selected = state.listFilter == LessonListFilter.ALL,
                    onClick = { onSelectListFilter(LessonListFilter.ALL) },
                    label = { Text("Tất cả ($total)") },
                )
                FilterChip(
                    selected = state.listFilter == LessonListFilter.RECENT,
                    onClick = {
                        onSelectListFilter(
                            if (state.listFilter == LessonListFilter.RECENT) LessonListFilter.ALL
                            else LessonListFilter.RECENT,
                        )
                    },
                    label = { Text(if (recentCount > 0) "🕒 Gần đây ($recentCount)" else "🕒 Gần đây") },
                )
                FilterChip(
                    selected = state.listFilter == LessonListFilter.STARRED,
                    onClick = {
                        onSelectListFilter(
                            if (state.listFilter == LessonListFilter.STARRED) LessonListFilter.ALL
                            else LessonListFilter.STARRED,
                        )
                    },
                    label = { Text(if (starredCount > 0) "★ Câu khó ($starredCount)" else "★ Câu khó") },
                )
            }

            Spacer(Modifier.height(8.dp))

            val list = state.filteredLessons
            if (list.isEmpty()) {
                Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Text(
                            when (state.listFilter) {
                                LessonListFilter.RECENT -> "Chưa có bài học xem gần đây"
                                LessonListFilter.STARRED -> "Chưa có câu khó (★)"
                                LessonListFilter.ALL -> "Chưa có bài học phù hợp"
                            },
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.SemiBold,
                        )
                        Spacer(Modifier.height(6.dp))
                        Text(
                            when (state.listFilter) {
                                LessonListFilter.RECENT -> "Mở một bài học bất kỳ để ghi nhận lịch sử xem gần đây."
                                LessonListFilter.STARRED -> "Bấm biểu tượng ngôi sao ☆ ở bài học hoặc trong Mindmap để thêm vào danh mục Câu khó."
                                LessonListFilter.ALL -> "Bấm '+ Import JSON' để nhập bài học từ file .json hoặc dán từ AI."
                            },
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            } else {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(bottom = 88.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    items(list, key = { it.id }) { lesson ->
                        LessonCard(
                            lesson = lesson,
                            onOpen = { onOpenLesson(lesson.id) },
                            onToggleFav = { onToggleFavorite(lesson) },
                            onEdit = { editingLesson = lesson },
                            onShare = { onShareLessonJson(lesson) },
                            onDelete = { deletingLesson = lesson },
                        )
                    }
                }
            }
        }
    }

    if (showImportSheet) {
        ImportJsonSheet(
            onDismiss = { showImportSheet = false },
            onPickFile = {
                showImportSheet = false
                onPickJsonFile()
            },
            onAnalyzeImport = onAnalyzeImport,
            onConfirmImport = { raw, subj, mode ->
                if (onImportPasteJson(raw, subj, mode)) {
                    showImportSheet = false
                }
            },
        )
    }

    if (showManageSubjects) {
        ManageSubjectsSheet(
            subjects = state.allSubjectsWithCounts,
            hiddenCount = state.hiddenSubjectCount,
            showHiddenTemporarily = state.showHiddenSubjects,
            onDismiss = { showManageSubjects = false },
            onToggleShowHidden = onToggleShowHidden,
            onToggleHidden = onToggleSubjectHidden,
            onRequestDelete = { deletingSubject = it },
        )
    }

    deletingSubject?.let { summary ->
        AlertDialog(
            onDismissRequest = { deletingSubject = null },
            title = { Text("Xóa toàn bộ môn học") },
            text = {
                Text(
                    "Bạn chắc chắn muốn xóa môn '${summary.name}' cùng toàn bộ ${summary.lessonCount} bài học (${summary.totalNodes} nodes)? Hành động này không thể hoàn tác.",
                )
            },
            confirmButton = {
                Button(
                    colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error),
                    onClick = {
                        onDeleteSubject(summary.name)
                        deletingSubject = null
                    },
                ) { Text("Xóa cả môn") }
            },
            dismissButton = {
                TextButton(onClick = { deletingSubject = null }) { Text("Hủy") }
            },
        )
    }

    editingLesson?.let { lesson ->
        EditLessonDialog(
            lesson = lesson,
            onDismiss = { editingLesson = null },
            onSave = { t, s, o ->
                onUpdateLessonMeta(lesson.id, t, s, o)
                editingLesson = null
            },
        )
    }

    deletingLesson?.let { lesson ->
        AlertDialog(
            onDismissRequest = { deletingLesson = null },
            title = { Text("Xóa bài học") },
            text = { Text("Bạn chắc chắn muốn xóa '${lesson.title}'?") },
            confirmButton = {
                Button(
                    onClick = {
                        onDeleteLesson(lesson.id)
                        deletingLesson = null
                    },
                ) { Text("Xóa") }
            },
            dismissButton = {
                TextButton(onClick = { deletingLesson = null }) { Text("Hủy") }
            },
        )
    }
}

@Composable
private fun KpiPill(label: String, value: String, modifier: Modifier = Modifier) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(10.dp),
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 1.dp,
    ) {
        Column(
            modifier = Modifier.padding(vertical = 8.dp, horizontal = 6.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text(
                value,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.primary,
            )
            Text(
                label,
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun LessonCard(
    lesson: LessonRecord,
    onOpen: () -> Unit,
    onToggleFav: () -> Unit,
    onEdit: () -> Unit,
    onShare: () -> Unit,
    onDelete: () -> Unit,
) {
    var menuExpanded by remember { mutableStateOf(false) }

    Card(
        onClick = onOpen,
        shape = RoundedCornerShape(14.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        elevation = CardDefaults.cardElevation(defaultElevation = 1.dp),
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = MaterialTheme.colorScheme.primaryContainer,
                ) {
                    Text(
                        lesson.subject,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = FontWeight.SemiBold,
                        color = MaterialTheme.colorScheme.onPrimaryContainer,
                    )
                }
                Spacer(Modifier.weight(1f))
                IconButton(onClick = onToggleFav, modifier = Modifier.size(32.dp)) {
                    Icon(
                        if (lesson.isFavorite) Icons.Filled.Star else Icons.Outlined.StarOutline,
                        contentDescription = "Câu khó",
                        tint = if (lesson.isFavorite) Color(0xFFF59E0B) else MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                Box {
                    IconButton(onClick = { menuExpanded = true }, modifier = Modifier.size(32.dp)) {
                        Icon(Icons.Default.MoreVert, contentDescription = "Tùy chọn")
                    }
                    DropdownMenu(expanded = menuExpanded, onDismissRequest = { menuExpanded = false }) {
                        DropdownMenuItem(
                            text = { Text("Sửa tên / Môn / Đề cương") },
                            leadingIcon = { Icon(Icons.Default.Edit, null) },
                            onClick = {
                                menuExpanded = false
                                onEdit()
                            },
                        )
                        DropdownMenuItem(
                            text = { Text("Xuất / Chia sẻ JSON") },
                            leadingIcon = { Icon(Icons.Default.Share, null) },
                            onClick = {
                                menuExpanded = false
                                onShare()
                            },
                        )
                        DropdownMenuItem(
                            text = { Text("Xóa bài học") },
                            leadingIcon = { Icon(Icons.Default.Delete, null) },
                            onClick = {
                                menuExpanded = false
                                onDelete()
                            },
                        )
                    }
                }
            }

            Spacer(Modifier.height(6.dp))
            if (lesson.outlineTitle.isNotBlank()) {
                Text(
                    "📑 ${lesson.outlineTitle}",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.secondary,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.height(3.dp))
            }
            Text(
                lesson.title,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            if (lesson.description.isNotBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(
                    lesson.description,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Spacer(Modifier.height(8.dp))
            val profBadge = if (lesson.document.explanations.isNotEmpty()) " • 🎓 Giải thích" else ""
            Text(
                "${lesson.document.root.children.size} ý chính • ${lesson.nodeCount} nodes • ${lesson.maxDepth + 1} tầng$profBadge • Mở Mindmap ➜",
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.primary,
                fontWeight = FontWeight.Medium,
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ManageSubjectsSheet(
    subjects: List<SubjectSummary>,
    hiddenCount: Int,
    showHiddenTemporarily: Boolean,
    onDismiss: () -> Unit,
    onToggleShowHidden: (Boolean) -> Unit,
    onToggleHidden: (String) -> Unit,
    onRequestDelete: (SubjectSummary) -> Unit,
) {
    ModalBottomSheet(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 18.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Text(
                "Quản lý Môn học",
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
            )
            Text(
                "Tạm ẩn môn học chưa cần ôn tập hoặc xóa toàn bộ bài học thuộc một môn.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )

            if (hiddenCount > 0 || showHiddenTemporarily) {
                Surface(
                    shape = RoundedCornerShape(12.dp),
                    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 12.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            "Hiện tạm thời các môn đang ẩn ($hiddenCount)",
                            modifier = Modifier.weight(1f),
                            style = MaterialTheme.typography.bodyMedium,
                        )
                        Switch(
                            checked = showHiddenTemporarily,
                            onCheckedChange = onToggleShowHidden,
                        )
                    }
                }
            }

            if (subjects.isEmpty()) {
                Text(
                    "Chưa có môn học nào.",
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(vertical = 12.dp),
                )
            } else {
                LazyColumn(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(290.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    items(subjects, key = { it.name }) { item ->
                        Surface(
                            shape = RoundedCornerShape(12.dp),
                            color = MaterialTheme.colorScheme.surface,
                            tonalElevation = 2.dp,
                        ) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(horizontal = 12.dp, vertical = 10.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Column(modifier = Modifier.weight(1f)) {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Text(
                                            item.name,
                                            fontWeight = FontWeight.SemiBold,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis,
                                        )
                                        if (item.isHidden) {
                                            Spacer(Modifier.width(8.dp))
                                            Surface(
                                                shape = RoundedCornerShape(6.dp),
                                                color = MaterialTheme.colorScheme.secondaryContainer,
                                            ) {
                                                Text(
                                                    "Đang ẩn",
                                                    modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
                                                    style = MaterialTheme.typography.labelSmall,
                                                )
                                            }
                                        }
                                    }
                                    Text(
                                        "${item.lessonCount} bài học • ${item.totalNodes} nodes",
                                        style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    )
                                }

                                OutlinedButton(
                                    onClick = { onToggleHidden(item.name) },
                                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp),
                                ) {
                                    Icon(
                                        if (item.isHidden) Icons.Default.Visibility else Icons.Default.VisibilityOff,
                                        contentDescription = null,
                                        modifier = Modifier.size(16.dp),
                                    )
                                    Spacer(Modifier.width(4.dp))
                                    Text(if (item.isHidden) "Hiện lại" else "Tạm ẩn")
                                }
                                Spacer(Modifier.width(4.dp))
                                IconButton(onClick = { onRequestDelete(item) }) {
                                    Icon(
                                        Icons.Default.Delete,
                                        contentDescription = "Xóa môn",
                                        tint = MaterialTheme.colorScheme.error,
                                    )
                                }
                            }
                        }
                    }
                }
            }

            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                TextButton(onClick = onDismiss) { Text("Đóng") }
            }
            Spacer(Modifier.height(10.dp))
        }
    }
}

@Composable
fun ImportConflictDialog(
    analysis: SubjectImportAnalysis,
    sourceFileName: String,
    onDismiss: () -> Unit,
    onConfirm: (ImportConflictMode) -> Unit,
) {
    var selectedMode by remember { mutableStateOf(ImportConflictMode.SMART_UPDATE) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Trùng môn học '${analysis.resolvedSubject}'") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                if (sourceFileName.isNotBlank()) {
                    Text(
                        "Tệp: $sourceFileName",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                Text(
                    "Môn '${analysis.resolvedSubject}' đang có ${analysis.existingCount} bài. " +
                        "Dữ liệu nhập gồm ${analysis.incomingCount} bài:",
                    style = MaterialTheme.typography.bodyMedium,
                )
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.45f),
                ) {
                    Text(
                        "+${analysis.newCount} câu mới • ↻${analysis.updatedCount} câu thay đổi • =${analysis.unchangedCount} giữ nguyên",
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = FontWeight.SemiBold,
                        color = MaterialTheme.colorScheme.primary,
                    )
                }

                ConflictModeOptionRow(
                    selected = selectedMode == ImportConflictMode.SMART_UPDATE,
                    title = "Cập nhật thông minh (Khuyên dùng)",
                    subtitle = "Chỉ thêm câu mới và cập nhật câu có nội dung thay đổi; giữ lại ghi chú & đánh dấu sao cũ.",
                    onClick = { selectedMode = ImportConflictMode.SMART_UPDATE },
                )
                ConflictModeOptionRow(
                    selected = selectedMode == ImportConflictMode.REPLACE_SUBJECT,
                    title = "Thay thế toàn bộ nội dung cũ",
                    subtitle = "Xóa ${analysis.existingCount} bài cũ trong môn '${analysis.resolvedSubject}' và nạp mới hoàn toàn.",
                    onClick = { selectedMode = ImportConflictMode.REPLACE_SUBJECT },
                )
            }
        },
        confirmButton = {
            Button(onClick = { onConfirm(selectedMode) }) {
                Text("Xác nhận nhập")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Hủy") }
        },
    )
}

@Composable
private fun ConflictModeOptionRow(
    selected: Boolean,
    title: String,
    subtitle: String,
    onClick: () -> Unit,
) {
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(10.dp),
        color = if (selected) {
            MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.5f)
        } else {
            MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.35f)
        },
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 8.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            RadioButton(selected = selected, onClick = onClick)
            Spacer(Modifier.width(4.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(title, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
                Text(
                    subtitle,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ImportJsonSheet(
    onDismiss: () -> Unit,
    onPickFile: () -> Unit,
    onAnalyzeImport: (rawJson: String, explicitSubject: String?) -> Result<Pair<ParseImportResult, SubjectImportAnalysis>>,
    onConfirmImport: (rawJson: String, explicitSubject: String?, mode: ImportConflictMode) -> Unit,
) {
    var subject by remember { mutableStateOf("") }
    var rawJson by remember { mutableStateOf("") }
    var conflictMode by remember { mutableStateOf(ImportConflictMode.SMART_UPDATE) }

    val previewInfo = remember(rawJson, subject) {
        if (rawJson.isBlank()) {
            null
        } else {
            onAnalyzeImport(rawJson, subject.ifBlank { null })
        }
    }

    ModalBottomSheet(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 18.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Text(
                "Import Bài Học từ JSON (Schema v1.0)",
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
            )

            OutlinedButton(
                onClick = onPickFile,
                modifier = Modifier.fillMaxWidth(),
            ) {
                Icon(Icons.Default.FolderOpen, contentDescription = null)
                Spacer(Modifier.width(8.dp))
                Text("Chọn file .json từ bộ nhớ máy")
            }

            OutlinedTextField(
                value = subject,
                onValueChange = { subject = it },
                modifier = Modifier.fillMaxWidth(),
                label = { Text("Tên môn học (bỏ trống để tự lấy từ JSON)") },
                placeholder = { Text("Ví dụ: Sinh lý học") },
                singleLine = true,
            )

            OutlinedTextField(
                value = rawJson,
                onValueChange = { rawJson = it },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(150.dp),
                label = { Text("Hoặc dán nội dung JSON tại đây") },
                placeholder = { Text("{\"schema_version\": \"1.0\", \"title\": \"...\", \"root\": {...}}") },
            )

            val analysisSuccess = previewInfo?.getOrNull()?.second
            if (previewInfo != null) {
                previewInfo.fold(
                    onSuccess = { (res, analysis) ->
                        val count = res.documents.sumOf { it.root.totalNodeCount() }
                        Text(
                            "✅ Hợp lệ: ${res.documents.size} bài ($count nodes) • Môn: ${analysis.resolvedSubject}",
                            color = Color(0xFF15803D),
                            style = MaterialTheme.typography.bodySmall,
                            fontWeight = FontWeight.SemiBold,
                        )
                        if (analysis.hasSubjectConflict) {
                            Surface(
                                shape = RoundedCornerShape(10.dp),
                                color = MaterialTheme.colorScheme.secondaryContainer.copy(alpha = 0.5f),
                            ) {
                                Column(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .padding(10.dp),
                                    verticalArrangement = Arrangement.spacedBy(6.dp),
                                ) {
                                    Text(
                                        "Môn '${analysis.resolvedSubject}' đã có ${analysis.existingCount} bài (+${analysis.newCount} mới, ↻${analysis.updatedCount} đổi, =${analysis.unchangedCount} giữ nguyên)",
                                        style = MaterialTheme.typography.labelMedium,
                                        fontWeight = FontWeight.SemiBold,
                                    )
                                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        FilterChip(
                                            selected = conflictMode == ImportConflictMode.SMART_UPDATE,
                                            onClick = { conflictMode = ImportConflictMode.SMART_UPDATE },
                                            label = { Text("Cập nhật mới / thay đổi") },
                                        )
                                        FilterChip(
                                            selected = conflictMode == ImportConflictMode.REPLACE_SUBJECT,
                                            onClick = { conflictMode = ImportConflictMode.REPLACE_SUBJECT },
                                            label = { Text("Thay thế cả môn") },
                                        )
                                    }
                                }
                            }
                        }
                    },
                    onFailure = { err ->
                        Text(
                            "❌ ${err.message ?: "JSON chưa hợp lệ"}",
                            color = MaterialTheme.colorScheme.error,
                            style = MaterialTheme.typography.bodySmall,
                        )
                    },
                )
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.End,
            ) {
                TextButton(onClick = onDismiss) { Text("Đóng") }
                Spacer(Modifier.width(8.dp))
                Button(
                    enabled = analysisSuccess != null,
                    onClick = {
                        onConfirmImport(
                            rawJson,
                            subject.ifBlank { null },
                            conflictMode,
                        )
                    },
                ) {
                    Text(
                        if (analysisSuccess?.hasSubjectConflict == true &&
                            conflictMode == ImportConflictMode.REPLACE_SUBJECT
                        ) {
                            "Thay thế & Mở"
                        } else {
                            "Lưu & Mở Mindmap"
                        },
                    )
                }
            }
            Spacer(Modifier.height(16.dp))
        }
    }
}

@Composable
private fun EditLessonDialog(
    lesson: LessonRecord,
    onDismiss: () -> Unit,
    onSave: (String, String, String) -> Unit,
) {
    var title by remember { mutableStateOf(lesson.title) }
    var subject by remember { mutableStateOf(lesson.subject) }
    var outlineTitle by remember { mutableStateOf(lesson.outlineTitle) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Cập nhật bài học") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = title,
                    onValueChange = { title = it },
                    label = { Text("Tên bài học") },
                    singleLine = true,
                )
                OutlinedTextField(
                    value = subject,
                    onValueChange = { subject = it },
                    label = { Text("Môn học") },
                    singleLine = true,
                )
                OutlinedTextField(
                    value = outlineTitle,
                    onValueChange = { outlineTitle = it },
                    label = { Text("Bộ đề cương (tùy chọn)") },
                    singleLine = true,
                )
            }
        },
        confirmButton = {
            Button(onClick = { onSave(title, subject, outlineTitle) }) { Text("Lưu") }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Hủy") }
        },
    )
}
