import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/localization/localization.dart';
import '../../../app/router/app_router.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../core/widgets/demo_access.dart';
import '../../../core/widgets/feature_panel.dart';
import '../../../core/widgets/surface_widgets.dart';
import '../../../data/repositories/dependencies.dart';
import '../../settings/application/preferences_controller.dart';
import '../../settings/presentation/preferences_feedback.dart';
import '../application/navigation_controller.dart';
import 'favorite_places_dialog.dart';

class NavigationScreen extends ConsumerStatefulWidget {
  const NavigationScreen({super.key});

  @override
  ConsumerState<NavigationScreen> createState() => _NavigationScreenState();
}

class _NavigationScreenState extends ConsumerState<NavigationScreen> {
  final _destination = TextEditingController();
  final _scroll = ScrollController();
  bool _invalid = false;
  bool _showAddress = false;

  @override
  void dispose() {
    _destination.dispose();
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _plan(String input, {bool fillAddress = false}) async {
    final text = input.trim();
    if (text.isEmpty) {
      setState(() => _invalid = true);
      return;
    }
    final strings = context.strings;
    if (fillAddress) {
      _destination.text = text;
      setState(() => _invalid = false);
    }
    if (ref.read(integrationsProvider) == null) {
      await showInformation(
        context,
        strings.startRoute,
        strings.routeUnavailable,
      );
      return;
    }
    FocusScope.of(context).unfocus();
    final demo = ref.read(demoEnabledProvider);
    final confirmed = await confirmAction(
      context,
      title: strings.confirmDestination,
      message: demo ? '$text\n\n${strings.routeDemoDescription}' : text,
      confirmLabel: demo ? strings.startDemoRoute : strings.startRoute,
    );
    if (mounted && confirmed && demo == ref.read(demoEnabledProvider)) {
      _scroll.jumpTo(0);
      await ref.read(navigationProvider.notifier).start(text);
    }
  }

  Future<void> _editFavorites(FavoritePlaces current) async {
    final result = await editFavoritePlaces(context, current);
    if (result == null || result == current || !mounted) return;
    await savePreferences(
      context,
      ref,
      (prefs) =>
          prefs.copyWith(homeAddress: result.home, workAddress: result.work),
    );
  }

  @override
  Widget build(BuildContext context) {
    final strings = context.strings;
    final state = ref.watch(navigationProvider);
    final demo = ref.watch(demoEnabledProvider);
    final integrated = ref.watch(integrationsProvider) != null;
    final preferences = ref.watch(preferencesProvider).requireValue;
    final favorites = (
      home: preferences.preferences.homeAddress,
      work: preferences.preferences.workAddress,
    );
    final controller = ref.read(navigationProvider.notifier);
    final route = state.route;
    return ScreenPage(
      title: strings.navigation,
      scrollController: _scroll,
      children: [
        if (route == null) ...[
          FeaturePanel(
            signal: Icons.graphic_eq_rounded,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Semantics(
                  header: true,
                  child: Text(
                    strings.whereTo,
                    style: Theme.of(context).textTheme.headlineSmall,
                  ),
                ),
                const SizedBox(height: AppSpacing.small),
                Text(strings.routeIdle),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.medium),
          ActionButton(
            strings.voiceInput,
            () => showInformation(
              context,
              strings.voiceInput,
              strings.voiceInputUnavailable,
            ),
            primary: true,
            large: true,
            icon: Icons.mic_none_rounded,
          ),
          Text(
            strings.voiceStatusNote,
            style: Theme.of(context).textTheme.bodyMedium,
          ),
          if (state.loading || state.failed)
            Padding(
              padding: const EdgeInsets.only(top: AppSpacing.medium),
              child: ScreenFeedback(
                state.loading ? strings.routeLoading : strings.routeFailed,
                tone: state.failed ? StatusTone.critical : StatusTone.neutral,
              ),
            ),
          if (!integrated)
            const DemoAccess(secondary: true)
          else if (demo)
            ActionButton(
              strings.exampleRoute,
              state.loading ? null : () => _plan(strings.exampleDestination),
              icon: Icons.directions_walk_rounded,
            ),
          Section(strings.favoriteDestinations, [
            MenuGroup(
              children: [
                MenuLink(
                  strings.favoriteHome,
                  state.loading || preferences.saving
                      ? null
                      : favorites.home.isEmpty
                      ? () => _editFavorites(favorites)
                      : () => _plan(favorites.home, fillAddress: true),
                  subtitle: favorites.home.isEmpty
                      ? strings.favoriteNotSet
                      : favorites.home,
                  icon: Icons.home_outlined,
                ),
                MenuLink(
                  strings.favoriteWork,
                  state.loading || preferences.saving
                      ? null
                      : favorites.work.isEmpty
                      ? () => _editFavorites(favorites)
                      : () => _plan(favorites.work, fillAddress: true),
                  subtitle: favorites.work.isEmpty
                      ? strings.favoriteNotSet
                      : favorites.work,
                  icon: Icons.work_outline_rounded,
                ),
                MenuLink(
                  strings.favoriteEdit,
                  preferences.saving ? null : () => _editFavorites(favorites),
                  icon: Icons.bookmark_border_rounded,
                ),
              ],
            ),
          ]),

          Semantics(
            expanded: _showAddress,
            child: TextButton(
              onPressed: () => setState(() => _showAddress = !_showAddress),
              child: Text(strings.manualDestination),
            ),
          ),
          if (_showAddress) ...[
            TextField(
              controller: _destination,
              enabled: !state.loading,
              textCapitalization: TextCapitalization.sentences,
              textInputAction: TextInputAction.go,
              onSubmitted: _plan,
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
              demo ? strings.startDemoRoute : strings.startRoute,
              state.loading ? null : () => _plan(_destination.text),
            ),
          ],
          if (state.recent.isNotEmpty)
            Section(strings.recentAddresses, [
              MenuGroup(
                children: [
                  for (final address in state.recent)
                    MenuLink(
                      address,
                      state.loading
                          ? null
                          : () => _plan(address, fillAddress: true),
                      icon: Icons.history_rounded,
                    ),
                ],
              ),
            ]),
        ] else ...[
          FeaturePanel(
            signal: Icons.near_me_rounded,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                LiveText(
                  state.completed
                      ? strings.routeComplete
                      : route.demonstration
                      ? strings.demoRouteActive
                      : strings.routeActive,
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                Text(strings.routeDestination(route.destination)),
                Text(strings.routeDistance(route.distanceMeters)),
                if (route.demonstration) Text(strings.routeVoicePending),
              ],
            ),
          ),
          if (route.demonstration)
            Section(strings.currentInstruction, [
              LiveText(
                strings.instruction(route.steps[state.step]),
                style: Theme.of(context).textTheme.titleLarge,
              ),
              if (!state.completed)
                ActionButton(
                  strings.nextRouteStep,
                  controller.advanceDemo,
                  primary: true,
                  large: true,
                  icon: Icons.arrow_forward_rounded,
                ),
            ]),
          ActionButton(strings.stopRoute, () {
            _scroll.jumpTo(0);
            controller.stop();
          }, icon: Icons.stop_rounded),
          Section(strings.routeInstructions, [
            for (final (index, step) in route.steps.indexed)
              if (!route.demonstration || index != state.step)
                Padding(
                  padding: const EdgeInsets.symmetric(
                    vertical: AppSpacing.small,
                  ),
                  child: Text(strings.instruction(step)),
                ),
          ]),
        ],
        const SizedBox(height: AppSpacing.medium),
        MenuGroup(
          children: [
            MenuLink(
              strings.voiceGuidanceSettings,
              () => context.push(AppRoute.navigationVoice),
              subtitle: strings.voice,
              icon: Icons.record_voice_over_outlined,
            ),
          ],
        ),
      ],
    );
  }
}
