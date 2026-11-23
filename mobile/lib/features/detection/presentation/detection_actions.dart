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
  });

  final DetectionPhase phase;
  final bool demo;
  final bool ready;
  final VoidCallback? openDetection;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = context.strings;
    final controller = ref.read(detectionProvider.notifier);
    if (phase == DetectionPhase.running ||
        phase == DetectionPhase.starting ||
        phase == DetectionPhase.stopping) {
      return ActionButton(
        strings.stopDetection,
        phase == DetectionPhase.stopping ? null : controller.stop,
        primary: true,
      );
    }
    return ActionButton(
      demo ? strings.startDemoDetection : strings.startDetection,
      ready ? controller.start : openDetection,
      primary: true,
    );
  }
}
