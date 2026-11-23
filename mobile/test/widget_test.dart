import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:smartvision_app/app/smart_vision_app.dart';
import 'package:smartvision_app/core/constants/app_constants.dart';
import 'package:smartvision_app/core/widgets/accessible_widgets.dart';
import 'package:smartvision_app/data/models/preferences.dart';
import 'package:smartvision_app/data/repositories/local_preferences_repository.dart';
import 'package:smartvision_app/data/repositories/repositories.dart';
import 'package:smartvision_app/features/detection/application/detection_controller.dart';
import 'package:smartvision_app/features/settings/application/preferences_controller.dart';
import 'package:smartvision_app/main.dart' as app;

const _application = ProviderScope(child: SmartVisionApp());

Future<void> _mount(WidgetTester tester) async {
  await tester.pumpWidget(_application);
  await tester.pumpAndSettle();
}

Future<Finder> _reveal(WidgetTester tester, String text) async {
  final matches = find.text(text);
  if (matches.evaluate().isEmpty) {
    final scrollable = find.byType(Scrollable).first;
    tester.state<ScrollableState>(scrollable).position.jumpTo(0);
    await tester.pumpAndSettle();
    if (matches.evaluate().isEmpty) {
      await tester.scrollUntilVisible(matches, 200, scrollable: scrollable);
    }
  }
  final target = matches.last;
  await tester.ensureVisible(target);
  await tester.pumpAndSettle();
  return target;
}

Future<void> _tap(WidgetTester tester, String text) async {
  await tester.tap(await _reveal(tester, text));
  await tester.pumpAndSettle();
}

Future<void> _back(WidgetTester tester) async {
  await tester.tap(find.byType(BackButtonIcon));
  await tester.pumpAndSettle();
}

