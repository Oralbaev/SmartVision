import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/localization/app_localizations.dart';
import '../../../app/localization/localization.dart';
import '../../../app/router/app_router.dart';
import '../../../core/constants/app_constants.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/demo_access.dart';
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
      showBack: true,
      children: [
        ActionButton(strings.voice, () => context.push(AppRoute.voice)),
        ActionButton(
          strings.detectionSettings,
          () => context.push(AppRoute.detectionSettings),
        ),
        Section(strings.appLanguage, [
          if (locales.length == 1)
            Text(strings.languageAvailability)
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
        ]),
        Section(strings.accessibility, [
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
          Text(strings.systemScaleHelp),
        ]),
        Section(strings.notifications, [
          SwitchListTile(
            title: Text(strings.notificationSwitch),
            value: preferences.notifications,
            onChanged: saving
                ? null
                : (enabled) => savePreferences(
                    context,
                    ref,
                    (value) => value.copyWith(notifications: enabled),
                  ),
          ),
          Text(strings.notificationNote),
        ]),
        Section(strings.demoMode, [
          SwitchListTile(
            title: Text(strings.demoToggle),
            value: preferences.demoEnabled,
            onChanged: saving
                ? null
                : (enabled) => changeDemoMode(context, ref, enabled),
          ),
          LiveText(preferences.demoEnabled ? strings.demoOn : strings.demoOff),
          Text(strings.demoDescription),
        ]),
        Section(strings.aboutApp, [
          Text(strings.appVersion(AppConstants.appVersion)),
          ActionButton(strings.help, () => context.push(AppRoute.help)),
        ]),
        ActionButton(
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
                    (_) => const AppPreferences(),
                  );
                  if (saved && context.mounted) {
                    showFeedback(context, strings.settingsReset);
                  }
                },
        ),
      ],
    );
  }
}
