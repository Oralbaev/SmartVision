import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../data/models/smart_vision_models.dart';
import '../../../data/repositories/dependencies.dart';
import '../../settings/application/preferences_controller.dart';
import 'device_controller.dart';

final _telemetryStreamProvider = StreamProvider.autoDispose<DeviceTelemetry?>((
  ref,
) {
  final device = ref.watch(deviceProvider.select((state) => state.connected));
  final demo = ref.watch(demoEnabledProvider);
  final repository = ref.watch(hardwareIntegrationsProvider)?.telemetry;
  if (demo || device == null || device.demonstration || repository == null) {
    return Stream.value(null);
  }
  return repository.observe(device);
});

final deviceTelemetryProvider = Provider.autoDispose<DeviceTelemetry?>((ref) {
  final value = ref.watch(_telemetryStreamProvider);
  return value.isLoading ? null : value.asData?.value;
});
