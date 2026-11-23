import 'package:flutter/material.dart';

import '../../app/localization/localization.dart';

class ScreenPage extends StatelessWidget {
  const ScreenPage({
    super.key,
    required this.title,
    required this.children,
    this.showBack = false,
  });

  final String title;
  final List<Widget> children;
  final bool showBack;

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 620),
          child: Column(
            children: [
              if (showBack)
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  child: Align(
                    alignment: AlignmentDirectional.centerStart,
                    child: TextButton.icon(
                      onPressed: () => Navigator.of(context).maybePop(),
                      icon: const BackButtonIcon(),
                      label: Text(
                        MaterialLocalizations.of(context).backButtonTooltip,
                      ),
                    ),
                  ),
                ),
              Expanded(
                child: ListView(
                  keyboardDismissBehavior:
                      ScrollViewKeyboardDismissBehavior.onDrag,
                  padding: EdgeInsets.fromLTRB(20, showBack ? 6 : 28, 20, 28),
                  children: [
                    Semantics(
                      header: true,
                      namesRoute: true,
                      child: Text(
                        title,
                        style: Theme.of(context).textTheme.headlineMedium,
                      ),
                    ),
                    const SizedBox(height: 18),
                    ...children,
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    ),
  );
}

class Section extends StatelessWidget {
  const Section(this.title, this.children, {super.key});

  final String title;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 20, bottom: 6),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(
          header: true,
          child: Text(title, style: Theme.of(context).textTheme.titleLarge),
        ),
        const SizedBox(height: 8),
        ...children,
      ],
    ),
  );
}

class ActionButton extends StatelessWidget {
  const ActionButton(
    this.label,
    this.onPressed, {
    super.key,
    this.primary = false,
  });

  final String label;
  final VoidCallback? onPressed;
  final bool primary;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: SizedBox(
      width: double.infinity,
      child: primary
          ? FilledButton(
              onPressed: onPressed,
              child: Text(label, textAlign: TextAlign.center),
            )
          : OutlinedButton(onPressed: onPressed, child: Text(label)),
    ),
  );
}

class StatusPanel extends StatelessWidget {
  const StatusPanel({
    super.key,
    required this.children,
    this.emphasized = false,
  });

  final List<Widget> children;
  final bool emphasized;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Container(
      margin: const EdgeInsets.symmetric(vertical: 4),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: emphasized ? colors.secondaryContainer : colors.surface,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: emphasized ? colors.outline : colors.outlineVariant,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: children,
      ),
    );
  }
}

class LiveText extends StatelessWidget {
  const LiveText(this.message, {super.key});

  final String message;

  @override
  Widget build(BuildContext context) =>
      Semantics(liveRegion: true, child: Text(message));
}

class ChoiceField<T> extends StatelessWidget {
  const ChoiceField({
    super.key,
    required this.label,
    required this.value,
    required this.options,
    required this.name,
    required this.onChanged,
  });

  final String label;
  final T value;
  final List<T> options;
  final String Function(T value) name;
  final ValueChanged<T>? onChanged;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: SizedBox(
      width: double.infinity,
      child: OutlinedButton(
        onPressed: onChanged == null ? null : () => _choose(context),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label),
            Text(name(value), style: Theme.of(context).textTheme.bodyMedium),
          ],
        ),
      ),
    ),
  );

  Future<void> _choose(BuildContext context) async {
    final result = await showDialog<({T value})>(
      context: context,
      builder: (dialogContext) => SimpleDialog(
        title: Text(label),
        children: [
          for (final option in options)
            ListTile(
              minTileHeight: 48,
              selected: option == value,
              title: Text(name(option)),
              onTap: () => Navigator.pop(dialogContext, (value: option)),
            ),
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: Text(context.strings.cancel),
          ),
        ],
      ),
    );
    if (context.mounted && result != null && result.value != value) {
      onChanged?.call(result.value);
    }
  }
}

Future<bool> confirmAction(
  BuildContext context, {
  required String title,
  required String message,
}) async =>
    await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text(title),
        content: Text(message),
        scrollable: true,
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            child: Text(context.strings.cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(dialogContext, true),
            child: Text(context.strings.confirm),
          ),
        ],
      ),
    ) ??
    false;

void showFeedback(BuildContext context, String message) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(message)));
}

Future<void> showInformation(
  BuildContext context,
  String title,
  String message,
) => showDialog<void>(
  context: context,
  builder: (dialogContext) => AlertDialog(
    title: Text(title),
    content: Text(message),
    scrollable: true,
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(dialogContext),
        child: Text(context.strings.close),
      ),
    ],
  ),
);
