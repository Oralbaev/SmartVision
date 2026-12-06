import 'package:flutter/material.dart';

import '../constants/app_constants.dart';

abstract final class AppSpacing {
  static const small = 8.0;
  static const medium = 16.0;
  static const page = 24.0;
  static const section = 32.0;
  static const maxPageWidth = 600.0;
}

abstract final class AppShape {
  static const control = 16.0;
  static const panel = 24.0;
}

enum StatusTone { neutral, positive, warning, critical }

abstract final class AppTheme {
  static final light = _build(Brightness.light, false);
  static final dark = _build(Brightness.dark, false);
  static final highContrast = _build(Brightness.light, true);
  static final highContrastDark = _build(Brightness.dark, true);

  static ThemeData _build(Brightness brightness, bool contrast) {
    final dark = brightness == Brightness.dark;
    const indigo = Color(0xFF5744C7);
    final palette =
        ColorScheme.fromSeed(
          seedColor: indigo,
          brightness: brightness,
          contrastLevel: contrast ? .78 : .25,
        ).copyWith(
          surface: dark
              ? (contrast ? const Color(0xFF0C1023) : const Color(0xFF11162B))
              : (contrast ? Colors.white : const Color(0xFFF8F8FF)),
          onSurface: dark ? const Color(0xFFF4F2FF) : const Color(0xFF1E2039),
          onSurfaceVariant: dark
              ? const Color(0xFFC9C5E3)
              : const Color(0xFF464866),
          primary: dark
              ? const Color(0xFFCEC4FF)
              : (contrast ? const Color(0xFF4633AD) : indigo),
          onPrimary: dark ? const Color(0xFF24165B) : Colors.white,
          surfaceContainerLow: dark
              ? const Color(0xFF1B203B)
              : const Color(0xFFF1EFFF),
          surfaceContainer: dark
              ? const Color(0xFF202746)
              : const Color(0xFFE9E5FD),
          secondaryContainer: dark
              ? const Color(0xFF38315C)
              : const Color(0xFFE6E0FF),
          onSecondaryContainer: dark
              ? const Color(0xFFEEE8FF)
              : const Color(0xFF3F2A82),
          outline: dark ? const Color(0xFFA5A3C3) : const Color(0xFF676887),
          outlineVariant: dark
              ? const Color(0xFF393E60)
              : const Color(0xFFD8D4EA),
        );
    final base = ThemeData(
      useMaterial3: true,
      colorScheme: palette,
      scaffoldBackgroundColor: palette.surface,
      materialTapTargetSize: MaterialTapTargetSize.padded,
    );
    const radius = BorderRadius.all(Radius.circular(AppShape.control));
    final buttonShape = RoundedRectangleBorder(borderRadius: radius);
    const minimum = Size(AppConstants.touchTarget, AppConstants.touchTarget);
    const padding = EdgeInsets.symmetric(
      horizontal: AppSpacing.medium,
      vertical: 12,
    );
    return base.copyWith(
      textTheme: base.textTheme.copyWith(
        headlineMedium: base.textTheme.headlineMedium?.copyWith(
          fontWeight: FontWeight.w700,
          height: 1.14,
          letterSpacing: -.25,
        ),
        headlineSmall: base.textTheme.headlineSmall?.copyWith(
          fontWeight: FontWeight.w700,
          height: 1.2,
        ),
        titleLarge: base.textTheme.titleLarge?.copyWith(
          fontWeight: FontWeight.w700,
        ),
        titleMedium: base.textTheme.titleMedium?.copyWith(
          fontWeight: FontWeight.w600,
        ),
        bodyMedium: base.textTheme.bodyMedium?.copyWith(
          fontSize: 16,
          height: 1.4,
        ),
        bodyLarge: base.textTheme.bodyLarge?.copyWith(height: 1.4),
        labelLarge: base.textTheme.labelLarge?.copyWith(
          fontSize: 15,
          fontWeight: FontWeight.w600,
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: actionFill(palette),
          foregroundColor: Colors.white,
          minimumSize: minimum,
          padding: padding,
          shape: buttonShape,
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          minimumSize: minimum,
          padding: padding,
          shape: buttonShape,
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          minimumSize: minimum,
          padding: padding,
          shape: buttonShape,
        ),
      ),
      dividerTheme: DividerThemeData(color: palette.outlineVariant, space: 1),
      listTileTheme: const ListTileThemeData(
        contentPadding: EdgeInsets.symmetric(
          horizontal: AppSpacing.medium,
          vertical: 4,
        ),
        minTileHeight: 56,
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: palette.surfaceContainerLow,
        indicatorColor: palette.secondaryContainer,
        elevation: 0,
      ),
      inputDecorationTheme: InputDecorationTheme(
        border: OutlineInputBorder(borderRadius: radius),
        contentPadding: padding,
      ),
      expansionTileTheme: const ExpansionTileThemeData(
        tilePadding: EdgeInsets.symmetric(horizontal: AppSpacing.medium),
      ),
    );
  }

  static const brandShade = Color(0xFF47329D);

  static Color actionFill(ColorScheme colors) =>
      colors.brightness == Brightness.dark
      ? const Color(0xFF6650CF)
      : colors.primary;

  static LinearGradient featureGradient(ColorScheme colors) => LinearGradient(
    begin: AlignmentDirectional.topStart,
    end: AlignmentDirectional.bottomEnd,
    colors: [
      colors.surfaceContainerLow,
      colors.brightness == Brightness.dark
          ? const Color(0xFF282346)
          : const Color(0xFFEAE5FC),
    ],
  );

  static ({Color foreground, Color background}) status(
    ColorScheme scheme,
    StatusTone tone,
  ) {
    final dark = scheme.brightness == Brightness.dark;
    return switch (tone) {
      StatusTone.neutral => (
        foreground: scheme.onSecondaryContainer,
        background: scheme.secondaryContainer,
      ),
      StatusTone.positive =>
        dark
            ? (
                foreground: const Color(0xFFB7E8C8),
                background: const Color(0xFF233D32),
              )
            : (
                foreground: const Color(0xFF23553A),
                background: const Color(0xFFE2F3E9),
              ),
      StatusTone.warning =>
        dark
            ? (
                foreground: const Color(0xFFFFDC9E),
                background: const Color(0xFF44341F),
              )
            : (
                foreground: const Color(0xFF704600),
                background: const Color(0xFFFFEECF),
              ),
      StatusTone.critical =>
        dark
            ? (
                foreground: const Color(0xFFFFC9CA),
                background: const Color(0xFF4B2B33),
              )
            : (
                foreground: const Color(0xFF8D2434),
                background: const Color(0xFFFBE6E9),
              ),
    };
  }
}
