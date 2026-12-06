import 'package:flutter/material.dart';

import '../core/theme/app_theme.dart';
import '../core/widgets/accessible_widgets.dart';
import '../core/widgets/feature_panel.dart';
import '../core/widgets/surface_widgets.dart';
import 'localization/localization.dart';

class StartupScreen extends StatelessWidget {
  const StartupScreen({super.key, required this.failed, required this.retry});

  final bool failed;
  final VoidCallback retry;

  @override
  Widget build(BuildContext context) {
    final strings = context.strings;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(AppSpacing.page),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const BrandMark(size: 72),
                const SizedBox(height: AppSpacing.medium),
                Semantics(
                  header: true,
                  child: Text(
                    strings.appTitle,
                    style: Theme.of(context).textTheme.headlineMedium,
                  ),
                ),
                const SizedBox(height: AppSpacing.medium),
                if (failed)
                  ScreenFeedback(
                    strings.settingsLoadFailed,
                    tone: StatusTone.critical,
                    actionLabel: strings.retry,
                    onAction: retry,
                  )
                else ...[
                  const ExcludeSemantics(
                    child: SizedBox.square(
                      dimension: 24,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    ),
                  ),
                  const SizedBox(height: AppSpacing.small),
                  LiveText(strings.settingsLoading),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class WelcomeScreen extends StatelessWidget {
  const WelcomeScreen({
    super.key,
    required this.onContinue,
    this.replay = false,
  });

  final VoidCallback? onContinue;
  final bool replay;

  @override
  Widget build(BuildContext context) {
    final strings = context.strings;
    return ScreenPage(
      title: strings.welcome,
      showBack: replay,
      children: [
        const Align(
          alignment: AlignmentDirectional.centerStart,
          child: BrandMark(size: 64),
        ),
        const SizedBox(height: AppSpacing.medium),
        MenuGroup(
          children: [
            StatusLine(
              strings.detection,
              strings.introDetection,
              icon: Icons.radar_rounded,
            ),
            StatusLine(
              strings.voice,
              strings.introVoice,
              icon: Icons.record_voice_over_outlined,
            ),
            StatusLine(
              strings.deviceTab,
              strings.introDevice,
              icon: Icons.sensors_rounded,
            ),
          ],
        ),
        const SizedBox(height: AppSpacing.page),
        ActionButton(
          replay ? strings.close : strings.getStarted,
          onContinue,
          primary: true,
          large: true,
        ),
      ],
    );
  }
}
