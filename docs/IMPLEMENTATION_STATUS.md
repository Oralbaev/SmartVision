# Состояние реализации SmartVision

| Функция | UI | Mock | Реальная интеграция | Статус |
|---|---|---|---|---|
| Запуск и переходы между разделами и экранами | Готов | — | — | Работает локально |
| Русский язык и инфраструктура ARB | Готов | — | Русский интерфейс | Казахский и английский запланированы |
| TalkBack, крупные элементы, системный масштаб | Готов | — | Flutter Semantics и Android | Есть автоматизированные проверки. Приёмка с пользователями впереди |
| Светлая и тёмная темы, размер текста, деморежим и сброс | Готов | — | SharedPreferences | Работает локально |
| Подключение, отключение, повтор попытки | Готов | Два демоустройства, одно выдаёт ошибку | BLE и Wi-Fi ожидаются | Демонстрация |
| Обнаружение и состояние камеры и ToF | Готов | Семь типов препятствий, ручное переключение | Камера, ToF, ML и слияние ожидаются | Демонстрация |
| Профили и параметры обнаружения | Готов | Демосценарий с заданными препятствиями | SharedPreferences, применение к устройству ожидается | Сохранение работает локально |
| Избранные адреса, тестовый маршрут и текстовые шаги | Готов | Фиксированный сценарий для введённого адреса | 2GIS и GPS ожидаются | Демонстрация |
| Голосовой ввод адреса | Кнопка с объяснением | — | Ожидается | Запланирован |
| Громкость, скорость и язык предупреждений | Готов | Параметры передаются аудиорепозиторию | SharedPreferences, звуковой вывод ожидается | Настройки сохраняются |
| Тест и повтор голосового предупреждения | Готов | Текстовый результат аудиокоманды | MAX98357A и служба Pi ожидаются | Демонстрация без звука |
| Журнал, фильтрация и очистка | Готов | Предупреждения и события подключения хранятся в памяти | Реальный поток и долговременное хранение ожидаются | Работает за сеанс |
| Системные уведомления | Переключатель и описание | — | SharedPreferences, каналы Android ожидаются | Сохраняется только настройка |
| Справка, ограничения и версия | Готов | — | — | Работает локально |

Демонстрационные устройства, маршруты и препятствия появляются в явно включённом деморежиме. Обнаружение и маршрут запускаются отдельным действием. При выключении деморежима активные сценарии прекращаются. Ранее записанные предупреждения остаются в памяти до очистки или перезапуска и сохраняют пометку источника.

Голосовые предупреждения SmartVision проходят через отдельный аудиорепозиторий. TalkBack продолжает озвучивать интерфейс независимо от настройки голоса SmartVision.

Аппаратные зависимости, критерии интеграции и приоритеты описаны в [плане дальнейшей реализации](FUTURE_IMPLEMENTATION.md).

## Файлы

### Добавлены

- `docs/FUTURE_IMPLEMENTATION.md`
- `docs/IMPLEMENTATION_STATUS.md`
- `mobile/l10n.yaml`
- `mobile/lib/app/localization/app_ru.arb`
- `mobile/lib/app/localization/localization.dart`
- `mobile/lib/app/router/app_router.dart`
- `mobile/lib/core/accessibility/reading_text_scaler.dart`
- `mobile/lib/core/accessibility/warning_rate_limit.dart`
- `mobile/lib/core/widgets/accessible_widgets.dart`
- `mobile/lib/core/widgets/demo_access.dart`
- `mobile/lib/core/widgets/preference_slider.dart`
- `mobile/lib/core/widgets/warning_tile.dart`
- `mobile/lib/data/mock/mock_repositories.dart`
- `mobile/lib/data/models/preferences.dart`
- `mobile/lib/data/models/smart_vision_models.dart`
- `mobile/lib/data/repositories/dependencies.dart`
- `mobile/lib/data/repositories/local_preferences_repository.dart`
- `mobile/lib/data/repositories/repositories.dart`
- `mobile/lib/features/detection/application/detection_controller.dart`
- `mobile/lib/features/detection/presentation/detection_actions.dart`
- `mobile/lib/features/detection/presentation/detection_screen.dart`
- `mobile/lib/features/detection_settings/presentation/detection_settings_screen.dart`
- `mobile/lib/features/device/application/device_controller.dart`
- `mobile/lib/features/device/presentation/device_screen.dart`
- `mobile/lib/features/help/presentation/help_screen.dart`
- `mobile/lib/features/history/application/history_controller.dart`
- `mobile/lib/features/history/presentation/history_screen.dart`
- `mobile/lib/features/navigation/application/navigation_controller.dart`
- `mobile/lib/features/navigation/presentation/navigation_screen.dart`
- `mobile/lib/features/settings/application/preferences_controller.dart`
- `mobile/lib/features/settings/presentation/preferences_feedback.dart`
- `mobile/lib/features/settings/presentation/settings_screen.dart`
- `mobile/lib/features/voice/application/voice_controller.dart`
- `mobile/lib/features/voice/presentation/voice_screen.dart`
- `mobile/test/detection_and_preferences_test.dart`

