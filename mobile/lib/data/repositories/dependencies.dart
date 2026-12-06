import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../features/settings/application/preferences_controller.dart';
import '../mock/mock_repositories.dart';
import 'repositories.dart';

class Integrations {
  const Integrations({
    required this.device,
    required this.detection,
    required this.navigation,
    required this.audio,
    this.nextDemoObstacle,
    this.telemetry,
  });

  final DeviceRepository device;
  final DeviceTelemetryRepository? telemetry;
  final DetectionRepository detection;
  final NavigationRepository navigation;
  final AudioRepository audio;
  final void Function()? nextDemoObstacle;
}

final hardwareIntegrationsProvider = Provider<Integrations?>((ref) => null);

final demoIntegrationsProvider = Provider<Integrations>((ref) {
  final detection = MockDetectionRepository();
  return Integrations(
    device: MockDeviceRepository(),
    detection: detection,
    navigation: MockNavigationRepository(),
    audio: MockAudioRepository(),
    nextDemoObstacle: detection.nextObstacle,
  );
});

final integrationsProvider = Provider<Integrations?>((ref) {
  return ref.watch(demoEnabledProvider)
      ? ref.watch(demoIntegrationsProvider)
      : ref.watch(hardwareIntegrationsProvider);
});

final historyRepositoryProvider = Provider<WarningHistoryRepository>(
  (ref) => MockWarningHistoryRepository(),
);
