enum DetectionProfile { standard, cautious, custom }

enum WarningLanguage { russian, kazakh, english }

enum AppearanceMode { system, light, dark }

enum ReadingSize { system, large, extraLarge }

typedef DetectionPreferences = ({
  DetectionProfile profile,
  int sensitivity,
  int distanceCm,
  bool stairs,
  bool drops,
  bool repeat,
});

typedef VoicePreferences = ({
  bool enabled,
  int volume,
  int speed,
  WarningLanguage language,
});

abstract final class PreferenceLimits {
  static const sensitivityMin = 1;
  static const sensitivityMax = 5;
  static const distanceMin = 50;
  static const distanceMax = 300;
  static const distanceStep = 50;
  static const volumeMax = 100;
  static const speedMin = 50;
  static const speedMax = 150;
  static const percentStep = 10;

  static const standard = (
    profile: DetectionProfile.standard,
    sensitivity: 3,
    distanceCm: 150,
    stairs: true,
    drops: true,
    repeat: false,
  );

  static const cautious = (
    profile: DetectionProfile.cautious,
    sensitivity: 5,
    distanceCm: 250,
    stairs: true,
    drops: true,
    repeat: true,
  );
}

class AppPreferences {
  const AppPreferences({
    this.locale = 'ru',
    this.highContrast = true,
    this.theme = AppearanceMode.system,
    this.onboardingComplete = false,
    this.homeAddress = '',
    this.workAddress = '',
    this.readingSize = ReadingSize.system,
    this.notifications = true,
    this.demoEnabled = false,
    this.voice = (
      enabled: true,
      volume: 80,
      speed: 100,
      language: WarningLanguage.russian,
    ),
    this.detection = PreferenceLimits.standard,
  });

  factory AppPreferences.fromJson(Map<String, Object?> json) {
    const defaults = AppPreferences();
    final voice = json['voice'];
    final detection = json['detection'];
    final v = voice is Map<String, Object?> ? voice : <String, Object?>{};
    final d = detection is Map<String, Object?>
        ? detection
        : <String, Object?>{};
    final profile = _enum(
      d['profile'],
      DetectionProfile.values,
      defaults.detection.profile,
    );
    final preset = profile == DetectionProfile.cautious
        ? PreferenceLimits.cautious
        : PreferenceLimits.standard;
    return AppPreferences(
      locale: json['locale'] is String
          ? json['locale'] as String
          : defaults.locale,
      highContrast: _bool(json['highContrast'], defaults.highContrast),
      theme: _enum(json['theme'], AppearanceMode.values, defaults.theme),
      // Existing installations already have a preferences record.
      onboardingComplete: _bool(json['onboardingComplete'], true),
      homeAddress: _address(json['homeAddress']),
      workAddress: _address(json['workAddress']),
      readingSize: _enum(
        json['readingSize'],
        ReadingSize.values,
        defaults.readingSize,
      ),
      notifications: _bool(json['notifications'], defaults.notifications),
      demoEnabled: _bool(json['demoEnabled'], defaults.demoEnabled),
      voice: (
        enabled: _bool(v['enabled'], defaults.voice.enabled),
        volume: _int(
          v['volume'],
          defaults.voice.volume,
          0,
          PreferenceLimits.volumeMax,
          PreferenceLimits.percentStep,
        ),
        speed: _int(
          v['speed'],
          defaults.voice.speed,
          PreferenceLimits.speedMin,
          PreferenceLimits.speedMax,
          PreferenceLimits.percentStep,
        ),
        language: _enum(
          v['language'],
          WarningLanguage.values,
          defaults.voice.language,
        ),
      ),
      detection: profile == DetectionProfile.custom
          ? (
              profile: profile,
              sensitivity: _int(
                d['sensitivity'],
                preset.sensitivity,
                PreferenceLimits.sensitivityMin,
                PreferenceLimits.sensitivityMax,
                1,
              ),
              distanceCm: _int(
                d['distanceCm'],
                preset.distanceCm,
                PreferenceLimits.distanceMin,
                PreferenceLimits.distanceMax,
                PreferenceLimits.distanceStep,
              ),
              stairs: _bool(d['stairs'], preset.stairs),
              drops: _bool(d['drops'], preset.drops),
              repeat: _bool(d['repeat'], preset.repeat),
            )
          : preset,
    );
  }

  final String locale;
  final bool highContrast;
  final AppearanceMode theme;
  final bool onboardingComplete;
  final String homeAddress;
  final String workAddress;
  final ReadingSize readingSize;
  final bool notifications;
  final bool demoEnabled;
  final VoicePreferences voice;
  final DetectionPreferences detection;

  AppPreferences copyWith({
    String? locale,
    bool? highContrast,
    AppearanceMode? theme,
    bool? onboardingComplete,
    String? homeAddress,
    String? workAddress,
    ReadingSize? readingSize,
    bool? notifications,
    bool? demoEnabled,
    VoicePreferences? voice,
    DetectionPreferences? detection,
  }) => AppPreferences(
    locale: locale ?? this.locale,
    highContrast: highContrast ?? this.highContrast,
    theme: theme ?? this.theme,
    onboardingComplete: onboardingComplete ?? this.onboardingComplete,
    homeAddress: homeAddress ?? this.homeAddress,
    workAddress: workAddress ?? this.workAddress,
    readingSize: readingSize ?? this.readingSize,
    notifications: notifications ?? this.notifications,
    demoEnabled: demoEnabled ?? this.demoEnabled,
    voice: voice ?? this.voice,
    detection: detection ?? this.detection,
  );

  Map<String, Object?> toJson() => {
    'locale': locale,
    'highContrast': highContrast,
    'theme': theme.name,
    'onboardingComplete': onboardingComplete,
    'homeAddress': homeAddress,
    'workAddress': workAddress,
    'readingSize': readingSize.name,
    'notifications': notifications,
    'demoEnabled': demoEnabled,
    'voice': {
      'enabled': voice.enabled,
      'volume': voice.volume,
      'speed': voice.speed,
      'language': voice.language.name,
    },
    'detection': {
      'profile': detection.profile.name,
      'sensitivity': detection.sensitivity,
      'distanceCm': detection.distanceCm,
      'stairs': detection.stairs,
      'drops': detection.drops,
      'repeat': detection.repeat,
    },
  };

  static String _address(Object? value) => value is String ? value.trim() : '';

  static bool _bool(Object? value, bool fallback) =>
      value is bool ? value : fallback;

  static T _enum<T extends Enum>(Object? value, List<T> values, T fallback) =>
      values.where((item) => item.name == value).firstOrNull ?? fallback;

  static int _int(Object? value, int fallback, int min, int max, int step) =>
      value is int && value >= min && value <= max && (value - min) % step == 0
      ? value
      : fallback;
}
