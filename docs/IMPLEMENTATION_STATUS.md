# Состояние реализации SmartVision

| Функция | UI | Mock | Реальная интеграция | Статус |
|---|---|---|---|---|
| Запуск и переходы между девятью экранами | Готов | — | — | Работает локально |
| Русский язык и инфраструктура ARB | Готов | — | Русский интерфейс | Казахский и английский запланированы |
| TalkBack, крупные элементы, системный масштаб | Готов | — | Flutter Semantics и Android | Есть автоматизированные проверки. Приёмка с пользователями впереди |
| Тема, размер текста, выбор деморежима, сброс | Готов | — | SharedPreferences | Работает локально |
| Подключение, отключение, повтор попытки | Готов | Два демоустройства, одно выдаёт ошибку | BLE и Wi-Fi ожидаются | Демонстрация |
| Обнаружение и состояние камеры и ToF | Готов | Семь типов препятствий, ручное переключение | Камера, ToF, ML и слияние ожидаются | Демонстрация |
| Профили и параметры обнаружения | Готов | Демосценарий с заданными препятствиями | SharedPreferences, применение к устройству ожидается | Сохранение работает локально |
| Пешеходный маршрут и текстовые шаги | Готов | Фиксированный сценарий для введённого адреса | 2GIS и GPS ожидаются | Демонстрация |
| Голосовой ввод адреса | Кнопка с объяснением | — | Ожидается | Запланирован |
| Громкость, скорость и язык предупреждений | Готов | Параметры передаются аудиорепозиторию | SharedPreferences, звуковой вывод ожидается | Настройки сохраняются |
| Тест и повтор голосового предупреждения | Готов | Текстовый результат аудиокоманды | MAX98357A и служба Pi ожидаются | Демонстрация без звука |
| История, фильтрация и очистка | Готов | До 50 тестовых событий в памяти | Реальный поток и долговременное хранение ожидаются | Работает за сессию |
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

## Проверки

- `flutter pub get`, `dart format .` и `flutter analyze` выполнены успешно.
- `flutter test` прошёл 13 тестов. Среди них переходы между девятью экранами, сохранение настроек, ошибки, запуск и остановка демообнаружения, семантика и доступность контролов при системном масштабе текста 200% и настройке приложения «Очень крупный».
- Отладочный APK собран и запущен на Pixel 7. На эмуляторе проверены переход с главной к экрану обнаружения, запуск TalkBack и наличие основных кнопок в дереве доступности Android.
- Ручное прослушивание озвучивания и проверка сценариев с пользователями TalkBack остаются открытыми.
