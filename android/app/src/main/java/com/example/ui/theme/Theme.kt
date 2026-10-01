package com.example.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable

private val CrispLightColorScheme = lightColorScheme(
    primary = PrimaryBlack,
    onPrimary = PureWhite,
    primaryContainer = CleanSurfaceAltLight,
    onPrimaryContainer = PrimaryBlack,
    secondary = TextMuted,
    onSecondary = PureWhite,
    background = PureWhite,
    onBackground = PrimaryBlack,
    surface = PureWhite,
    onSurface = PrimaryBlack,
    surfaceVariant = CleanSurfaceLight,
    onSurfaceVariant = TextMuted,
    outline = BorderLight,
    outlineVariant = BorderStrongLight
)

private val CrispDarkColorScheme = darkColorScheme(
    primary = PureWhite,
    onPrimary = PureBlack,
    primaryContainer = DarkSurfaceAlt,
    onPrimaryContainer = PureWhite,
    secondary = DarkTextMuted,
    onSecondary = PureBlack,
    background = PureBlack,
    onBackground = PureWhite,
    surface = DarkSurface,
    onSurface = PureWhite,
    surfaceVariant = DarkSurfaceAlt,
    onSurfaceVariant = DarkTextMuted,
    outline = DarkBorder,
    outlineVariant = DarkBorderStrong
)

@Composable
fun MyDiaryTheme(
    themeMode: String = "light", // "light", "dark", "system"
    content: @Composable () -> Unit
) {
    val isSystemDark = isSystemInDarkTheme()
    val isDark = when (themeMode) {
        "dark" -> true
        "light" -> false
        else -> isSystemDark
    }
    val colorScheme = if (isDark) CrispDarkColorScheme else CrispLightColorScheme
    MaterialTheme(
        colorScheme = colorScheme,
        typography = Typography,
        content = content
    )
}
