import 'package:flutter/material.dart';

import '../theme/app_theme.dart';
import 'accessible_widgets.dart';

class StatusIcon extends StatelessWidget {
  const StatusIcon(
    this.icon, {
    super.key,
    this.tone = StatusTone.neutral,
    this.size = 44,
  });

  final IconData icon;
  final StatusTone tone;
  final double size;

  @override
  Widget build(BuildContext context) {
    final colors = AppTheme.status(Theme.of(context).colorScheme, tone);
    return ExcludeSemantics(
      child: Container(
        width: size,
        height: size,
        decoration: BoxDecoration(
          color: colors.background,
          borderRadius: BorderRadius.circular(AppShape.control),
        ),
        alignment: Alignment.center,
        child: Icon(icon, color: colors.foreground, size: size / 2),
      ),
    );
  }
}

class MenuGroup extends StatelessWidget {
  const MenuGroup({super.key, required this.children});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Material(
    color: Theme.of(context).colorScheme.surfaceContainerLow,
    borderRadius: BorderRadius.circular(AppShape.panel),
    clipBehavior: Clip.antiAlias,
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final (index, child) in children.indexed) ...[
          if (index > 0)
            const Divider(
              indent: AppSpacing.medium,
              endIndent: AppSpacing.medium,
            ),
          child,
        ],
      ],
    ),
  );
}

class MenuLink extends StatelessWidget {
  const MenuLink(this.label, this.onTap, {super.key, this.icon, this.subtitle});

  final String label;
  final VoidCallback? onTap;
  final IconData? icon;
  final String? subtitle;

  @override
  Widget build(BuildContext context) => ListTile(
    leading: icon == null ? null : ExcludeSemantics(child: Icon(icon)),
    title: Text(label),
    subtitle: subtitle == null ? null : Text(subtitle!),
    trailing: const ExcludeSemantics(child: Icon(Icons.chevron_right_rounded)),
    onTap: onTap,
  );
}

class StatusLine extends StatelessWidget {
  const StatusLine(this.label, this.value, {super.key, this.icon});

  final String label;
  final String value;
  final IconData? icon;

  @override
  Widget build(BuildContext context) => ListTile(
    leading: icon == null ? null : ExcludeSemantics(child: Icon(icon)),
    title: Text(label),
    subtitle: Text(value),
  );
}

class ScreenFeedback extends StatelessWidget {
  const ScreenFeedback(
    this.message, {
    super.key,
    this.tone = StatusTone.neutral,
    this.actionLabel,
    this.onAction,
    this.live = true,
  });

  final String message;
  final StatusTone tone;
  final String? actionLabel;
  final VoidCallback? onAction;
  final bool live;

  @override
  Widget build(BuildContext context) {
    final colors = AppTheme.status(Theme.of(context).colorScheme, tone);
    final style = TextStyle(color: colors.foreground);
    return DecoratedBox(
      decoration: BoxDecoration(
        color: colors.background,
        borderRadius: BorderRadius.circular(AppShape.control),
      ),
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.medium),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (live)
              LiveText(message, style: style)
            else
              Text(message, style: style),
            if (actionLabel case final label?)
              Align(
                alignment: AlignmentDirectional.centerStart,
                child: TextButton(onPressed: onAction, child: Text(label)),
              ),
          ],
        ),
      ),
    );
  }
}
