import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/localization/localization.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../application/detection_controller.dart';

class DetectionActions extends ConsumerWidget {
  const DetectionActions({
    super.key,
    required this.phase,
    required this.demo,
    required this.ready,
    this.openDetection,
    this.onHome = false,
  });

  final DetectionPhase phase;
  final bool demo;
  final bool ready;
  final VoidCallback? openDetection;
  final bool onHome;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = context.strings;
    final controller = ref.read(detectionProvider.notifier);
    final stopping = phase == DetectionPhase.stopping;
    if (phase == DetectionPhase.running ||
        phase == DetectionPhase.starting ||
        stopping) {
      return ActionButton(
        !onHome
            ? strings.stopDetection
            : demo
            ? strings.homeStopDemo
            : strings.homeStopAssistance,
        stopping
            ? null
            : () async {
                if (demo ||
                    phase == DetectionPhase.starting ||
                    await confirmAction(
                      context,
                      title: strings.stopAssistanceTitle,
                      message: strings.stopAssistanceBody,
                    )) {
                  if (context.mounted) await controller.stop();
                }
              },
        primary: true,
        large: onHome,
        icon: Icons.stop_rounded,
      );
    }
    return ActionButton(
      onHome
          ? demo
                ? strings.homeStartDemo
                : strings.homeStartAssistance
          : demo
          ? strings.startDemoDetection
          : strings.startDetection,
      ready ? controller.start : openDetection,
      primary: true,
      large: onHome,
      icon: Icons.play_arrow_rounded,
    );
  }
}
