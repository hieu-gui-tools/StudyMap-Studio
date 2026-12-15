package com.studymap.android

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import com.studymap.android.data.ImportConflictMode
import com.studymap.android.ui.screens.ImportConflictDialog
import com.studymap.android.ui.screens.LessonListScreen
import com.studymap.android.ui.screens.MindmapViewerScreen
import com.studymap.android.ui.theme.StudyMapAndroidTheme
import com.studymap.android.ui.viewmodel.StudyMapViewModel

class MainActivity : ComponentActivity() {
    private val viewModel: StudyMapViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        handleIncomingJsonIntent(intent)

        setContent {
            val state by viewModel.state.collectAsState()
            val snackbarHostState = remember { SnackbarHostState() }

            val filePickerLauncher = rememberLauncherForActivityResult(
                contract = ActivityResultContracts.OpenDocument(),
            ) { uri: Uri? ->
                if (uri != null) {
                    importFromUri(uri)
                }
            }

            LaunchedEffect(state.statusMessage) {
                val msg = state.statusMessage
                if (!msg.isNullOrBlank()) {
                    snackbarHostState.showSnackbar(msg)
                    viewModel.clearStatusMessage()
                }
            }

            StudyMapAndroidTheme(darkTheme = state.isDarkMode) {
                Scaffold(
                    snackbarHost = { SnackbarHost(snackbarHostState) },
                ) { innerPadding ->
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .padding(innerPadding),
                    ) {
                        val active = state.activeLesson
                        if (active != null) {
                            BackHandler { viewModel.closeMindmap() }
                            MindmapViewerScreen(
                                lesson = active,
                                state = state,
                                onBack = { viewModel.closeMindmap() },
                                onSelectTab = { viewModel.setActiveLessonTab(it) },
                                onToggleExpand = { viewModel.toggleNodeExpand(it) },
                                onCollapseAll = { viewModel.collapseAll() },
                                onExpandLevel = { viewModel.expandToLevel(it) },
                                onExpandAll = { viewModel.expandAll() },
                                onExpandNextLevel = { viewModel.expandNextLevel() },
                                onSelectNode = { viewModel.selectNode(it) },
                                onToggleHideReveal = { viewModel.toggleHideRevealMode() },
                                onRevealAll = { viewModel.revealAllMasked() },
                                onSelectTheme = { viewModel.setGlobalMindmapTheme(it) },
                                onToggleFavorite = { viewModel.toggleActiveLessonFavorite() },
                                onNavigateLesson = { viewModel.openAdjacentLesson(it) },
                                onSearchQueryChange = { viewModel.setInMapSearch(it) },
                                onStepSearch = { viewModel.stepInMapSearch(it) },
                                onSaveNodeNote = { nid, note -> viewModel.saveNodeNote(nid, note) },
                                onShareJson = { shareJson(active.id, active.title) },
                            )
                        } else {
                            LessonListScreen(
                                state = state,
                                onSearchChange = { viewModel.setSearchQuery(it) },
                                onSelectSubject = { viewModel.selectSubjectFilter(it) },
                                onSelectOutline = { viewModel.selectOutlineFilter(it) },
                                onSelectListFilter = { viewModel.selectListFilter(it) },
                                onSelectGlobalTheme = { viewModel.setGlobalMindmapTheme(it) },
                                onToggleTheme = { viewModel.toggleDarkMode() },
                                onSeedDemo = { viewModel.seedDemoLesson() },
                                onPickJsonFile = {
                                    filePickerLauncher.launch(arrayOf("application/json", "text/plain", "*/*"))
                                },
                                onImportPasteJson = { raw, subj, mode ->
                                    viewModel.executeImportJson(
                                        rawJson = raw,
                                        explicitSubject = subj,
                                        mode = mode,
                                    )
                                },
                                onAnalyzeImport = { raw, subj ->
                                    viewModel.analyzeImportPreview(raw, subj)
                                },
                                onToggleSubjectHidden = { viewModel.toggleSubjectHidden(it) },
                                onDeleteSubject = { viewModel.deleteSubject(it) },
                                onToggleShowHidden = { viewModel.setShowHiddenSubjects(it) },
                                onOpenLesson = { viewModel.openLesson(it) },
                                onToggleFavorite = { lesson ->
                                    viewModel.updateLessonMeta(lesson.id, isFavorite = !lesson.isFavorite)
                                },
                                onUpdateLessonMeta = { id, title, subj, outline ->
                                    viewModel.updateLessonMeta(
                                        lessonId = id,
                                        title = title,
                                        subject = subj,
                                        outlineTitle = outline,
                                    )
                                },
                                onShareLessonJson = { lesson -> shareJson(lesson.id, lesson.title) },
                                onDeleteLesson = { viewModel.deleteLesson(it) },
                            )
                        }

                        state.pendingImportConflict?.let { pending ->
                            ImportConflictDialog(
                                analysis = pending.analysis,
                                sourceFileName = pending.sourceFileName,
                                onDismiss = { viewModel.dismissPendingImport() },
                                onConfirm = { mode -> viewModel.confirmPendingImport(mode) },
                            )
                        }
                    }
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIncomingJsonIntent(intent)
    }

    private fun handleIncomingJsonIntent(intent: Intent?) {
        if (intent?.action == Intent.ACTION_VIEW) {
            val uri = intent.data ?: return
            importFromUri(uri)
        }
    }

    private fun importFromUri(uri: Uri) {
        runCatching {
            val fileName = resolveFileName(uri)
            val content = contentResolver.openInputStream(uri)?.bufferedReader(Charsets.UTF_8)?.use {
                it.readText()
            }.orEmpty()
            val fallbackSubj = fileName.substringBeforeLast('.').ifBlank { "Import JSON" }
            viewModel.requestImportJson(
                rawJson = content,
                explicitSubject = null,
                fallbackSubject = fallbackSubj,
                sourceFileName = fileName,
            )
        }
    }

    private fun resolveFileName(uri: Uri): String {
        contentResolver.query(uri, null, null, null, null)?.use { cursor ->
            val idx = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
            if (idx >= 0 && cursor.moveToFirst()) {
                return cursor.getString(idx) ?: "lesson.json"
            }
        }
        return uri.lastPathSegment ?: "lesson.json"
    }

    private fun shareJson(lessonId: String, title: String) {
        val raw = viewModel.exportLessonJson(lessonId) ?: return
        val sendIntent = Intent(Intent.ACTION_SEND).apply {
            type = "application/json"
            putExtra(Intent.EXTRA_SUBJECT, "$title.json")
            putExtra(Intent.EXTRA_TEXT, raw)
        }
        startActivity(Intent.createChooser(sendIntent, "Chia sẻ bài học JSON"))
    }
}
