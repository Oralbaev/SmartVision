import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/localization/localization.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/warning_tile.dart';
import '../../../data/models/smart_vision_models.dart';
import '../application/history_controller.dart';

class HistoryScreen extends ConsumerStatefulWidget {
  const HistoryScreen({super.key});

  @override
  ConsumerState<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends ConsumerState<HistoryScreen> {
  ObstacleKind? _filter;

  @override
  Widget build(BuildContext context) {
    final strings = context.strings;
    final all = ref.watch(warningHistoryProvider);
    final warnings = all
        .where((item) => _filter == null || item.kind == _filter)
        .toList();
    return ScreenPage(
      title: strings.history,
      showBack: true,
      children: [
        Text(strings.historyDemoNote),
        const SizedBox(height: 8),
        ChoiceField<ObstacleKind?>(
          label: strings.historyFilter,
          value: _filter,
          options: const [null, ...ObstacleKind.values],
          name: (type) =>
              type == null ? strings.allWarnings : strings.obstacle(type),
          onChanged: (type) => setState(() => _filter = type),
        ),
        ActionButton(
          strings.clearHistory,
          all.isEmpty
              ? null
              : () async {
                  if (!await confirmAction(
                        context,
                        title: strings.clearHistoryTitle,
                        message: strings.clearHistoryBody,
                      ) ||
                      !context.mounted) {
                    return;
                  }
                  ref.read(warningHistoryProvider.notifier).clear();
                  showFeedback(context, strings.historyCleared);
                },
        ),
        const SizedBox(height: 12),
        if (warnings.isEmpty)
          Text(all.isEmpty ? strings.noWarning : strings.nothingMatches),
        for (final item in warnings) WarningTile(item),
      ],
    );
  }
}
