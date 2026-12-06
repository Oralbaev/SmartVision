import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/localization/localization.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/surface_widgets.dart';
import '../../../core/widgets/warning_tile.dart';
import '../../../data/models/smart_vision_models.dart';
import '../application/device_events_controller.dart';
import '../application/history_controller.dart';

typedef _EventFilter = ({ObstacleKind? obstacle, bool deviceOnly});

class HistoryScreen extends ConsumerStatefulWidget {
  const HistoryScreen({super.key});

  @override
  ConsumerState<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends ConsumerState<HistoryScreen> {
  _EventFilter _filter = (obstacle: null, deviceOnly: false);

  @override
  Widget build(BuildContext context) {
    final strings = context.strings;
    final warnings = ref.watch(warningHistoryProvider);
    final deviceEvents = ref.watch(deviceEventsProvider);
    final hasEvents = warnings.isNotEmpty || deviceEvents.isNotEmpty;
    final entries = [
      if (!_filter.deviceOnly)
        for (final item in warnings)
          if (_filter.obstacle == null || item.kind == _filter.obstacle)
            (item.time, WarningTile(item)),
      if (_filter.obstacle == null)
        for (final item in deviceEvents) (item.time, _DeviceEventTile(item)),
    ]..sort((a, b) => b.$1.compareTo(a.$1));
    return ScreenPage(
      title: strings.history,
      showBack: true,
      children: [
        MenuGroup(
          children: [
            ChoiceField<_EventFilter>(
              label: strings.historyFilter,
              value: _filter,
              options: [
                (obstacle: null, deviceOnly: false),
                (obstacle: null, deviceOnly: true),
                for (final kind in ObstacleKind.values)
                  (obstacle: kind, deviceOnly: false),
              ],
              name: (value) => value.deviceOnly
                  ? strings.deviceHistory
                  : value.obstacle == null
                  ? strings.allEvents
                  : strings.obstacle(value.obstacle!),
              onChanged: (type) => setState(() => _filter = type),
            ),
          ],
        ),
        const SizedBox(height: AppSpacing.medium),
        if (entries.isEmpty)
          ScreenFeedback(
            hasEvents ? strings.historyNoMatching : strings.historyNoEvents,
            live: false,
          ),
        for (final (_, tile) in entries) tile,
        if (hasEvents)
          TextButton(
            onPressed: () async {
              if (!await confirmAction(
                    context,
                    title: strings.clearHistoryTitle,
                    message: strings.clearHistoryBody,
                  ) ||
                  !context.mounted) {
                return;
              }
              ref.read(warningHistoryProvider.notifier).clear();
              ref.read(deviceEventsProvider.notifier).clear();
              showFeedback(context, strings.historyCleared);
            },
            child: Text(strings.clearHistory),
          ),
      ],
    );
  }
}

class _DeviceEventTile extends StatelessWidget {
  const _DeviceEventTile(this.event);

  final DeviceHistoryEvent event;

  @override
  Widget build(BuildContext context) {
    final strings = context.strings;
    final label = switch (event.kind) {
      DeviceEventKind.connected => strings.eventConnected,
      DeviceEventKind.disconnected => strings.eventDisconnected,
      DeviceEventKind.searchFailure => strings.eventSearchFailure,
      DeviceEventKind.connectFailure => strings.eventConnectFailure,
      DeviceEventKind.disconnectFailure => strings.eventDisconnectFailure,
    };
    final isFailure = switch (event.kind) {
      DeviceEventKind.connected || DeviceEventKind.disconnected => false,
      _ => true,
    };
    return StatusPanel(
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            StatusIcon(
              isFailure ? Icons.error_outline_rounded : Icons.sensors_rounded,
              tone: isFailure ? StatusTone.critical : StatusTone.neutral,
            ),
            const SizedBox(width: AppSpacing.medium),
            Expanded(
              child: MergeSemantics(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(label, style: Theme.of(context).textTheme.titleMedium),
                    if (event.name case final name?) Text(name),
                    Text(context.eventTime(event.time)),
                    if (event.demonstration) Text(strings.demoEvent),
                  ],
                ),
              ),
            ),
          ],
        ),
      ],
    );
  }
}
