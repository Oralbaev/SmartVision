import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/localization/localization.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/demo_access.dart';
import '../../../data/repositories/dependencies.dart';
import '../../settings/application/preferences_controller.dart';
import '../application/device_controller.dart';

class DeviceScreen extends ConsumerWidget {
  const DeviceScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = context.strings;
    final state = ref.watch(deviceProvider);
    final demo = ref.watch(demoEnabledProvider);
    final integrated = ref.watch(integrationsProvider) != null;
    final controller = ref.read(deviceProvider.notifier);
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
      showBack: true,
      children: [
        StatusPanel(
          emphasized: demo,
          children: [
            if (demo) Text(strings.demoOn),
            LiveText(strings.connectionStatus(state.connected)),
            if (progress != null) LiveText(progress),
            if (failure != null) LiveText(failure),
          ],
        ),
        if (!integrated) ...[
          Text(strings.hardwarePending),
          const DemoAccess(),
        ] else ...[
          if (retry != null) ActionButton(strings.retry, retry, primary: true),
          if (state.connected != null)
            ActionButton(
              strings.disconnect,
              state.busy == null ? controller.disconnect : null,
            )
          else ...[
            ActionButton(
              strings.searchDevices,
              state.busy == null ? controller.search : null,
              primary: retry == null,
            ),
            Section(strings.foundDevices, [
              if (state.devices.isEmpty && state.busy == null)
                Text(state.searched ? strings.noDevices : strings.noSearch),
              if (demo && state.devices.isNotEmpty)
                Text(strings.demoConnectionHint),
              for (final device in state.devices)
                ActionButton(
                  device.demonstration
                      ? strings.connectDemoNamed(device.name)
                      : strings.connectNamed(device.name),
                  state.busy == null ? () => controller.connect(device) : null,
                ),
            ]),
          ],
        ],
      ],
    );
  }
}