### Изменены

- `mobile/.gitignore`
- `mobile/README.md`
- `mobile/android/app/src/main/AndroidManifest.xml`
- `mobile/android/gradle.properties`
- `mobile/lib/app/smart_vision_app.dart`
- `mobile/lib/core/constants/app_constants.dart`
- `mobile/lib/core/theme/app_theme.dart`
- `mobile/lib/features/home/presentation/home_screen.dart`
- `mobile/lib/main.dart`
- `mobile/pubspec.lock`
- `mobile/pubspec.yaml`
- `mobile/test/widget_test.dart`

## Проверки до редизайна

- `flutter pub get`, `dart format .` и `flutter analyze` выполнены успешно.
- `flutter test` прошёл 13 тестов. Среди них переходы между девятью экранами, сохранение настроек, ошибки, запуск и остановка демообнаружения, семантика и доступность контролов при системном масштабе текста 200% и настройке приложения «Очень крупный».
- Отладочный APK собран и запущен на Pixel 7. На эмуляторе проверены переход с главной к экрану обнаружения, запуск TalkBack и наличие основных кнопок в дереве доступности Android.
- Ручное прослушивание озвучивания и проверка сценариев с пользователями TalkBack остаются открытыми.

## Редизайн интерфейса

- Основные разделы «Главная», «Навигация», «Устройство» и «Настройки». Обнаружение, диагностика, журнал и справка открываются из разделов по смыслу.
- Добавлены экран загрузки, короткое знакомство при первом запуске, выбор светлой, тёмной или системной темы, адреса «Дом» и «Работа» и события подключения в журнале.
- Подключение к оборудованию, GPS, 2GIS, речевой ввод и озвучивание маршрута ожидают соответствующих интеграций. Диагностика помечает данные деморежима и показывает, для каких компонентов показания недоступны.

### Проверки редизайна

- Выполнены `dart format .`, `flutter analyze` и `flutter test`. Статический анализ без замечаний, прошли все 15 тестов.
- Проверены переходы между разделами, демосценарии, сохранение темы и настроек, журнал, основные пары цветов и элементы управления при 200% масштаба.
- На Pixel 7 запущен отладочный APK. Проверены светлая и тёмная темы, навигация, доступность меню «Разделы» при увеличении системного шрифта и активация TalkBack.

### Ручная проверка TalkBack

На Android с включённым TalkBack проверить обход каждого раздела и вторичных экранов смахиваниями, объявление выбранной вкладки и названия экрана, возврат фокуса после диалогов и кнопки «Назад». Проверить озвучивание ошибок связи, статусов запуска и остановки помощи, адреса перед подтверждением маршрута и статусов диагностики. Повторить основные сценарии с крупным системным шрифтом и тёмной темой. Разборчивость озвучивания и проверка с пользователями требуют отдельной ручной сессии.

### Файлы редизайна

