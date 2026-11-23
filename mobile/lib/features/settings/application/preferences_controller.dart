import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../data/models/preferences.dart';
import '../../../data/repositories/local_preferences_repository.dart';
import '../../../data/repositories/repositories.dart';

final preferencesRepositoryProvider = Provider<PreferencesRepository>(
  (ref) => LocalPreferencesRepository(),
);

typedef PreferencesState = ({AppPreferences preferences, bool saving});

final preferencesProvider =
    AsyncNotifierProvider<PreferencesController, PreferencesState>(
      PreferencesController.new,
      retry: (_, _) => null,
    );

final demoEnabledProvider = Provider<bool>(
  (ref) => ref.watch(
    preferencesProvider.select(
      (value) => value.asData?.value.preferences.demoEnabled ?? false,
    ),
  ),
);

class PreferencesController extends AsyncNotifier<PreferencesState> {
  @override
  Future<PreferencesState> build() async {
    final repository = ref.watch(preferencesRepositoryProvider);
    return (preferences: await repository.load(), saving: false);
  }

  Future<bool> change(AppPreferences Function(AppPreferences) update) async {
    final current = state.asData?.value;
    if (current == null || current.saving) return false;
    final next = update(current.preferences);
    final repository = ref.read(preferencesRepositoryProvider);
    final operationRef = ref;
    state = AsyncData((preferences: current.preferences, saving: true));
    try {
      await repository.save(next);
      if (!operationRef.mounted) return false;
      state = AsyncData((preferences: next, saving: false));
      return true;
    } catch (_) {
      if (operationRef.mounted) {
        state = AsyncData((preferences: current.preferences, saving: false));
      }
      return false;
    }
  }
}
