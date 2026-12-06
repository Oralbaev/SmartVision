import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/localization/localization.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/demo_access.dart';
import '../../../core/widgets/preference_slider.dart';
import '../../../core/widgets/surface_widgets.dart';
import '../../../data/models/preferences.dart';
import '../../../data/repositories/dependencies.dart';
import '../../history/application/history_controller.dart';
import '../../settings/application/preferences_controller.dart';
import '../../settings/presentation/preferences_feedback.dart';
import '../application/voice_controller.dart';

class VoiceScreen extends ConsumerWidget {
  const VoiceScreen({super.key, this.audioOnly = false, this.audioPath});

  final bool audioOnly;
  final String? audioPath;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = context.strings;
    final prefs = ref.watch(preferencesProvider).requireValue;
    final voice = prefs.preferences.voice;
    final demo = ref.watch(demoEnabledProvider);
    final integrated = ref.watch(integrationsProvider) != null;
    final status = ref.watch(voiceProvider);
    final warning = ref.watch(
      warningHistoryProvider.select(
        (items) =>
            items.where((warning) => warning.demonstration == demo).firstOrNull,
      ),
    );
    final controller = ref.read(voiceProvider.notifier);
    final busy = status == VoiceFeedback.playing;
    final message = switch (status) {
      VoiceFeedback.idle => null,
      VoiceFeedback.playing => strings.voicePlaying,
      VoiceFeedback.tested =>
        demo ? strings.voiceDemoTested : strings.voiceTested,
      VoiceFeedback.repeated =>
        demo ? strings.voiceDemoRepeated : strings.voiceRepeated,
      VoiceFeedback.failed => strings.voiceFailed,
    };
    Future<bool> save({
      bool? enabled,
      int? volume,
      int? speed,
      WarningLanguage? language,
    }) => savePreferences(context, ref, (value) {
      final current = value.voice;
      return value.copyWith(
        voice: (
          enabled: enabled ?? current.enabled,
          volume: volume ?? current.volume,
          speed: speed ?? current.speed,
          language: language ?? current.language,
        ),
      );
    });

    if (audioOnly) {
      return ScreenPage(
        title: strings.audioSettings,
        showBack: true,
        children: [
          PreferenceSlider(
            label: strings.voiceVolume,
            value: voice.volume,
            min: 0,
            max: PreferenceLimits.volumeMax,
            step: PreferenceLimits.percentStep,
            format: strings.percentValue,
            onChanged: prefs.saving ? null : (volume) => save(volume: volume),
          ),
          PreferenceSlider(
            label: strings.voiceSpeed,
            value: voice.speed,
            min: PreferenceLimits.speedMin,
            max: PreferenceLimits.speedMax,
            step: PreferenceLimits.percentStep,
            format: strings.percentValue,
            onChanged: prefs.saving ? null : (speed) => save(speed: speed),
          ),
          const SizedBox(height: AppSpacing.medium),
        ],
      );
    }

    return ScreenPage(
      title: strings.voice,
      showBack: true,
      children: [
        Text(strings.voiceExplanation),
        const SizedBox(height: AppSpacing.medium),
        MenuGroup(
          children: [
            SwitchListTile(
              title: Text(strings.voiceEnabled),
              value: voice.enabled,
              onChanged: prefs.saving
                  ? null
                  : (enabled) => save(enabled: enabled),
            ),
            ChoiceField<WarningLanguage>(
              label: strings.voiceLanguage,
              value: voice.language,
              options: WarningLanguage.values,
              name: strings.warningLanguage,
              onChanged: prefs.saving
                  ? null
                  : (language) => save(language: language),
            ),
          ],
        ),
        const SizedBox(height: AppSpacing.medium),
        if (audioPath case final path?)
          MenuGroup(
            children: [
              MenuLink(
                strings.audioSettings,
                () => context.push(path),
                icon: Icons.volume_up_outlined,
              ),
            ],
          ),
        const SizedBox(height: AppSpacing.medium),
        if (demo)
          StatusPanel(
            emphasized: true,
            children: [Text(strings.voiceDemoExplanation)],
          ),
        if (!integrated) ...[
          Text(strings.voiceOutputUnavailable),
          const DemoAccess(),
        ] else ...[
          if (!voice.enabled) Text(strings.voiceDisabled),
          ActionButton(
            strings.testVoice,
            voice.enabled && !busy ? () => controller.preview() : null,
            primary: true,
          ),
          ActionButton(
            strings.repeatWarning,
            voice.enabled && !busy && warning != null
                ? () => controller.preview(warning)
                : null,
          ),
          if (voice.enabled && warning == null) Text(strings.voiceNoWarning),
          if (message != null)
            ScreenFeedback(
              message,
              tone: status == VoiceFeedback.failed
                  ? StatusTone.critical
                  : StatusTone.neutral,
            ),
        ],
      ],
    );
  }
}
