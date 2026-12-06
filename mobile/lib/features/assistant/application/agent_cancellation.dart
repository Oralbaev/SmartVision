import 'dart:async';

import '../domain/agent_models.dart';

/// Adapters should abort pending I/O when [whenCancelled] completes.
class AgentCancellation {
  final _cancelled = Completer<void>();

  bool get isCancelled => _cancelled.isCompleted;
  Future<void> get whenCancelled => _cancelled.future;

  void cancel() {
    if (!isCancelled) _cancelled.complete();
  }

  void throwIfCancelled() {
    if (isCancelled) throw AgentError.cancelled;
  }
}
