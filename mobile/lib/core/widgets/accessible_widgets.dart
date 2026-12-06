import 'package:flutter/material.dart';

import 'package:go_router/go_router.dart';

import '../../app/localization/localization.dart';
import '../../app/router/app_router.dart';
import '../theme/app_theme.dart';

class ScreenPage extends StatelessWidget {
  const ScreenPage({
    super.key,
    required this.title,
    required this.children,
    this.heading,
    this.scrollController,
    this.showBack = false,
  });

  final String title;
  final List<Widget> children;
  final bool showBack;
  final Widget? heading;
  final ScrollController? scrollController;

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: AppSpacing.maxPageWidth),
          child: Column(
            children: [
              if (showBack)
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  child: Align(
                    alignment: AlignmentDirectional.centerStart,
                    child: TextButton.icon(
                      onPressed: () {
                        if (context.canPop()) {
                          context.pop();
                        } else {
                          context.go(AppRoute.home);
                        }
                      },
                      icon: const BackButtonIcon(),
                      label: Text(
                        MaterialLocalizations.of(context).backButtonTooltip,
                      ),
                    ),
                  ),
                ),
              Expanded(
                child: ListView(
                  controller: scrollController,
                  keyboardDismissBehavior:
                      ScrollViewKeyboardDismissBehavior.onDrag,
                  padding: EdgeInsets.fromLTRB(
                    AppSpacing.page,
                    showBack ? 6 : AppSpacing.page,
                    AppSpacing.page,
                    AppSpacing.section,
                  ),
                  children: [
                    Semantics(
                      header: true,
                      namesRoute: true,
                      child:
                          heading ??
                          Text(
                            title,
                            style: Theme.of(context).textTheme.headlineMedium,
                          ),
                    ),
                    const SizedBox(height: AppSpacing.page),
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
    padding: const EdgeInsets.only(
      top: AppSpacing.page,
      bottom: AppSpacing.small,
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(
          header: true,
          child: Text(title, style: Theme.of(context).textTheme.titleLarge),
        ),
        const SizedBox(height: AppSpacing.small),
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
    this.large = false,
    this.icon,
  });

  final String label;
  final VoidCallback? onPressed;
  final bool primary;
  final bool large;
  final IconData? icon;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: SizedBox(
      width: double.infinity,
      child: primary
          ? FilledButton(
              style: large
                  ? FilledButton.styleFrom(minimumSize: const Size(48, 60))
                  : null,
              onPressed: onPressed,
              child: _label(),
            )
          : OutlinedButton(onPressed: onPressed, child: _label()),
    ),
  );

  Widget _label() {
    final text = Text(label, textAlign: TextAlign.center);
    return icon == null
        ? text
        : Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              ExcludeSemantics(child: Icon(icon)),
              const SizedBox(width: AppSpacing.small),
              Flexible(child: text),
            ],
          );
  }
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
      padding: const EdgeInsets.all(AppSpacing.medium),
      decoration: BoxDecoration(
        color: emphasized
            ? colors.secondaryContainer
            : colors.surfaceContainerLow,
        borderRadius: BorderRadius.circular(AppShape.panel),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: children,
      ),
    );
  }
}

class LiveText extends StatelessWidget {
  const LiveText(this.message, {super.key, this.style});

  final String message;
  final TextStyle? style;

  @override
  Widget build(BuildContext context) => Semantics(
    container: true,
    liveRegion: true,
    child: Text(message, style: style),
  );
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
  Widget build(BuildContext context) => ListTile(
    title: Text(label),
    subtitle: Text(name(value)),
    trailing: const ExcludeSemantics(child: Icon(Icons.expand_more_rounded)),
    onTap: onChanged == null ? null : () => _choose(context),
  );

  Future<void> _choose(BuildContext context) async {
    final result = await chooseOption<T>(
      context,
      title: label,
      value: value,
      options: options,
      label: name,
    );
    if (context.mounted && result != null && result.value != value) {
      onChanged?.call(result.value);
    }
  }
}

Future<({T value})?> chooseOption<T>(
  BuildContext context, {
  required String title,
  required T value,
  required List<T> options,
  required String Function(T) label,
}) => showDialog<({T value})>(
  context: context,
  builder: (dialogContext) => SimpleDialog(
    title: Text(title),
    children: [
      for (final option in options)
        ListTile(
          selected: option == value,
          title: Text(label(option)),
          onTap: () => Navigator.pop(dialogContext, (value: option)),
        ),
      TextButton(
        onPressed: () => Navigator.pop(dialogContext),
        child: Text(context.strings.cancel),
      ),
    ],
  ),
);

Future<bool> confirmAction(
  BuildContext context, {
  required String title,
  required String message,
  String? confirmLabel,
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
            child: Text(confirmLabel ?? context.strings.confirm),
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
