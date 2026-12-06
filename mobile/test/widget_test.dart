import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:smartvision_app/app/smart_vision_app.dart';
import 'package:smartvision_app/core/theme/app_theme.dart';
import 'package:smartvision_app/core/widgets/accessible_widgets.dart';
import 'package:smartvision_app/data/mock/mock_repositories.dart';
import 'package:smartvision_app/data/models/preferences.dart';
import 'package:smartvision_app/data/models/smart_vision_models.dart';
import 'package:smartvision_app/data/repositories/dependencies.dart';
import 'package:smartvision_app/data/repositories/local_preferences_repository.dart';
import 'package:smartvision_app/data/repositories/repositories.dart';
import 'package:smartvision_app/features/detection/application/detection_controller.dart';
import 'package:smartvision_app/features/device/application/device_controller.dart';
import 'package:smartvision_app/features/settings/application/preferences_controller.dart';
import 'package:smartvision_app/main.dart' as app;

const _application = ProviderScope(child: SmartVisionApp());

Future<void> _mount(WidgetTester tester, {AppPreferences? preferences}) async {
  if (preferences != null) {
    await LocalPreferencesRepository().save(
      preferences.copyWith(onboardingComplete: true),
    );
  }
  await tester.pumpWidget(_application);
  await tester.pumpAndSettle();
  if (find.text('Начать пользоваться').evaluate().isNotEmpty) {
    await _tap(tester, 'Начать пользоваться');
  }
}

