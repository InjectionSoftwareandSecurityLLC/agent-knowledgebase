# KB Assistant voice worker (LiveKit): Local and Cloud engines

The worker behind the KB Assistant voice (see the harness
[README](../README.md#kb-assistant-voice-local-or-cloud-livekit)): one LiveKit Agents agent for both
engines. The harness server never imports it; it runs two copies as child processes
([`live_api.py`](../live_api.py)), one per LiveKit server, chosen with `KB_LIVE_SERVER=local|cloud`:

- on **this Mac's** `livekit-server` (`ws://127.0.0.1:7880`, key pair `local_api_key`/`local_api_secret`): runs **both** pipelines, picked per call from the dispatch metadata's `engine`. That is how a Cloud call whose browser can't reach LiveKit Cloud's media still gets the Cloud voice;
- on **LiveKit Cloud** (`livekit_url`, `api_key`, `api_secret`): the cloud pipeline.

| Engine (pipeline) | STT | TTS | LLM step |
|---|---|---|---|
| local | `WhisperSTT` (faster-whisper, on this Mac) behind the local VAD and `v1-mini` turn detector | `SayTTS` (macOS `say`, voice/rate from the caller) | the harness bridge only |
| cloud | LiveKit Inference (signed with the LiveKit Cloud keys through `LIVEKIT_INFERENCE_API_KEY`/`_SECRET`, on either server) | ElevenLabs, your `voice_id` | the bridge, or Gemini for general questions |

Both workers run with `load_threshold=inf`: LiveKit's production default (0.7 CPU) made the worker
refuse calls whenever the Mac was busy.

## Turns

Each user turn is routed by `HermesAgent._decide` (text + the caller's General switch only), called from `llm_node` itself: LiveKit can skip `on_user_turn_completed` (mid-interruption), and handing the route over from that hook once sent a weather question to a chat. The hook only adds the camera frame to Gemini turns. Every turn logs `route: <kind> (general on|off)`. After an answer has been spoken, the worker sets `kb.turn_done` on itself so the page can hang up a one-request call.

1. **Chat command** ([`commands.py`](commands.py)): "next chat", "previous chat", "new chat [in plan|edit|auto mode]", "switch to the … chat", "which chat", "turn on/off general questions". Short whole-utterance phrasings only. A "switch to X" without the word "chat" counts only if X matches a chat title (`match_chat`, titles from `GET /api/livekit/bridge/chats`). The page owns the picker, so the worker asks it over RPC (`kb.control`: next, prev, new, select, which, general_on/off) and speaks the result.
2. **General question** (cloud, when the caller's `kb.general` is "1" and a Gemini key is set): with General on, **every** turn that isn't a chat command goes to Gemini (the maintainer directs it, no classifier: 2026-12-18), except an explicit "tell the chat ..." ([`general_route.py`](general_route.py) `explicit_route`). Gemini answers with the camera frame, `web_search`, `read_page`, `now`, `calculate`, `convert_units` and the timer tools, with per-turn main/cheap model routing. Both models are free-tier Gemini models (never a chat model): the routed model falls back to the other one after 8 s or on any error (`RoutedLLM._chain`, LiveKit's `FallbackAdapter`), a model already refused for its daily quota is skipped at once, and if both fail KB Assistant says why instead of going silent (`_gemini_failure_text`). (`general_route.classify` is no longer called.)
3. **Chat turn** (everything else): the text and the latest camera frame go to the selected chat through the loopback bridge (`POST /api/livekit/bridge/turn`, [`chat_bridge.py`](chat_bridge.py)), which streams back the model's acknowledgment and the closing spoken brief. If the chat is mid-turn, the bridge first sends `interrupting` (spoken) and interrupts that turn with the new request, as a typed message would. With no chat selected ("+ New chat"), the worker first asks the page to start one (`kb.control` new), so only real requests create chats.

Caller attributes, read per turn: `kb.session_id`, `kb.general`, `kb.say_voice`, `kb.say_rate` (local voice), `kb.ack` ("0": no acknowledgment), `kb.speak` ("0": say only "Done. It's on screen."), `kb.progress` ("0": no "Still working" after 90 s of silence). Endpointing waits 0.8-6 s (`ENDPOINTING`) so a pause doesn't split a request. Preemptive generation is off: a chat turn must run once, on the final transcript. The session always carries an LLM (`BridgeLLM` when there's no Gemini), because AgentSession skips replying without one.

## Files

| File | Role |
|---|---|
| [`agent.py`](agent.py) | Entry point: the `kb-harness` agent server (one idle process, a random health port, exits if the harness dies), `HermesAgent` (routing, commands over RPC, chat turns through the bridge with an "On it" fallback, the timer tools), the per-engine session (`max_tool_steps=6`) |
| [`commands.py`](commands.py) | Spoken chat commands and chat-title matching (pure) |
| [`general_route.py`](general_route.py) | Cloud: general-question routing (explicit phrases, the Gemini classifier; pure helpers) |
| [`local_plugins.py`](local_plugins.py) | Local: `WhisperSTT` (faster-whisper, loaded once per process, near-silent audio skipped), `SayTTS` (macOS `say` through `core.harness.voice`), and `ClonedTTS` (local zero-shot cloned voice via `custom_voice.py`) |
| [`custom_voice.py`](custom_voice.py) | Private local zero-shot voice cloning (F5-TTS on Apple Silicon MLX, 8-bit quantized): a multi-voice library under `~/.config/kb-harness/custom_voice/voices/<id>/` with `active.json` for the chosen voice (mode 0700/0600, never in git; legacy single-voice layouts migrate automatically). Upload as many voices as you like, select/rename/remove each, and switch live mid-call (the worker reads the active voice per sentence) |
| [`chat_bridge.py`](chat_bridge.py) | Client for the harness bridge: loopback-only URL check, the worker token, NDJSON events, the chat list |
| [`config.py`](config.py) | Reads `~/.config/kb-harness/livekit.json` (refuses a loose mode), per-engine required keys, `ensure_local_keys()`, env overrides, `config_status()` with presence booleans only |
| [`vision.py`](vision.py) | `Assistant`: the camera's latest frame (once a second, JPEG, 768x768) and the general-question instructions and tools |
| [`routed_llm.py`](routed_llm.py) / [`routing.py`](routing.py) | General questions: per-turn main/cheap Gemini choice (`route_model()` is pure); `BridgeLLM`, the placeholder for bridge-only sessions |
| [`tools.py`](tools.py) / [`browser_tool.py`](browser_tool.py) / [`osint_tools.py`](osint_tools.py) / [`url_safety.py`](url_safety.py) | General questions' `web_search` (ddgs), `read_page` (static fetch + links + query/offset), `browse_page` (headless Chrome CDP, SSRF-gated), keyless OSINT tools (`osint_domain`, `osint_ip`, `osint_cve`, `osint_entity`), currency/weather, and Mac tools (`now`, `calculate`, `convert_units`) |
| [`usage.py`](usage.py) | Gemini requests per model per day, counted under a file lock next to `livekit.json` (`KB_GEMINI_USAGE` overrides); marks a model used up on a per-day 429 (`used_up`, `snapshot`, `attach`) |
| [`history.py`](history.py) | Private 0600 voice conversation history across calls and page reloads (`voice_history.json` next to `livekit.json`): the working copy, last 50 exchanges. `harness.db` keeps every General and Command exchange; Clear and "forget our conversation" start fresh but leave that record |
| [`text_chat.py`](text_chat.py) | Silent HTTP text chat with KB Assistant (`POST /api/livekit/text`): shares the free-tier Gemini pool, stock tools, `usage.py`, `history.py`, optional camera snapshots, and unified chat routing |
| [`tests.py`](tests.py) | Worker tests without network or keys (the Whisper/say tests run on macOS) |
| [`__init__.py`](__init__.py) | Package exports (config and routing only; nothing that imports LiveKit) |

## Install

```
.venv/bin/pip install -r core/harness/requirements-livekit.txt
```

The `images` extra (Pillow) is required: camera frames are JPEG-encoded in the worker.
Local also needs the server binary, `brew install livekit`; faster-whisper downloads its
`base.en` model (about 140 MB) on first use.

## Configure

Create `~/.config/kb-harness/livekit.json` with mode 600:

```
mkdir -p ~/.config/kb-harness
chmod 700 ~/.config/kb-harness
chmod 600 ~/.config/kb-harness/livekit.json
```

```json
{
  "livekit_url": "wss://<project>.livekit.cloud",
  "api_key": "<livekit-api-key>",
  "api_secret": "<livekit-api-secret>",
  "eleven_api_key": "<elevenlabs-api-key>",
  "voice_id": "<your-custom-elevenlabs-voice-id>",
  "google_api_key": "<google-api-key, only for general questions>",
  "main_model": "gemini-3.8-flash",
  "cheap_model": "gemini-3.5-flash-lite",
  "stt_model": "assemblyai/assemblyai-stt-3-7-realtime-agent",
  "tts_model": "eleven_multilingual_v2",
  "room_prefix": "kb-harness-",
  "local_stt_model": "base.en"
}
```

Local needs none of these: the harness adds `local_api_key` and `local_api_secret` itself on
first start. Cloud needs the first five fields; general questions also need `google_api_key`. The
ElevenLabs key needs text-to-speech permission only (the voice list isn't read).
Env overrides: `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `ELEVEN_API_KEY`,
`GOOGLE_API_KEY`. Missing required fields raise a `ConfigError` naming each one.
`config_status()` returns presence booleans and model names only.

## Run

The harness runs it (`... agent start`) with `KB_LIVE_SERVER`, `KB_HARNESS_BRIDGE_TOKEN` and
`KB_HARNESS_PID` in its environment and logs to `~/.config/kb-harness/logs/livekit_worker.log`
(this Mac's server) and `livekit_worker_cloud.log` (LiveKit Cloud). Each call logs its engine,
server and target chat id, and every chat turn logs the chat id it went to (never the text).
`KB_LIVE_AGENT_NAME` (default `kb-harness`) and `KB_LIVEKIT_PORT_BASE` (default 7880) let
`live_check` run a throwaway copy beside the real one.
By hand, for development (local needs the harness's LiveKit server running):

```
KB_LIVE_SERVER=cloud .venv/bin/python -m core.harness.livekit_agent.agent dev
```

(chat turns then have no bridge token and says it can't reach the harness). Only rooms whose
name starts with `room_prefix` are served; the agent registers as `kb-harness` and is
dispatched explicitly by the room token the harness mints.

## Defaults

- `main_model`: `gemini-3.8-flash` (capable) for long turns and turns about
  vision, search, browser or files.
- `cheap_model`: `gemini-3.5-flash-lite` (affordable) for short, simple turns.
  Both are free-tier Gemini models on the same key, each with its own daily quota;
  the fallback is always Gemini. `route_model()` is pure; test it without LiveKit or keys.
- `stt_model`: LiveKit Inference (`assemblyai/assemblyai-stt-3-7-realtime-agent`),
  no separate STT key.
- `tts_model`: `eleven_multilingual_v2` through the ElevenLabs plugin with the
  maintainer's own key and custom `voice_id`. ElevenLabs is retired from LiveKit
  Inference, so the plugin is required.

## Vision

The latest camera frame (at most one a second, fit to 768x768) is taken when a user turn
ends: a general question gets it as `ImageContent`; a chat turn sends it to the bridge, which saves
it privately and names the file in the prompt. A camera turned on mid-call is picked up. With
no video track, or if encoding fails, the turn goes ahead without an image.

## Tools (general questions)

Only General mode uses these; a chat turn never reaches Gemini or the tools.

- `web_search`: the `ddgs` metasearch library (no key, no account), returning top results'
  title, snippet and URL. Supports optional `site` domain filter, `topic="news"`, and up to 10
  results. Backends are tried in turn (`duckduckgo`, `brave`, `startpage`, `auto`, `yahoo`)
  until one gives real page URLs; each attempt has a 6 s timeout and the whole search a 15 s
  deadline.
- `read_page`: fast `httpx` reader for public http(s) pages only; blocks private, loopback,
  link-local and non-http(s) targets, caps bytes, extracts title/meta description/text/links,
  supports `query` filtering and `offset` pagination, and hints `browse_page` on JS-only shells.
- `browse_page`: headless Chrome over CDP ([`browser_tool.py`](browser_tool.py)) for
  JavaScript-heavy pages, clicking links/buttons (`click_text`), and scrolling (`scroll=True`).
  Uses CDP `Fetch.enable` to enforce SSRF checks on every network request, detects login walls
  and anti-bot gates without bypassing them, and cleans up Chrome + its temp profile on exit.
- `osint_domain`, `osint_ip`, `osint_cve`, `osint_entity` ([`osint_tools.py`](osint_tools.py)):
  keyless, read-only public security/OSINT lookups (DNS/RDAP/TLS/headers/crt.sh, PTR/RDAP/Shodan
  InternetDB, MITRE CVE + CISA KEV, and public web/indexed LinkedIn/GitHub leads).
- `convert_currency`, `weather`: keyless live data (Frankfurter reference rates, Open-Meteo city
  weather).
- `now`, `calculate`, `convert_units`: the date and time (here or an IANA zone), exact
  arithmetic on a parsed expression (no `eval`), and unit conversion (length, mass, volume,
  speed, time, data, temperature).
- `show_on_screen`: sends clickable `http(s)` links, IPs, OSINT records, CVE IDs, or structured
  text directly to the Voice view's card over `kb.control` (`show_card`, stored in `localStorage`
  with rich formatting, category badges, copyable CVE/IP/code chips, link cards, Copy/Dismiss,
  and synchronized reveal when KB Assistant begins speaking), without opening the Chat view or reading
  raw URLs aloud.
- **Check-in greeting & ready chime**: the browser plays a short ready-to-listen chime the moment
  the agent enters `listening`, and resets the 15 s idle hang-up countdown after any spoken
  greeting finishes. The spoken greeting itself is configurable and toggleable in the Voice card
  (`greeting_enabled`, `greeting_text` in `/api/livekit/settings`); with a custom local voice
  (`custom_voice.py`), greetings and short phrases are cached per voice on disk (`voices/<id>/cache/*.pcm`,
  invalidated on `ref.wav` change) for instant playback, while longer replies stream sentence by
  sentence (`DEFAULT_STEPS=8`).
- **Unified multi-chat orchestration (Local & Cloud parity)**: with **General scope OFF** (the
  default) and a Gemini key configured, KB Assistant runs in Unified mode on *both* Local and Cloud
  engines: free-tier Gemini handles web search, OSINT, weather, timers, and lookups directly
  (zero chat tokens), while coding/project instructions route via `list_open_chats`,
  `send_to_chat`, `check_chat_status`, `stop_chat`, and `focus_chat` (current-first, staying on
  the current screen unless directed to focus, asking before creating a new chat, clarifying
  ambiguous matches, and asking before interrupting a busy background chat). With **General scope
  ON**, KB Assistant stays strictly in Gemini unless you explicitly target a chat.
- `set_timer`, `list_timers`, `cancel_timer`: a timer or reminder that KB Assistant speaks out loud
  when it's due. It lives in the page (`kb.timers` in `localStorage`, spoken by
  `static/live.js`), not in the call, because a one-request call hangs up right after the
  answer; it survives a reload and fires once even with several tabs open.

`max_tool_steps=6` (LiveKit's default is 3): a search plus a page or two that may block the
reader ran out mid-lookup, and the forced final step came back as an ignored tool call (silence).

## Gemini use today

`usage.py` counts every request the routed Gemini models make, per model, per day (the free
tier's limits are per model per day and reset at midnight Pacific). Only General mode calls
Gemini, so the count is the whole of KB Assistant's Gemini use; no prompt or answer is stored, only
numbers. A model refused with a per-day 429 is marked used up until the day turns and the router
sends the next question to the other Gemini model at once. The Voice view's General row shows
the day's requests per model (`gemini_today` in `GET /api/livekit/status`).

## Tests

```
.venv/bin/python -m pytest core/harness/livekit_agent/tests.py core/harness/live_api_tests.py
```

A real call was checked end to end on 2026-12-18: a throwaway harness, headless Chrome with a
spoken WAV as its microphone (`--use-file-for-fake-audio-capture`, which on macOS also needs
`--disable-features=AudioServiceSandbox`), the real LiveKit project and ElevenLabs voice, and the
stand-in `claude` as the chat. Verified: the greeting, the transcript reaching the chat, the
model's acknowledgment and brief spoken back, the camera frame reaching the prompt, and a
mid-call chat switch sending the next turn to the newly chosen chat.
