import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/localization/localization.dart';
import '../../../app/router/app_router.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/demo_access.dart';
import '../../../core/widgets/warning_tile.dart';
import '../../../data/repositories/dependencies.dart';
import '../../device/application/device_controller.dart';
import '../../history/application/history_controller.dart';
import '../../settings/application/preferences_controller.dart';
import '../application/detection_controller.dart';
import 'detection_actions.dart';

class DetectionScreen extends ConsumerWidget {
  const DetectionScreen({super.key});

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
    final last = warnings.firstOrNull;
    final controller = ref.read(detectionProvider.notifier);
    final ready =
        integrated && (demo || (connected != null && !connected.demonstration));
    return ScreenPage(
      title: strings.detection,
      showBack: true,
      children: [
        StatusPanel(
          emphasized: demo,
          children: [
            if (demo)
              Text(
                strings.demoOn,
                style: Theme.of(context).textTheme.titleMedium,
              ),
            if (demo) Text(strings.demoDescription),
            LiveText(strings.detectionStatus(state.phase, demo: demo)),
          ],
        ),
        if (!integrated) ...[
          Text(strings.connectionNeeded),
          const DemoAccess(),
        ] else if (!ready) ...[
          Text(strings.detectionNeedDevice),
          ActionButton(
            strings.connectDevice,
            () => context.push(AppRoute.device),
            primary: true,
          ),
        ] else ...[
          DetectionActions(phase: state.phase, demo: demo, ready: true),
          if (demo && state.phase == DetectionPhase.running)
            ActionButton(strings.nextObstacle, controller.nextDemoObstacle),
        ],
        Section(strings.lastWarning, [
          if (last == null)
            Text(strings.noWarning)
          else
            WarningTile(last, live: demo),
        ]),
        Section(strings.sensorsTitle, [
          StatusPanel(
            children: [
              Text(strings.camera(strings.sensor(state.camera, demo: demo))),
              Text(strings.sensors(strings.sensor(state.sensors, demo: demo))),
            ],
          ),
        ]),
        Section(strings.recentWarnings, [
          if (warnings.length < 2) Text(strings.noEarlierWarnings),
          for (final item in warnings.skip(1).take(3))
            WarningTile(item, compact: true),
          ActionButton(
            strings.openHistory,
            () => context.push(AppRoute.history),
          ),
        ]),
      ],
    );
  }
}
