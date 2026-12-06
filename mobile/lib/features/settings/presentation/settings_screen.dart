import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/localization/app_localizations.dart';
import '../../../app/localization/localization.dart';
import '../../../app/router/app_router.dart';
import '../../../core/constants/app_constants.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/demo_access.dart';
import '../../../core/widgets/surface_widgets.dart';
import '../../../data/models/preferences.dart';
import '../application/preferences_controller.dart';
import 'preferences_feedback.dart';

class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = context.strings;
    final snapshot = ref.watch(preferencesProvider).requireValue;
    final preferences = snapshot.preferences;
    final saving = snapshot.saving;
    final locales = AppLocalizations.supportedLocales
        .map((item) => item.languageCode)
        .toList();
    final locale = locales.contains(preferences.locale)
        ? preferences.locale
        : locales.first;
    return ScreenPage(
      title: strings.settings,
      children: [
        Section(strings.accessibility, [
          MenuGroup(
            children: [
              ChoiceField<ReadingSize>(
                label: strings.readingSize,
                value: preferences.readingSize,
                options: ReadingSize.values,
                name: strings.readingSizeName,
                onChanged: saving
                    ? null
                    : (size) => savePreferences(
                        context,
                        ref,
                        (value) => value.copyWith(readingSize: size),
                      ),
              ),
              SwitchListTile(
                title: Text(strings.contrast),
                value: preferences.highContrast,
                onChanged: saving
                    ? null
                    : (enabled) => savePreferences(
                        context,
                        ref,
                        (value) => value.copyWith(highContrast: enabled),
                      ),
              ),
            ],
          ),
        ]),
        Section(strings.assistanceSettings, [
          MenuGroup(
            children: [
              MenuLink(
                strings.voice,
                () => context.push(AppRoute.voice),
                icon: Icons.record_voice_over_outlined,
              ),
              MenuLink(
                strings.audioSettings,
                () => context.push(AppRoute.audio),
                icon: Icons.volume_up_outlined,
              ),
              MenuLink(
                strings.detectionSettings,
                () => context.push(AppRoute.detectionSettings),
                icon: Icons.radar_rounded,
              ),
              MenuLink(
                strings.history,
                () => context.push(AppRoute.history),
                icon: Icons.history_rounded,
              ),
            ],
          ),
        ]),
        Section(strings.appearance, [
          MenuGroup(
            children: [
              ChoiceField<AppearanceMode>(
                label: strings.theme,
                value: preferences.theme,
                options: AppearanceMode.values,
                name: (value) => switch (value) {
                  AppearanceMode.system => strings.themeSystem,
                  AppearanceMode.light => strings.themeLight,
                  AppearanceMode.dark => strings.themeDark,
                },
                onChanged: saving
                    ? null
                    : (value) => savePreferences(
                        context,
                        ref,
                        (prefs) => prefs.copyWith(theme: value),
                      ),
              ),
              if (locales.length == 1)
                StatusLine(
                  strings.appLanguage,
                  strings.languageName(locale),
                  icon: Icons.language_rounded,
                )
              else
                ChoiceField<String>(
                  label: strings.appLanguage,
                  value: locale,
                  options: locales,
                  name: strings.languageName,
                  onChanged: saving
                      ? null
                      : (code) => savePreferences(
                          context,
                          ref,
                          (value) => value.copyWith(locale: code),
                        ),
                ),
            ],
          ),
        ]),
        Section(strings.demoLabel, [
          MenuGroup(
            children: [
              SwitchListTile(
                title: Text(strings.demoToggle),
                subtitle: Text(strings.demoDescription),
                value: preferences.demoEnabled,
                onChanged: saving
                    ? null
                    : (enabled) => changeDemoMode(context, ref, enabled),
              ),
            ],
          ),
        ]),
        Section(strings.appAndAccount, [
          MenuGroup(
            children: [
              StatusLine(
                strings.account,
                strings.accountUnavailable,
                icon: Icons.person_outline_rounded,
              ),
              MenuLink(
                strings.help,
                () => context.push(AppRoute.help),
                subtitle: strings.appVersion(AppConstants.appVersion),
                icon: Icons.info_outline_rounded,
              ),
              SwitchListTile(
                title: Text(strings.notificationSwitch),
                subtitle: Text(strings.notificationNote),
                value: preferences.notifications,
                onChanged: saving
                    ? null
                    : (enabled) => savePreferences(
                        context,
                        ref,
                        (value) => value.copyWith(notifications: enabled),
                      ),
              ),
              MenuLink(
                strings.resetSettings,
                saving
                    ? null
                    : () async {
                        if (!await confirmAction(
                              context,
                              title: strings.resetTitle,
                              message: strings.resetBody,
                            ) ||
                            !context.mounted) {
                          return;
                        }
                        final saved = await savePreferences(
                          context,
                          ref,
                          (current) => AppPreferences(
                            onboardingComplete: current.onboardingComplete,
                          ),
                        );
                        if (saved && context.mounted) {
                          showFeedback(context, strings.settingsReset);
                        }
                      },
                icon: Icons.restart_alt_rounded,
              ),
            ],
          ),
        ]),
      ],
    );
  }
}
