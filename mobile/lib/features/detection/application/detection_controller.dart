import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../data/models/smart_vision_models.dart';
import '../../../data/repositories/dependencies.dart';
import '../../device/application/device_controller.dart';
import '../../history/application/history_controller.dart';
import '../../settings/application/preferences_controller.dart';
import '../../voice/application/voice_controller.dart';

enum DetectionPhase { stopped, starting, running, stopping, failed }

typedef DetectionState = ({
  DetectionPhase phase,
  SensorStatus camera,
  SensorStatus sensors,
});

final detectionProvider = NotifierProvider<DetectionController, DetectionState>(
  DetectionController.new,
);

class DetectionController extends Notifier<DetectionState> {
  static const _stopped = (
    phase: DetectionPhase.stopped,
    camera: SensorStatus.unknown,
    sensors: SensorStatus.unknown,
  );
  StreamSubscription<DetectionUpdate>? _session;

  @override
  DetectionState build() {
    ref.watch(integrationsProvider);
    if (!ref.watch(demoEnabledProvider)) {
      ref.watch(deviceProvider.select((value) => value.connected));
    }
    _session = null;
    ref.onDispose(() {
      final session = _session;
      if (session != null) {
        unawaited(session.cancel().then<void>((_) {}, onError: (Object _) {}));
      }
    });
    return _stopped;
  }

  void start() {
    final integrations = ref.read(integrationsProvider);
    final preferences = ref.read(preferencesProvider).asData?.value.preferences;
    if (integrations == null ||
        preferences == null ||
        (state.phase != DetectionPhase.stopped &&
            state.phase != DetectionPhase.failed)) {
      return;
    }
    final device = ref.read(deviceProvider).connected;
    if (!preferences.demoEnabled && (device == null || device.demonstration)) {
      return;
    }
    final operationRef = ref;
    state = (
      phase: DetectionPhase.starting,
      camera: SensorStatus.unknown,
      sensors: SensorStatus.unknown,
    );
    try {
      _session = integrations.detection
          .monitor(device, preferences.detection)
          .listen(
            (update) {
              if (!operationRef.mounted) return;
              state = (
                phase: DetectionPhase.running,
                camera: update.camera,
                sensors: update.sensors,
              );
              final warning = update.warning;
              if (warning == null ||
                  warning.demonstration != preferences.demoEnabled) {
                return;
              }
              ref.read(warningHistoryProvider.notifier).append(warning);
              ref.read(voiceProvider.notifier).deliver(warning);
            },
            onError: (Object _) {
              if (operationRef.mounted) _fail();
            },
            onDone: () {
              if (!operationRef.mounted) return;
              _session = null;
              state = _stopped;
            },
            cancelOnError: true,
          );
    } catch (_) {
      _fail();
    }
  }

  void nextDemoObstacle() {
    if (state.phase == DetectionPhase.running &&
        ref.read(demoEnabledProvider)) {
      ref.read(integrationsProvider)?.nextDemoObstacle?.call();
    }
  }

  Future<void> stop() async {
    final session = _session;
    if (session == null || state.phase == DetectionPhase.stopping) return;
    final operationRef = ref;
    state = (
      phase: DetectionPhase.stopping,
      camera: state.camera,
      sensors: state.sensors,
    );
    try {
      await session.cancel();
      if (!operationRef.mounted) return;
      _session = null;
      state = _stopped;
    } catch (_) {
      if (operationRef.mounted) _fail();
    }
  }

  void _fail() {
    _session = null;
    state = (
      phase: DetectionPhase.failed,
      camera: SensorStatus.unknown,
      sensors: SensorStatus.unknown,
    );
  }
}
