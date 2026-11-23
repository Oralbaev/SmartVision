import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../features/detection/presentation/detection_screen.dart';
import '../../features/detection_settings/presentation/detection_settings_screen.dart';
import '../../features/device/presentation/device_screen.dart';
import '../../features/help/presentation/help_screen.dart';
import '../../features/history/presentation/history_screen.dart';
import '../../features/home/presentation/home_screen.dart';
import '../../features/navigation/presentation/navigation_screen.dart';
import '../../features/settings/presentation/settings_screen.dart';
import '../../features/voice/presentation/voice_screen.dart';

abstract final class AppRoute {
  static const home = '/';
  static const device = '/device';
  static const detection = '/detection';
  static const navigation = '/navigation';
  static const settings = '/settings';
  static const voice = '/settings/voice';
  static const detectionSettings = '/settings/detection';
  static const history = '/history';
  static const help = '/settings/help';
}

final routerProvider = Provider<GoRouter>((ref) {
  final router = GoRouter(
    routes: [
      GoRoute(
        path: AppRoute.home,
        builder: (context, state) => const HomeScreen(),
        routes: [
          GoRoute(
            path: 'device',
            builder: (context, state) => const DeviceScreen(),
          ),
          GoRoute(
            path: 'detection',
            builder: (context, state) => const DetectionScreen(),
          ),
          GoRoute(
            path: 'navigation',
            builder: (context, state) => const NavigationScreen(),
          ),
          GoRoute(
            path: 'history',
            builder: (context, state) => const HistoryScreen(),
          ),
          GoRoute(
            path: 'settings',
            builder: (context, state) => const SettingsScreen(),
            routes: [
              GoRoute(
                path: 'voice',
                builder: (context, state) => const VoiceScreen(),
              ),
              GoRoute(
                path: 'detection',
                builder: (context, state) => const DetectionSettingsScreen(),
              ),
              GoRoute(
                path: 'help',
                builder: (context, state) => const HelpScreen(),
              ),
            ],
          ),
        ],
      ),
    ],
  );
  ref.onDispose(router.dispose);
  return router;
});
