import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/accessibility/warning_rate_limit.dart';
import '../../../data/models/smart_vision_models.dart';
import '../../../data/repositories/dependencies.dart';
import '../../settings/application/preferences_controller.dart';

enum VoiceFeedback { idle, playing, tested, repeated, failed }

final voiceProvider = NotifierProvider<VoiceController, VoiceFeedback>(
  VoiceController.new,
);

class VoiceController extends Notifier<VoiceFeedback> {
  late WarningRateLimit _limit;

  @override
  VoiceFeedback build() {
    ref.watch(integrationsProvider);
    _limit = WarningRateLimit();
    return VoiceFeedback.idle;
  }

  Future<void> preview([WarningEvent? warning]) async {
    if (state == VoiceFeedback.playing) return;
    final audio = ref.read(integrationsProvider)?.audio;
    final preferences = ref
        .read(preferencesProvider)
        .asData
        ?.value
        .preferences
        .voice;
    if (audio == null || preferences == null || !preferences.enabled) return;
    if (warning != null &&
        warning.demonstration != ref.read(demoEnabledProvider)) {
      return;
    }
    final operationRef = ref;
    state = VoiceFeedback.playing;
    try {
      if (warning == null) {
        await audio.playTest(preferences);
      } else {
        await audio.playWarning(warning, preferences);
      }
      if (!operationRef.mounted) return;
      state = warning == null ? VoiceFeedback.tested : VoiceFeedback.repeated;
    } catch (_) {
      if (operationRef.mounted) state = VoiceFeedback.failed;
    }
  }

  void deliver(WarningEvent warning) {
    final audio = ref.read(integrationsProvider)?.audio;
    final preferences = ref
        .read(preferencesProvider)
        .asData
        ?.value
        .preferences
        .voice;
    if (audio == null ||
        preferences == null ||
        !preferences.enabled ||
        warning.demonstration != ref.read(demoEnabledProvider) ||
        !_limit.take(warning.level)) {
      return;
    }
    final operationRef = ref;
    unawaited(() async {
      try {
        await audio.playWarning(warning, preferences);
      } catch (_) {
        if (operationRef.mounted && state != VoiceFeedback.playing) {
          state = VoiceFeedback.failed;
        }
      }
    }());
  }
}
