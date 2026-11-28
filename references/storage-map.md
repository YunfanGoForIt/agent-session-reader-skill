# Session storage map

Paths use `$HOME` (`~`). The executable is
`scripts/session_reader.py`; it uses only Python's standard library plus the `zstd`
CLI for compressed Codex/DSH logs.

## Source matrix

| Source key | Agent | Session entry point | Encoding |
|---|---|---|---|
| `kimi` | Kimi Code | `~/.kimi-code/sessions/<workspace>/<session>/agents/main/wire.jsonl` | JSONL event log |
| `dsh` | DSH / DeepSeek Harness | `~/.dsh/sessions/<workspace>/<session>/session.v4.jsonl.zstd` | Zstandard JSONL |
| `stepcode` | StepCode | `~/.stepcode/agent/sessions/<workspace>/<time>_<id>.jsonl` | JSONL |
| `antigravity` | Antigravity | `~/.gemini/antigravity/brain/<id>/.system_generated/logs/transcript_full.jsonl` | JSONL transcript |
| `workbuddy` | WorkBuddy | `~/.workbuddy/projects/<workspace>/<id>.jsonl` | JSONL |
| `mcode` | mcode / MiniMax Code | `~/.minimax/v2/sessions/<Y>/<M>/<D>/<time>-<dir>/messages.jsonl` | JSONL |
| `codex` | Codex | `~/.codex/sessions/<Y>/<M>/<D>/rollout-*.jsonl[.zst]` | JSONL / Zstandard JSONL |
| `claude` | Claude Code | `~/.claude/projects/<encoded-workspace>/<id>.jsonl` | JSONL |

Codex archives live in `~/.codex/archived_sessions/`. Kimi child-agent logs may exist
under the same session in `agents/<name>/wire.jsonl`; the reader deliberately chooses
`agents/main/wire.jsonl` for the primary conversation.

## Event shapes used by adapters

### Kimi Code

Users:

```json
{"type":"context.append_message","time":1795529275353,
 "message":{"role":"user","origin":{"kind":"user"},"content":[{"type":"text","text":"..."}]}}
```

Injections use `origin.kind != "user"` and are skipped by default.

Assistant output is in loop events:

```json
{"type":"context.append_loop_event","event":{"type":"content.part","part":{"type":"text","text":"..."}}}
```

Model reasoning uses `part.type = "think"`. Tool events use `tool.call` / `tool.result`.

### DSH

- `user/message` has `.data.source.kind`; only kind `user` is treated as a human turn.
- `assistant/message` has `.data.message.content`.
- Context snapshots, skill catalogs, and time context are also `user/message`, which is
  why the source-kind check matters.

### StepCode

`type=message` contains `.message.role` and `.message.content`. Tool results use
`role=toolResult`, so they are opt-in.

### Antigravity

`transcript_full.jsonl` events:

- `USER_INPUT` → `.content`
- `PLANNER_RESPONSE` → `.content`, `.thinking`, `.tool_calls`
- `GENERIC` → tool/system event, shown only with `--include-tools`

The per-conversation `.db` has Protobuf payloads in `steps.step_payload`; do not decode
it as text. `conversation_summaries.db` is useful for finding a title/ID.

### WorkBuddy

Message rows have top-level `type=message`, `.role`, `.content`, `.timestamp`.
The first user row can contain a long `<system-reminder data-role="user-context">`
wrapper. The real query is inside `<user_query>...</user_query>`; the reader extracts
it. The SQLite `~/.workbuddy/workbuddy.db` `sessions` table is metadata, not the full
transcript.

### mcode / MiniMax Code

Each session directory has `messages.jsonl` and `manifest.json`. The manifest is the
authoritative source for the public `mvs_...` session ID. User rows can also begin with
a `<system-reminder>` block; any actual query follows the closing tag and is extracted.
`manifest.json` also points to snapshots, reports, and tool outputs.

### Codex

Relevant records:

```json
{"type":"response_item","payload":{"type":"message","role":"user",
 "content":[{"type":"input_text","text":"..."}],
 "internal_chat_message_metadata_passthrough":{"content_item_kinds":["user.text"]}}}
```

Only `user.text` messages are real user turns. `plugins.recommendations`,
`agents_md.instructions`, and environment items are context. Assistant text uses
`output_text`. Compressed rollouts end in `.zst`; archives are separate.

### Claude Code

Top-level `type=user|assistant`, with `.message.role` and `.message.content`. Content
can be a string or a list of blocks. `isMeta=true` and sidechain rows are context /
sub-agent traffic and are skipped by default.

## Adding or fixing an adapter

1. Inspect only event structure first, not private content:
   ```bash
   jq -r '[.type, (.payload.type // "-"), (.message.role // "-")] | @tsv' FILE |
     sort | uniq -c
   ```
2. Add a discoverer in `DISCOVERERS` that returns `Session` objects.
3. Add a branch in `event_message()` that returns
   `{"role","text","timestamp"}`.
4. Add the source key to `SOURCE_ALIASES` and `SOURCE_NAMES`.
5. Re-test with `find`, `read`, `search`, truncation, and an ambiguous-prefix query.

Keep session files read-only. Compression is streamed to stdout; SQLite is not
required for normal reading.
