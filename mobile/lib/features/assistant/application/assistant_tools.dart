import '../../../data/models/preferences.dart';
import '../domain/tool_models.dart';
import 'tool_registry.dart';

ToolRegistry createAssistantToolRegistry({
  Map<String, ToolBinding> mobileBindings = const {},
}) => ToolRegistry(
  [
    ToolDefinition(
      name: 'get_device_status',
      description: 'Read connection and sensor status for the wearable.',
    ),
    ToolDefinition(
      name: 'get_battery_level',
      description: 'Read the measured battery percentage of the wearable.',
    ),
    ToolDefinition(
      name: 'connect_device',
      description: 'Connect to a previously discovered SmartVision wearable.',
      parameters: {'device_id': ToolArgument.text()},
      requiresConfirmation: true,
    ),
    ToolDefinition(
      name: 'disconnect_device',
      description: 'Disconnect the currently connected SmartVision wearable.',
      requiresConfirmation: true,
    ),
    ToolDefinition(
      name: 'describe_environment',
      description: 'Describe the current surroundings using available sensors.',
    ),
    ToolDefinition(
      name: 'detect_obstacles',
      description: 'Read current obstacle observations from the wearable.',
    ),
    ToolDefinition(
      name: 'identify_objects',
      description: 'Identify objects in the current camera view.',
    ),
    ToolDefinition(
      name: 'read_visible_text',
      description: 'Read text in the current camera view.',
    ),
    ToolDefinition(
      name: 'get_current_location',
      description: 'Read the phone location with the user’s permission.',
      requiresConfirmation: true,
    ),
    ToolDefinition(
      name: 'search_places',
      description: 'Find places matching a search query.',
      parameters: {'query': ToolArgument.text()},
      target: ToolTarget.backend,
    ),
    ToolDefinition(
      name: 'start_navigation',
      description: 'Start guidance to a destination.',
      parameters: {'destination': ToolArgument.text()},
      requiresConfirmation: true,
    ),
    ToolDefinition(
      name: 'stop_navigation',
      description: 'Stop the active guidance session.',
    ),
    ToolDefinition(
      name: 'navigate_home',
      description: 'Start guidance to the user’s saved home address.',
      requiresConfirmation: true,
    ),
    ToolDefinition(
      name: 'adjust_volume',
      description: 'Set the assistant speech volume as a percentage.',
      parameters: {
        'percent': const ToolArgument.integer(
          minimum: 0,
          maximum: PreferenceLimits.volumeMax,
          multipleOf: PreferenceLimits.percentStep,
        ),
      },
    ),
    ToolDefinition(
      name: 'adjust_speech_rate',
      description: 'Set the assistant speech rate, where 100 is normal speed.',
      parameters: {
        'percent': const ToolArgument.integer(
          minimum: PreferenceLimits.speedMin,
          maximum: PreferenceLimits.speedMax,
          multipleOf: PreferenceLimits.percentStep,
        ),
      },
    ),
    ToolDefinition(
      name: 'open_screen',
      description: 'Open a supported SmartVision screen.',
      parameters: {
        'screen': ToolArgument.text(
          choices: [
            'home',
            'detection',
            'navigation',
            'device',
            'diagnostics',
            'settings',
            'voice',
            'history',
            'help',
          ],
        ),
      },
    ),
    ToolDefinition(
      name: 'get_current_datetime',
      description: 'Read the local date, time and UTC offset from the phone.',
    ),
    ToolDefinition(
      name: 'web_search',
      description: 'Find current information on the web.',
      parameters: {'query': ToolArgument.text()},
      target: ToolTarget.backend,
    ),
  ],
  mobileBindings: {
    'get_current_datetime': ToolBinding((_, _) {
      final now = DateTime.now();
      return ToolResult.success({
        'local_datetime': now.toIso8601String(),
        'utc_offset_minutes': now.timeZoneOffset.inMinutes,
      });
    }),
    ...mobileBindings,
  },
);
