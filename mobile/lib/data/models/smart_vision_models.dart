enum ObstacleKind { ahead, left, right, stairsUp, stairsDown, drop, unknown }

enum ObstacleDirection { ahead, left, right, unknown }

enum HazardLevel { caution, high, critical }

enum SensorStatus { unknown, available, unavailable }

enum DeviceLinkStatus { unknown, connecting, disconnected, connected }

class DeviceTelemetry {
  const DeviceTelemetry({
    this.bluetooth = DeviceLinkStatus.unknown,
    this.wifi = DeviceLinkStatus.unknown,
    this.batteryPercent,
    this.camera,
    this.sensors,
  });

  final DeviceLinkStatus bluetooth;
  final DeviceLinkStatus wifi;
  final int? batteryPercent;
  final SensorStatus? camera;
  final SensorStatus? sensors;

  int? get measuredBatteryPercent {
    final percent = batteryPercent;
    return percent != null && percent >= 0 && percent <= 100 ? percent : null;
  }
}

class SmartVisionDevice {
  const SmartVisionDevice({
    required this.id,
    required this.name,
    this.demonstration = false,
  });

  final String id;
  final String name;
  final bool demonstration;
}

class WarningEvent {
  const WarningEvent({
    required this.time,
    required this.kind,
    required this.direction,
    required this.level,
    this.distanceCm,
    this.demonstration = false,
  });

  final DateTime time;
  final ObstacleKind kind;
  final ObstacleDirection direction;
  final HazardLevel level;
  final int? distanceCm;
  final bool demonstration;
}

class DetectionUpdate {
  const DetectionUpdate({
    required this.camera,
    required this.sensors,
    this.warning,
  });

  final SensorStatus camera;
  final SensorStatus sensors;
  final WarningEvent? warning;
}

enum Maneuver { start, straight, right, arrival }

class RouteStep {
  const RouteStep(this.maneuver, {this.distanceMeters});

  final Maneuver maneuver;
  final int? distanceMeters;
}

class RoutePlan {
  const RoutePlan({
    required this.destination,
    required this.steps,
    required this.distanceMeters,
    this.demonstration = false,
  });

  final String destination;
  final List<RouteStep> steps;
  final int distanceMeters;
  final bool demonstration;
}
