import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import '../models/preferences.dart';
import 'repositories.dart';

class LocalPreferencesRepository implements PreferencesRepository {
  LocalPreferencesRepository({SharedPreferencesAsync? storage})
    : _storage = storage ?? SharedPreferencesAsync();

  static const _key = 'smartvision.preferences';
  final SharedPreferencesAsync _storage;

  @override
  Future<AppPreferences> load() async {
    final raw = await _storage.getString(_key);
    if (raw == null) return const AppPreferences();
    final decoded = jsonDecode(raw);
    if (decoded is! Map<String, Object?>) {
      throw const FormatException('Invalid SmartVision preferences');
    }
    return AppPreferences.fromJson(decoded);
  }

  @override
  Future<void> save(AppPreferences preferences) =>
      _storage.setString(_key, jsonEncode(preferences.toJson()));
}
