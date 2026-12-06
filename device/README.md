# SmartVision voice assistant v0.6

SmartVision is a Windows laptop prototype for the wearable assistant. Recognition and Piper synthesis run locally by default. Specialized cloud speech recognition is available with explicit consent. Gemini Developer API handles conversation and selects tools through native function calls. Codex CLI remains selectable with the developer's existing ChatGPT sign-in.

## Windows setup

Use PowerShell and Python 3.12 or 3.11. The setup script creates or reuses `.venv`, installs the voice and development dependencies, downloads the configured Whisper model and available Piper voices, and checks the audio devices. Pass `-SkipModels` if the models are already installed.

```powershell
Set-Location 'B:\KBTU\Diploma Project\device'
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\setup.ps1
```

If you already have a local `.env`, keep it. If you need a key, create one in Google AI Studio and set `GEMINI_API_KEY` in that local file. SmartVision reads process variables before `.env` and saved preferences. `.env` is ignored by Git. Put only placeholders in `.env.example`. [Gemini API key setup](https://ai.google.dev/gemini-api/docs/api-key)

| Setting | Default | Meaning |
| --- | --- | --- |
| `SMARTVISION_PROVIDER` | `gemini` | Selects `gemini`, `codex`, or `offline`. `LLM_PROVIDER` is an alias. |
| `GEMINI_API_KEY` | Empty | Local Google AI Studio key. `SMARTVISION_GEMINI_API_KEY` and `GOOGLE_API_KEY` are also accepted. |
| `SMARTVISION_GEMINI_MODEL` | `gemini-3.1-flash-lite` | Model identifier for the Gemini Developer API. |
| `SMARTVISION_GEMINI_THINKING_LEVEL` | `minimal` | Flash-Lite also supports `low`, `medium`, and `high`. Use `default` to let the chosen model select its setting. |
| `SMARTVISION_GEMINI_TIMEOUT_SECONDS` | `15` | Time budget per Gemini round, including client startup and any retry. |
| `SMARTVISION_GEMINI_MAX_OUTPUT_TOKENS` | `512` | Generation cap. Increase it if a selected model repeatedly runs out of space for detailed replies. |
| `SMARTVISION_CODEX_FALLBACK` | `false` | Opt in to Codex after eligible Gemini failures before any tool execution. |

The Gemini-specific options also accept the corresponding `GEMINI_*` aliases without the `SMARTVISION_` prefix. `SMARTVISION_CONTEXT_TURNS` defaults to eight completed turns, `SMARTVISION_CONTEXT_BYTES` to 8,000 bytes of history, and `SMARTVISION_TOOL_ITERATIONS` to four tool rounds plus a final reply. [Gemini thinking settings](https://ai.google.dev/gemini-api/docs/thinking) · [Full configuration example](.env.example)

```powershell
.\.venv\Scripts\python.exe -m smartvision --provider gemini check --live
.\.venv\Scripts\python.exe -m smartvision --provider gemini text --ask 'Сколько будет 15 процентов от 4500?' --language ru
.\.venv\Scripts\python.exe -m smartvision --provider gemini --metrics run --mode wake
```

`check` validates local settings. `check --live` sends a single fixed English greeting and reports whether Google accepted the configured key and model. The normal runtime reuses one asynchronous SDK client and skips separate authentication probes. A missing or rejected key is reported with local configuration guidance. For a model or parameter error, verify the model identifier and its supported thinking setting in Google AI Studio. A 429 signifies project rate limits or quota. The assistant attempts one retry only when Google indicates a delay that fits the remaining budget. Daily quota exhaustion, authentication failures, and safety blocks return immediately. Local controls and timer notifications remain available. [Rate limits and active quotas](https://ai.google.dev/gemini-api/docs/rate-limits)

### Use Codex or offline mode

Codex remains available with the developer's existing ChatGPT sign-in. Run `codex login status` and use `codex login` if needed. CLI 0.172.0 was verified with the isolated exec flags. If Codex stores auth in the OS keyring, set `SMARTVISION_CODEX_AUTH_STORE=keyring` locally. [Codex CLI installation](https://developers.openai.com/codex/cli)

```powershell
codex login status
.\.venv\Scripts\python.exe -m smartvision --provider codex check
.\.venv\Scripts\python.exe -m smartvision --provider codex --metrics run --mode wake
.\.venv\Scripts\python.exe -m smartvision --provider offline run --mode enter
```

Set `SMARTVISION_PROVIDER=codex` in the local `.env` to select Codex persistently. Set `SMARTVISION_CODEX_FALLBACK=true` with Gemini selected to allow a switch on transient service, network, timeout, quota, or model availability errors. A turn stays with the provider after tools begin, and an opted-in Codex turn stays with Codex until it finishes.

## Use SmartVision

- `python -m smartvision` starts Enter activation. Press Enter, wait for the listening tone, and speak. You can also type a request in the terminal.
- `python -m smartvision run --mode wake` listens for “SmartVision,” “Смарт Вижен,” “Привет, Смарт Вижен,” or “Hello, SmartVision.” A wake phrase alone plays a 120 ms activation tone and begins listening without contacting the configured model. You can start speaking during the tone, or include a short question in the same utterance. Set `SMARTVISION_SPOKEN_ACTIVATION=true` if you prefer an additional spoken “Слушаю.” With that setting, wait until the spoken cue ends. The default 7 s wake capture limit includes the wake phrase and any attached question.
- After a wake-mode reply, speak again once playback ends. SmartVision keeps the conversation and allows 12 s for the next question without a wake phrase. Silence returns it quietly to wake detection. Say “Закончи разговор” or type `/end` to end follow-up listening. `/new` separately clears the conversation.
- On Windows, **Escape** interrupts speech or cancels the active request. Typing `/stop` and Enter also cancels. During speech playback the input stream stays open and microphone frames are discarded through a short cooldown. Use Escape to interrupt a reply. “Остановись,” “stop speaking,” and “тоқта” are local stop controls when the assistant is listening.
- Type `/new` or say “новый разговор,” “new conversation,” or “жаңа әңгіме” to clear the session. Type `/repeat` or ask to repeat the previous answer.
- Use `Ctrl+C` or type `/quit` to exit. Timers run for the life of the process and announce by tone and voice as soon as the current audio interaction releases the speaker.

These examples use the virtual environment directly and can be run without activating it.

```powershell
.\.venv\Scripts\python.exe -m smartvision check
.\.venv\Scripts\python.exe -m smartvision devices
.\.venv\Scripts\python.exe -m smartvision mic
.\.venv\Scripts\python.exe -m smartvision tts --language ru
.\.venv\Scripts\python.exe -m smartvision tts --language en
.\.venv\Scripts\python.exe -m smartvision text --ask 'What is the largest planet?'
.\.venv\Scripts\python.exe -m smartvision text
.\.venv\Scripts\python.exe -m smartvision --metrics run --mode wake
```

## Speech recognition and privacy

SmartVision starts with local Faster Whisper small, CPU INT8, beam 5, adaptive RMS VAD, and automatic input language detection. Russian, Kazakh, and English language hints are available through `--language ru`, `kk`, or `en`. A fixed language controls recognition and reply language. Automatic mode can follow the recognized language and selects the corresponding installed voice. Use the actual language for single-language utterances and `auto` to compare uncertain or mixed speech.

```powershell
Set-Location 'B:\KBTU\Diploma Project\device'
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe -m smartvision mic --list
.\.venv\Scripts\python.exe -m smartvision run --mode enter --stt-provider whisper --language ru --ui pretty
.\.venv\Scripts\python.exe -m smartvision run --mode wake --stt-provider whisper --ui pretty
```

For a real spoken test, press Enter and say “Поставь таймер на двадцать секунд,” then say “Не меняй громкость.” In wake mode use a standalone “Смарт Вижен” and a combined phrase. After an answer, try a short follow-up without a second wake phrase. A timeout after silence returns quietly to local wake detection. An active recognition failure allows one short retry; a capped recording cannot execute a partial command. The wake capture cap is seven seconds and the active capture cap is twenty seconds.

### Opt-in cloud speech recognition

Gemini's specialized models use the existing local key. They were exercised with the Developer API by sending selected nonsensitive benchmark audio. Enable audio transmission explicitly with `--cloud-audio` or `SMARTVISION_ALLOW_CLOUD_AUDIO=true`. Selecting a cloud provider alone is insufficient. Free-tier terms can permit Google to process submitted audio and text for service improvement. Use local STT for sensitive speech. [Transcribe model and pricing](https://aistudio.google.com/docs/models/gemini-3.5-transcribe) · [Gemini terms](https://ai.google.dev/gemini-api/terms)

```powershell
.\.venv\Scripts\python.exe -m smartvision run --mode enter --stt-provider gemini --cloud-audio --language ru --ui pretty
.\.venv\Scripts\python.exe -m smartvision run --mode wake --stt-provider gemini-live --cloud-audio --ui pretty
.\.venv\Scripts\python.exe -m smartvision run --mode wake --stt-provider whisper --no-cloud-audio --ui plain
```

Batch uses an inline mono PCM16 WAV in a stateless Interactions API request, with explicit verbatim mode and remote interaction storage disabled. Live opens an experimental WebSocket after local speech confirmation, sends ordered little-endian 16 kHz PCM in small blocks, and finalizes with the local endpoint. Interim text updates a single region. Only committed transcription followed by the documented completion signal reaches the agent. A cancelled or interrupted stream closes, and the next utterance starts a new session. Audio is never streamed during local wake detection. Combined wake-and-command audio is transcribed entirely locally. [Batch transcription](https://aistudio.google.com/docs/transcribe) · [Live transcription](https://aistudio.google.com/docs/live-api/live-transcribe)

The default connection timeout is five seconds and the recognition/finalization timeout is twelve seconds. An enabled `SMARTVISION_STT_FALLBACK=true` permits one clearly reported Whisper attempt on the retained utterance after a cloud failure. A missing key, rejected model, 429, connection loss, missing final, or timeout returns a concise error. No same-utterance cloud retry or billing change is made. The two model IDs are fixed to these verified endpoints. `SMARTVISION_STT_VOCABULARY` optionally supplies up to twelve pipe-separated proper names. `SMARTVISION_WHISPER_HOTWORDS` and `SMARTVISION_WHISPER_INITIAL_PROMPT` are separate local command settings, empty by default. A cloud language label may come from the requested language or script when the API omits it. Metrics identify the source.

### Microphone stages

```powershell
.\.venv\Scripts\python.exe -m smartvision mic --list
.\.venv\Scripts\python.exe -m smartvision mic --device 18 --language ru --stages --compare-vad
.\.venv\Scripts\python.exe -m smartvision mic --device 18 --language ru --stages --play-stage original --play-stage recognizer
```

Use the current WASAPI microphone index from `mic --list`. Index 18 was the built-in AMD device in validation, at 48 kHz stereo float32. The normal default was the same microphone exposed by MME at 44.1 kHz. Say “Я проверяю микрофон. Конец фразы” when recording starts. The stage command records one five-second clip and compares original channels, local segmentation, resampling, normalization, and the exact input prepared for Whisper. It prints RMS, peaks, clipping, gain, selected channel, timing, dropped frames, and both transcripts. Choose `--play-stage segmented`, `resampled`, `normalized`, or `recognizer` to listen in memory. Use `--temp-wav` to explicitly write a temporary file that is deleted on exit or `--keep-wav` to retain it.

If the raw audio clips or loses syllables, compare Windows input devices and check **Settings → System → Sound → Input** and **Privacy & security → Microphone**. An A/B recording with Windows device enhancements or automatic gain controls disabled can isolate a driver effect. If the raw audio is clear, compare recognition before and after segmentation and verify the intended language. `--compare-vad` also compares Whisper's internal VAD on the same clip. It is off by default to avoid filtering speech a second time. [Windows microphone settings](https://support.microsoft.com/en-us/accessibility/windows/voice-access/set-up-voice-access) · [Faster Whisper](https://github.com/SYSTRAN/faster-whisper)

### Terminal modes

```powershell
.\.venv\Scripts\python.exe -m smartvision run --mode wake --ui pretty
.\.venv\Scripts\python.exe -m smartvision run --mode wake --ui plain --privacy
.\.venv\Scripts\python.exe -m smartvision run --mode enter --ui pretty --verbose
.\.venv\Scripts\python.exe -m smartvision run --mode wake --ui json --privacy
.\.venv\Scripts\python.exe -m smartvision run --mode wake --ui headless
```

Rich displays component status, a single live listening region, a measured microphone meter, and chronological user and assistant turns. Tool status shows actual execution outcome and time. A component checked on its first request is labeled configured. `pretty` falls back to plain on redirected or unsupported output. `plain` works with screen readers, `verbose` shows diagnostics, and `json` emits line-delimited events without decoration. `--metrics` still emits the legacy timing records in plain mode. `--privacy` hides the input echo, partials, transcripts, and reply text while retaining state and latency. The visible transcript may remain in terminal scrollback. `NO_COLOR` disables Rich colors. Separate `SMARTVISION_UI_SHOW_*` switches control the meter, partial text, conversation, and panel. Enter starts recording in Enter mode, Escape or `/stop` cancels, `/end` leaves follow-up, and Ctrl+C exits. Voice cues and playback remain available in all modes.

### Collect and benchmark spoken phrases

```powershell
.\.venv\Scripts\python.exe -m smartvision stt record --output .runtime\my-voice-test --device 18 --limit 40 --seconds 7
.\.venv\Scripts\python.exe -m smartvision stt benchmark --manifest .runtime\my-voice-test\manifest.json --models small --beams 1 3 5 --language reference
.\.venv\Scripts\python.exe -m smartvision stt benchmark --manifest .runtime\my-voice-test\manifest.json --models small --language auto --segmentation silero
```

The collection command writes WAV files only to the explicitly selected directory and records its references alongside. The 40 prompts cover Russian, Kazakh, English, mixed speech, numbers, negations, names, and wake phrases. Read a few quietly, quickly, and with natural pauses. Use `--wake-only` to collect the tagged activation phrases and negative controls for future local-detector training. Choose a new directory per speaker or device. A manifest contains objects with `path`, `text`, and optional `language`, `kind`, `numbers`, `negative`, `anchors`, and `wake`. Replay does not execute commands. Comparative cloud transmission always requires `--cloud-audio` on the benchmark command. Keep private speech local.

```powershell
.\.venv\Scripts\python.exe scripts\download_models.py --whisper medium --voices
.\.venv\Scripts\python.exe scripts\download_models.py --whisper large-v3-turbo --voices
.\.venv\Scripts\python.exe -m smartvision stt benchmark --manifest .runtime\v05_samples\multilingual.json --models small medium large-v3-turbo --language reference --segmentation rms
.\.venv\Scripts\python.exe -m smartvision stt benchmark --manifest .runtime\v05_synthetic\manifest.json --providers gemini gemini-live --cloud-audio --realtime --limit 6 --language reference --segmentation rms
```

WER and CER use edit distance after NFC and case normalization, punctuation filtering and Russian ё→е normalization. CER ignores whitespace. Decimal separators, signs and numeral values are retained. Separately tagged checks compare numeric values, negations, and required intent anchors. An ambiguous transcription such as `4.500` where the reference number is 4500 still fails the numeric check. Wake metrics count tagged positive and negative clips. These rates do not estimate false activations per hour. The JSON reports model load, first clip, median, p95, sampled memory, CPU time, and cloud transfers. Live replay counts the audible clip duration in its overall wall time and reports finalization from the explicit endpoint separately. The FLEURS subset had ten public human clips per language, taken from the start of the official Russian, Kazakh, and English test archives. Synthetic fixtures are reported separately. [FLEURS corpus and license](https://huggingface.co/datasets/google/fleurs)

### Local commands

The clock, calculator, timers, repeat, and conversation reset can be called with terminal commands even when the network is down. For example, type `/time`, `/calc 15% of 4500`, `/timer 10 чай`, `/timers`, or `/cancel-timer t1`. In voice mode `/volume 80` and `/rate 0.9` change assistant playback. Type `/help` for the full list. Set `SMARTVISION_PROVIDER=offline` for a session that uses only local commands. The model handles arbitrary natural language when online. The offline command syntax is explicit, and timers continue to announce after a failed online turn.

### Languages and licenses

The multilingual Whisper model can transcribe Russian, English, and Kazakh, with accuracy varying by speaker, language, and recording. The default Piper voices are `ru_RU-ruslan-medium`, `en_US-lessac-medium`, and `kk_KZ-iseke-x_low`. A compatible local Kazakh model with matching `.onnx.json` metadata can be selected using `SMARTVISION_VOICE_KK`. The runtime checks the language before selecting a voice and announces the limitation with the configured default voice when possible.

Optional `SMARTVISION_WINDOWS_VOICE_FALLBACK=true` enables local SAPI voices after checking their installed language. The app sends the fallback audio through the selected SoundDevice output so assistant volume still applies.

- Faster Whisper and the selected CTranslate2 Whisper model are MIT licensed. [Faster Whisper](https://github.com/SYSTRAN/faster-whisper) · [Whisper small model card](https://huggingface.co/Systran/faster-whisper-small)
- Piper is GPL-3.0. Voice and training-data terms are listed separately. The voice repository is tagged MIT and the Ruslan model card lists CC BY-NC-SA 4.0 for the training dataset. The Lessac card links to the Blizzard Challenge dataset terms. Review both model cards before redistribution. [Piper license](https://github.com/OHF-Voice/piper1-gpl/blob/main/COPYING) · [Ruslan model card](https://huggingface.co/rhasspy/piper-voices/blob/v1.0.0/ru/ru_RU/ruslan/medium/MODEL_CARD) · [Lessac model card](https://huggingface.co/rhasspy/piper-voices/blob/v1.0.0/en/en_US/lessac/medium/MODEL_CARD)

## Validation

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
```

Automated tests use deterministic model replies and audio adapters. To smoke-test on the laptop, run `check`, `mic`, both `tts` previews, and `text --ask`, then start wake mode. Check for the appropriate tone and spoken reply at each step.

| Say | Listen for |
| --- | --- |
| Привет, SmartVision. | Activation and the listening tone |
| Расскажи, что такое искусственный интеллект. / А теперь объясни это проще. | A reply followed by a simpler explanation of the same subject |
| Сколько сейчас времени? / Который час? | The laptop's local time for both phrasings |
| Сколько будет 15 процентов от 4500? | 675 |
| Засеки десять секунд. | Timer confirmation and a completion announcement |
| Ты слишком быстро говоришь. / Можешь говорить немного громче? | Slower speech and louder assistant playback |
| Повтори последнее сообщение. | The preceding reply spoken again |
| Что находится передо мной? | An explicit explanation that wearable sensors are unavailable |
| Какие функции тебе сейчас доступны? / What can you do? | Actual current capabilities in Russian and English |
| Қазір сағат қанша? | Current time in Kazakh, with local Kazakh audio when installed |

## Performance

```powershell
.\.venv\Scripts\python.exe -m smartvision --metrics run --mode enter
.\.venv\Scripts\python.exe scripts\benchmark.py --wake
.\.venv\Scripts\python.exe scripts\benchmark.py --wake-models small base
.\.venv\Scripts\python.exe scripts\benchmark.py --vad-compare .\.runtime\v02_samples\ru.json --language ru
.\.venv\Scripts\python.exe scripts\provider_benchmark.py --live --limit 6
```

The audio comparison takes a UTF-8 JSON manifest with local `path` and reference `text` fields. The example uses the six cached Russian Golos clips from this laptop. You can also pass `--samples MANIFEST` to compare general recognition using those clips. The optional `base` comparison needs locally cached base weights. Run `scripts\download_models.py --whisper base --voices` with the venv Python if they are missing. `--codex` uses the signed-in account and sends six fixed public prompts. [Golos dataset](https://www.openslr.org/114)

### Speech segmentation and wake recognition

Both VADs replayed the same six human recordings with 30 reference words. The quiet version scales the speech to roughly 0.0017 RMS and adds seeded noise. The endpoint measurement uses an energy-estimated last word in the fixture. Small CPU INT8, beam 5, and four threads remain the default.

| Configuration | Clean word errors | Quiet word errors | Median endpoint clean / quiet |
| --- | ---: | ---: | ---: |
| v0.2 adaptive RMS | 7/30 | 8/30 | 740 / 515 ms |
| v0.3 adaptive RMS | 7/30 | 7/30 | 650 / 425 ms |
| v0.3 Silero ONNX | 9/30 | 7/30 | 530 / 335 ms |

Every configuration detected all six clips in both versions. The median segmentation compute time per clip was about 14 ms with RMS and 65–66 ms with Silero. The clean-set recognition result favors the adaptive RMS default. Set `SMARTVISION_VAD_BACKEND=silero` to compare ONNX on your microphone. Initialization and streaming failures fall back to RMS. The benchmark does not measure a population false-activation rate.

On six identical synthetic wake clips, small recognized all four wake phrases in both versions and rejected both unrelated clips. The space question was transcribed exactly after removing punctuation. The clock question was imperfectly transcribed as “Ской-то сейчас времени.” The two wake-only clips reached detection 4.00–4.10 s after the last audio sample in v0.2 and 3.84–3.87 s in v0.3. Median Whisper decoding alone was 3.46 s before and 3.41 s after in this run. In the same comparison, base decoded in a median 1.10 s and used about 180 MiB process RSS versus 351 MiB with small, but missed the space-question activation. The default stays on small. The stock openWakeWord ONNX benchmark and App Server compatibility check are recorded in the [embedded assistant design](../docs/embedded_ai_agent.md).

The WASAPI hardware check opened the AMD microphone array once at 48 kHz, two channels, float32 and reused it for two windows. There were zero overflows and zero lost frames in those windows. Playback isolation and preservation of speech during the activation sound were exercised with injected frames. These checks use different methods from a live spoken microphone test.

### Provider benchmark

The live benchmark sends fixed public text prompts with identical prior context and mock audio availability. The default is six cases per provider, paced at four seconds between cases. Use the following commands to repeat the small comparison or select representative actions. `--live` explicitly enables remote calls. `--show-replies` prints only the replies for the fixed benchmark prompts.

```powershell
.\.venv\Scripts\python.exe scripts\provider_benchmark.py --live --limit 6
.\.venv\Scripts\python.exe scripts\provider_benchmark.py --live --limit 12 --cases greeting knowledge kazakh follow_up clock percentage timer_create timer_cancel capabilities multiple navigation cancel
```

This run used the locally configured Google AI Studio key and the existing Codex ChatGPT login. Timings are seconds from submitting text to a completed reply. Each provider had the same 12 cases, including an intentional cancellation. Latency percentiles below use successful responses only. With small samples, nearest-rank p95 is also the maximum.

| Provider | First | Warm median | Overall median | Min–p95/max | Successful samples | Remote attempts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex, account default | 9.46 | 7.86 | 7.88 | 6.97–17.77 | 11 | 13 |
| Gemini 3.1 Flash-Lite, minimal | 2.45 | 1.05 | 1.09 | 0.72–2.45 | 11 | 13 |
| Gemini 3.1 Flash-Lite, low | 2.37 | 1.24 | 1.37 | 0.92–2.66 | 10 | 14 |

All three selected the expected tools in the paired sample. With Gemini minimal, greetings, follow-ups, clock, percentage, timer creation and cancellation, and capabilities took one request per turn. Setting two timers used two requests, and both results were validated before the reply. Gemini low executed both timers but its confirmation request timed out at 15 s. The observed failure rate excluding cancellation was 0/11 for minimal and Codex and 1/11 for low. The comparison recorded no 429s. A separate eight-case minimal run also verified date, status, volume, speech rate, dependent timer cancellation, unavailable camera, and invalid timer duration. Its arithmetic request timed out once before tool selection. Repeating that exact request returned 8,700 through the calculator in 2.53 s, with a 1.67 s API request. Individual requests can still exceed 15 seconds. Use minimal for the tested model.

| Provider | Reported input tokens | Reported output tokens | Reported thinking tokens |
| --- | ---: | ---: | ---: |
| Codex | 73,344 | 590 | Not reported in the comparison |
| Gemini minimal | 24,400 | 380 | Not reported |
| Gemini low | 24,671 | 408 | 1,089 |

Token totals exclude unreported usage on cancelled or timed-out requests. Missing thinking usage does not imply thinking was disabled. Gemini answered the Kazakh question in Kazakh. When a Kazakh Piper voice is absent, SmartVision prints the Kazakh response and gives the existing voice-availability notice.

### v0.4 replay and LLM streaming baseline

A fixed synthetic Russian clock question reached the first audible Windows output in 6.97 s with Gemini minimal, compared with 13.54 s in the v0.3 Codex replay. Its estimated endpoint was 631 ms, Whisper 3.42 s, Gemini network request 1.27 s, cold client setup 582 ms, Piper 426 ms, and sampled process-tree peak 624 MiB. Network and device conditions differed. This replay used a generated audio fixture fed into segmentation, with real local recognition, synthesis, and playback. A person speaking into the microphone was not part of the v0.4 replay.

An SDK streaming probe returned the first visible text at 965 ms and completed at 1,086 ms on one conversational prompt. Its calculator probe returned a native tool call around 2,033 ms and completed around 2,034 ms. With short replies the measured text lead was about 121 ms. SmartVision synthesizes complete validated answers. Tool-capable generation can yield partial text or function arguments, so speaking arbitrary chunks could announce an action before execution. [Async streaming in the Google Gen AI SDK](https://googleapis.github.io/python-genai/#generate-content-asynchronous-streaming)

`--metrics` logs transcript-free JSON with audio capture gaps, speech boundaries, final speech to the first audible reply, model round and API durations, client setup, retries, rate limits, token usage, local tool time, TTS, and sampled memory. `llm_requests` counts logical model rounds, while `provider_requests` includes API retries and opt-in fallback attempts. Ordinary generation measures completion. Time to first visible text applies only to the streaming probe. Opt in to `--verbose` for local speech transcripts and runtime state diagnostics.

## v0.5 recognition results

On this laptop, the CPU exposed six physical cores and twelve logical cores, RAM was 15.3 GiB, and about 43 GiB of disk was free before the model trials. The RTX 3050 Ti reported 4 GiB. CTranslate2 could enumerate its CUDA device but failed inference because `cublas64_12.dll` was unavailable. The measured comparisons used CPU INT8, four threads, and the cached models. Large-v3 was deferred after the larger CPU models exceeded the interactive latency budget.

Thirty public FLEURS human recordings, ten per language, used the same adaptive RMS segmentation and a supplied language hint. Percentages are lexical errors and include any losses from the prototype's capture limits.

| Model | WER | CER | RU WER | KK WER | EN WER | Median / p95 | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Whisper small | 35.38% | 20.37% | 27.84% | 76.24% | 7.14% | 2.97 / 4.12 s | 388 MiB |
| Whisper medium | 28.03% | 16.36% | 25.77% | 56.91% | 5.24% | 7.07 / 14.69 s | 903 MiB |
| Whisper large-v3-turbo | 20.17% | 13.78% | 22.16% | 33.70% | 6.67% | 7.92 / 11.06 s | 958 MiB |

Small with automatic language selection returned 37.09% WER and 26.78% CER on the same 30 recordings. In a six-clip raw pilot, beam 1/3/5 WER was 31.90%, 31.03%, and 31.90%. Beam 5 had the lowest CER of the three. Whisper's internal VAD left WER at 31.90% and increased CER from 21.02% to 23.94% compared with the same unfiltered beam-5 run. The local default remains small, beam 5, with internal VAD off. At the same 870 ms endpoint median, Silero improved small's WER/CER on the 30 public clips to 29.23%/14.89%, compared with RMS at 35.38%/20.37%. Russian WER was 8.25% with Silero and 27.84% with RMS. On the 20 shorter synthetic Russian and English clips both VADs yielded 33.33% WER, 30.16% CER, and a 630 ms median endpoint. Kazakh WER on the public set was 77.35% with Silero and 76.24% with RMS. Set `$env:SMARTVISION_VAD_BACKEND = 'silero'` to try the optional Russian profile with your voice. For a laptop offline accuracy pass, explicitly select large-v3-turbo. For primarily Russian speech, compare with an explicit `ru` hint. In five synthetic Russian proper-name and control clips with 24 reference words, the default had 9 word errors, a short optional hotword list had 3, the same names as an initial prompt had 5, and enabling previous text had 9. For similar names, try `$env:SMARTVISION_WHISPER_HOTWORDS = 'SmartVision Смарт Вижен Raspberry Pi Алматы Астана'`. General speech keeps vocabulary injection disabled until broader validation. These small tests do not establish accuracy for all speakers or environments.

For the separate matched set of six public human clips shorter than 14 seconds, cloud replay was explicitly enabled.

| Provider | WER | CER | RU WER | KK WER | EN WER | Median |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Whisper small | 32.32% | 14.39% | 4.17% | 80.00% | 7.50% | 3.55 s transcription |
| Gemini batch | 8.08% | 2.37% | 0.00% | 14.29% | 7.50% | 1.67 s transcription |
| Gemini Live | 8.08% | 2.37% | 0.00% | 14.29% | 7.50% | 0.48 s endpoint-to-final |

On six identical synthetic Russian commands, WER/CER were 40.74%/35.63% for Whisper small and 22.22%/28.75% for each cloud model. Both Gemini modes preserved the tested negation and returned the ambiguous `4.500` on one numerical case, for 1/2 numerically correct. Batch median was 1.07 s and Live finalization median was 0.60 s. Packed real-time replay wall time includes audio and connection duration. This lexical scoring counts formatting differences and has a separate numeric check to surface changes in value. The public and synthetic cloud tests verify API availability for the configured key. They do not establish recognition for spontaneous live speech.

Two short ambient WASAPI windows reported zero overflows and zero lost frames. In a fixed ambient check the stereo channels both measured 0.000423 RMS and 0% clipping. That is a device and noise-floor check, not an assessment of spoken audio quality or Windows enhancements. A slow combined synthetic phrase hit the old 5 s wake limit, while the 7 s limit let it end on silence. Whisper still misheard the brand in that clip. In a separate six-case wake replay it activated on all four positives and rejected both negatives, with wake-only detection about 2.17–2.19 s from the last audio sample. The approved aliases remain local. A validated sub-second SmartVision keyword model is future work.

The same synthesized clock utterance was injected into the audio callback, segmented by the runtime, answered through Gemini, and played on the Windows output device. Whisper small reached the estimated first audible sample in 5.36 s with a sampled 627 MiB process-tree peak. Two Gemini Live runs reached it in 3.55 and 4.86 s with 297–307 MiB peak. Finalization after the transmitted audio ended was 0.65–0.77 s. The LLM request took 1.11–2.82 s in those runs. The previous v0.4 synthetic result was 6.97 s using a different replay harness. Endpoint delay in the two v0.5 runs was about 630 ms and the measured Piper stage was 199–311 ms. A longer-utterance endpoint in the public set had a median of 870 ms with RMS. Replay, ambient driver checks, and public human audio are distinct. No developer or other live spoken microphone test was part of the measurement.

Russian Ruslan and English Lessac remain the configured local Piper voices. In a small isolated synthesis probe the second short reply took 85 ms in Russian and 94 ms in English. Cold loads were approximately 763 ms and 716 ms. These tests do not establish a naturalness ranking for other Russian voices or a Kazakh voice. Test replacements with `tts --language ru` and the same phrases, and review the voice model's license before distributing it. For a wearable, measure ONNX wake, voice and memory on the actual ARM target before selecting models. See the [embedded design](../docs/embedded_ai_agent.md) for the previous openWakeWord Windows benchmark and custom-detector collection plan.


## v0.6 multilingual voice and conversation

### Run and select a language

```powershell
Set-Location 'B:\KBTU\Diploma Project\device'
.\.venv\Scripts\python.exe scripts\download_models.py --skip-whisper --voices kk
.\.venv\Scripts\python.exe -m smartvision audio check
.\.venv\Scripts\python.exe -m smartvision --metrics run --mode enter --language auto
.\.venv\Scripts\python.exe -m smartvision --metrics run --mode wake --language kk
```

Use `--language auto`, `ru`, `kk`, or `en`. Fixed mode sets the utterance language and conversation reply language. Wake detection stays multilingual and local. Whisper retains automatic language identification in auto mode. Gemini recognizers get RU, KK, and EN hints in auto mode. Language tags from the recognizer are preferred when available, followed by a script signal when the provider omits the tag. Unambiguous unsupported scripts and unsupported recognizer language codes prompt the user to speak a supported language before the model or a tool is called. Latin-script Kazakh is accepted. Automatic disambiguation of ASCII Kazakh, English, or Uzbek without an engine language tag and accurate mixed-language recognition remain open.

Ask the assistant to change language, list the voices, switch to an installed voice, change verbosity, adjust volume or speaking rate, or reset preferences. The model uses validated registry tools. Use `/language kk`, `/language auto`, `/voices`, `/style short`, `/rate 1.1`, `/volume 75`, or `/reset-preferences` without the model. `short`, `balanced` and `detailed` are supported. Volume, rate, style, language, and local voice choices are saved atomically in ignored `.runtime/preferences.json`. Startup precedence is CLI, process environment, `.env`, saved preferences, then application defaults. Leave preference fields empty in `.env` to restore them across runs. Cloud consent and credentials are configured separately and cannot be set by voice.

The display keeps the original answer and actual tool values. Speech normalization expands digits, decimal signs, selected units, currencies, percentages, time, dates and simple operators in the selected language. A source value such as `4.500` keeps its separator and all digits in speech. It is never converted into a tool argument. Captured audio, spoken replies, and generated WAVs are not saved by normal operation. JSON terminal privacy mode suppresses transcript events. Metrics contain language, provider, voice, timing, retry and fallback metadata.

### Preview and benchmark voices

```powershell
.\.venv\Scripts\python.exe -m smartvision tts voices
.\.venv\Scripts\python.exe -m smartvision tts preview --language kk
.\.venv\Scripts\python.exe -m smartvision tts preview --language kk --voice kk_KZ-issai-high:2
.\.venv\Scripts\python.exe -m smartvision tts preview --language ru --voice ru_RU-dmitri-medium
.\.venv\Scripts\python.exe -m smartvision tts preview --language en --voice en_US-ryan-medium
.\.venv\Scripts\python.exe -m smartvision tts benchmark --output .runtime\v06-voices
Invoke-Item .runtime\v06-voices
```

The normal installer downloads the default voices. Download comparison models explicitly with `scripts\download_models.py --skip-whisper --voices kk_KZ-raya-x_low kk_KZ-issai-high ru_RU-dmitri-medium en_US-ryan-medium`. Piper keeps at most two resident voice sessions by default, loading other voices on demand. `tts preview` can write a single explicit `--output` WAV. Add `--no-play` to export without playback.

Windows Piper 1.8.0 ran the same phrases per language for all candidates. First chunk is the median warm inference time across three or four phrases. The real-time factor divides synthesis wall time by generated audio duration. RSS changes are relative to the pre-model process in a sequential run. They include runtime allocations and vary with the previously released model. CPU is from process time as a percentage of one core.

| Voice | Model MiB | Cold load ms | First chunk ms | Median RTF | RSS increase MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Kazakh Iseke | 26.8 | 1,426 | 106 | 0.044 | 146 |
| Kazakh Raya | 26.8 | 1,341 | 99 | 0.046 | 105 |
| Kazakh ISSAI, speakers 0–5 | 121.9 | 1,315 | 671–929 | 0.290–0.413 | 228–277 |
| Russian Ruslan | 60.3 | 1,390 | 216 | 0.078 | 208 |
| Russian Dmitri | 60.3 | 906 | 205 | 0.066 | 186 |
| English Lessac | 60.3 | 1,148 | 193 | 0.077 | 158 |
| English Ryan | 60.3 | 870 | 121 | 0.074 | 156 |

Most runs used 5.4–6.0 core equivalents during active synthesis on this laptop. The ISSAI speaker 5 CPU sample was an outlier and needs repeat measurement. Iseke and Raya are mono 16 kHz single-speaker voices. ISSAI is mono 22.05 kHz with six speaker IDs. The initial defaults are Iseke, Ruslan, and Lessac. Iseke's size and measured throughput suit the first desktop profile. A human listening comparison is pending for pronunciation, stress, and naturalness. The preview directory contains all six ISSAI speakers. The three Kazakh model cards attribute the KazakhTTS dataset from IS2AI under CC BY 4.0. Dmitri's card identifies its dataset as CC0 and Ryan's card lists CC BY-NC-SA 4.0. Downloading preserves each upstream model card beside the weights. Review the weights, dataset, and engine terms for redistribution separately. [Kazakh voice cards](https://huggingface.co/rhasspy/piper-voices/tree/main/kk/kk_KZ) · [KazakhTTS](https://github.com/IS2AI/Kazakh_TTS) · [Piper engine](https://github.com/OHF-Voice/piper1-gpl)

### Experimental audio settings

```powershell
$env:SMARTVISION_PIPER_STREAMING = 'true'
.\.venv\Scripts\python.exe -m smartvision --metrics run --mode enter
$env:SMARTVISION_PIPER_STREAMING = 'false'

$env:SMARTVISION_ALLOW_CLOUD_TTS = 'true'
$env:SMARTVISION_TTS_PROVIDER = 'auto'
.\.venv\Scripts\python.exe -m smartvision tts preview --cloud --language kk
$env:SMARTVISION_ALLOW_CLOUD_TTS = 'false'
$env:SMARTVISION_TTS_PROVIDER = 'piper'
```

Gemini TTS uses `gemini-3.8-flash-lite-tts`, the Interactions API, a reusable async client, voice `Kore`, and little-endian mono 16-bit PCM at 24 kHz. Google lists a standard free tier. This project's API accepted the fixed Kazakh, Russian, and English samples in 5.55 s, 2.54 s, and 2.12 s respectively. For one native streamed Kazakh request, the first audio arrived at 4.14 s and finalization took 5.80 s across 46 chunks. The runtime buffers cloud output and uses local fallback after the configurable six-second timeout or an error. Tool results, system notices, repetition, recognized negations, numeric text and non-default speech rate are kept on the local route. The cloud route sends the eligible reply text. Review Google's free-tier data terms before enabling it. [Speech generation and voices](https://aistudio.google.com/docs/speech-generation) · [Gemini 3.8 Flash-Lite TTS pricing](https://aistudio.google.com/docs/pricing#gemini-3.8-flash-lite-tts)

Piper streaming is an opt-in playback path for native chunks from the validated response. A three-chunk queue preserves order and is discarded on cancellation. One warm Kazakh passage on the Windows speaker reached the estimated first playback at 388 ms with streaming and 1,138 ms with full buffering. The playback APIs provide different timing estimates. Use this as a single-device observation. Native Gemini streaming was measured separately and is off in normal operation.

The Windows audio pipeline keeps a half-duplex microphone gate around playback. Escape or `/stop` cancels a turn or playback. Spoken stop controls operate while listening. The queue serializes timer, response, and cue playback. A pending timer gets precedence over the optional slow cue when `SMARTVISION_TIMER_PRIORITY` is enabled. A timer waits for active capture or response playback to finish. AEC and acoustic barge-in stay off. In an isolated Windows wheel test with WebRTC 0.2.0 at 16 kHz and a known synthetic 40 ms echo path, the steady-state echo-only reduction was 56.3 dB. Residual error with synthetic double-talk was 2.4 dB worse than the input echo reference. Processing used approximately 0.12 ms per 10 ms frame and 4–5 MiB added process RSS. This prototype still needs a time-aligned far-end reference, variable-delay and double-talk verification, and physical speaker-to-microphone testing before enabling AEC. [WebRTC Python binding](https://github.com/strands-labs/pywebrtc-audio)

### Speech and timeout validation

Six public FLEURS recordings, two per language, were replayed from WAV files in automatic mode. Whisper small WER/CER was 39.39%/32.60%. Gemini Live WER/CER was 8.08%/2.37%, with a 2.58 s median finalization and a 1.42 s median first partial. Kazakh WER was 100% for Whisper and 14.29% for Live in this sample. The Live result remains above the 800 ms target. Samples and unrelated laptop load make these results unsuitable as a whole-pipeline latency estimate. [FLEURS](https://huggingface.co/datasets/google/fleurs) · [Live transcription](https://aistudio.google.com/docs/live-api/live-transcribe)

Three generated clock questions were also replayed through the input callback, recognizer, actual Gemini tool selection and Windows speaker. Kazakh with Live and Russian with Whisper both called the clock tool and used their language's local voice. Their end-of-speech to estimated first reply was 8.79 s and 19.81 s. The Russian request made one retry after a transient unavailable response. English decoded locally and played its localized timeout message at 20.30 s. All three endpoint measurements were 630 ms. Sampled peak process RSS across these sequential cases was 342 MiB to 722 MiB, including recognizers, models and client. These three runs did not meet the 2–4 s end-to-end target.

The default keeps a 15-second Gemini API limit within a 20-second conversation turn budget. One delayed processing cue reports a slow turn. Only transient API failures with enough remaining time can be retried once, and the same local action is never executed twice in one interaction. The execution journal retains any confirmed action when formulation or TTS fails. Two six-request runs on fixed public text both completed four cases. Completed model turns took 1.15–2.62 s with the 15-second limit and 1.59–3.92 s with a 4-second limit. Kazakh timer creation timed out before the tool in both runs. There was no reported 429 for those calls. In two fresh fixed-Kazakh sessions the timer tool created and verified one twenty-second timer each, at 6.57 s with the duration spoken as words in the text request and 1.63 s with digits. Fault-injection tests cover completion, duplicates, partial failure, and recovery. The entire automated suite passed 177 tests. The 15-second default remains in place.

For physical microphone testing, run the Enter command above and speak `Қазір сағат неше?`, `Жиырма секундқа таймер қой.`, `Сколько будет 15 процентов от 4500?`, and `Speak English.`. Verify displayed text, selected voice, and actual timer behavior. Then try `Смарт Вижен, қазір сағат неше?` in wake mode and a wake-only phrase followed by a separate request. Use the microphone-stage diagnostic below if the words are truncated. To compare Live on your own speech with consent, add `--stt-provider gemini-live --cloud-audio`. This release's TTS benchmarks used generated samples and physical Windows speaker playback. The recognition comparison used public WAVs. Live human conversation and listening evaluation on this hardware are pending.

Whisper remains the active wake detector. Lightweight openWakeWord was previously measured on Windows with its stock English classifier. The stock classifiers are unsuitable for claiming SmartVision wake accuracy. The published Sherpa-ONNX Zipformer keyword spotters cover English or Chinese/English. A SmartVision-specific model still needs held-out Cyrillic and Latin pronunciation variants and background negatives. Use `stt record --wake-only --output .runtime\wake-speaker-01` with consent, keeping a separate directory per speaker. Measure false activations per hour, missed activations, latency and CPU on held-out devices before changing the default. Raspberry Pi Zero 2 W readiness still requires ARM wheel validation, resource measurements, audio clock alignment, and independent safety alert hardware. [Dedicated wake evaluation](../docs/embedded_ai_agent.md#dedicated-wake-word-evaluation) · [Sherpa-ONNX models](https://github.com/k2-fsa/sherpa/blob/master/docs/source/onnx/kws/pretrained_models/index.rst)


## Data and prototype limits

Audio stays on the laptop with the default Whisper setting, and synthesis is local. With cloud STT enabled, transmission to the chosen Gemini speech endpoint starts after local onset and can include bounded pre-roll from that authorized listening window. The LLM receives recognized or typed text, bounded recent context, and allowlisted tool results. Camera images, GPS, and unrelated device data are outside the voice request. Normal use does not persist audio or transcripts. Explicit diagnostic or dataset commands can save WAV files. Gemini uses stateless generation requests, and Codex uses isolated ephemeral sessions. Keep sensitive, confidential, and personal information out of free-tier cloud sessions. [Gemini API terms](https://ai.google.dev/gemini-api/terms)

The wearable camera, distance sensors, battery telemetry, GPS, and navigation are future work. The recognizer can miss a wake phrase or mishear part of a combined question. During synthesized speech, use Escape to stop playback before speaking. Dedicated wake-word training and hands-free interruption during speech remain open work. See the [embedded assistant design](../docs/embedded_ai_agent.md) for provider migration and Raspberry Pi work.
