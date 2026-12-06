import 'package:flutter/material.dart';

import '../../../app/localization/localization.dart';
import '../../../core/theme/app_theme.dart';

typedef FavoritePlaces = ({String home, String work});

Future<FavoritePlaces?> editFavoritePlaces(
  BuildContext context,
  FavoritePlaces current,
) {
  final strings = context.strings;
  var home = current.home;
  var work = current.work;
  return showDialog<FavoritePlaces>(
    context: context,
    builder: (dialogContext) => AlertDialog(
      title: Text(strings.favoriteEdit),
      scrollable: true,
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextFormField(
            initialValue: home,
            textInputAction: TextInputAction.next,
            decoration: InputDecoration(
              labelText: strings.favoriteHome,
              hintText: strings.favoriteHint,
            ),
            onChanged: (value) => home = value,
          ),
          const SizedBox(height: AppSpacing.medium),
          TextFormField(
            initialValue: work,
            decoration: InputDecoration(
              labelText: strings.favoriteWork,
              hintText: strings.favoriteHint,
            ),
            onChanged: (value) => work = value,
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(dialogContext),
          child: Text(strings.cancel),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(dialogContext, (
            home: home.trim(),
            work: work.trim(),
          )),
          child: Text(strings.save),
        ),
      ],
    ),
  );
}
