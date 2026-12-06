# SmartVision embedded assistant

The Python project in [device](../device/README.md) runs the Windows voice prototype. Its interfaces separate local audio, speech recognition, synthesis, model decisions, Python tool execution, and the runtime state machine. The Flutter assistant foundation remains available for future companion-app integration.

## Voice turn

```mermaid
sequenceDiagram
    actor User
    participant Runtime
    participant Speech as Local audio and speech
    participant Agent
    participant Provider as Gemini or Codex
    participant Tools as Python tools
    User->>Runtime: Enter or local wake phrase
    Runtime->>Speech: Segment persistent microphone input and transcribe
    Speech-->>Runtime: Text and detected language
    opt Standalone wake phrase
        Runtime-->>User: 120 ms activation tone
        User->>Runtime: Command
        Runtime->>Speech: Segment buffered command and transcribe
        Speech-->>Runtime: Command and detected language
    end
    Runtime->>Agent: Transcript and speech languages
    Agent->>Provider: Instructions, bounded history, tool schemas
    alt Conversation turn
        Provider-->>Agent: Final answer or clarification
    else Tool turn
        Provider-->>Agent: Native Gemini function calls or Codex structured JSON
        Agent->>Tools: Validate and execute
        Tools-->>Agent: Results with call IDs
        alt One successful tool with a complete deterministic answer
            Agent->>Agent: Render the validated result locally
        else Dependent or non-template request
            Agent->>Provider: Results and current context
            Provider-->>Agent: Final answer, clarification, or next tool batch
        end
    end
    Agent-->>Runtime: Text and language
    Runtime->>Speech: Synthesize and play
    Speech-->>User: Spoken reply
```

