import 'dart:async';

import '../models/preferences.dart';
import '../models/smart_vision_models.dart';
import '../repositories/repositories.dart';

class MockDeviceRepository implements DeviceRepository {
  static const available = SmartVisionDevice(
    id: 'demo-01',
    name: 'SmartVision 01',
    demonstration: true,
  );
  static const unavailable = SmartVisionDevice(
    id: 'demo-02',
    name: 'SmartVision 02',
    demonstration: true,
  );

  @override
  Future<List<SmartVisionDevice>> discover() async => [available, unavailable];

  @override
  Future<void> connect(SmartVisionDevice device) async {
    if (!device.demonstration || device.id != available.id) {
      throw StateError('Demo device is unavailable');
    }
  }

  @override
  Future<void> disconnect() async {
    // The demo transport has no socket to release.
  }
}

class MockDetectionRepository implements DetectionRepository {
  MockDetectionRepository({DateTime Function()? now})
    : _now = now ?? DateTime.now;

  static const _scenario = [
    (ObstacleKind.ahead, ObstacleDirection.ahead, HazardLevel.caution, 145),
    (ObstacleKind.left, ObstacleDirection.left, HazardLevel.caution, 110),
    (ObstacleKind.right, ObstacleDirection.right, HazardLevel.high, 75),
    (ObstacleKind.stairsUp, ObstacleDirection.ahead, HazardLevel.high, 90),
    (
      ObstacleKind.stairsDown,
      ObstacleDirection.ahead,
      HazardLevel.critical,
      65,
    ),
    (ObstacleKind.drop, ObstacleDirection.ahead, HazardLevel.critical, 50),
    (
      ObstacleKind.unknown,
      ObstacleDirection.unknown,
      HazardLevel.caution,
      null,
    ),
  ];

  final DateTime Function() _now;
  StreamController<DetectionUpdate>? _session;
  int _next = 0;

  @override
  Stream<DetectionUpdate> monitor(
    SmartVisionDevice? device,
    DetectionPreferences preferences,
  ) {
    late final StreamController<DetectionUpdate> controller;
    controller = StreamController<DetectionUpdate>(
      onListen: () {
        _session = controller;
        _next = 0;
        nextObstacle();
      },
      onCancel: () async {
        if (identical(_session, controller)) _session = null;
        unawaited(controller.close());
      },
    );
    return controller.stream;
  }

  void nextObstacle() {
    final session = _session;
    if (session == null) return;
    final (kind, direction, level, distance) = _scenario[_next];
    _next = (_next + 1) % _scenario.length;
    session.add(
      DetectionUpdate(
        camera: SensorStatus.available,
        sensors: SensorStatus.available,
        warning: WarningEvent(
          time: _now(),
          kind: kind,
          direction: direction,
          level: level,
          distanceCm: distance,
          demonstration: true,
        ),
      ),
    );
  }
}

class MockNavigationRepository implements NavigationRepository {
  @override
  Future<RoutePlan> plan(String destination) async => RoutePlan(
    destination: destination,
    distanceMeters: 300,
    demonstration: true,
    steps: const [
      RouteStep(Maneuver.start),
      RouteStep(Maneuver.straight, distanceMeters: 200),
      RouteStep(Maneuver.right),
      RouteStep(Maneuver.straight, distanceMeters: 100),
      RouteStep(Maneuver.arrival),
    ],
  );
}

class MockAudioRepository implements AudioRepository {
  @override
  Future<void> playTest(VoicePreferences preferences) => _simulate(preferences);

  @override
  Future<void> playWarning(WarningEvent warning, VoicePreferences preferences) {
    if (!warning.demonstration) {
      return Future.error(StateError('Expected a demo warning'));
    }
    return _simulate(preferences);
  }

  Future<void> _simulate(VoicePreferences preferences) async {
    if (!preferences.enabled) throw StateError('Voice preferences disabled');
  }
}

class MockWarningHistoryRepository implements WarningHistoryRepository {
  static const _capacity = 50;
  final _events = <WarningEvent>[];

  @override
  List<WarningEvent> read() => List.unmodifiable(_events.reversed);

  @override
  void append(WarningEvent warning) {
    if (_events.length == _capacity) _events.removeAt(0);
    _events.add(warning);
  }

  @override
  void clear() => _events.clear();
}
