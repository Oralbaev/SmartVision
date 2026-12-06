import '../models/preferences.dart';
import '../models/smart_vision_models.dart';

abstract interface class DeviceRepository {
  Future<List<SmartVisionDevice>> discover();
  Future<void> connect(SmartVisionDevice device);
  Future<void> disconnect();
}

abstract interface class DeviceTelemetryRepository {
  /// Reports measurements from the currently connected physical device.
  Stream<DeviceTelemetry> observe(SmartVisionDevice device);
}

abstract interface class DetectionRepository {
  /// Starts a detection session. Cancelling the subscription releases it.
  Stream<DetectionUpdate> monitor(
    SmartVisionDevice? device,
    DetectionPreferences preferences,
  );
}

abstract interface class NavigationRepository {
  Future<RoutePlan> plan(String destination);
}

abstract interface class AudioRepository {
  Future<void> playTest(VoicePreferences preferences);
  Future<void> playWarning(WarningEvent warning, VoicePreferences preferences);
}

abstract interface class WarningHistoryRepository {
  List<WarningEvent> read();
  void append(WarningEvent warning);
  void clear();
}

abstract interface class PreferencesRepository {
  Future<AppPreferences> load();
  Future<void> save(AppPreferences preferences);
}
