package com.studymap.android.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val LightColors = lightColorScheme(
    primary = Color(0xFF0B6E8C),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFE0F2FE),
    onPrimaryContainer = Color(0xFF075068),
    secondary = Color(0xFF0D9488),
    onSecondary = Color.White,
    background = Color(0xFFEDF2F7),
    onBackground = Color(0xFF1A2433),
    surface = Color.White,
    onSurface = Color(0xFF1A2433),
    surfaceVariant = Color(0xFFF8FAFC),
    onSurfaceVariant = Color(0xFF526074),
    outline = Color(0xFFD8E1EC),
)

private val DarkColors = darkColorScheme(
    primary = Color(0xFF38BDF8),
    onPrimary = Color(0xFF0B111A),
    primaryContainer = Color(0xFF12384A),
    onPrimaryContainer = Color(0xFF7DD3FC),
    secondary = Color(0xFF2DD4BF),
    onSecondary = Color(0xFF0B111A),
    background = Color(0xFF14181F),
    onBackground = Color(0xFFE6EDF5),
    surface = Color(0xFF1E242E),
    onSurface = Color(0xFFE6EDF5),
    surfaceVariant = Color(0xFF242B37),
    onSurfaceVariant = Color(0xFF9AA8BC),
    outline = Color(0xFF2F3947),
)

@Composable
fun StudyMapAndroidTheme(
    darkTheme: Boolean,
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkColors else LightColors,
        content = content,
    )
}
