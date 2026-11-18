
# SmartVision — Sequence Diagram

## 1. Обнаружение препятствия с помощью камеры и ML

```mermaid
sequenceDiagram
    autonumber

    participant Camera as Camera
    participant Pi as Raspberry Pi
    participant App as Flutter App
    participant ML as ML Model
    participant ToF as ToF Sensor
    participant Haptic as Vibration Motors
    participant Audio as Audio System

    Camera->>Pi: Capture frame
    Pi->>App: Send JPEG frame via Wi-Fi
    App->>ML: Process image
    ML-->>App: Detection result
    App->>Pi: Send ML event

    ToF->>Pi: Distance measurement

    Pi->>Pi: Analyze ML and ToF events
    Pi->>Pi: Determine warning priority

    alt Obstacle detected
        Pi->>Haptic: Activate selected motor
        Pi->>Audio: Play warning
    else No obstacle detected
        Pi->>Pi: Continue monitoring
    end
```

## 2. Потеря соединения со смартфоном

```mermaid
sequenceDiagram
    autonumber

    participant Pi as Raspberry Pi
    participant App as Flutter App
    participant ToF as ToF Sensor
    participant Haptic as Vibration Motors
    participant Audio as Audio System

    Pi->>App: Send frame
    Note over Pi,App: Connection lost

    App--xPi: No response

    Pi->>ToF: Read sensor data
    ToF-->>Pi: Distance measurement

    Pi->>Pi: Analyze local sensor data

    alt Obstacle detected
        Pi->>Haptic: Activate motor
        Pi->>Audio: Play local warning
    else No obstacle detected
        Pi->>Pi: Continue monitoring
    end
```

## 3. Голосовая навигация

```mermaid
sequenceDiagram
    autonumber

    participant App as Flutter App
    participant Navigation as Navigation Module
    participant Pi as Raspberry Pi
    participant Audio as Audio System

    App->>Navigation: Request route instruction
    Navigation->>Navigation: Calculate next instruction
    Navigation-->>App: Voice instruction
    App->>Pi: Send speech request
    Pi->>Audio: Play instruction
    Audio-->>Pi: Playback completed
```

## 4. Приоритет голосовых сообщений

```mermaid
sequenceDiagram
    autonumber

    participant App as Flutter App
    participant Pi as Raspberry Pi
    participant Audio as Audio System
    participant ToF as ToF Sensor

    App->>Pi: Navigation instruction
    Pi->>Audio: Play navigation instruction

    ToF->>Pi: Critical obstacle detected
    Pi->>Audio: Interrupt navigation
    Pi->>Audio: Play critical warning

    Audio-->>Pi: Warning completed
    Pi->>Audio: Resume navigation if still relevant
```
