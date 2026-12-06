import 'package:flutter/material.dart';

import '../../data/models/preferences.dart';
import '../../data/models/smart_vision_models.dart';
import '../../features/detection/application/detection_controller.dart';
import 'app_localizations.dart';

extension LocalizedContext on BuildContext {
  AppLocalizations get strings => AppLocalizations.of(this)!;

  String eventTime(DateTime time) {
    final local = time.toLocal();
    final platform = MaterialLocalizations.of(this);
    return strings.warningTime(
      platform.formatMediumDate(local),
      platform.formatTimeOfDay(
        TimeOfDay.fromDateTime(local),
        alwaysUse24HourFormat: MediaQuery.alwaysUse24HourFormatOf(this),
      ),
    );
  }
}

extension LocalizedModels on AppLocalizations {
  String obstacle(ObstacleKind kind) => switch (kind) {
    ObstacleKind.ahead => obstacleAhead,
    ObstacleKind.left => obstacleLeft,
    ObstacleKind.right => obstacleRight,
    ObstacleKind.stairsUp => obstacleStairsUp,
    ObstacleKind.stairsDown => obstacleStairsDown,
    ObstacleKind.drop => obstacleDrop,
    ObstacleKind.unknown => obstacleUnknown,
  };

  String direction(ObstacleDirection direction) => switch (direction) {
    ObstacleDirection.ahead => directionAhead,
    ObstacleDirection.left => directionLeft,
    ObstacleDirection.right => directionRight,
    ObstacleDirection.unknown => directionUnknown,
  };

  String hazard(HazardLevel level) => switch (level) {
    HazardLevel.caution => hazardCaution,
    HazardLevel.high => hazardHigh,
    HazardLevel.critical => hazardCritical,
  };

  String sensor(SensorStatus status, {required bool demo}) => switch (status) {
    SensorStatus.unknown => sensorUnknown,
    SensorStatus.available => demo ? sensorAvailableDemo : sensorAvailable,
    SensorStatus.unavailable => sensorUnavailable,
  };

  String deviceLink(DeviceLinkStatus status) => switch (status) {
    DeviceLinkStatus.unknown => healthUnavailable,
    DeviceLinkStatus.connecting => linkConnecting,
    DeviceLinkStatus.disconnected => linkDisconnected,
    DeviceLinkStatus.connected => linkConnected,
  };

  String detectionStatus(DetectionPhase phase, {required bool demo}) =>
      switch (phase) {
        DetectionPhase.stopped => detectionStopped,
        DetectionPhase.starting => detectionStarting,
        DetectionPhase.running =>
          demo ? demoDetectionRunning : detectionRunning,
        DetectionPhase.stopping => detectionStopping,
        DetectionPhase.failed => detectionFailed,
      };

  String connectionStatus(SmartVisionDevice? device) => switch (device) {
    null => disconnected,
    SmartVisionDevice(demonstration: true, :final name) => demoConnected(name),
    SmartVisionDevice(:final name) => connected(name),
  };

  String instruction(RouteStep step) => switch (step.maneuver) {
    Maneuver.start => routeStepStart,
    Maneuver.straight => routeStepStraight(step.distanceMeters ?? 0),
    Maneuver.right => routeStepRight,
    Maneuver.arrival => routeStepArrival,
  };

  String profileName(DetectionProfile value) => switch (value) {
    DetectionProfile.standard => standard,
    DetectionProfile.cautious => cautious,
    DetectionProfile.custom => custom,
  };

  String languageName(String code) => switch (code) {
    'ru' => langRussian,
    'kk' => langKazakh,
    'en' => langEnglish,
    _ => code,
  };

  String warningLanguage(WarningLanguage value) => switch (value) {
    WarningLanguage.russian => langRussian,
    WarningLanguage.kazakh => langKazakh,
    WarningLanguage.english => langEnglish,
  };

  String readingSizeName(ReadingSize value) => switch (value) {
    ReadingSize.system => sizeSystem,
    ReadingSize.large => sizeLarge,
    ReadingSize.extraLarge => sizeExtra,
  };
}
