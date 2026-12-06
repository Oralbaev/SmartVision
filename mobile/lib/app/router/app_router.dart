import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../features/detection/presentation/detection_screen.dart';
import '../../features/detection_settings/presentation/detection_settings_screen.dart';
import '../../features/device/presentation/device_screen.dart';
import '../../features/device/presentation/diagnostics_screen.dart';
import '../../features/help/presentation/help_screen.dart';
import '../../features/history/presentation/history_screen.dart';
import '../../features/home/presentation/home_screen.dart';
import '../../features/navigation/presentation/navigation_screen.dart';
import '../../features/settings/presentation/settings_screen.dart';
import '../../features/voice/presentation/voice_screen.dart';
import '../welcome_screen.dart';
import 'main_shell.dart';

abstract final class AppRoute {
  static const home = '/';
  static const detection = '/detection';
  static const homeHistory = '/detection/history';
  static const navigation = '/navigation';
  static const navigationVoice = '/navigation/voice';
  static const navigationAudio = '/navigation/voice/audio';
  static const device = '/device';
  static const deviceDetection = '/device/detection';
  static const deviceHistory = '/device/detection/history';
  static const diagnostics = '/device/diagnostics';
  static const diagnosticsHelp = '/device/diagnostics/help';
  static const settings = '/settings';
  static const voice = '/settings/voice';
  static const audio = '/settings/voice/audio';
  static const detectionSettings = '/settings/detection';
  static const history = '/settings/history';
  static const help = '/settings/help';
  static const welcome = '/welcome';
}

GoRoute _detectionRoute(String historyPath) => GoRoute(
  path: 'detection',
  builder: (_, _) => DetectionScreen(historyPath: historyPath),
  routes: [GoRoute(path: 'history', builder: (_, _) => const HistoryScreen())],
);

GoRoute _voiceRoute(String audioPath) => GoRoute(
  path: 'voice',
  builder: (_, _) => VoiceScreen(audioPath: audioPath),
  routes: [
    GoRoute(
      path: 'audio',
      builder: (_, _) => const VoiceScreen(audioOnly: true),
    ),
  ],
);

final routerProvider = Provider<GoRouter>((ref) {
  final router = GoRouter(
    routes: [
      StatefulShellRoute.indexedStack(
        builder: (_, _, shell) => MainShell(shell),
        branches: [
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: AppRoute.home,
                builder: (_, _) => const HomeScreen(),
                routes: [_detectionRoute(AppRoute.homeHistory)],
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: AppRoute.navigation,
                builder: (_, _) => const NavigationScreen(),
                routes: [_voiceRoute(AppRoute.navigationAudio)],
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: AppRoute.device,
                builder: (_, _) => const DeviceScreen(),
                routes: [
                  _detectionRoute(AppRoute.deviceHistory),
                  GoRoute(
                    path: 'diagnostics',
                    builder: (_, _) => const DiagnosticsScreen(),
                    routes: [
                      GoRoute(
                        path: 'help',
                        builder: (_, _) => const HelpScreen(),
                      ),
                    ],
                  ),
                ],
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: AppRoute.settings,
                builder: (_, _) => const SettingsScreen(),
                routes: [
                  _voiceRoute(AppRoute.audio),
                  GoRoute(
                    path: 'detection',
                    builder: (_, _) => const DetectionSettingsScreen(),
                  ),
                  GoRoute(
                    path: 'history',
                    builder: (_, _) => const HistoryScreen(),
                  ),
                  GoRoute(path: 'help', builder: (_, _) => const HelpScreen()),
                ],
              ),
            ],
          ),
        ],
      ),
      GoRoute(path: '/history', redirect: (_, _) => AppRoute.history),
      GoRoute(
        path: AppRoute.welcome,
        builder: (context, _) => WelcomeScreen(
          onContinue: () =>
              context.canPop() ? context.pop() : context.go(AppRoute.home),
          replay: true,
        ),
      ),
    ],
  );
  ref.onDispose(router.dispose);
  return router;
});