- `docs/IMPLEMENTATION_STATUS.md`
- `mobile/android/app/src/main/AndroidManifest.xml`
- `mobile/android/app/src/main/res/drawable/smartvision_icon.xml`
- `mobile/lib/app/localization/app_ru.arb`
- `mobile/lib/app/localization/localization.dart`
- `mobile/lib/app/router/app_router.dart`
- `mobile/lib/app/router/main_shell.dart`
- `mobile/lib/app/smart_vision_app.dart`
- `mobile/lib/app/welcome_screen.dart`
- `mobile/lib/core/theme/app_theme.dart`
- `mobile/lib/core/widgets/accessible_widgets.dart`
- `mobile/lib/core/widgets/demo_access.dart`
- `mobile/lib/core/widgets/surface_widgets.dart`
- `mobile/lib/core/widgets/warning_tile.dart`
- `mobile/lib/data/models/preferences.dart`
- `mobile/lib/features/detection/presentation/detection_actions.dart`
- `mobile/lib/features/detection/presentation/detection_screen.dart`
- `mobile/lib/features/detection_settings/presentation/detection_settings_screen.dart`
- `mobile/lib/features/device/application/device_controller.dart`
- `mobile/lib/features/device/presentation/device_health.dart`
- `mobile/lib/features/device/presentation/device_screen.dart`
- `mobile/lib/features/device/presentation/diagnostics_screen.dart`
- `mobile/lib/features/help/presentation/help_screen.dart`
- `mobile/lib/features/history/application/device_events_controller.dart`
- `mobile/lib/features/history/presentation/history_screen.dart`
- `mobile/lib/features/home/presentation/home_screen.dart`
- `mobile/lib/features/navigation/presentation/favorite_places_dialog.dart`
- `mobile/lib/features/navigation/presentation/navigation_screen.dart`
- `mobile/lib/features/settings/presentation/settings_screen.dart`
- `mobile/lib/features/voice/presentation/voice_screen.dart`
- `mobile/README.md`
- `mobile/test/widget_test.dart`

## Навигация и дизайн по референсу

- Четыре вкладки Material 3 работают через отдельные стеки StatefulShellRoute. Вкладки сохраняют состояние при переключении, включая открытый дочерний экран. Высота панели учитывает перенос длинных подписей при крупном тексте.
- Главная объединяет статус обнаружения, компактную пометку деморежима, одно основное действие и сведения о связи. Заряд на главной появляется по измерению физического устройства.
- Телеметрия поступает из необязательного DeviceTelemetryRepository. Переключение на деморежим, отсутствие устройства или недоступное измерение исключают показ заряда. Демоисточники помечены в интерфейсе.
- Фокус и озвучивание диалогов, смены вкладок, запуска и остановки обнаружения и статуса подключения требуют ручной проверки TalkBack со звуком.

### Проверки обновления

- `dart format .` и `flutter analyze` выполнены успешно. Прошли все 17 тестов.
- Тесты подтверждают сохранение открытых экранов и введённого адреса при смене вкладок, показ заряда по телеметрии и доступность элементов при системном масштабе 200%. Для основных пар цветов проверен контраст не менее 4,5 к 1.
- На Pixel 7 проверены обе темы и четыре вкладки в диагностике при масштабе 200%. TalkBack активирован. Android показывает метки вкладок «Навигация» и «Устройство» в дереве доступности.

### Файлы обновления

| Область | Файлы |
|---|---|
| Навигация и локализация | `app/router/{app_router,main_shell}.dart`, `app/localization/{app_ru.arb,localization.dart}` |
| Брендинг и компоненты | `app/welcome_screen.dart`, `core/theme/app_theme.dart`, `core/widgets/{accessible_widgets,feature_panel,surface_widgets}.dart`, `android/app/src/main/res/drawable/smartvision_icon.xml` |
| Экраны | `features/{home,navigation,settings,voice,detection}/presentation/*_screen.dart`, `features/device/presentation/{device_screen,device_health,diagnostics_screen}.dart` |
| Телеметрия | `features/device/application/device_telemetry.dart`, `data/models/smart_vision_models.dart`, `data/repositories/{dependencies,repositories}.dart` |
| Тесты и документация | `test/widget_test.dart`, `mobile/README.md`, `docs/{FUTURE_IMPLEMENTATION,IMPLEMENTATION_STATUS}.md` |
