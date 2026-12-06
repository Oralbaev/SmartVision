import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../core/theme/app_theme.dart';
import '../localization/localization.dart';

class MainShell extends StatelessWidget {
  const MainShell(this.shell, {super.key});

  final StatefulNavigationShell shell;

  @override
  Widget build(BuildContext context) {
    final strings = context.strings;
    return Scaffold(
      body: shell,
      bottomNavigationBar: _MainNavigationBar(
        selected: shell.currentIndex,
        onSelected: shell.goBranch,
        destinations: [
          (strings.homeTab, Icons.home_outlined, Icons.home_rounded),
          (strings.navigation, Icons.near_me_outlined, Icons.near_me_rounded),
          (
            strings.deviceTab,
            Icons.devices_other_outlined,
            Icons.devices_other_rounded,
          ),
          (
            strings.settingsTab,
            Icons.settings_outlined,
            Icons.settings_rounded,
          ),
        ],
      ),
    );
  }
}

class _MainNavigationBar extends StatelessWidget {
  const _MainNavigationBar({
    required this.selected,
    required this.onSelected,
    required this.destinations,
  });

  final int selected;
  final ValueChanged<int> onSelected;
  final List<(String, IconData, IconData)> destinations;

  @override
  Widget build(BuildContext context) {
    final media = MediaQuery.of(context);
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final style = theme.textTheme.labelMedium!.copyWith(
      height: 1.12,
      letterSpacing: 0,
      fontWeight: FontWeight.w700,
    );
    final direction = Directionality.of(context);
    return LayoutBuilder(
      builder: (context, constraints) {
        const labelPadding = 4.0;
        final tabWidth =
            (constraints.maxWidth - media.padding.horizontal) /
            destinations.length;
        final labelWidth = math.max(1.0, tabWidth - 2 * labelPadding);
        var fontSize = media.textScaler.scale(style.fontSize!);
        double heightFor(TextStyle style) {
          var tallest = 0.0;
          for (final (label, _, _) in destinations) {
            final painter = TextPainter(
              text: TextSpan(text: label, style: style),
              textDirection: direction,
              locale: Localizations.localeOf(context),
            )..layout(maxWidth: labelWidth);
            tallest = math.max(tallest, painter.height);
            painter.dispose();
          }
          return math.max(72.0, tallest.ceilToDouble() + 48);
        }

        var labelStyle = style.copyWith(fontSize: fontSize);
        var height = heightFor(labelStyle);
        // Keep room for the page on short landscape windows, even at very large text sizes.
        final availableHeight = math.max(
          72.0,
          (media.size.height - media.padding.vertical) * .45,
        );
        while (height > availableHeight && fontSize > style.fontSize!) {
          fontSize = math.max(style.fontSize!, fontSize - 1);
          labelStyle = style.copyWith(fontSize: fontSize);
          height = heightFor(labelStyle);
        }

        return ClipRRect(
          borderRadius: const BorderRadius.vertical(
            top: Radius.circular(AppShape.panel),
          ),
          child: MediaQuery(
            // The measured label size already includes the active Android text scale.
            data: media.copyWith(textScaler: TextScaler.noScaling),
            child: NavigationBar(
              selectedIndex: selected,
              onDestinationSelected: onSelected,
              height: height,
              animationDuration: media.disableAnimations
                  ? Duration.zero
                  : const Duration(milliseconds: 180),
              labelPadding: const EdgeInsets.symmetric(
                horizontal: labelPadding,
              ),
              labelTextStyle: WidgetStateProperty.resolveWith(
                (states) => labelStyle.copyWith(
                  color: states.contains(WidgetState.selected)
                      ? colors.onSurface
                      : colors.onSurfaceVariant,
                  fontWeight: states.contains(WidgetState.selected)
                      ? FontWeight.w700
                      : FontWeight.w500,
                ),
              ),
              destinations: [
                for (final (label, icon, selectedIcon) in destinations)
                  NavigationDestination(
                    label: label,
                    icon: ExcludeSemantics(child: Icon(icon)),
                    selectedIcon: ExcludeSemantics(child: Icon(selectedIcon)),
                  ),
              ],
            ),
          ),
        );
      },
    );
  }
}
