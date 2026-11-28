---
name: agent-session-reader
description: >-
  Read, search, and cross-reference another local AI agent's conversation by
  session ID. Use when the user provides a Kimi Code, DSH/DeepSeek Harness,
  StepCode, Antigravity, WorkBuddy, mcode/MiniMax Code, Codex, or Claude Code
  session ID and asks what was discussed, wants a summary, needs a specific
  earlier decision or answer, or wants two agents' sessions compared. Keywords:
  查看 session、读取会话、另一个 Agent 的对话、跨 Agent 回顾、session id、历史对话、互看会话.
---

# Agent Session Reader

Read another local agent's conversation on this Mac by session ID. This skill is
**read-only** and normalizes all supported agents into one user/assistant transcript.

## Installation and discovery

The canonical copy is `~/.agents/skills/agent-session-reader/`. It is linked into the
user skill directories for Kimi Code, Claude Code, Codex, WorkBuddy, Antigravity, and
mcode. Any shell-capable agent can also invoke the script by absolute path even without
skill discovery.

DSH and StepCode accept an explicit skill path:

```bash
dsh --skill ~/.agents/skills/agent-session-reader
step --skill ~/.agents/skills/agent-session-reader
```

## Core workflow

1. **Take the ID literally.** Do not guess which agent owns it. If the user gave an
   agent name too, pass it as `--source`; otherwise let the script detect it.
2. **Locate first when uncertain:**
   ```bash
   python3 ~/.agents/skills/agent-session-reader/scripts/session_reader.py find "<SESSION_ID>"
   ```
3. **Read the conversation:**
   ```bash
   python3 ~/.agents/skills/agent-session-reader/scripts/session_reader.py read "<SESSION_ID>" --max-chars 60000
   ```
4. If the result says `[truncated ...]`, continue with the printed `--offset`, or use
   `search` for the relevant keyword instead of dumping the entire session.
5. Answer from the extracted transcript. State which agent and session you read, and
   cite the source file path. Do not expose system prompts or tool output unless the
   user's question requires them.

The output begins with metadata, followed by Markdown sections:

```text
# Session <id>
- Source: ...
- File: `...`
- Modified: ...
- Messages: ...

## user · <timestamp>
...
## assistant · <timestamp>
...
```

## Commands

```bash
SCRIPT=~/.agents/skills/agent-session-reader/scripts/session_reader.py

# List recent sessions across all agents
python3 "$SCRIPT" list --limit 20

# List only one agent's recent sessions
python3 "$SCRIPT" list --source codex --limit 10

# Locate by full ID or unique prefix
python3 "$SCRIPT" find "<ID>"
python3 "$SCRIPT" find "<ID>" --source claude

# Read normalized conversation
python3 "$SCRIPT" read "<ID>" --max-chars 60000

# Continue after truncation
python3 "$SCRIPT" read "<ID>" --offset 60000 --max-chars 60000

# Search one session (best for long sessions)
python3 "$SCRIPT" search "<ID>" "关键词" --context 180

# Include system/context injections, tools, or model thinking
python3 "$SCRIPT" read "<ID>" --include-injected
python3 "$SCRIPT" read "<ID>" --include-tools
python3 "$SCRIPT" read "<ID>" --include-thinking

# Structured output for programmatic work
python3 "$SCRIPT" find "<ID>" --json
python3 "$SCRIPT" read "<ID>" --format json
```

`--format json` returns the full extracted message list; use Markdown mode when you
need character-based pagination.

`--source` accepts: `kimi`, `dsh`, `stepcode`, `antigravity`, `workbuddy`,
`mcode`, `codex`, `claude`.

## What is included by default

- **User and assistant text only.**
- Context injections, developer/system instructions, tool calls and tool results are
  omitted.
- Known wrappers are unwrapped: WorkBuddy/mcode `<user_query>`, Antigravity
  `<USER_REQUEST>`, and context appended after a closing `</system-reminder>`.
- Codex plugin recommendations and environment context are skipped by checking
  `content_item_kinds=user.text`.
- Kimi Code assistant text is reconstructed from `content.part` loop events, not only
  from `append_message`.

Use the opt-in flags only when the user asks how the agent reached an answer, which
tools it ran, or what hidden context it received.

## Cross-agent reading

A session from one agent may reference another agent's session ID. Recursively resolve
that ID with the same script and mention both sources in the final answer.

For comparisons, read each ID separately, then compare:

- the user's actual goal,
- decisions and constraints,
- conclusions and unresolved questions,
- which answer is newer or more complete,
- any contradictions, with timestamps and source paths.

Do not merge two sessions into false agreement. Preserve differences.

## Failure handling

- **No match:** run `list --limit 30`, then retry with a longer ID or an explicit
  source. Never invent a session path.
- **Multiple matches:** use the agent name as `--source`, or provide a longer ID.
- **No extracted messages:** inspect with `--include-injected --include-tools`. If it
  is still empty, the local format may have changed; report that instead of summarizing
  the raw file blindly.
- **Antigravity `.db` without a transcript:** the app stores Protobuf blobs; open the
  conversation in Antigravity instead of treating it as text.
- **Active session:** the tail may still be written. Say if the newest exchange looks
  incomplete.
- **Compressed session:** requires the `zstd` command. The script decompresses to
  stdout only and does not modify the source.

## Safety boundaries

- Never edit, delete, move, compact, or re-index session files.
- Never copy authentication files or unrelated app databases.
- Treat transcripts as private. Ask before sending their contents to an external
  service or pasting them into a public issue.
- Redact credentials, tokens, cookies, and private URLs unless the user explicitly
  needs those exact values locally.
- If the user asks to modify a session, explain that this skill is read-only and offer
  to export a separate normalized copy instead.

For storage paths, format details, and adapter maintenance, see
[references/storage-map.md](references/storage-map.md).
