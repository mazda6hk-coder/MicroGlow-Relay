# Changelog

All notable changes to this project are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [2.11] - 2026-12-31

### Fixed

- The Codex and Claude connection switches no longer turn off when a session switches to another model in the client. Client-written `model` (and Codex's `web_search`) are excluded from the integration fingerprint; routing-critical keys stay strictly verified.

## [2.1] - 2026-12-28

### Fixed

- Requests use healthy channels from the selected provider first. An identically named model from another provider is used when the selected provider has no healthy eligible channel.
- A successful recovery probe restores preference within its own provider configuration and preserves requests explicitly directed to other providers.

## [2.0] - 2026-12-28

### Added

- Disruption history in Logs. Open the resolved count to see successful recoveries for the selected dates, including the model, failure category, providers and duration.

### Changed

- Logs now show Token usage, requests, success rate and resolved disruptions together, with a wider live log and clearly labeled status columns.
- Recent requests show the provider used for the request and the client name. Codex and Claude Code access switches reflect their active state.
- Same-model supplier switches use a short message naming the affected and receiving providers.

### Fixed

- Improved upstream retry handling, request accounting and shutdown behavior.
- Restored Linux startup, per-user data paths and desktop autostart. Linux update checks use the Linux AppImage feed.

## [1.8] - 2026-12-24

### Fixed

- **Same-name cross-supplier failover channels now send their own API key.**
  `_group_profile()` built the same-model group from the public profile view
  (`settings.profiles()`), which strips `secret` / `channel_secrets`. Peer
  channels therefore carried no `api_key`, so Relay sent no `Authorization`
  header and upstreams answered 401 (for example "API key is required in
  Authorization header" or "API 密钥无效"), surfacing in Codex as
  `unexpected status 401 Unauthorized`. Peers are now loaded with
  `include_key=True`, matching the legacy router path.
- Regression test: `SameModelKeyTests.test_peer_channel_carries_its_own_api_key`
  in `tests/test_failover_replay.py` routes a request to a same-model peer and
  asserts the peer receives its own `Bearer` key.

## [1.7] - 2026-12-15

### Added

- **Named-model failover across suppliers.** Profiles with the exact same
  upstream model name now form one failover group for direct slugs and friendly
  aliases too, rather than only for the legacy router model. Different upstream
  protocols are supported because the request is rebuilt for each profile.
- **Whole-turn replay before delivery.** Control-only SSE events such as
  `response.created` are buffered locally. A connection loss before any text or
  tool payload reaches the client causes the whole original context to be
  recomputed on a healthy peer. Once content has been delivered, Relay never
  splices another model's answer into that stream.
- **Visible recovery log and post-delivery health checks.** The Relay log shows
  the failed channel, the switch, the successful replay and the subsequent
  probe. A successful primary probe clears cooldown for later requests; a
  failed probe leaves the backup in service. Probes never rewrite a delivered
  answer or inject errors into the agent's event stream.
- `tests/test_failover_replay.py` covers full-context replay, cross-protocol
  recovery, successful and failed primary probes, restoring the original
  channel as preferred, and the no-mixed-stream boundary.

### Changed

- **Native catalog snapshot refreshed to Codex desktop 26.1212.** Adds
  `gpt-6.3-astra` passthrough and corrects the context windows for
  `gpt-6.2-sol`, `gpt-6.1-sol` and `gpt-6.1-terra` (500k, not 272k).
- `ResourcePoolNoMatchingBinding` is eligible for same-model failover.
- The Models heading and its summary now align with the list's inner text
  gutter (48 design px), rather than hugging the outer page edge.

## [1.6] - 2026-12-04

The Chat Completions adapter now follows the specification on the normal path.
Every compatibility concession was moved out of the request builder and into
an explicit, error-driven fallback: nothing is rewritten unless the upstream
rejects a field by name. This closes the remaining A/B/C items from the
protocol audit started in 1.5.

### Changed

- **Tool `parameters` are sent verbatim.** `oneOf`/`anyOf` branches are no
  longer merged into one object and `required` is no longer intersected; both
  rewrites silently turned mutually exclusive schemas into "anything goes".
  Schema collapsing survives only as the 400-driven `collapse_schema` path.
- **`tools[].function.strict` is forwarded.** It was dropped from every
  request before, disabling the caller's strict validation without a signal.
- **`developer` stays `developer`.** The role is no longer downgraded to
  `system`, which also relocated mid-conversation developer instructions.
- **No fabricated reasoning.** The fixed string
  "Continue with the recorded tool result." is gone; `reasoning_content` is
  echoed only when the previous turn's real reasoning text is available.
  Upstreams that insist on the field are repaired reactively.
- **One assistant turn is one message.** Text and `tool_calls` are no longer
  emitted as two consecutive assistant messages.
- **`max_completion_tokens`** is used for OpenAI reasoning models and
  `max_tokens` elsewhere (`max_tokens_field` overrides); a 400 swaps the field
  once and records the lesson.
- **Request-level fields are forwarded**: `temperature`, `top_p`,
  `presence_penalty`, `frequency_penalty`, `seed`, `stop`, `user`,
  `parallel_tool_calls`, `service_tier`, `metadata`, `store`, `logprobs`,
  `top_logprobs`; `text.format` becomes `response_format`; `reasoning.effort`
  becomes `reasoning_effort` for thinking models.
- **`stream_options.include_usage`** is requested so streaming turns report
  usage at all.

### Fixed

- **`finish_reason: "content_filter"`** maps to `incomplete` instead of
  `completed`.
- **Unknown or missing `finish_reason`** is no longer silently reported as
  completed: it is logged, and a turn with no output at all is delivered as
  `incomplete`.
- **`refusal` content** is relayed as Responses refusal parts instead of
  surfacing as an empty message.
- **Empty turns** (`stop` with zero output) report `incomplete`.
- **In-stream `{"error": ...}` events** surface the provider's own sentence
  instead of degrading into a generic `truncated_stream`.
- **Streams that end after the final `finish_reason` without sending
  `[DONE]`** are no longer rejected as truncated.
- **`n > 1`** relays choice `index == 0` only instead of concatenating
  candidates.
- **Non-streaming `choices[].message` responses** are parsed; upstream
  `total_tokens` is honoured; `completion_tokens_details.reasoning_tokens`
  reaches the client.
- **Shape lessons were never persisted.** `_upstream_stream` referenced
  `self.server.gateway` inside a module-level context manager, so every
  `record_shape_lesson` call raised `NameError` and was swallowed. Lessons now
  travel through an explicit `on_lesson` callback, and the new end-to-end test
  asserts they land in `shape_lessons`.

### Added

- `tests/test_chat_protocol_spec_full.py` — 27 assertions covering the full
  A/B/C audit list.
- `tests/test_chat_request_repair.py` — end-to-end replay against a mock
  upstream: 400 repair and replay, missing `[DONE]`, `content_filter`.

## [1.5] - 2026-12-04

Chat Completions adapter brought into line with the protocol specification.
Five concrete deviations were found by comparing the adapter against the
OpenAI Chat Completions reference and confirmed against live upstreams.

### Fixed

- **Images returned by a tool were stringified into the tool message.** The
  Chat Completions spec allows only text content parts in a `tool` message, so
  the adapter serialised the whole result array with `compact_json`, base64
  image included, and the upstream billed it as text. Measured on a live
  upstream with one 355 KB PNG: 324,462 prompt tokens before, 1,035 after.
  Images now travel in a `tool` placeholder plus a following `user` message,
  which is the shape the spec intends and which upstreams read as an image.
- **Tool-result text arrays were JSON-encoded instead of flattened.** The
  model was shown `[{"type":"input_text","text":...}]` rather than the output
  itself. Arrays are now flattened with the same helper already used for
  orphan outputs.
- **Legacy `delta.function_call` was dropped silently.** The spec still lists
  `function_call` as a valid (deprecated) `finish_reason` and delta form. An
  upstream using it produced a text-only turn with no error, no log entry and
  no usage anomaly — indistinguishable, from the outside, from a model that
  simply declined to act.
- **`finish_reason: "length"` was reported as `completed`.** Chat signals
  truncation with `length`; the Responses equivalent is `status: "incomplete"`
  with `incomplete_details`. Relaying the truncated turn as `completed` made
  clients treat a half sentence as a finished answer (with `max_tokens: 24`
  the model emitted an English reasoning fragment that became the reply).
- **Duplicate namespace declarations reached the upstream.** When Codex sends
  the same namespace both at the top level and inside `additional_tools`, the
  flattened child names collided and the upstream rejected the request with
  `Tool names must be unique`. De-duplication now covers `namespace`, not just
  `function` and `custom`.
- **Anthropic upstreams rejected `image_url` content parts.** The Chat and
  Anthropic paths share one intermediate message shape; the Anthropic converter
  only understood `input_image`, so any image on that path raised a protocol
  error. Both spellings now map to an Anthropic `image` block, and a tool-result
  image merges into the accompanying `tool_result` turn.

### Changed

- None of the above alters the request shape for text-only traffic; the
  no-image and no-tool-result paths are byte-identical to 1.4.

### Tests

- Added `test_chat_protocol_conformance` (15 cases, 38 assertions) covering
  each fix plus the Anthropic round trip. Router, tool-shape, carrier,
  namespace and orphan-output suites unchanged and green.

## [1.4] - 2026-11-24

Slug stabilisation and sub-agent input adaptation.

### Fixed

- **Configuration slugs are now frozen at first assignment.** Previously the slug
  was recomputed on every catalog export (model name plus an id suffix on
  collisions), so adding or removing a duplicate-named profile, or splitting a
  parent model into channels, could rename an existing profile and make recorded
  sessions fail with "model not found". Slugs are now persisted in the settings
  file and never recomputed. Older settings files without a slug are backfilled
  once on load using the previous algorithm, so an upgrade does not break
  existing sessions.
- **`agent_message` input type** used by Codex multi-agent dispatch is now folded
  into a plain user message for Chat Completions and Anthropic upstreams instead
  of being rejected by the input-type allowlist. The two text segments
  (`input_text` and `encrypted_content`) are preserved and annotated with sender
  and recipient session ids. Native passthrough keeps the original payload
  untouched.
- Installer: `installer/TelemetryConsent.iss` used `;` comments in a Pascal
  include, which made Inno Setup fail with `'BEGIN' expected`; switched to `//`.

### Tests

- Added `test_slug_stability` (10) and `test_agent_message` (12); router,
  native-passthrough and friendly-name suites unchanged and green.

## [1.3] - 2026-11-23

Native model passthrough. When no configured profile matches a native Codex
model name, Relay forwards the request to Codex's own official backend
(`chatgpt.com/backend-api/codex/responses`), authenticating with the ChatGPT
login already present in `~/.codex/auth.json`.

### Added

- Native passthrough: a session can use a native model as the orchestrator and
  third-party models for worker turns, without quitting Relay or editing config.
- Reasoning chains stay intact for native turns: `encrypted_content` round-trips
  because the same account produces and consumes it.
- Native catalog snapshot (`src/native_catalog.json.gz`, 11 entries) captured from
  `codex debug models --bundled`, so instruction layer and reasoning levels match
  what Codex itself ships. Refresh with `tools/capture_native_catalog.py`.

### Changed

- Native entries with no usable path are no longer exported to the model catalog.
- A ChatGPT backend `200` without `Content-Type` is now treated as a healthy
  stream instead of being misread as `502 not_sse`.
- Native 401/403 messages now say the Codex login expired or the plan does not
  include the model, instead of pointing at API-key configuration.

### Security

- `~/.codex/auth.json` is read on every native request and never written back.
- The native token is applied only in the passthrough branch. Requests to
  third-party providers never receive it; forwarded client headers come from a
  fixed allowlist that excludes `Authorization`.

## [1.2] - 2026-11-22

### Changed

- Model catalog is grouped by provider: entries from one provider are contiguous,
  sorted by model name, and provider blocks follow first-appearance order.
- Unified naming: `Provider｜Model` (previously `Provider · Model`); native models
  use `Native｜`.
- Removed the global "follow Relay" catalog entry. Models are chosen per session;
  the exported default model falls back to the currently selected profile, then
  the first available one.
- Native models merged into the same list, re-checked against
  `codex debug models --bundled` (11 entries, including GPT-6.2 / GPT-6.1 / GPT-6
  families).
- Restored the feedback entry (mailto) in the About card.

## [1.1] - 2026-11-21

### Fixed

- Tool-shape compatibility in three layers before reaching upstream: known
  rewrites (`custom`/freeform to function, collapse top-level `oneOf`/`anyOf`,
  fill missing `parameters`), a fallback that drops unknown private carriers, and
  one reactive retry when an upstream 400/422 points at tool fields.
- Window masking on borderless frames.

## [1.0] - 2026-11-19

First public source release. The Windows build was previously distributed as a
binary only; this release publishes the source, documentation and license files.

### Added

- Local gateway on `127.0.0.1:4141` (configurable) serving both OpenAI Responses
  and Anthropic Messages inbound protocols, with adapters for OpenAI Chat
  Completions, OpenAI Responses and Anthropic Messages upstreams.
- Endpoints: `POST /v1/responses`, `POST /v1/messages`,
  `POST /v1/messages/count_tokens` (local estimate), `GET /v1/models`,
  `GET /health`.
- Streaming, tool calls (including parallel tool calls), reasoning/thinking
  blocks, image input and prompt-caching passthrough where the upstream supports
  them.
- Per-channel retry before the response starts, weighted random selection across
  channels, failure cooldown, and automatic failover to another channel when the
  response has not started.
- One-click integration and restore for `~/.codex/config.toml` and
  `~/.claude/settings.json`, with backups and drift detection.
- API key and local access token encryption with Windows DPAPI.
- Trip Token: two independent subtotals (A/B) scoped to All / Codex / Claude,
  with naming, a 10-second undo after reset, and automatic ledger entries.
- Eight interface languages: 简体中文, 繁體中文, English, Deutsch, 日本語, ไทย,
  Español, 한국어.
- Four seasonal skins with day and night palettes (eight combinations).
- Opt-in anonymous daily aggregate statistics; automatic update check.

### Known limitations

- Windows only in this release. A Linux copy exists in the internal tree but has
  not been regression-tested or released; this repository does not claim Linux
  support.
- The installer (`MicroGlow-Relay-1.0-Setup.exe`) is not code-signed. Windows
  SmartScreen may warn. Verify the published SHA-256.
- The Windows build is packaged with PyInstaller **onefile**. The LGPL-3.0
  obligations of the bundled Qt/PySide6 libraries are described in
  `THIRD_PARTY_NOTICES.md`; the replacement/relinking question is not yet
  confirmed with counsel.
- Reasoning text is cached locally for up to 7 days (max 2000 entries) to support
  multi-turn continuation. Request and response bodies themselves are not stored.
- Upstream errors are stored as a redacted, truncated excerpt (max 800
  characters) in the local usage log.
- Some builder-side tests (`test_ui3.py`) contain stale assertions and may stop
  the full `build-app.ps1` pipeline. The unit tests relevant to the gateway pass.
- Cross-model session continuation is planned, not implemented.

[1.0]: https://github.com/mazda6hk-coder/MicroGlow-Relay/releases/tag/v1.0

[1.3]: https://github.com/mazda6hk-coder/MicroGlow-Relay/releases/tag/v1.3
[1.2]: https://github.com/mazda6hk-coder/MicroGlow-Relay/releases/tag/v1.2
[1.1]: https://github.com/mazda6hk-coder/MicroGlow-Relay/releases/tag/v1.1
[1.4]: https://github.com/mazda6hk-coder/MicroGlow-Relay/releases/tag/v1.4