SoundDevice owns a single PortAudio input stream for the voice runtime. WASAPI open, start, abort and close stay on the owning event-loop thread. The callback copies frames and ADC timestamps into a bounded 12 s ring. Segmentation runs off the callback, preserves 900 ms of pre-roll, and resamples a selected mono channel to 16 kHz for Faster Whisper. A stalled stream is closed and reopened for the next listening window. The device keeps continuous microphone data in memory. See [validation and measurements](../device/README.md#performance).

The 120 ms wake cue uses a fixed tone frequency. The ring tags frames captured around the cue, and segmentation subtracts that narrow frequency band so speech can be captured through the cue. Full Piper playback and other output gate the input through a configurable cooldown to prevent self-activation. An optional synthesized “Слушаю” uses the same playback gate. A combined wake phrase and short command use the same capture and decode. The default wake clip is capped at seven seconds. A command ending at a capture cap is treated as incomplete and cannot reach the tool registry. The primary decoder remains multilingual Whisper small with CPU INT8, beam 5 and four threads. A vocabulary hint is configurable and limited to short wake candidates.

Adaptive RMS handles speech onset and silence by default. A lightweight streaming Silero adapter uses the bundled Faster Whisper ONNX model and falls back to RMS if it cannot run. The default timeout is 420 ms after wake speech. Command endpoints adapt from 480 ms for very short speech through 620 ms to 850 ms for a long utterance. The follow-up window is 12 s by default. On inactivity, wake detection resumes quietly and context remains available. Escape cancels recognition, a pending request, or playback. Say “Закончи разговор” or type `/end` to leave follow-up. A confirmed timer or settings change may remain effective if the turn is cancelled after execution. Timer announcements share the voice output gate.

### Speech recognizers and terminal events

A replaceable batch speech recognizer returns final text and provider metadata. The streaming contract accepts ordered audio blocks and a separate interim-text callback. Voice mode uses local Whisper for wake and combined utterances. A cloud-selected command may use inline verbatim Gemini Transcribe or a per-utterance Gemini Live session. The capture worker feeds Live only after local VAD confirms speech in an authorized active window. A bounded queue and an incremental PCM converter preserve pre-roll and ordering. Playback remains gated. The registry receives a recognized request only after local capture completes and the speech provider has delivered a final transcript. The wake recognizer can be selected independently. Use the tagged dataset workflow to collect positives and near negatives before training a local keyword detector. [Gemini Transcribe](https://aistudio.google.com/docs/transcribe) · [Gemini Live Transcribe](https://aistudio.google.com/docs/live-api/live-transcribe)

The terminal consumes runtime state, final user/assistant messages, interim text, measured RMS, tool outcomes, and structured performance data. Rich has a single live status region and a persistent transcript display in terminal scrollback. Plain, verbose, JSON and headless output use the same runtime events. The microphone callback performs capture only. The segmentation worker samples scalar RMS at up to 8 Hz for the meter.

## Multilingual synthesis and preferences

The v0.6 runtime passes validated replies to a speech-output router. It keeps the original transcript and structured tool data and normalizes only the text sent to TTS. Piper voices cover Russian, Kazakh, and English. Voice sessions load on demand and use a bounded cache. System events, deterministic tool outcomes, numbers and recognized negation stay on the local route. Explicitly authorized Gemini TTS uses a separate asynchronous client and falls back to local output on failure. Opt-in Piper playback consumes native chunks through a bounded queue and removes pending audio when cancelled. The common half-duplex gate covers both playback paths. Timer notifications and responses share the same serial runtime. AEC needs a clock-aligned speaker reference and physical double-talk validation. [Measurements and controls](../device/README.md#v06-multilingual-voice-and-conversation)

Language mode, voice, volume, speaking rate and response style are stored in a versioned local JSON file. Registry tools update these preferences explicitly. Provider choice, microphone consent, cloud TTS consent and API credentials remain under local configuration. The 20-second Gemini interaction deadline includes model rounds and tool execution, inside which the per-request 15-second limit and budgeted transient retry apply.

## Model and tools

`LlmProvider.decide` takes instructions, current user text, recent exchanges, available tools, and results from this turn. The default bounds are eight exchanges and an 8,000-byte history selection budget. Historic capabilities results become tool IDs and no-argument schemas serialize as `null`. The provider contract accepts a final reply, a clarification, or a batch of tool calls. The registry advertises the available tools, validates arguments, rejects unknown tools and duplicates, and returns structured outcomes. When a single successful tool answers the request, the model can choose `{result}` and SmartVision renders the actual value in Russian, English or Kazakh. Dependent requests and results needing explanation can use another model round. General conversation and natural-language interpretation remain model-driven. An in-memory journal records actual tool outcomes under a unique interaction ID. Canonical argument signatures and call IDs prevent duplicate writes within that interaction. If the final model request fails after deterministic results exist, the agent reports those results locally and indicates an incomplete reply. A later explicit interaction can intentionally repeat the same command.

Gemini is the v0.4 default. The adapter uses the asynchronous Google Gen AI SDK with the Gemini Developer API, reuses one client, and runs TLS setup away from the event loop. It sends stateless content requests built from the agent's in-memory history. Only the current tool turn holds native response metadata. On continuation the adapter resends the original model content, including thought signatures and function-call metadata, followed by the validated local result with the same native call ID. The agent owns the conversation history, turn limits, cancellation, duplicate-call checks, and tool execution.

The Gemini catalog maps the Python argument schemas to native function declarations. Two Gemini-only arguments select the reply language and tell the agent whether one standard local reply fully answers the request. The adapter removes those arguments before validation. With one suitable tool, the registry renders the actual result after execution. Automatic SDK execution and provider-hosted tools are disabled. For service limits, transport errors, and fallback configuration see the [device README](../device/README.md).

The Gemini LLM receives typed or recognized text, bounded history, and local tool results. Audio stays local by default. The separately gated Gemini STT configuration can transmit authorized audio after local speech onset. The free-tier API has project limits and its data terms permit product improvement and human review. A deployed assistive device needs a separate privacy and retention decision. [Gemini API terms](https://ai.google.dev/gemini-api/terms) · [Google Gen AI SDK](https://googleapis.github.io/python-genai/)

The current catalog includes the clock, arithmetic, timer creation/list/cancellation, app volume and speech-rate settings, exact repeat, stop playback, and live status and capabilities. Audio settings and playback controls are advertised in voice sessions. Local commands and timer announcements remain available during provider outages.

### Codex App Server evaluation

Codex CLI 0.172.0 completed `initialize` and `account/read` with the existing managed ChatGPT sign-in in 2.37 s. The probe read account type only and created no conversation thread. The official App Server protocol supports managed ChatGPT authentication, ephemeral threads, structured per-turn output schemas, read-only permissions, and client tool results. The local executable rejected both `codex app-server --ignore-user-config --help` and `codex app-server --ignore-rules --help`. The equivalent exec flags isolate the assistant from the developer account’s local config and execution rules. Equivalent supported App Server isolation for this account was not established. The optional Codex adapter uses ephemeral `codex exec`. The App Server probe was limited to account metadata. A successful handshake or supported schema alone would not measure model speed or establish equivalent isolation. [App Server protocol](https://developers.openai.com/codex/app-server) · [CLI reference](https://developers.openai.com/codex/cli/reference)

The adapter launches the native CLI asynchronously in a fresh temporary directory with a read-only sandbox, no approval requests, ignored user config and execution rules, ephemeral history, and disabled discovery of host tooling. Enterprise requirements still apply. When the full response schema and completed-turn boundary are validated, the reply is available while the subprocess finishes and is reaped. The next request waits when cleanup is still running. Piper only receives complete, validated answers. In the measured remote calls, the first model event was already the full answer, so no incremental structured-audio benefit was verified.

### Dedicated wake-word evaluation

The runtime uses a replaceable `WakeDetector` with a Whisper implementation. An openWakeWord candidate can eventually report activation and its position in the shared audio, so the normal recognizer only decodes command audio. Upstream openWakeWord uses ONNX on Windows. Linux deployment depends on inference runtime and ARM wheel availability. The upstream example reports 15–20 stock models running in real time on one Raspberry Pi 3 core. That figure does not establish process memory or performance on a Pi Zero 2 W. The library is Apache-2.0 and the included wake classifiers use Creative Commons Attribution-NonCommercial-ShareAlike 4.0. Review the terms of any training data separately. Its supplied wake models and documented training are English-oriented. In an isolated Windows run, openWakeWord 0.6.0 with the stock Hey Jarvis ONNX model processed 60 s of replay in 4.48 CPU seconds, equivalent to 7.47% of one core at real time. Median 80 ms frame processing was 6.11 ms. Sampled peak process RSS was 180.3 MiB, 48 MiB above the post-import baseline. The synthesized English keyword scored 0.9987 and the Russian fixture stream peaked at 0.0005. This verifies the stock Windows inference path. A Russian SmartVision model and measurements on the eventual ARM target are still needed. [openWakeWord documentation and license](https://github.com/dscripka/openWakeWord) · [Custom model configuration](https://github.com/dscripka/openWakeWord/blob/main/examples/custom_model.yml)

For the future model, collect consented Russian and English examples of “Смарт Вижен” and “SmartVision” alone, in greetings, and before questions. Include similar phrases, other speech, room noise, activation cues and the assistant’s replies as negatives. Adapt the upstream custom training workflow to Russian-positive speech, use held-out speakers and microphones to measure missed activations and false activations per hour, and export ONNX. Compare wake, attached-command retention, CPU time and RSS on Windows and the intended ARM board before choosing an engine. A separate local Whisper base comparison was faster and used less memory, but it missed one of four positive wake examples. Whisper small stays active. [Local benchmark](../device/README.md#speech-segmentation-and-wake-recognition)

## Future device contracts

Each tool below will require a real adapter registered only when its transport and dependencies are ready. Use the measured timestamp and source for sensor data, filter stale readings, and return an unavailable or stale status when appropriate. Match the identifiers and unit conventions in the [device protocol](../protocol/README.md) and the existing mobile tool catalog where possible.

| Proposed tool | Dependency and result |
| --- | --- |
| describe_environment, detect_obstacles, identify_objects | Current wearable camera or ToF data. Return source, timestamp, and confidence where measured. |
| read_visible_text | Wearable frame and OCR adapter. Return recognized text and frame age. |
| get_distance | Calibrated ToF reading. Return measured distance and direction with units and timestamp. |
| get_device_status, get_battery_level | Physical device telemetry. Return measured connectivity, component health, or battery percentage. |
| get_current_location, search_places | Location service or companion GPS with permission and fresh coordinates, plus a place provider where needed. |
| start_navigation, stop_navigation, navigate_home, get_next_navigation_instruction | A real route session, live location, permissions, and user-approved saved destinations where applicable. |

Critical obstacle detection and warnings must run independently of the agent, speech recognition, the network, and model latency. The laptop implementation has no adapters for these tools.

## Provider and Raspberry Pi migration

Codex CLI is a personal development dependency. A local model adapter can implement the same bounded decision contract. The Gemini adapter already maps native function calls and correlated results into the existing registry and executor. A future OpenAI Responses API adapter can reuse that decision contract. Keep server credentials in a service or an appropriately secured gateway for a deployed wearable. On Raspberry Pi Zero 2 W, remeasure model loading, CPU and RAM, ongoing wake cost, energy usage, and available ARM builds. A smaller recognizer, a dedicated wake engine, a platform audio adapter, or a remote model gateway may be required.

For a future Realtime API deployment, map session and item events to the runtime, and route tool requests through the same local registry. Add cancellation and interruption mapping where the transport supports it. If adopting remote audio streaming, design a separate audio consent and data retention policy because the current prototype transmits recognized text only. [Realtime API guide](https://platform.openai.com/docs/guides/realtime)
