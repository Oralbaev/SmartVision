import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:smartvision_app/core/accessibility/warning_rate_limit.dart';
import 'package:smartvision_app/data/mock/mock_repositories.dart';
import 'package:smartvision_app/data/models/preferences.dart';
import 'package:smartvision_app/data/models/smart_vision_models.dart';
import 'package:smartvision_app/data/repositories/local_preferences_repository.dart';

void main() {
  test('local settings round-trip all option groups', () async {
    SharedPreferencesAsyncPlatform.instance =
        InMemorySharedPreferencesAsync.empty();
    const preferences = AppPreferences(
      highContrast: false,
      readingSize: ReadingSize.extraLarge,
      notifications: false,
      demoEnabled: true,
      voice: (
        enabled: false,
        volume: 60,
        speed: 120,
        language: WarningLanguage.kazakh,
      ),
      detection: (
        profile: DetectionProfile.custom,
        sensitivity: 4,
        distanceCm: 200,
        stairs: false,
        drops: false,
        repeat: true,
      ),
    );
    await LocalPreferencesRepository().save(preferences);
    final restored = await LocalPreferencesRepository().load();
    expect(restored.toJson(), preferences.toJson());
  });

  test(
    'demo emits seven distinguishable samples only while subscribed',
    () async {
      final repository = MockDetectionRepository(
        now: () => DateTime(2026, 1, 1),
      );
      repository.nextObstacle();
      final updates = <DetectionUpdate>[];
      final first = repository
          .monitor(null, PreferenceLimits.standard)
          .listen(updates.add);
      for (var index = 1; index < ObstacleKind.values.length; index++) {
        repository.nextObstacle();
      }
      await pumpEventQueue();
      final events = updates.map((update) => update.warning!).toList();
      expect(events.map((event) => event.kind), ObstacleKind.values);
      expect(events.every((event) => event.demonstration), isTrue);
      expect(events.last.distanceCm, isNull);
      await first.cancel();
      repository.nextObstacle();
      await pumpEventQueue();
      expect(updates, hasLength(ObstacleKind.values.length));
      final restarted = await repository
          .monitor(null, PreferenceLimits.standard)
          .first;
      expect(restarted.warning?.kind, ObstacleKind.ahead);
    },
  );

  test('warning rate limit suppresses repeated and lower priority audio', () {
    var elapsed = Duration.zero;
    final limiter = WarningRateLimit(elapsed: () => elapsed);
    expect(limiter.take(HazardLevel.caution), isTrue);
    expect(limiter.take(HazardLevel.caution), isFalse);
    expect(limiter.take(HazardLevel.critical), isTrue);
    expect(limiter.take(HazardLevel.high), isFalse);
    expect(limiter.take(HazardLevel.critical), isFalse);
    elapsed += WarningRateLimit.interval;
    expect(limiter.take(HazardLevel.high), isTrue);
  });
}
