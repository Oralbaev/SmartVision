import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/localization/localization.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/demo_access.dart';
import '../../../data/repositories/dependencies.dart';
import '../../settings/application/preferences_controller.dart';
import '../application/navigation_controller.dart';

class NavigationScreen extends ConsumerStatefulWidget {
  const NavigationScreen({super.key});

  @override
  ConsumerState<NavigationScreen> createState() => _NavigationScreenState();
}

class _NavigationScreenState extends ConsumerState<NavigationScreen> {
  final _destination = TextEditingController();
  bool _invalid = false;

  @override
  void dispose() {
    _destination.dispose();
    super.dispose();
  }

  void _start() {
    final text = _destination.text.trim();
    setState(() => _invalid = text.isEmpty);
    if (text.isEmpty) return;
    FocusScope.of(context).unfocus();
    ref.read(navigationProvider.notifier).start(text);
  }

  @override
  Widget build(BuildContext context) {
    final strings = context.strings;
    final state = ref.watch(navigationProvider);
    final demo = ref.watch(demoEnabledProvider);
    final integrated = ref.watch(integrationsProvider) != null;
    final controller = ref.read(navigationProvider.notifier);
    final route = state.route;
    final status = switch ((
      state.loading,
      state.failed,
      state.completed,
      route,
    )) {
      (true, _, _, _) => strings.routeLoading,
      (_, true, _, _) => strings.routeFailed,
      (_, _, true, _) => strings.routeComplete,
      (_, _, _, final activeRoute?) =>
        activeRoute.demonstration
            ? strings.demoRouteActive
            : strings.routeActive,
      _ => strings.routeIdle,
    };
    return ScreenPage(
      title: strings.navigation,
      showBack: true,
      children: [
        StatusPanel(
          emphasized: demo,
          children: [
            if (demo) Text(strings.routeDemoDescription),
            LiveText(status),
            if (route != null) ...[
              Text(strings.routeDestination(route.destination)),
              Text(strings.routeDistance(route.distanceMeters)),
            ],
          ],
        ),
        if (route == null) ...[
          const SizedBox(height: 12),
          TextField(
            controller: _destination,
            enabled: !state.loading,
            textCapitalization: TextCapitalization.sentences,
            textInputAction: TextInputAction.go,
            onSubmitted: integrated ? (_) => _start() : null,
            onChanged: (_) {
              if (_invalid) setState(() => _invalid = false);
            },
            decoration: InputDecoration(
              labelText: strings.destination,
              hintText: strings.destinationHint,
              error: _invalid ? LiveText(strings.destinationError) : null,
            ),
          ),
          ActionButton(
            strings.voiceInput,
            () => showInformation(
              context,
              strings.voiceInput,
              strings.voiceInputUnavailable,
            ),
          ),
          if (integrated)
            ActionButton(
              demo ? strings.startDemoRoute : strings.startRoute,
              state.loading ? null : _start,
              primary: true,
            )
          else ...[
            ActionButton(
              strings.startRoute,
              () => showInformation(
                context,
                strings.startRoute,
                strings.routeUnavailable,
              ),
            ),
            const DemoAccess(),
          ],
        ] else ...[
          ActionButton(strings.stopRoute, controller.stop, primary: true),
          Section(strings.routeInstructions, [
            if (route.demonstration) ...[
              LiveText(
                strings.routeCurrentStep(
                  strings.instruction(route.steps[state.step]),
                ),
              ),
              if (!state.completed)
                ActionButton(strings.nextRouteStep, controller.advanceDemo),
            ],
            for (final (index, step) in route.steps.indexed)
              if (!route.demonstration || index != state.step)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 4),
                  child: Text(strings.instruction(step)),
                ),
          ]),
        ],
        if (route == null)
          Section(strings.recentAddresses, [
            if (state.recent.isEmpty) Text(strings.noAddresses),
            for (final address in state.recent)
              ActionButton(
                address,
                state.loading
                    ? null
                    : () {
                        _destination.text = address;
                        if (_invalid) setState(() => _invalid = false);
                      },
              ),
          ]),
      ],
    );
  }
}
