import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/localization/localization.dart';
import '../../../app/router/app_router.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/feature_panel.dart';
import '../../../core/widgets/surface_widgets.dart';
import '../../../data/repositories/dependencies.dart';
import '../../detection/application/detection_controller.dart';
import '../../detection/presentation/detection_actions.dart';
import '../../device/application/device_controller.dart';
import '../../device/application/device_telemetry.dart';
import '../../settings/application/preferences_controller.dart';

class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = context.strings;
    final theme = Theme.of(context);
    final demo = ref.watch(demoEnabledProvider);
    final integrated = ref.watch(integrationsProvider) != null;
    final device = ref.watch(deviceProvider.select((value) => value.connected));
    final phase = ref.watch(detectionProvider.select((value) => value.phase));
    final battery = ref.watch(
      deviceTelemetryProvider.select((state) => state?.measuredBatteryPercent),
    );
    final (status, icon, tone) = switch (phase) {
      DetectionPhase.running => (
        demo ? strings.demoAssistanceActive : strings.assistanceActive,
        Icons.radar_rounded,
        demo ? StatusTone.neutral : StatusTone.positive,
      ),
      DetectionPhase.starting => (
        strings.assistanceStarting,
        Icons.radar_rounded,
        StatusTone.neutral,
      ),
      DetectionPhase.stopping => (
        strings.assistanceStopping,
        Icons.pause_rounded,
        StatusTone.neutral,
      ),
      DetectionPhase.failed => (
        strings.assistanceFailed,
        Icons.error_outline_rounded,
        StatusTone.critical,
      ),
      DetectionPhase.stopped => (
        strings.assistanceInactive,
        Icons.shield_outlined,
        StatusTone.neutral,
      ),
    };

    return ScreenPage(
      title: strings.appTitle,
      heading: Row(
        children: [
          const BrandMark(),
          const SizedBox(width: AppSpacing.medium),
          Flexible(
            child: Text(
              strings.appTitle,
              style: theme.textTheme.headlineMedium,
            ),
          ),
        ],
      ),
      children: [
        FeaturePanel(
          signal: icon,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                strings.detection,
                style: theme.textTheme.labelLarge?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
              const SizedBox(height: AppSpacing.small),
              LiveText(status, style: theme.textTheme.headlineSmall),
              if (demo) ...[
                const SizedBox(height: AppSpacing.medium),
                StatusBadge(strings.demoLabel, tone: tone),
              ],
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.medium),
        DetectionActions(
          phase: phase,
          demo: demo,
          ready:
              integrated && (demo || (device != null && !device.demonstration)),
          openDetection: () => context.push(AppRoute.detection),
          onHome: true,
        ),
        const SizedBox(height: AppSpacing.page),
        MenuGroup(
          children: [
            if (device == null)
              MenuLink(
                strings.connectDevice,
                () => context.go(AppRoute.device),
                subtitle: strings.disconnected,
                icon: Icons.bluetooth_rounded,
              )
            else
              StatusLine(
                strings.deviceTab,
                strings.connectionStatus(device),
                icon: Icons.devices_other_rounded,
              ),
            if (device != null && !device.demonstration && battery != null)
              StatusLine(
                strings.batteryLabel,
                strings.percentValue(battery),
                icon: Icons.battery_std_rounded,
              ),
          ],
        ),
      ],
    );
  }
}
