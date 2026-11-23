import 'package:flutter/material.dart';

import '../../../app/localization/localization.dart';
import '../../../core/constants/app_constants.dart';
import '../../../core/widgets/accessible_widgets.dart';

class HelpScreen extends StatelessWidget {
  const HelpScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final strings = context.strings;
    return ScreenPage(
      title: strings.help,
      showBack: true,
      children: [
        StatusPanel(emphasized: true, children: [Text(strings.safetyNotice)]),
        Section(strings.helpWhatTitle, [Text(strings.helpWhat)]),
        Section(strings.helpDeviceTitle, [Text(strings.helpDevice)]),
        Section(strings.helpDetectionTitle, [Text(strings.helpDetection)]),
        Section(strings.helpNavigationTitle, [Text(strings.helpNavigation)]),
        Section(strings.helpWarningsTitle, [Text(strings.helpWarnings)]),
        Section(strings.helpTalkBackTitle, [Text(strings.helpTalkBack)]),
        Section(strings.limitsTitle, [Text(strings.limits)]),
        const SizedBox(height: 14),
        Text(strings.appVersion(AppConstants.appVersion)),
      ],
    );
  }
}
