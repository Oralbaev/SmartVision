# SmartVision AI agent roadmap

## Embedded assistant

The current primary prototype runs in [device/](../device/README.md). On Windows it combines local Faster Whisper recognition and Piper synthesis with the Gemini Developer API, bounded context, and a Python tool registry. It supports Enter and local wake activation. Gemini 3.1 Flash-Lite uses native function calling by default and Codex CLI remains selectable. Speech defaults to local Whisper, with separately consented Gemini batch and experimental Live transcription. v0.6 adds three-language Piper output, persisted voice preferences, optional Gemini TTS and native Piper chunk playback. Terminal modes share runtime status, tool outcomes, and metrics. The [embedded assistant design](embedded_ai_agent.md) covers tool validation, unavailable wearable functions, and migration to a production provider.

Next, validate desktop voice interaction with controlled live human speech in Russian, Kazakh and English, compare Piper samples with human listeners, and measure echo cancellation with physical devices during simultaneous speech. Gather same-speaker wake positives and near negatives before training a compact ONNX detector. Then measure the pipeline on the Raspberry Pi Zero 2 W, choose deployable speech and model components, and connect physical telemetry and sensor adapters. Define production credential storage and consent before sending assistive-device data to a remote provider. Keep critical obstacle warnings independent of assistant processing and connectivity.

## Mobile assistant foundation

The Flutter assistant foundation lives in [mobile/lib/features/assistant](../mobile/lib/features/assistant). It follows the app's feature-based structure and uses Riverpod for state and dependency injection. The existing GoRouter shell, voice settings screens, and warning delivery are independent of this feature.

| Component | Responsibility |
| --- | --- |
| AiAgentService and AgentOrchestrator | Run a text turn, relay mobile tool requests to the executor, and resume the backend turn. |
| AiProvider | Offer a transport-independent mobile API for starting a turn and resuming it with a correlated tool result. The default implementation reports that the backend is unavailable. |
| ConversationManager | Keep one active in-memory session. Commit user and assistant messages together after a completed turn. Starting a new session creates a fresh ID and transcript. |
| ToolRegistry and ToolExecutor | Own the mobile allowlist, generate JSON Schemas, validate typed arguments, check current availability, request confirmation when required, and return structured results. |
| SpeechRecognitionService and TextToSpeechService | Define asynchronous ports for a single utterance and a single playback operation. The default implementations report unavailable. |
| AssistantController and AssistantState | Expose session snapshots, turn progress, pending confirmation, errors, and cancellation through the Riverpod assistantProvider. Listening and speaking are reserved for the future voice flow. |

AgentCancellation provides a cooperative cancellation signal for providers, voice adapters, and tool handlers. The controller serializes text turns, releases pending confirmation on cancellation, and guards state updates from obsolete operations. Calls that already changed device or app state can have lasting effects even if the turn is cancelled or the backend fails.

## Existing integration points

| Area | Reuse in the assistant |
| --- | --- |
| Device connection | DeviceController owns discovery, connection, and UI state. Reuse its connection lifecycle and resolve device IDs against discovered devices. DeviceRepository is backed by a demo integration today. |
| Device telemetry | DeviceTelemetryRepository.observe and deviceTelemetryProvider provide the path for physical-device readings. Use measuredBatteryPercent and return unavailable for absent or stale telemetry. |
| Detection and warnings | DetectionController receives DetectionRepository updates and forwards warnings to history and VoiceController.deliver. Future agent tools may consume current observations. Keep ToF warning generation on the Pi and keep warning delivery independent of model responses, consent prompts, and assistant playback. |
| Navigation and saved places | NavigationController runs the current demo route. PreferencesController persists home and work addresses with SharedPreferences. Real place search, location, and route guidance still need integrations. |
| Voice settings | VoiceController and AudioRepository handle warning playback and previews. The tool schemas reuse PreferenceLimits for percentage ranges. Add assistant-specific playback preferences so assistant volume changes leave warning audio independent. |
| App routes and accessibility | routerProvider and AppRoute own GoRouter paths. Map open_screen's allowed IDs to those paths in a future adapter. Reuse the app's localization and accessible widgets, and verify the assistant with TalkBack. |

