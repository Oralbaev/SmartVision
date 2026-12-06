import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/localization/localization.dart';
import '../../../app/router/app_router.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/surface_widgets.dart';
import '../../settings/application/preferences_controller.dart';
import '../application/device_controller.dart';
import 'device_health.dart';

class DiagnosticsScreen extends ConsumerWidget {
  const DiagnosticsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = context.strings;
    final connected = ref.watch(
      deviceProvider.select((state) => state.connected),
    );
    final demo = ref.watch(demoEnabledProvider);
    return ScreenPage(
      title: strings.diagnostics,
      showBack: true,
      children: [
        LiveText(strings.connectionStatus(connected)),
        const SizedBox(height: AppSpacing.medium),
        const DeviceHealth(includeLinks: true),
        const SizedBox(height: AppSpacing.medium),
        ScreenFeedback(
          demo ? strings.diagnosticsDemo : strings.diagnosticsPending,
          live: false,
        ),
        Section(strings.support, [
          MenuGroup(
            children: [
              MenuLink(
                strings.help,
                () => context.push(AppRoute.diagnosticsHelp),
                icon: Icons.help_outline_rounded,
              ),
            ],
          ),
        ]),
      ],
    );
  }
}