Future<Finder> _reveal(WidgetTester tester, String text) async {
  final dialog = find.byWidgetPredicate(
    (widget) => widget is AlertDialog || widget is SimpleDialog,
  );
  final base = find.text(text);
  final matches = dialog.evaluate().isEmpty
      ? base
      : find.descendant(of: dialog, matching: base);
  if (matches.evaluate().isEmpty) {
    final scrollable = find.byType(Scrollable).first;
    tester.state<ScrollableState>(scrollable).position.jumpTo(0);
    await tester.pumpAndSettle();
    if (matches.evaluate().isEmpty) {
      await tester.scrollUntilVisible(matches, 180, scrollable: scrollable);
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

Future<void> _tab(WidgetTester tester, String label) async {
  final tab = find.widgetWithText(NavigationDestination, label);
  expect(tab, findsOneWidget);
  await tester.tap(tab);
  await tester.pumpAndSettle();
}

Future<void> _back(WidgetTester tester) async {
  await tester.tap(find.byType(BackButtonIcon));
  await tester.pumpAndSettle();
}

String _title(WidgetTester tester) =>
    tester.widget<ScreenPage>(find.byType(ScreenPage)).title;

Future<void> _openDetection(WidgetTester tester) async {
  await _tab(tester, 'Устройство');
  await _tap(tester, 'Обнаружение препятствий');
}

void main() {
  setUp(() {
    SharedPreferencesAsyncPlatform.instance =
        InMemorySharedPreferencesAsync.empty();
  });

  testWidgets('first launch explains the app once and opens the minimal home', (
    tester,
  ) async {
    app.main();
    await tester.pumpAndSettle();
    expect(find.text('Добро пожаловать в SmartVision'), findsOneWidget);
    await _tap(tester, 'Начать пользоваться');
    expect(_title(tester), 'SmartVision');
    expect(find.text('Помощь выключена'), findsOneWidget);
    expect(find.text('Устройство не подключено'), findsOneWidget);
    expect(find.text('Деморежим'), findsNothing);
    expect(find.text('Открыть обнаружение'), findsNothing);
    expect(
      find.widgetWithText(FilledButton, 'Начать обнаружение'),
      findsOneWidget,
    );
    await tester.pumpWidget(const SizedBox.shrink());
    await _mount(tester);
    expect(find.text('Добро пожаловать в SmartVision'), findsNothing);
  });

  testWidgets(
    'four tabs expose all secondary screens and back restores the tab',
    (tester) async {
      await _mount(tester);
      expect(_title(tester), 'SmartVision');
      await _tab(tester, 'Навигация');
      expect(_title(tester), 'Навигация');
      await _tab(tester, 'Устройство');
      expect(_title(tester), 'Подключение устройства');
      for (final title in ['Обнаружение препятствий', 'Диагностика']) {
        await _tap(tester, title);
        expect(_title(tester), title);
        await _back(tester);
        expect(_title(tester), 'Подключение устройства');
      }
      await _tab(tester, 'Настройки');
      expect(_title(tester), 'Настройки приложения');
      for (final title in [
        'Голосовые предупреждения',
        'Настройки звука',
        'Настройки обнаружения',
        'Журнал событий',
        'Помощь и информация',
      ]) {
        await _tap(tester, title);
        expect(_title(tester), title);
        await _back(tester);
      }
      await _tab(tester, 'Главная');
      expect(_title(tester), 'SmartVision');
    },
  );

  testWidgets('navigation remains visible across retained nested tab stacks', (
    tester,
  ) async {
    await _mount(tester);
    await _tab(tester, 'Навигация');
    await _tap(tester, 'Ввести адрес вручную');
    await tester.enterText(find.byType(TextField), 'Абая, 10');
    FocusManager.instance.primaryFocus?.unfocus();
    await tester.pumpAndSettle();
    await _tab(tester, 'Устройство');
    await _tap(tester, 'Диагностика');
    expect(_title(tester), 'Диагностика');
    expect(find.byType(NavigationDestination), findsNWidgets(4));
    await _tab(tester, 'Навигация');
    expect(
      tester.widget<TextField>(find.byType(TextField)).controller!.text,
      'Абая, 10',
    );
    await _tab(tester, 'Устройство');
    expect(_title(tester), 'Диагностика');
    await _back(tester);
    expect(_title(tester), 'Подключение устройства');
  });

  testWidgets('battery and link statuses originate from physical telemetry', (
    tester,
  ) async {
    await LocalPreferencesRepository().save(
      const AppPreferences(onboardingComplete: true),
    );
    final telemetry = _TestTelemetry();
    addTearDown(telemetry.events.close);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          deviceProvider.overrideWith(_TestPhysicalLink.new),
          hardwareIntegrationsProvider.overrideWithValue(
            Integrations(
              device: MockDeviceRepository(),
              detection: MockDetectionRepository(),
              navigation: MockNavigationRepository(),
              audio: MockAudioRepository(),
              telemetry: telemetry,
            ),
          ),
        ],
        child: const SmartVisionApp(),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Заряд батареи'), findsNothing);
    telemetry.events.add(
      const DeviceTelemetry(
        bluetooth: DeviceLinkStatus.connected,
        wifi: DeviceLinkStatus.disconnected,
        batteryPercent: 67,
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('67 %'), findsOneWidget);
    expect(find.text('Подключить устройство'), findsNothing);
    await _tab(tester, 'Устройство');
    await _reveal(tester, 'Wi‑Fi');
    expect(find.text('Bluetooth'), findsOneWidget);
    expect(find.text('Отключено'), findsOneWidget);
    telemetry.events.add(const DeviceTelemetry(batteryPercent: 123));
    await tester.pumpAndSettle();
    expect(find.text('123 %'), findsNothing);
    await _tab(tester, 'Главная');
    expect(find.text('Заряд батареи'), findsNothing);
  });

  testWidgets('demo starts only after consent and stops when disabled', (
    tester,
  ) async {
    await _mount(tester);
    await _tap(tester, 'Начать обнаружение');
    expect(
      find.textContaining('требуется подключённое устройство'),
      findsOneWidget,
    );
    expect(find.text('Начать демонстрацию обнаружения'), findsNothing);
    await _tap(tester, 'Включить демонстрационный режим');
    await _tap(tester, 'Отмена');
    expect(find.text('Начать демонстрацию обнаружения'), findsNothing);
    await _tap(tester, 'Включить демонстрационный режим');
    await _tap(tester, 'Подтвердить');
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
    await _back(tester);
    await _tap(tester, 'Начать демонстрацию');
    expect(find.text('Демонстрация активна'), findsOneWidget);
    await _tap(tester, 'Остановить демонстрацию');
    expect(find.text('Помощь выключена'), findsOneWidget);
    await _tap(tester, 'Начать демонстрацию');
    await _tab(tester, 'Настройки');
    await _tap(tester, 'Использовать тестовые сценарии');
    await _tab(tester, 'Главная');
    expect(find.text('Помощь выключена'), findsOneWidget);
    expect((await LocalPreferencesRepository().load()).demoEnabled, isFalse);
  });

  testWidgets('connection, retry, diagnostics and session event history', (
    tester,
  ) async {
    await _mount(tester, preferences: const AppPreferences(demoEnabled: true));
    await _tap(tester, 'Подключить устройство');
    await _tap(tester, 'Найти устройства');
    await _tap(tester, 'Демоустройство: SmartVision 02');
    await _tap(tester, 'Подключить');
    const error =
        'Не удалось подключиться к SmartVision 02. Повторите попытку или выберите другое устройство.';
    await _reveal(tester, error);
    expect(find.bySemanticsLabel(error), findsOneWidget);
    await _tap(tester, 'Повторить попытку');
    expect(find.text(error), findsOneWidget);
    await _tap(tester, 'Демоустройство: SmartVision 01');
    await _tap(tester, 'Подключить');
    final container = ProviderScope.containerOf(
      tester.element(find.byType(ScreenPage)),
    );
    expect(container.read(deviceProvider).connected?.name, 'SmartVision 01');
    await _reveal(tester, 'Демоустройство подключено: SmartVision 01');
    expect(
      find.text('Демоустройство подключено: SmartVision 01'),
      findsOneWidget,
    );
    await _tap(tester, 'Диагностика');
    await _reveal(tester, 'Динамик');
    expect(find.text('Динамик'), findsOneWidget);
    expect(find.text('В деморежиме звук недоступен'), findsOneWidget);
    expect(find.text('Заряд батареи'), findsOneWidget);
    await _back(tester);
    await _tap(tester, 'Отключить устройство');
    await _reveal(tester, 'Устройство не подключено');
    expect(find.text('Устройство не подключено'), findsOneWidget);
    await _tab(tester, 'Настройки');
    await _tap(tester, 'Журнал событий');
    await _tap(tester, 'Тип события');
    await _tap(tester, 'События устройства');
    expect(find.text('Ошибка подключения'), findsWidgets);
    expect(find.text('Событие деморежима'), findsWidgets);
  });

  testWidgets(
    'navigation explains voice availability, confirms the address and keeps recent destinations',
    (tester) async {
      await _mount(
        tester,
        preferences: const AppPreferences(demoEnabled: true),
      );
      await _tab(tester, 'Навигация');
      await _tap(tester, 'Ввести адрес голосом');
      expect(
        find.textContaining('Голосовой ввод адреса пока недоступен'),
        findsOneWidget,
      );
      await _tap(tester, 'Закрыть');
      await _tap(tester, 'Ввести адрес вручную');
      await _tap(tester, 'Начать тестовый маршрут');
      expect(find.text('Введите адрес или название места.'), findsOneWidget);
      const address = 'Улица Абая, 10';
      await tester.enterText(find.byType(TextField), address);
      await _tap(tester, 'Начать тестовый маршрут');
      expect(find.text('Подтвердите пункт назначения'), findsOneWidget);
      await _tap(tester, 'Начать тестовый маршрут');
      expect(find.text('Тестовый маршрут активен'), findsOneWidget);
      expect(find.text('Пункт назначения: Улица Абая, 10'), findsOneWidget);
      for (var step = 0; step < 4; step++) {
        await _tap(tester, 'Следующая инструкция');
      }
      expect(find.text('Тестовый маршрут завершён'), findsOneWidget);
      await _tap(tester, 'Остановить маршрут');
      await _reveal(tester, 'Ввести адрес вручную');
      await tester.enterText(find.byType(TextField), '');
      FocusManager.instance.primaryFocus?.unfocus();
      await tester.pumpAndSettle();
      await _tap(tester, address);
      expect(find.text('Подтвердите пункт назначения'), findsOneWidget);
      await _tap(tester, 'Отмена');
      expect(
        tester.widget<TextField>(find.byType(TextField)).controller!.text,
        address,
      );
    },
  );

  testWidgets('saved bookmarks and the demo route can start without typing', (
    tester,
  ) async {
    await _mount(tester, preferences: const AppPreferences(demoEnabled: true));
    await _tab(tester, 'Навигация');
    await _tap(tester, 'Дом');
    await tester.enterText(
      find.byType(TextFormField).first,
      'Улица Панфилова, 15',
    );
    await _tap(tester, 'Сохранить');
    expect(
      (await LocalPreferencesRepository().load()).homeAddress,
      'Улица Панфилова, 15',
    );
    await _tap(tester, 'Дом');
    expect(find.text('Подтвердите пункт назначения'), findsOneWidget);
    await _tap(tester, 'Начать тестовый маршрут');
    expect(find.text('Пункт назначения: Улица Панфилова, 15'), findsOneWidget);
    await _tap(tester, 'Остановить маршрут');
    await _tap(tester, 'Попробовать тестовый маршрут');
    await _tap(tester, 'Начать тестовый маршрут');
    expect(find.byType(TextField), findsNothing);
    expect(
      find.text('Пункт назначения: Тестовый пункт назначения'),
      findsOneWidget,
    );
  });

  testWidgets('warning history filters and clears with confirmation', (
    tester,
  ) async {
    await _mount(tester, preferences: const AppPreferences(demoEnabled: true));
    await _tap(tester, 'Начать демонстрацию');
    await _openDetection(tester);
    await _tap(tester, 'Следующее тестовое препятствие');
    await _tap(tester, 'Открыть журнал событий');
    expect(find.text('Расстояние: 110 см'), findsOneWidget);
    await _tap(tester, 'Тип события');
    await _tap(tester, 'Препятствие впереди');
    expect(find.text('Препятствие слева'), findsNothing);
    expect(find.text('Расстояние: 145 см'), findsOneWidget);
    await _tap(tester, 'Очистить историю');
    await _tap(tester, 'Отмена');
    expect(find.text('Расстояние: 145 см'), findsOneWidget);
    await _tap(tester, 'Очистить историю');
    await _tap(tester, 'Подтвердить');
    expect(find.text('Событий пока нет'), findsOneWidget);
  });

  testWidgets('voice preview and repeat identify silent demo output', (
    tester,
  ) async {
    await _mount(tester, preferences: const AppPreferences(demoEnabled: true));
    await _tap(tester, 'Начать демонстрацию');
    await _tab(tester, 'Настройки');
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
    'dark mode and text preferences persist and reset without repeating onboarding',
    (tester) async {
      await _mount(tester);
      await _tab(tester, 'Настройки');
      await _tap(tester, 'Высококонтрастная тема');
      await _tap(tester, 'Тема');
      await _tap(tester, 'Тёмная');
      await _tap(tester, 'Размер текста');
      await _tap(tester, 'Крупный');
      final stored = await LocalPreferencesRepository().load();
      expect(stored.highContrast, isFalse);
      expect(stored.readingSize, ReadingSize.large);
      expect(stored.theme, AppearanceMode.dark);

      await tester.pumpWidget(const SizedBox.shrink());
      await _mount(tester);
      expect(
        Theme.of(tester.element(find.byType(ScreenPage))).brightness,
        Brightness.dark,
      );
      await _tab(tester, 'Настройки');
      await _tap(tester, 'Сбросить настройки');
      await _tap(tester, 'Подтвердить');
      final reset = await LocalPreferencesRepository().load();
      expect(reset.highContrast, isTrue);
      expect(reset.readingSize, ReadingSize.system);
      expect(reset.theme, AppearanceMode.system);
      expect(reset.onboardingComplete, isTrue);
    },
  );

  testWidgets(
    'load errors can be retried and saving failure preserves the setting',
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
      await _tab(tester, 'Настройки');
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

  test('core text colors meet the AA threshold in both palettes', () {
    for (final theme in [
      AppTheme.light,
      AppTheme.dark,
      AppTheme.highContrast,
      AppTheme.highContrastDark,
    ]) {
      final colors = theme.colorScheme;
      final pairs = [
        (colors.onSurface, colors.surface),
        (colors.onSurface, colors.surfaceContainerLow),
        (colors.onSurfaceVariant, colors.surfaceContainerLow),
        (colors.onPrimary, colors.primary),
        (Colors.white, AppTheme.actionFill(colors)),
        for (final stop in AppTheme.featureGradient(colors).colors)
          (colors.onSurface, stop),
        for (final tone in StatusTone.values)
          (
            AppTheme.status(colors, tone).foreground,
            AppTheme.status(colors, tone).background,
          ),
      ];
      for (final (foreground, background) in pairs) {
        final first = foreground.computeLuminance();
        final second = background.computeLuminance();
        final ratio = first > second
            ? (first + .05) / (second + .05)
            : (second + .05) / (first + .05);
        expect(
          ratio,
          greaterThanOrEqualTo(4.5),
          reason: '$foreground on $background',
        );
      }
    }
  });

  testWidgets(
    'large text and dark theme keep labels, sections and touch targets reachable',
    (tester) async {
      tester.view.physicalSize = const Size(320, 680);
      tester.view.devicePixelRatio = 1;
      tester.platformDispatcher.textScaleFactorTestValue = 2;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      await _mount(
        tester,
        preferences: const AppPreferences(
          readingSize: ReadingSize.extraLarge,
          theme: AppearanceMode.dark,
        ),
      );
      await _reveal(tester, 'Начать обнаружение');
      expect(find.bySemanticsLabel('Начать обнаружение'), findsOneWidget);
      await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
      await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
      await _tab(tester, 'Настройки');
      await _tap(tester, 'Использовать тестовые сценарии');
      await _tap(tester, 'Подтвердить');
      await _tab(tester, 'Навигация');
      await _tap(tester, 'Ввести адрес голосом');
      expect(
        find.textContaining('Голосовой ввод адреса пока недоступен'),
        findsOneWidget,
      );
      await _tap(tester, 'Закрыть');
      await _tap(tester, 'Ввести адрес вручную');
      final destination = find.byType(TextField);
      await tester.scrollUntilVisible(
        destination,
        150,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.pumpAndSettle();
      expect(find.bySemanticsLabel(RegExp('Пункт назначения')), findsWidgets);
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
    return const AppPreferences(onboardingComplete: true);
  }

  @override
  Future<void> save(AppPreferences preferences) async {
    throw StateError('Test write failure');
  }
}

class _TestPhysicalLink extends DeviceController {
  @override
  DeviceState build() => (
    devices: const [],
    connected: const SmartVisionDevice(
      id: 'physical-test',
      name: 'SmartVision Test',
    ),
    attempted: null,
    searched: false,
    busy: null,
    error: null,
  );
}

class _TestTelemetry implements DeviceTelemetryRepository {
  final events = StreamController<DeviceTelemetry>.broadcast();

  @override
  Stream<DeviceTelemetry> observe(SmartVisionDevice device) => events.stream;
}
