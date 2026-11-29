# Agent Session Reader Skill

English | [简体中文](README.zh-CN.md)

Read, search, and cross-reference conversations from local AI coding agents on macOS —
using only a session ID.

Different agents store histories in incompatible JSONL, compressed JSONL, SQLite, and
Protobuf formats. Agent Session Reader normalizes them into one read-only
user/assistant transcript.

## Supported agents

| Source | Agent | Storage |
|---|---|---|
| `kimi` | Kimi Code | JSONL event log |
| `dsh` | DSH / DeepSeek Harness | Zstandard-compressed JSONL |
| `stepcode` | StepCode | JSONL |
| `antigravity` | Antigravity | JSONL transcript, or SQLite app data |
| `workbuddy` | WorkBuddy | JSONL |
| `mcode` | mcode / MiniMax Code | JSONL |
| `codex` | Codex | JSONL or Zstandard-compressed JSONL |
| `claude` | Claude Code | JSONL |

## Features

- Find a session by full ID or unique prefix, without knowing which agent created it.
- Read a normalized Markdown transcript with user and assistant turns.
- Search inside long sessions and return contextual matches.
- Continue long transcripts with character-based pagination.
- Exclude system prompts, environment injections, tool calls, and model thinking by
  default.
- Recover real user queries from agent-specific context wrappers.
- Compare sessions across agents.
- Never edits, moves, compacts, or re-indexes source sessions.

## Requirements

- macOS
- Python 3
- `zstd` for compressed DSH/Codex sessions

## Install as an Agent Skill

The canonical location is:

```text
~/.agents/skills/agent-session-reader/
```

Clone the repository there:

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/YunfanGoForIt/agent-session-reader-skill.git \
  ~/.agents/skills/agent-session-reader
```

> The GitHub repository is named `agent-session-reader-skill`, while the Skill
> identifier and canonical directory remain `agent-session-reader`.

Some agents discover `~/.agents/skills` directly. Others use their own skill directory;
symlink the canonical copy where needed:

```bash
ln -s ../../.agents/skills/agent-session-reader ~/.claude/skills/agent-session-reader
ln -s ../../.agents/skills/agent-session-reader ~/.codex/skills/agent-session-reader
ln -s ../../.agents/skills/agent-session-reader ~/.workbuddy/skills/agent-session-reader
ln -s ../../../.agents/skills/agent-session-reader ~/.gemini/config/skills/agent-session-reader
ln -s ../../.agents/skills/agent-session-reader ~/.minimax/skills/agent-session-reader
```

DSH and StepCode can load it explicitly:

```bash
dsh --skill ~/.agents/skills/agent-session-reader
step --skill ~/.agents/skills/agent-session-reader
```

## Usage

```bash
SCRIPT=~/.agents/skills/agent-session-reader/scripts/session_reader.py

# List recent sessions across all agents
python3 "$SCRIPT" list --limit 20

# Locate a session by full ID or unique prefix
python3 "$SCRIPT" find "<SESSION_ID>"

# Read the normalized conversation
python3 "$SCRIPT" read "<SESSION_ID>" --max-chars 60000

# Continue after truncation
python3 "$SCRIPT" read "<SESSION_ID>" --offset 60000 --max-chars 60000

# Search inside one session
python3 "$SCRIPT" search "<SESSION_ID>" "keyword" --context 180

# Include context, tools, or model thinking
python3 "$SCRIPT" read "<SESSION_ID>" --include-injected
python3 "$SCRIPT" read "<SESSION_ID>" --include-tools
python3 "$SCRIPT" read "<SESSION_ID>" --include-thinking

# Restrict detection to one agent
python3 "$SCRIPT" list --source codex --limit 10
python3 "$SCRIPT" read "<SESSION_ID>" --source claude
```

The first output section contains source metadata:

```text
# Session <id>
- Source: Codex
- File: `/path/to/session.jsonl`
- Modified: 2026-11-29T00:00:00+08:00
- Messages: 24
```

## How default filtering works

By default, only actual user and assistant text is included:

- Codex plugin recommendations and environment instructions are skipped using
  `content_item_kinds=user.text`.
- WorkBuddy and mcode `<system-reminder>` wrappers are unwrapped to their real user
  query.
- Antigravity `<USER_REQUEST>` wrappers are unwrapped.
- Kimi Code assistant text is reconstructed from `content.part` loop events.
- Tool calls, tool results, metadata, and system context are opt-in.

## Safety

Session histories are private. Review transcript contents before sharing them. The tool
is read-only and does not read authentication files, but sessions can contain source
code, local paths, private URLs, or secrets that appeared in earlier conversations.

## Structure

```text
SKILL.md                       Agent Skill instructions
README.md                      English guide
README.zh-CN.md                Chinese guide
scripts/session_reader.py      Cross-agent parser and CLI
references/storage-map.md      Storage formats and adapter maintenance
```

## Adding an agent

See [references/storage-map.md](references/storage-map.md). Each adapter needs:

1. A discoverer that returns session candidates.
2. An event normalizer that returns role, text, and timestamp.
3. A source key and display name.
