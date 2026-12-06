import 'package:flutter/material.dart';

import '../../app/localization/localization.dart';
import '../../data/models/smart_vision_models.dart';
import '../theme/app_theme.dart';
import 'accessible_widgets.dart';
import 'surface_widgets.dart';

class WarningTile extends StatelessWidget {
  const WarningTile(
    this.warning, {
    super.key,
    this.compact = false,
    this.live = false,
  });

  final WarningEvent warning;
  final bool compact;
  final bool live;

  @override
  Widget build(BuildContext context) {
    final strings = context.strings;
    final distance = warning.distanceCm;
    final kind = strings.obstacle(warning.kind);
    final level = strings.warningHazard(strings.hazard(warning.level));
    final (icon, tone) = switch (warning.level) {
      HazardLevel.caution => (Icons.info_outline_rounded, StatusTone.warning),
      HazardLevel.high => (Icons.warning_amber_rounded, StatusTone.warning),
      HazardLevel.critical => (
        Icons.error_outline_rounded,
        StatusTone.critical,
      ),
    };
    final details = [
      kind,
      level,
      if (!compact) ...[
        strings.warningDirection(strings.direction(warning.direction)),
        distance != null
            ? strings.warningDistance(distance)
            : strings.warningNoDistance,
        context.eventTime(warning.time),
      ],
      if (warning.demonstration) strings.demoWarning,
    ];
    return Semantics(
      liveRegion: live,
      label: details.join('. '),
      excludeSemantics: true,
      child: StatusPanel(
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              StatusIcon(icon, tone: tone),
              const SizedBox(width: AppSpacing.medium),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(kind, style: Theme.of(context).textTheme.titleMedium),
                    for (final detail in details.skip(1)) Text(detail),
                  ],
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
