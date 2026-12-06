import 'package:flutter_riverpod/flutter_riverpod.dart';

enum DeviceEventKind {
  connected,
  disconnected,
  searchFailure,
  connectFailure,
  disconnectFailure,
}

class DeviceHistoryEvent {
  const DeviceHistoryEvent({
    required this.time,
    required this.kind,
    required this.demonstration,
    this.name,
  });

  final DateTime time;
  final DeviceEventKind kind;
  final bool demonstration;
  final String? name;
}

final deviceEventsProvider =
    NotifierProvider<DeviceEventsController, List<DeviceHistoryEvent>>(
      DeviceEventsController.new,
    );

class DeviceEventsController extends Notifier<List<DeviceHistoryEvent>> {
  static const _limit = 50;

  @override
  List<DeviceHistoryEvent> build() => const [];

  void append(DeviceHistoryEvent event) {
    state = List.unmodifiable([event, ...state.take(_limit - 1)]);
  }

  void clear() => state = const [];
}
