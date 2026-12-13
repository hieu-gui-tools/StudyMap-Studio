package com.studymap.android.ui.screens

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
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.DarkMode
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.FolderOpen
import androidx.compose.material.icons.filled.LightMode
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Science
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.outlined.StarOutline
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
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
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.studymap.android.data.JsonMindmapParser
import com.studymap.android.model.LessonRecord
import com.studymap.android.model.LessonStatus
import com.studymap.android.ui.viewmodel.StudyMapUiState

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LessonListScreen(
    state: StudyMapUiState,
    onSearchChange: (String) -> Unit,
    onSelectSubject: (String?) -> Unit,
    onSelectStatus: (LessonStatus?) -> Unit,
    onToggleTheme: () -> Unit,
    onSeedDemo: () -> Unit,
    onPickJsonFile: () -> Unit,
    onImportPasteJson: (rawJson: String, subject: String) -> Boolean,
    onOpenLesson: (String) -> Unit,
    onToggleFavorite: (LessonRecord) -> Unit,
    onUpdateLessonMeta: (String, String, String, LessonStatus) -> Unit,
    onShareLessonJson: (LessonRecord) -> Unit,
    onDeleteLesson: (String) -> Unit,
) {
    var showImportSheet by remember { mutableStateOf(false) }
    var editingLesson by remember { mutableStateOf<LessonRecord?>(null) }
    var deletingLesson by remember { mutableStateOf<LessonRecord?>(null) }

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
            // KPI strip
            val total = state.lessons.size
            val mastered = state.lessons.count { it.status == LessonStatus.MASTERED }
            val review = state.lessons.count { it.status == LessonStatus.NEEDS_REVIEW }
            val totalNodes = state.lessons.sumOf { it.nodeCount }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                KpiPill("Bài học", total.toString(), Modifier.weight(1f))
                KpiPill("Đã thuộc", mastered.toString(), Modifier.weight(1f))
                KpiPill("Cần ôn", review.toString(), Modifier.weight(1f))
                KpiPill("Tổng node", totalNodes.toString(), Modifier.weight(1f))
            }

            Spacer(Modifier.height(10.dp))

            // Search box
            OutlinedTextField(
                value = state.searchQuery,
                onValueChange = onSearchChange,
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
                placeholder = { Text("Tìm bài học, môn học (hỗ trợ không dấu)...") },
                leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
                trailingIcon = {
                    if (state.searchQuery.isNotEmpty()) {
                        IconButton(onClick = { onSearchChange("") }) {
                            Icon(Icons.Default.Close, contentDescription = "Xóa")
                        }
                    }
                },
                shape = RoundedCornerShape(12.dp),
            )

            Spacer(Modifier.height(8.dp))

            // Subject Filter Chips
            if (state.availableSubjects.isNotEmpty()) {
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
                        FilterChip(
                            selected = state.selectedSubject == subj,
                            onClick = {
                                onSelectSubject(if (state.selectedSubject == subj) null else subj)
                            },
                            label = { Text(subj) },
                        )
                    }
                }
            }

            // Status Filter Chips
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                FilterChip(
                    selected = state.selectedStatus == null,
                    onClick = { onSelectStatus(null) },
                    label = { Text("Mọi trạng thái") },
                )
                LessonStatus.entries.forEach { st ->
                    FilterChip(
                        selected = state.selectedStatus == st,
                        onClick = { onSelectStatus(if (state.selectedStatus == st) null else st) },
                        label = { Text(st.labelVi) },
                    )
                }
            }

            Spacer(Modifier.height(8.dp))

            val list = state.filteredLessons
            if (list.isEmpty()) {
                Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Text(
                            "Chưa có bài học phù hợp",
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.SemiBold,
                        )
                        Spacer(Modifier.height(6.dp))
                        Text(
                            "Bấm '+ Import JSON' để nhập bài học từ file .json hoặc dán từ AI.",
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
            onConfirmPaste = { raw, subj ->
                if (onImportPasteJson(raw, subj)) {
                    showImportSheet = false
                }
            },
        )
    }

    editingLesson?.let { lesson ->
        EditLessonDialog(
            lesson = lesson,
            onDismiss = { editingLesson = null },
            onSave = { t, s, st ->
                onUpdateLessonMeta(lesson.id, t, s, st)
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
    val statusColor = when (lesson.status) {
        LessonStatus.MASTERED -> Color(0xFF15803D)
        LessonStatus.NEEDS_REVIEW -> Color(0xFFD97706)
        LessonStatus.STUDYING -> Color(0xFF0B6E8C)
        LessonStatus.NOT_STARTED -> Color(0xFF64748B)
    }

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
                Spacer(Modifier.width(8.dp))
                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = statusColor.copy(alpha = 0.14f),
                ) {
                    Text(
                        lesson.status.labelVi,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = FontWeight.SemiBold,
                        color = statusColor,
                    )
                }
                Spacer(Modifier.weight(1f))
                IconButton(onClick = onToggleFav, modifier = Modifier.size(32.dp)) {
                    Icon(
                        if (lesson.isFavorite) Icons.Filled.Star else Icons.Outlined.StarOutline,
                        contentDescription = "Quan trọng",
                        tint = if (lesson.isFavorite) Color(0xFFF59E0B) else MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                Box {
                    IconButton(onClick = { menuExpanded = true }, modifier = Modifier.size(32.dp)) {
                        Icon(Icons.Default.MoreVert, contentDescription = "Tùy chọn")
                    }
                    DropdownMenu(expanded = menuExpanded, onDismissRequest = { menuExpanded = false }) {
                        DropdownMenuItem(
                            text = { Text("Sửa tên / Môn / Trạng thái") },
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
            Text(
                "${lesson.nodeCount} nodes • ${lesson.maxDepth + 1} tầng • Mở Mindmap ➜",
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.primary,
                fontWeight = FontWeight.Medium,
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ImportJsonSheet(
    onDismiss: () -> Unit,
    onPickFile: () -> Unit,
    onConfirmPaste: (rawJson: String, subject: String) -> Unit,
) {
    var subject by remember { mutableStateOf("Tổng hợp") }
    var rawJson by remember { mutableStateOf("") }

    val previewInfo = remember(rawJson) {
        if (rawJson.isBlank()) {
            null
        } else {
            runCatching { JsonMindmapParser.parseImportPayload(rawJson) }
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
                label = { Text("Tên môn học / Nhóm") },
                singleLine = true,
            )

            OutlinedTextField(
                value = rawJson,
                onValueChange = { rawJson = it },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(170.dp),
                label = { Text("Hoặc dán nội dung JSON tại đây") },
                placeholder = { Text("{\"schema_version\": \"1.0\", \"title\": \"...\", \"root\": {...}}") },
            )

            if (previewInfo != null) {
                previewInfo.fold(
                    onSuccess = { res ->
                        val count = res.documents.sumOf { it.root.totalNodeCount() }
                        Text(
                            "✅ Hợp lệ: ${res.documents.size} bài học ($count nodes)",
                            color = Color(0xFF15803D),
                            style = MaterialTheme.typography.bodySmall,
                            fontWeight = FontWeight.SemiBold,
                        )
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
                    enabled = previewInfo?.isSuccess == true,
                    onClick = { onConfirmPaste(rawJson, subject) },
                ) {
                    Text("Lưu & Mở Mindmap")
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
    onSave: (String, String, LessonStatus) -> Unit,
) {
    var title by remember { mutableStateOf(lesson.title) }
    var subject by remember { mutableStateOf(lesson.subject) }
    var status by remember { mutableStateOf(lesson.status) }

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
                Text("Trạng thái học:", style = MaterialTheme.typography.labelMedium)
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    LessonStatus.entries.forEach { st ->
                        AssistChip(
                            onClick = { status = st },
                            label = {
                                Text(
                                    st.labelVi,
                                    fontWeight = if (status == st) FontWeight.Bold else FontWeight.Normal,
                                )
                            },
                        )
                    }
                }
            }
        },
        confirmButton = {
            Button(onClick = { onSave(title, subject, status) }) { Text("Lưu") }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Hủy") }
        },
    )
}
