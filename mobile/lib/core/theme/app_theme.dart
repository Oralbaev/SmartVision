import 'package:flutter/material.dart';

import '../constants/app_constants.dart';

abstract final class AppTheme {
  static final light = _build(false);
  static final highContrast = _build(true);

  static ThemeData _build(bool highContrast) {
    const ink = Color(0xFF131C2C);
    final primary = highContrast
        ? const Color(0xFF005149)
        : const Color(0xFF21665D);
    final background = highContrast ? Colors.white : const Color(0xFFF4F7F6);
    final scheme =
        ColorScheme.fromSeed(
          seedColor: primary,
          contrastLevel: highContrast ? 1 : .35,
        ).copyWith(
          primary: primary,
          onPrimary: Colors.white,
          surface: background,
          onSurface: ink,
          onSurfaceVariant: highContrast ? ink : const Color(0xFF344B4D),
          outline: highContrast
              ? const Color(0xFF415554)
              : const Color(0xFF677977),
          outlineVariant: const Color(0xFFB4C3C1),
          secondaryContainer: const Color(0xFFE6F2EF),
          onSecondaryContainer: const Color(0xFF143C37),
        );
    final base = ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: background,
      materialTapTargetSize: MaterialTapTargetSize.padded,
      visualDensity: VisualDensity.standard,
    );
    const buttonSize = Size(AppConstants.touchTarget, AppConstants.touchTarget);
    const buttonPadding = EdgeInsets.symmetric(horizontal: 16, vertical: 12);
    return base.copyWith(
      textTheme: base.textTheme.copyWith(
        headlineMedium: base.textTheme.headlineMedium?.copyWith(
          fontWeight: FontWeight.w800,
          color: ink,
          height: 1.15,
        ),
        titleLarge: base.textTheme.titleLarge?.copyWith(
          fontWeight: FontWeight.w700,
          color: ink,
        ),
        bodyMedium: base.textTheme.bodyMedium?.copyWith(
          fontSize: 16,
          height: 1.4,
        ),
        bodyLarge: base.textTheme.bodyLarge?.copyWith(height: 1.4),
        labelLarge: base.textTheme.labelLarge?.copyWith(
          fontSize: 16,
          fontWeight: FontWeight.w700,
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: buttonSize,
          padding: buttonPadding,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          minimumSize: buttonSize,
          padding: buttonPadding,
          alignment: Alignment.centerLeft,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
          ),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          minimumSize: buttonSize,
          padding: buttonPadding,
        ),
      ),
      inputDecorationTheme: const InputDecorationTheme(
        border: OutlineInputBorder(),
      ),
    );
  }
}
