import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../data/models/smart_vision_models.dart';
import '../../../data/repositories/dependencies.dart';
import '../../settings/application/preferences_controller.dart';

typedef NavigationState = ({
  RoutePlan? route,
  int step,
  List<String> recent,
  bool loading,
  bool failed,
  bool completed,
});

final navigationProvider =
    NotifierProvider<NavigationController, NavigationState>(
      NavigationController.new,
    );

class NavigationController extends Notifier<NavigationState> {
  static const recentLimit = 5;

  @override
  NavigationState build() {
    ref.watch(integrationsProvider);
    return (
      route: null,
      step: 0,
      recent: const [],
      loading: false,
      failed: false,
      completed: false,
    );
  }

  Future<void> start(String input) async {
    final repository = ref.read(integrationsProvider)?.navigation;
    final destination = input.trim();
    if (repository == null ||
        destination.isEmpty ||
        state.loading ||
        state.route != null) {
      return;
    }
    final demo = ref.read(demoEnabledProvider);
    final previous = state.recent;
    final operationRef = ref;
    state = (
      route: null,
      step: 0,
      recent: previous,
      loading: true,
      failed: false,
      completed: false,
    );
    try {
      final route = await repository.plan(destination);
      if (!operationRef.mounted) return;
      if (route.demonstration != demo || route.steps.isEmpty) {
        throw const FormatException('Invalid route plan');
      }
      final recent = [
        destination,
        ...previous.where(
          (entry) => entry.toLowerCase() != destination.toLowerCase(),
        ),
      ].take(recentLimit);
      state = (
        route: route,
        step: 0,
        recent: List.unmodifiable(recent),
        loading: false,
        failed: false,
        completed: false,
      );
    } catch (_) {
      if (operationRef.mounted) {
        state = (
          route: null,
          step: 0,
          recent: previous,
          loading: false,
          failed: true,
          completed: false,
        );
      }
    }
  }

  void advanceDemo() {
    final route = state.route;
    if (route == null ||
        !route.demonstration ||
        !ref.read(demoEnabledProvider)) {
      return;
    }
    final next = state.step + 1;
    if (next >= route.steps.length) return;
    state = (
      route: route,
      step: next,
      recent: state.recent,
      loading: false,
      failed: false,
      completed: next == route.steps.length - 1,
    );
  }

  void stop() {
    if (state.route == null) return;
    state = (
      route: null,
      step: 0,
      recent: state.recent,
      loading: false,
      failed: false,
      completed: false,
    );
  }
}
