import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/accessibility/reading_text_scaler.dart';
import '../core/theme/app_theme.dart';
import '../data/models/preferences.dart';
import '../features/settings/application/preferences_controller.dart';
import '../features/settings/presentation/preferences_feedback.dart';
import 'localization/app_localizations.dart';
import 'localization/localization.dart';
import 'router/app_router.dart';
import 'welcome_screen.dart';

class SmartVisionApp extends ConsumerWidget {
  const SmartVisionApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final snapshot = ref.watch(preferencesProvider);
    final state = snapshot.asData?.value;
    final preferences = state?.preferences ?? const AppPreferences();
    final preferred = Locale(preferences.locale);
    final router = ref.watch(routerProvider);
    return MaterialApp.router(
      onGenerateTitle: (context) => context.strings.appTitle,
      debugShowCheckedModeBanner: false,
      locale: AppLocalizations.supportedLocales.contains(preferred)
          ? preferred
          : AppLocalizations.supportedLocales.first,
      supportedLocales: AppLocalizations.supportedLocales,
      localizationsDelegates: AppLocalizations.localizationsDelegates,
      theme: preferences.highContrast ? AppTheme.highContrast : AppTheme.light,
      darkTheme: preferences.highContrast
          ? AppTheme.highContrastDark
          : AppTheme.dark,
      highContrastTheme: AppTheme.highContrast,
      highContrastDarkTheme: AppTheme.highContrastDark,
      themeMode: switch (preferences.theme) {
        AppearanceMode.system => ThemeMode.system,
        AppearanceMode.light => ThemeMode.light,
        AppearanceMode.dark => ThemeMode.dark,
      },
      routerConfig: router,
      builder: (context, child) {
        final media = MediaQuery.of(context);
        final factor = switch (preferences.readingSize) {
          ReadingSize.system => 1.0,
          ReadingSize.large => 1.15,
          ReadingSize.extraLarge => 1.3,
        };
        return MediaQuery(
          data: media.copyWith(
            textScaler: factor == 1
                ? media.textScaler
                : ReadingTextScaler(media.textScaler, factor),
          ),
          child: state == null
              ? StartupScreen(
                  failed: snapshot.hasError,
                  retry: () => ref.invalidate(preferencesProvider),
                )
              : preferences.onboardingComplete
              ? child!
              : Builder(
                  builder: (context) => WelcomeScreen(
                    onContinue: state.saving
                        ? null
                        : () => savePreferences(
                            context,
                            ref,
                            (settings) =>
                                settings.copyWith(onboardingComplete: true),
                          ),
                  ),
                ),
        );
      },
    );
  }
}
