import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/localization/localization.dart';
import '../../../app/router/app_router.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/warning_tile.dart';
import '../../../data/repositories/dependencies.dart';
import '../../detection/application/detection_controller.dart';
import '../../detection/presentation/detection_actions.dart';
import '../../device/application/device_controller.dart';
import '../../history/application/history_controller.dart';
import '../../settings/application/preferences_controller.dart';

class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = context.strings;
    final demo = ref.watch(demoEnabledProvider);
    final integrated = ref.watch(integrationsProvider) != null;
    final device = ref.watch(deviceProvider.select((value) => value.connected));
    final phase = ref.watch(detectionProvider.select((value) => value.phase));
    final warning = ref.watch(
      warningHistoryProvider.select((value) => value.firstOrNull),
    );
    final ready =
        integrated && (demo || (device != null && !device.demonstration));
    return ScreenPage(
      title: strings.appTitle,
      children: [
        Text(strings.homeIntro, style: Theme.of(context).textTheme.bodyLarge),
        const SizedBox(height: 12),
        StatusPanel(
          emphasized: demo,
          children: [
            if (demo)
              Text(
                strings.demoOn,
                style: Theme.of(context).textTheme.titleMedium,
              ),
            LiveText(strings.connectionStatus(device)),
            LiveText(strings.detectionStatus(phase, demo: demo)),
          ],
        ),
        DetectionActions(
          phase: phase,
          demo: demo,
          ready: ready,
          openDetection: () => context.push(AppRoute.detection),
        ),
        if (ready)
          ActionButton(
            strings.openDetection,
            () => context.push(AppRoute.detection),
          ),
        ActionButton(
          device == null ? strings.connectDevice : strings.deviceTitle,
          () => context.push(AppRoute.device),
        ),
        Section(strings.lastWarning, [
          if (warning == null)
            Text(strings.noWarning)
          else
            WarningTile(warning, compact: true),
          ActionButton(
            strings.openHistory,
            () => context.push(AppRoute.history),
          ),
        ]),
        const SizedBox(height: 8),
        ActionButton(
          strings.navigation,
          () => context.push(AppRoute.navigation),
        ),
        ActionButton(strings.settings, () => context.push(AppRoute.settings)),
      ],
    );
  }
}
