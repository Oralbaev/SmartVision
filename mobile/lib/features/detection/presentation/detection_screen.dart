import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/localization/localization.dart';
import '../../../app/router/app_router.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/demo_access.dart';
import '../../../core/widgets/surface_widgets.dart';
import '../../../core/widgets/warning_tile.dart';
import '../../../data/repositories/dependencies.dart';
import '../../device/application/device_controller.dart';
import '../../device/presentation/device_health.dart';
import '../../history/application/history_controller.dart';
import '../../settings/application/preferences_controller.dart';
import '../application/detection_controller.dart';
import 'detection_actions.dart';

class DetectionScreen extends ConsumerWidget {
  const DetectionScreen({super.key, required this.historyPath});

  final String historyPath;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = context.strings;
    final demo = ref.watch(demoEnabledProvider);
    final integrated = ref.watch(integrationsProvider) != null;
    final connected = ref.watch(
      deviceProvider.select((value) => value.connected),
    );
    final state = ref.watch(detectionProvider);
    final warnings = ref.watch(warningHistoryProvider);
    final controller = ref.read(detectionProvider.notifier);
    final ready =
        integrated && (demo || (connected != null && !connected.demonstration));
    return ScreenPage(
      title: strings.detection,
      showBack: true,
      children: [
        StatusPanel(
          children: [
            LiveText(
              strings.detectionStatus(state.phase, demo: demo),
              style: Theme.of(context).textTheme.titleLarge,
            ),
            if (demo) Text(strings.demoDescription),
          ],
        ),
        if (!integrated) ...[
          const SizedBox(height: AppSpacing.small),
          Text(strings.connectionNeeded),
          const DemoAccess(),
        ] else if (!ready) ...[
          Text(strings.detectionNeedDevice),
          ActionButton(
            strings.connectDevice,
            () => context.go(AppRoute.device),
            primary: true,
          ),
        ] else ...[
          DetectionActions(phase: state.phase, demo: demo, ready: true),
          if (demo && state.phase == DetectionPhase.running)
            ActionButton(
              strings.nextObstacle,
              controller.nextDemoObstacle,
              icon: Icons.arrow_forward_rounded,
            ),
        ],
        Section(strings.lastWarning, [
          if (warnings.firstOrNull case final item?)
            WarningTile(
              item,
              live: demo && state.phase == DetectionPhase.running,
            )
          else
            Text(strings.noWarning),
        ]),
        Section(strings.recentWarnings, [
          for (final item in warnings.skip(1).take(3))
            WarningTile(item, compact: true),
          MenuGroup(
            children: [
              MenuLink(
                strings.openHistory,
                () => context.push(historyPath),
                icon: Icons.history_rounded,
              ),
            ],
          ),
        ]),
        Section(strings.sensorsTitle, [const DeviceHealth()]),
      ],
    );
  }
}
