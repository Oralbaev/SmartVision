import 'package:flutter/material.dart';

import '../../app/localization/localization.dart';
import '../../data/models/smart_vision_models.dart';
import 'accessible_widgets.dart';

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
    final platform = MaterialLocalizations.of(context);
    final time = warning.time.toLocal();
    final distance = warning.distanceCm;
    final kind = strings.obstacle(warning.kind);
    final level = strings.warningHazard(strings.hazard(warning.level));
    final source = warning.demonstration ? strings.demoWarning : null;
    final details = [
      kind,
      level,
      ?source,
      if (!compact) ...[
        strings.warningDirection(strings.direction(warning.direction)),
        distance != null
            ? strings.warningDistance(distance)
            : strings.warningNoDistance,
        strings.warningTime(
          platform.formatMediumDate(time),
          platform.formatTimeOfDay(
            TimeOfDay.fromDateTime(time),
            alwaysUse24HourFormat: MediaQuery.alwaysUse24HourFormatOf(context),
          ),
        ),
      ],
    ];
    return Semantics(
      liveRegion: live,
      label: details.join('. '),
      excludeSemantics: true,
      child: StatusPanel(
        children: [
          Text(kind, style: Theme.of(context).textTheme.titleMedium),
          for (final detail in details.skip(1)) Text(detail),
        ],
      ),
    );
  }
}
