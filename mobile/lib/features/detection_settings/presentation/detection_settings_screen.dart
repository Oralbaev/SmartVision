import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/localization/localization.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/preference_slider.dart';
import '../../../core/widgets/surface_widgets.dart';
import '../../../data/models/preferences.dart';
import '../../settings/application/preferences_controller.dart';
import '../../settings/presentation/preferences_feedback.dart';

class DetectionSettingsScreen extends ConsumerWidget {
  const DetectionSettingsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = context.strings;
    final snapshot = ref.watch(preferencesProvider).requireValue;
    final detection = snapshot.preferences.detection;
    final editable =
        !snapshot.saving && detection.profile == DetectionProfile.custom;
    Future<bool> save({
      DetectionProfile? profile,
      int? sensitivity,
      int? distance,
      bool? stairs,
      bool? drops,
      bool? repeat,
    }) => savePreferences(context, ref, (value) {
      final settings = value.detection;
      final next = switch (profile ?? settings.profile) {
        DetectionProfile.standard => PreferenceLimits.standard,
        DetectionProfile.cautious => PreferenceLimits.cautious,
        DetectionProfile.custom => (
          profile: DetectionProfile.custom,
          sensitivity: sensitivity ?? settings.sensitivity,
          distanceCm: distance ?? settings.distanceCm,
          stairs: stairs ?? settings.stairs,
          drops: drops ?? settings.drops,
          repeat: repeat ?? settings.repeat,
        ),
      };
      return value.copyWith(detection: next);
    });

    return ScreenPage(
      title: strings.detectionSettings,
      showBack: true,
      children: [
        ScreenFeedback(strings.savedDetectionNote, live: false),
        const SizedBox(height: AppSpacing.small),
        ChoiceField<DetectionProfile>(
          label: strings.profile,
          value: detection.profile,
          options: DetectionProfile.values,
          name: strings.profileName,
          onChanged: snapshot.saving ? null : (value) => save(profile: value),
        ),
        if (detection.profile != DetectionProfile.custom)
          Text(strings.editProfileHint),
        const SizedBox(height: AppSpacing.medium),
        PreferenceSlider(
          label: strings.sensitivity,
          value: detection.sensitivity,
          min: PreferenceLimits.sensitivityMin,
          max: PreferenceLimits.sensitivityMax,
          step: 1,
          format: strings.numberValue,
          onChanged: editable ? (value) => save(sensitivity: value) : null,
        ),
        PreferenceSlider(
          label: strings.detectionDistance,
          value: detection.distanceCm,
          min: PreferenceLimits.distanceMin,
          max: PreferenceLimits.distanceMax,
          step: PreferenceLimits.distanceStep,
          format: strings.distanceValue,
          onChanged: editable ? (value) => save(distance: value) : null,
        ),
        MenuGroup(
          children: [
            SwitchListTile(
              title: Text(strings.stairs),
              value: detection.stairs,
              onChanged: editable ? (value) => save(stairs: value) : null,
            ),
            SwitchListTile(
              title: Text(strings.drops),
              value: detection.drops,
              onChanged: editable ? (value) => save(drops: value) : null,
            ),
            SwitchListTile(
              title: Text(strings.repeatDetection),
              value: detection.repeat,
              onChanged: editable ? (value) => save(repeat: value) : null,
            ),
          ],
        ),
      ],
    );
  }
}
