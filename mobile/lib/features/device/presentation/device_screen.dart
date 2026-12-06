import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/localization/localization.dart';
import '../../../app/router/app_router.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/demo_access.dart';
import '../../../core/widgets/feature_panel.dart';
import '../../../core/widgets/surface_widgets.dart';
import '../../../data/repositories/dependencies.dart';
import '../../settings/application/preferences_controller.dart';
import '../application/device_controller.dart';
import 'device_health.dart';

class DeviceScreen extends ConsumerStatefulWidget {
  const DeviceScreen({super.key});

  @override
  ConsumerState<DeviceScreen> createState() => _DeviceScreenState();
}

class _DeviceScreenState extends ConsumerState<DeviceScreen> {
  final _scroll = ScrollController();
  String? _selectedId;

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _showConnectionProgress(Future<void> Function() action) async {
    _scroll.jumpTo(0);
    await action();
  }

  @override
  Widget build(BuildContext context) {
    final strings = context.strings;
    final state = ref.watch(deviceProvider);
    final demo = ref.watch(demoEnabledProvider);
    final integrated = ref.watch(integrationsProvider) != null;
    final controller = ref.read(deviceProvider.notifier);
    final selected =
        state.devices.where((device) => device.id == _selectedId).firstOrNull ??
        state.devices.firstOrNull;
    final failure = switch (state.error) {
      DeviceOperation.search => strings.searchFailed,
      DeviceOperation.connect => strings.connectFailed(state.attempted!.name),
      DeviceOperation.disconnect => strings.disconnectFailed,
      null => null,
    };
    final progress = switch (state.busy) {
      DeviceOperation.search => strings.searching,
      DeviceOperation.connect => strings.connecting,
      DeviceOperation.disconnect => strings.disconnecting,
      null => null,
    };
    final retry = switch (state.error) {
      DeviceOperation.search => controller.search,
      DeviceOperation.connect => () => controller.connect(state.attempted!),
      DeviceOperation.disconnect => controller.disconnect,
      null => null,
    };
    return ScreenPage(
      title: strings.deviceTitle,
      scrollController: _scroll,
      children: [
        FeaturePanel(
          signal: Icons.bluetooth_rounded,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              LiveText(
                progress ?? strings.connectionStatus(state.connected),
                style: Theme.of(context).textTheme.titleLarge,
              ),
              if (demo && state.connected == null) ...[
                const SizedBox(height: AppSpacing.small),
                StatusBadge(strings.demoLabel),
              ],
            ],
          ),
        ),
        if (failure != null)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: AppSpacing.small),
            child: ScreenFeedback(
              failure,
              tone: StatusTone.critical,
              actionLabel: strings.retry,
              onAction: retry == null
                  ? null
                  : () => _showConnectionProgress(retry),
            ),
          ),
        if (!integrated) ...[
          const SizedBox(height: AppSpacing.small),
          Text(strings.discoveryPending),
          const DemoAccess(),
        ] else if (state.connected != null) ...[
          if (retry == null)
            ActionButton(
              strings.disconnect,
              state.busy == null
                  ? () => _showConnectionProgress(controller.disconnect)
                  : null,
              primary: true,
            ),
        ] else ...[
          ActionButton(
            strings.searchDevices,
            state.busy == null ? controller.search : null,
            primary: state.devices.isEmpty && retry == null,
          ),
          if (state.searched || state.devices.isNotEmpty)
            Section(strings.foundDevices, [
              if (state.devices.isEmpty)
                ScreenFeedback(strings.noDevices, live: false)
              else ...[
                RadioGroup<String>(
                  groupValue: selected?.id,
                  onChanged: (id) => setState(() => _selectedId = id),
                  child: MenuGroup(
                    children: [
                      for (final device in state.devices)
                        RadioListTile<String>(
                          value: device.id,
                          enabled: state.busy == null,
                          title: Text(
                            device.demonstration
                                ? strings.demoDevice(device.name)
                                : device.name,
                          ),
                        ),
                    ],
                  ),
                ),
                ActionButton(
                  strings.connect,
                  selected != null && state.busy == null
                      ? () => _showConnectionProgress(
                          () => controller.connect(selected),
                        )
                      : null,
                  primary: true,
                  icon: Icons.bluetooth_rounded,
                ),
              ],
            ]),
        ],
        Section(strings.sensorsTitle, [const DeviceHealth(includeLinks: true)]),
        Section(strings.moreSettings, [
          MenuGroup(
            children: [
              MenuLink(
                strings.detection,
                () => context.push(AppRoute.deviceDetection),
                icon: Icons.radar_rounded,
              ),
              MenuLink(
                strings.diagnostics,
                () => context.push(AppRoute.diagnostics),
                subtitle: strings.diagnosticsSummary,
                icon: Icons.monitor_heart_outlined,
              ),
            ],
          ),
        ]),
      ],
    );
  }
}
