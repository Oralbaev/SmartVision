import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/localization/localization.dart';
import '../../features/settings/application/preferences_controller.dart';
import 'accessible_widgets.dart';

Future<void> changeDemoMode(
  BuildContext context,
  WidgetRef ref,
  bool enabled,
) async {
  final strings = context.strings;
  if (enabled &&
      !await confirmAction(
        context,
        title: strings.demoStartTitle,
        message: strings.demoStartBody,
      )) {
    return;
  }
  if (!context.mounted) return;
  final saved = await ref
      .read(preferencesProvider.notifier)
      .change((preferences) => preferences.copyWith(demoEnabled: enabled));
  if (!saved && context.mounted) {
    showFeedback(context, strings.settingsSaveFailed);
  }
}

class DemoAccess extends ConsumerWidget {
  const DemoAccess({super.key, this.secondary = false});

  final bool secondary;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = context.strings;
    final saving = ref.watch(
      preferencesProvider.select((value) => value.asData?.value.saving == true),
    );
    return ActionButton(
      strings.enableDemo,
      saving ? null : () => changeDemoMode(context, ref, true),
      primary: !secondary,
    );
  }
}
