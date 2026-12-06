import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../app/localization/localization.dart';
import '../../../app/router/app_router.dart';
import '../../../core/constants/app_constants.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/surface_widgets.dart';

class HelpScreen extends StatelessWidget {
  const HelpScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final strings = context.strings;
    return ScreenPage(
      title: strings.help,
      showBack: true,
      children: [
        StatusPanel(
          children: [
            Text(strings.safety, style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: AppSpacing.small),
            Text(strings.safetyNotice),
          ],
        ),
        Section(strings.quickStart, [
          MenuGroup(
            children: [
              MenuLink(
                strings.welcomeAgain,
                () => context.push(AppRoute.welcome),
                icon: Icons.sensors_rounded,
              ),
              _HelpTopic(strings.helpDeviceTitle, strings.helpDevice),
              _HelpTopic(strings.helpDetectionTitle, strings.helpDetection),
              _HelpTopic(strings.helpNavigationTitle, strings.helpNavigation),
              _HelpTopic(strings.helpTalkBackTitle, strings.helpTalkBack),
            ],
          ),
        ]),
        Section(strings.support, [
          MenuGroup(
            children: [
              _HelpTopic(strings.troubleshooting, strings.troubleshootingText),
              _HelpTopic(strings.helpWarningsTitle, strings.helpWarnings),
              _HelpTopic(strings.limitsTitle, strings.limits),
              _HelpTopic(strings.helpWhatTitle, strings.helpWhat),
            ],
          ),
        ]),
        const SizedBox(height: AppSpacing.medium),
        Text(strings.appVersion(AppConstants.appVersion)),
      ],
    );
  }
}

class _HelpTopic extends StatelessWidget {
  const _HelpTopic(this.title, this.description);

  final String title;
  final String description;

  @override
  Widget build(BuildContext context) => ExpansionTile(
    title: Text(title),
    expansionAnimationStyle: MediaQuery.disableAnimationsOf(context)
        ? AnimationStyle.noAnimation
        : null,
    expandedCrossAxisAlignment: CrossAxisAlignment.start,
    childrenPadding: const EdgeInsetsDirectional.fromSTEB(16, 0, 16, 16),
    children: [Text(description)],
  );
}
