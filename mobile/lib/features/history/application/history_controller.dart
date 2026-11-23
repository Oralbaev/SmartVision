import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../data/models/smart_vision_models.dart';
import '../../../data/repositories/dependencies.dart';

final warningHistoryProvider =
    NotifierProvider<WarningHistoryController, List<WarningEvent>>(
      WarningHistoryController.new,
    );

class WarningHistoryController extends Notifier<List<WarningEvent>> {
  @override
  List<WarningEvent> build() => ref.watch(historyRepositoryProvider).read();

  void append(WarningEvent warning) {
    final repository = ref.read(historyRepositoryProvider);
    repository.append(warning);
    state = repository.read();
  }

  void clear() {
    final repository = ref.read(historyRepositoryProvider);
    repository.clear();
    state = repository.read();
  }
}
