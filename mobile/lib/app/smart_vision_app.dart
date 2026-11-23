import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/accessibility/reading_text_scaler.dart';
import '../core/theme/app_theme.dart';
import '../core/widgets/accessible_widgets.dart';
import '../data/models/preferences.dart';
import '../features/settings/application/preferences_controller.dart';
import 'localization/app_localizations.dart';
import 'localization/localization.dart';
import 'router/app_router.dart';

class SmartVisionApp extends ConsumerWidget {
  const SmartVisionApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final preferences = ref.watch(
      preferencesProvider.select(
        (value) => value.asData?.value.preferences ?? const AppPreferences(),
      ),
    );
    final loaded = ref.watch(
      preferencesProvider.select((value) => value.hasValue),
    );
    final failed = ref.watch(
      preferencesProvider.select((value) => value.hasError),
    );
    final preferred = Locale(preferences.locale);
    return MaterialApp.router(
      onGenerateTitle: (context) => context.strings.appTitle,
      debugShowCheckedModeBanner: false,
      locale: AppLocalizations.supportedLocales.contains(preferred)
          ? preferred
          : AppLocalizations.supportedLocales.first,
      supportedLocales: AppLocalizations.supportedLocales,
      localizationsDelegates: AppLocalizations.localizationsDelegates,
      theme: AppTheme.light,
      highContrastTheme: AppTheme.highContrast,
      routerConfig: ref.watch(routerProvider),
      builder: (context, child) {
        final media = MediaQuery.of(context);
        final strings = context.strings;
        final factor = switch (preferences.readingSize) {
          ReadingSize.system => 1.0,
          ReadingSize.large => 1.15,
          ReadingSize.extraLarge => 1.3,
        };
        return Theme(
          data: preferences.highContrast || media.highContrast
              ? AppTheme.highContrast
              : AppTheme.light,
          child: MediaQuery(
            data: media.copyWith(
              textScaler: factor == 1
                  ? media.textScaler
                  : ReadingTextScaler(media.textScaler, factor),
            ),
            child: loaded
                ? child!
                : ScreenPage(
                    title: strings.appTitle,
                    children: [
                      if (failed) ...[
                        LiveText(strings.settingsLoadFailed),
                        ActionButton(
                          strings.retry,
                          () => ref.invalidate(preferencesProvider),
                        ),
                      ] else
                        LiveText(strings.settingsLoading),
                    ],
                  ),
          ),
        );
      },
    );
  }
}