void main() {
  setUp(() {
    SharedPreferencesAsyncPlatform.instance =
        InMemorySharedPreferencesAsync.empty();
  });

  testWidgets('production entry point starts in Russian with demo off', (
    tester,
  ) async {
    app.main();
    await tester.pumpAndSettle();
    expect(find.text(AppConstants.appName), findsOneWidget);
    expect(find.text('Помощник для ориентирования'), findsOneWidget);
    expect(find.text('Устройство не подключено'), findsOneWidget);
    expect(find.text('Обнаружение остановлено'), findsOneWidget);
    expect(find.text('Деморежим включён'), findsNothing);
    expect(find.text('Предупреждений пока нет'), findsOneWidget);
  });

  testWidgets('all nine screens open through visible controls', (tester) async {
    await _mount(tester);
    expect(find.text(AppConstants.appName), findsOneWidget);

    for (final (button, title) in [
      ('Подключить устройство', 'Подключение устройства'),
      ('Начать обнаружение', 'Обнаружение препятствий'),
      ('Навигация', 'Навигация'),
      ('Открыть историю предупреждений', 'История предупреждений'),
    ]) {
      await _tap(tester, button);
      expect(tester.widget<ScreenPage>(find.byType(ScreenPage)).title, title);
      await _back(tester);
    }

    await _tap(tester, 'Настройки приложения');
    expect(
      tester.widget<ScreenPage>(find.byType(ScreenPage)).title,
      'Настройки приложения',
    );
    for (final title in [
      'Голосовые предупреждения',
      'Настройки обнаружения',
      'Помощь и информация',
    ]) {
      await _tap(tester, title);
      expect(tester.widget<ScreenPage>(find.byType(ScreenPage)).title, title);
      await _back(tester);
    }
  });

  testWidgets('demo confirmation, start, stop and preference disabling', (
    tester,
  ) async {
    await _mount(tester);
    await _tap(tester, 'Начать обнаружение');
    expect(
      find.text(
        'Для реального обнаружения требуется подключённое устройство SmartVision.',
      ),
      findsOneWidget,
    );
    expect(find.text('Начать демонстрацию обнаружения'), findsNothing);
    await _tap(tester, 'Включить демонстрационный режим');
    await _tap(tester, 'Отмена');
    expect(find.text('Деморежим включён'), findsNothing);
    await _tap(tester, 'Включить демонстрационный режим');
    await _tap(tester, 'Подтвердить');
    expect(find.text('Деморежим включён'), findsOneWidget);
    await _tap(tester, 'Начать демонстрацию обнаружения');
    expect(find.text('Демонстрация обнаружения активна'), findsOneWidget);
    expect(find.text('Препятствие впереди'), findsOneWidget);
    await _tap(tester, 'Следующее тестовое препятствие');
    expect(find.text('Препятствие слева'), findsOneWidget);
    await _tap(tester, 'Остановить обнаружение');
    final container = ProviderScope.containerOf(
      tester.element(find.byType(ScreenPage)),
    );
    expect(container.read(detectionProvider).phase, DetectionPhase.stopped);
    await _reveal(tester, 'Обнаружение остановлено');
    expect(find.text('Обнаружение остановлено'), findsOneWidget);
    expect(find.text('Следующее тестовое препятствие'), findsNothing);

    await _tap(tester, 'Начать демонстрацию обнаружения');
    await _back(tester);
    await _tap(tester, 'Настройки приложения');
    await _tap(tester, 'Использовать тестовые сценарии');
    await _back(tester);
    expect(find.text('Обнаружение остановлено'), findsOneWidget);
    expect(find.text('Деморежим включён'), findsNothing);
    expect((await LocalPreferencesRepository().load()).demoEnabled, isFalse);
  });

  testWidgets('device status and connection retry report an accessible error', (
    tester,
  ) async {
    await LocalPreferencesRepository().save(
      const AppPreferences(demoEnabled: true),
    );
    await _mount(tester);
    await _tap(tester, 'Подключить устройство');
    await _tap(tester, 'Найти устройства');
    await _tap(tester, 'Подключить демоустройство SmartVision 02');
    const error =
        'Не удалось подключиться к SmartVision 02. Повторите попытку или выберите другое устройство.';
    expect(find.bySemanticsLabel(error), findsOneWidget);
    await _tap(tester, 'Повторить попытку');
    expect(find.text(error), findsOneWidget);
    await _tap(tester, 'Подключить демоустройство SmartVision 01');
    expect(
      find.text('Демоустройство подключено: SmartVision 01'),
      findsOneWidget,
    );
    await _tap(tester, 'Отключить устройство');
    expect(find.text('Устройство не подключено'), findsOneWidget);
    expect(find.text(error), findsNothing);
  });

  testWidgets(
    'test route validates input, advances and keeps recent addresses',
    (tester) async {
      await LocalPreferencesRepository().save(
        const AppPreferences(demoEnabled: true),
      );
      await _mount(tester);
      await _tap(tester, 'Навигация');
      await _tap(tester, 'Ввести адрес голосом');
      expect(
        find.textContaining('Голосовой ввод адреса пока недоступен'),
        findsOneWidget,
      );
      await _tap(tester, 'Закрыть');
      await _tap(tester, 'Начать тестовый маршрут');
      expect(find.text('Введите адрес или название места.'), findsOneWidget);
      const address = 'Улица Абая, 10';
      await tester.enterText(find.byType(TextField), address);
      await _tap(tester, 'Начать тестовый маршрут');
      expect(find.text('Тестовый маршрут активен'), findsOneWidget);
      expect(find.text('Пункт назначения: Улица Абая, 10'), findsOneWidget);
      for (var step = 0; step < 4; step++) {
        await _tap(tester, 'Следующая инструкция');
      }
      expect(find.text('Тестовый маршрут завершён'), findsOneWidget);
      await _tap(tester, 'Остановить маршрут');
      expect(find.text('Маршрут не запущен'), findsOneWidget);
      await tester.enterText(find.byType(TextField), '');
      await _tap(tester, address);
      expect(
        tester.widget<TextField>(find.byType(TextField)).controller!.text,
        address,
      );
    },
  );

  testWidgets('history provides filters and confirms clearing', (tester) async {
    await LocalPreferencesRepository().save(
      const AppPreferences(demoEnabled: true),
    );
    await _mount(tester);
    await _tap(tester, 'Начать демонстрацию обнаружения');
    await _tap(tester, 'Открыть обнаружение');
    await _tap(tester, 'Следующее тестовое препятствие');
    await _tap(tester, 'Открыть историю предупреждений');
    expect(find.text('Препятствие слева'), findsOneWidget);
    expect(find.text('Расстояние: 110 см'), findsOneWidget);
    await _tap(tester, 'Фильтр по типу препятствия');
    await _tap(tester, 'Препятствие впереди');
    expect(find.text('Препятствие слева'), findsNothing);
    expect(find.text('Расстояние: 145 см'), findsOneWidget);
    await _tap(tester, 'Очистить историю');
    await _tap(tester, 'Отмена');
    expect(find.text('Расстояние: 145 см'), findsOneWidget);
    await _tap(tester, 'Очистить историю');
    await _tap(tester, 'Подтвердить');
    expect(find.text('Предупреждений пока нет'), findsOneWidget);
  });

  testWidgets('voice preview and warning repeat identify silent demo output', (
    tester,
  ) async {
    await LocalPreferencesRepository().save(
      const AppPreferences(demoEnabled: true),
    );
    await _mount(tester);
    await _tap(tester, 'Начать демонстрацию обнаружения');
    await _tap(tester, 'Настройки приложения');
    await _tap(tester, 'Голосовые предупреждения');
    await _tap(tester, 'Проверить тестовое сообщение');
    expect(
      find.text('Тестовая аудиокоманда выполнена. Демонстрация без звука.'),
      findsOneWidget,
    );
    await _tap(tester, 'Повторить последнее предупреждение');
    expect(
      find.text('Повтор демопредупреждения выполнен. Демонстрация без звука.'),
      findsOneWidget,
    );
  });

  testWidgets(
    'settings persist after recreating the app and reset after confirmation',
    (tester) async {
      await _mount(tester);
      await _tap(tester, 'Настройки приложения');
      await _tap(tester, 'Высококонтрастная тема');
      await _tap(tester, 'Размер текста');
      await _tap(tester, 'Крупный');
      final stored = await LocalPreferencesRepository().load();
      expect(stored.highContrast, isFalse);
      expect(stored.readingSize, ReadingSize.large);

      await tester.pumpWidget(const SizedBox.shrink());
      await _mount(tester);
      await _tap(tester, 'Настройки приложения');
      final contrast = tester.widget<SwitchListTile>(
        find.widgetWithText(SwitchListTile, 'Высококонтрастная тема'),
      );
      expect(contrast.value, isFalse);
      expect(find.text('Крупный'), findsOneWidget);
      await _tap(tester, 'Сбросить настройки');
      await _tap(tester, 'Подтвердить');
      final reset = await LocalPreferencesRepository().load();
      expect(reset.highContrast, isTrue);
      expect(reset.readingSize, ReadingSize.system);
    },
  );

  testWidgets(
    'failed settings load can be retried and a failed write is rolled back',
    (tester) async {
      final repository = _FailingPreferences();
      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            preferencesRepositoryProvider.overrideWithValue(repository),
          ],
          child: const SmartVisionApp(),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Не удалось загрузить настройки.'), findsOneWidget);
      await _tap(tester, 'Повторить попытку');
      await _tap(tester, 'Настройки приложения');
      await _tap(tester, 'Высококонтрастная тема');
      expect(
        find.text('Не удалось сохранить настройки. Повторите действие.'),
        findsOneWidget,
      );
      final contrast = tester.widget<SwitchListTile>(
        find.widgetWithText(SwitchListTile, 'Высококонтрастная тема'),
      );
      expect(contrast.value, isTrue);
    },
  );

  testWidgets(
    'primary controls have labels and remain reachable with large system text',
    (tester) async {
      tester.view.physicalSize = const Size(320, 680);
      tester.view.devicePixelRatio = 1;
      tester.platformDispatcher.textScaleFactorTestValue = 2;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      await LocalPreferencesRepository().save(
        const AppPreferences(readingSize: ReadingSize.extraLarge),
      );
      await _mount(tester);
      await _reveal(tester, 'Начать обнаружение');
      expect(find.bySemanticsLabel('Начать обнаружение'), findsOneWidget);
      await _reveal(tester, 'Подключить устройство');
      expect(find.bySemanticsLabel('Подключить устройство'), findsOneWidget);
      await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
      await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
      await _tap(tester, 'Настройки приложения');
      await _tap(tester, 'Использовать тестовые сценарии');
      await _tap(tester, 'Подтвердить');
      expect(tester.takeException(), isNull);
      await _back(tester);
      await _tap(tester, 'Навигация');
      final destination = find.byType(TextField);
      await tester.scrollUntilVisible(
        destination,
        150,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.pumpAndSettle();
      expect(find.bySemanticsLabel(RegExp('Пункт назначения')), findsWidgets);
      await _tap(tester, 'Ввести адрес голосом');
      expect(
        find.textContaining('Голосовой ввод адреса пока недоступен'),
        findsOneWidget,
      );
      expect(tester.takeException(), isNull);
    },
  );
}

class _FailingPreferences implements PreferencesRepository {
  bool _shouldFailLoad = true;

  @override
  Future<AppPreferences> load() async {
    if (_shouldFailLoad) {
      _shouldFailLoad = false;
      throw StateError('Test read failure');
    }
    return const AppPreferences();
  }

  @override
  Future<void> save(AppPreferences preferences) async {
    throw StateError('Test write failure');
  }
}