The app selects demo or physical integrations in [dependencies.dart](../mobile/lib/data/repositories/dependencies.dart). hardwareIntegrationsProvider currently returns null. Keep demo fixtures out of live tool results. See [accessibility requirements](accessibility.md) and the [device protocol](../protocol/README.md).

## Planned mobile native function calling

1. The controller submits a user message with its locale and the session's committed messages. The mobile orchestrator sends that request and the schemas for currently available mobile tools through AiProvider.startTurn.
2. The backend authenticates the app, selects provider capabilities, and runs native function calling. It executes backend-owned search tools and returns either a final reply or a single mobile ToolCall with an opaque continuation token.
3. The phone checks the call ID, tool name, argument schema, and live availability. For tools marked for confirmation, the controller exposes the exact pending call for an accessible decision. After approval, the executor checks availability again and invokes the bound handler with typed arguments.
4. AiProvider.resumeTurn sends the continuation token, call ID, and structured result. The backend connects the result to the original native call, continues the same turn, and returns the next mobile call or the final response.
5. The controller commits the completed turn and exposes the reply. A future voice adapter can read that reply aloud, with critical warnings retaining priority.

The backend owns model credentials, prompts, native tool payloads, turn state, authorization, and web or place provider calls. The mobile app owns interaction, OS permissions, and execution of approved feature actions that need local access. AI API keys belong exclusively in server-side secret storage. Bind continuation tokens to the authenticated session and call, and make side-effecting calls idempotent before enabling retries.

The catalog is in [assistant_tools.dart](../mobile/lib/features/assistant/application/assistant_tools.dart). Only the phone clock is bound. The approved injection point for device, location, navigation, settings, or screen adapters is assistantToolRegistryProvider, using createAssistantToolRegistry with mobileBindings. The executor returns an explicit unavailable result for recognized tools without a ready mobile integration and rejects malformed arguments. search_places and web_search belong to the backend.

## Optional companion-app integration

1. Define the authenticated backend API and its wire format, including cancellation, timeouts, continuation expiry, call IDs, capability schemas, and typed errors. Add an HTTPS client adapter behind AiProvider. Exercise a text-only turn and a phone-clock call with a test backend.
2. Connect the existing mobile feature services as they become real. Add BLE and telemetry first for device functions, then location permissions, 2GIS place search and routing, and live sensor, ML, and OCR inputs. Validate permissions and data freshness for each action.
3. Add the accessible assistant screen with text input, transcript, cancel and retry controls, and a localized confirmation dialog. Test focus, announcements, and stale prompts with TalkBack.
4. Select platform speech recognition and TTS adapters, microphone permission handling, and an audio focus mechanism. Connect the listening and speaking phases after verifying interruption by critical alerts and avoiding duplicate TalkBack and assistant speech.
5. Add context limits, persistence and retention rules if needed, and end-to-end tests for offline behavior, timeouts, duplicate delivery, and cancellation during side effects.

Future dependencies are an authenticated HTTPS client and backend service, a server-side LLM SDK with native function calling, server-side web and place search APIs, and mobile platform adapters for BLE, GPS, speech recognition, and TTS. Camera and ML/OCR tools depend on real sensor integrations. The foundation adds no packages.

## Mobile foundation limits

- Sessions are in memory and context grows until a new session starts. History truncation, storage, and account synchronization are future work.
- The API has no transport or wire encoding yet. The mobile loop is sequential and limited to eight calls per turn. Duplicate call IDs are rejected within a turn. Production timeouts and replay protection need the backend contract.
- Argument schemas cover required strings and bounded integers. Tool implementations also need to verify device ownership, permissions, and freshness at execution time.
- Cooperative cancellation requires adapters to abort I/O and settle their futures. Device-dependent tools, backend dialogue, and voice are unavailable in the default configuration. The text controller has no screen entry point yet.
