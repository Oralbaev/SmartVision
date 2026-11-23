import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/localization/localization.dart';
import '../../../core/widgets/accessible_widgets.dart';
import '../../../data/models/preferences.dart';
import '../application/preferences_controller.dart';

Future<bool> savePreferences(
  BuildContext context,
  WidgetRef ref,
  AppPreferences Function(AppPreferences settings) update,
) async {
  final saved = await ref.read(preferencesProvider.notifier).change(update);
  if (!saved && context.mounted) {
    showFeedback(context, context.strings.settingsSaveFailed);
  }
  return saved;
}
