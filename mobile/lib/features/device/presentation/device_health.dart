import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/localization/localization.dart';
import '../../../core/widgets/surface_widgets.dart';
import '../../../data/models/smart_vision_models.dart';
import '../../detection/application/detection_controller.dart';
import '../../settings/application/preferences_controller.dart';
import '../application/device_telemetry.dart';

class DeviceHealth extends ConsumerWidget {
  const DeviceHealth({super.key, this.includeLinks = false});

  final bool includeLinks;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = context.strings;
    final demo = ref.watch(demoEnabledProvider);
    final telemetry = ref.watch(deviceTelemetryProvider);
    final (camera, sensors) = ref.watch(
      detectionProvider.select((state) => (state.camera, state.sensors)),
    );
    final battery = telemetry?.measuredBatteryPercent;
    return MenuGroup(
      children: [
        if (includeLinks) ...[
          StatusLine(
            strings.bluetoothLabel,
            strings.deviceLink(
              telemetry?.bluetooth ?? DeviceLinkStatus.unknown,
            ),
            icon: Icons.bluetooth_rounded,
          ),
          StatusLine(
            strings.wifiLabel,
            strings.deviceLink(telemetry?.wifi ?? DeviceLinkStatus.unknown),
            icon: Icons.wifi_rounded,
          ),
          StatusLine(
            strings.batteryLabel,
            battery == null
                ? strings.healthUnavailable
                : strings.percentValue(battery),
            icon: battery == null
                ? Icons.battery_unknown_outlined
                : Icons.battery_std_rounded,
          ),
        ],
        StatusLine(
          strings.cameraLabel,
          strings.sensor(telemetry?.camera ?? camera, demo: demo),
          icon: Icons.videocam_outlined,
        ),
        StatusLine(
          strings.tofLabel,
          strings.sensor(telemetry?.sensors ?? sensors, demo: demo),
          icon: Icons.radar_rounded,
        ),
        StatusLine(
          strings.speakerLabel,
          demo ? strings.speakerDemo : strings.healthUnavailable,
          icon: Icons.volume_up_outlined,
        ),
      ],
    );
  }
}
