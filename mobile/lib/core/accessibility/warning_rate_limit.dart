import '../../data/models/smart_vision_models.dart';

class WarningRateLimit {
  WarningRateLimit({Duration Function()? elapsed}) {
    final clock = Stopwatch()..start();
    _elapsed = elapsed ?? (() => clock.elapsed);
  }

  static const interval = Duration(seconds: 5);
  late final Duration Function() _elapsed;
  Duration? _last;
  HazardLevel? _lastLevel;

  bool take(HazardLevel level) {
    final now = _elapsed();
    final last = _last;
    if (last != null &&
        now - last < interval &&
        level.index <= _lastLevel!.index) {
      return false;
    }
    _last = now;
    _lastLevel = level;
    return true;
  }
}
