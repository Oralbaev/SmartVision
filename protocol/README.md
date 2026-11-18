
# SmartVision — Communication Protocol

## 1. Назначение

Протокол определяет формат обмена данными между Raspberry Pi и мобильным приложением SmartVision.

Основные задачи:
- Передача изображений.
- Передача результатов ML-распознавания.
- Управление устройством.
- Получение состояния устройства.
- Передача голосовых инструкций.
- Обработка ошибок и событий.

## 2. Каналы связи

| Канал | Назначение |
|---|---|
| Wi-Fi | Передача изображений и больших сообщений |
| BLE | Команды, настройки, статусы и телеметрия |

Для передачи изображений используется Wi-Fi.

Для управляющих сообщений первоначально предусматривается BLE. Конкретный транспорт и механизм доставки будут уточнены при реализации.

## 3. Общие правила сообщений

Все управляющие сообщения используют JSON.

Общие поля:

| Поле | Тип | Описание |
|---|---|---|
| message_id | string | Уникальный идентификатор сообщения |
| type | string | Тип сообщения |
| timestamp | number | Время создания сообщения |
| payload | object | Данные сообщения |

Пример:

```json
{
  "message_id": "a1b2c3",
  "type": "device_status",
  "timestamp": 1794942000,
  "payload": {
    "connected": true
  }
}
```

## 4. Типы сообщений

### 4.1 Image Frame

Передача изображения от Raspberry Pi на смартфон.

```json
{
  "type": "image_frame",
  "frame_id": "frame_001",
  "timestamp": 1794942000,
  "format": "jpeg",
  "width": 640,
  "height": 480
}
```

Само изображение передаётся отдельно от JSON через Wi-Fi.

### 4.2 Object Detection

Результат ML-распознавания от смартфона на Raspberry Pi.

```json
{
  "type": "object_detected",
  "event_id": "event_001",
  "timestamp": 1794942000,
  "payload": {
    "object": "stairs",
    "direction": "front",
    "confidence": 0.93
  }
}
```

### 4.3 Speech Request

Запрос на воспроизведение голосового сообщения.

```json
{
  "type": "speech_request",
  "message_id": "speech_001",
  "timestamp": 1794942000,
  "payload": {
    "priority": 2,
    "text": "Через пять метров поверните направо"
  }
}
```

### 4.4 Haptic Command

Команда управления вибромоторами.

```json
{
  "type": "haptic_command",
  "message_id": "haptic_001",
  "timestamp": 1794942000,
  "payload": {
    "motor": "left",
    "intensity": 70,
    "duration_ms": 500
  }
}
```

### 4.5 Device Status

Состояние устройства.

```json
{
  "type": "device_status",
  "message_id": "status_001",
  "timestamp": 1794942000,
  "payload": {
    "connected": true,
    "battery_level": 85,
    "mode": "extended",
    "tof_available": true,
    "camera_available": true
  }
}
```

### 4.6 Device Command

Команды управления устройством.

```json
{
  "type": "device_command",
  "message_id": "command_001",
  "timestamp": 1794942000,
  "payload": {
    "command": "set_mode",
    "value": "extended"
  }
}
```

## 5. Направления обмена

| Сообщение | Отправитель | Получатель |
|---|---|---|
| image_frame | Raspberry Pi | Mobile App |
| object_detected | Mobile App | Raspberry Pi |
| speech_request | Mobile App | Raspberry Pi |
| haptic_command | Mobile App | Raspberry Pi |
| device_status | Raspberry Pi | Mobile App |
| device_command | Mobile App | Raspberry Pi |

Примечание: Haptic Command в первой версии является внутренней командой Raspberry Pi. Мобильное приложение не должно напрямую управлять моторами. Таблица будет уточнена при окончательном согласовании протокола.

## 6. Приоритеты сообщений

| Приоритет | Значение | Назначение |
|---|---:|---|
| Critical | 3 | Непосредственная опасность |
| Warning | 2 | Потенциальная опасность |
| Navigation | 1 | Голосовая навигация |
| Information | 0 | Информационные сообщения |

## 7. Обработка ошибок

Предусмотреть следующие ситуации:

- Потеря соединения.
- Некорректный формат сообщения.
- Неизвестный тип сообщения.
- Устаревший результат ML.
- Недоступность камеры.
- Недоступность ToF.
- Ошибка воспроизведения аудио.

## 8. Версионирование

Протокол должен поддерживать версионирование.

При изменении структуры сообщений необходимо обновлять версию протокола и согласовывать изменения между мобильной и аппаратной частями.

Текущая версия: 1.0 (Draft).
