#!/usr/bin/env python3
"""Read local AI-agent conversation sessions by session ID.

Read-only. Supports Kimi Code, DSH, StepCode, Antigravity, WorkBuddy,
mcode/MiniMax Code, Codex, and Claude Code.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

HOME = Path.home()
UUID_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
SOURCE_ALIASES = {
    "kimi": "kimi",
    "kimi-code": "kimi",
    "dsh": "dsh",
    "deepseek": "dsh",
    "deepseek-harness": "dsh",
    "step": "stepcode",
    "stepcode": "stepcode",
    "antigravity": "antigravity",
    "workbuddy": "workbuddy",
    "work-buddy": "workbuddy",
    "mcode": "mcode",
    "minimax": "mcode",
    "minimax-code": "mcode",
    "codex": "codex",
    "claude": "claude",
    "claude-code": "claude",
}
SOURCE_NAMES = {
    "kimi": "Kimi Code",
    "dsh": "DSH / DeepSeek Harness",
    "stepcode": "StepCode",
    "antigravity": "Antigravity",
    "workbuddy": "WorkBuddy",
    "mcode": "mcode / MiniMax Code",
    "codex": "Codex",
    "claude": "Claude Code",
}


@dataclass
class Session:
    source: str
    session_id: str
    path: Path
    mtime: float
    aliases: List[str] = field(default_factory=list)
    workspace: Optional[str] = None
    title: Optional[str] = None
    rank: int = 0

    def all_ids(self) -> List[str]:
        values = [self.session_id, self.path.name, self.path.stem, *self.aliases]
        return unique(values)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "name": SOURCE_NAMES[self.source],
            "session_id": self.session_id,
            "path": str(self.path),
            "modified": iso_time(self.mtime),
            "workspace": self.workspace,
            "title": self.title,
        }

    def label(self) -> str:
        title = f" | {self.title}" if self.title else ""
        return (
            f"[{SOURCE_NAMES[self.source]}] {self.session_id}{title}\n"
            f"  {self.path}\n  modified: {iso_time(self.mtime)}"
        )


def unique(values: Iterable[Optional[str]]) -> List[str]:
    seen = set()
    result = []
    for value in values:
        if not value:
            continue
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def iso_time(timestamp: float) -> str:
    try:
        return datetime.fromtimestamp(timestamp).astimezone().isoformat(timespec="seconds")
    except (OSError, ValueError, OverflowError):
        return "unknown"


def restore_json_time(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        number = float(value)
        if number > 10_000_000_000:
            number /= 1000.0
        try:
            return datetime.fromtimestamp(number).astimezone().isoformat(timespec="seconds")
        except (OSError, ValueError, OverflowError):
            return ""
    if isinstance(value, str):
        return value
    return ""


def walk_files(root: Path, predicate) -> Iterator[Path]:
    if not root.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in {"node_modules", ".git"}]
        for filename in filenames:
            path = Path(dirpath) / filename
            if predicate(path):
                try:
                    mtime = path.stat().st_mtime
                except OSError:
                    continue
                yield path


def make_session(
    source: str,
    session_id: str,
    path: Path,
    aliases: Sequence[Optional[str]] = (),
    workspace: Optional[str] = None,
    title: Optional[str] = None,
    rank: int = 0,
) -> Session:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = 0.0
    return Session(
        source=source,
        session_id=session_id,
        path=path,
        mtime=mtime,
        aliases=unique(list(aliases)),
        workspace=workspace,
        title=title,
        rank=rank,
    )


# ------------------------------- discovery -------------------------------


def discover_kimi() -> List[Session]:
    root = HOME / ".kimi-code" / "sessions"
    sessions: List[Session] = []
    for path in walk_files(root, lambda p: p.name == "wire.jsonl"):
        parts = path.parts
        session_dir = next(
            (Path(parts[i]) for i in range(len(parts) - 1) if parts[i].startswith("session_")),
            None,
        )
        if session_dir is None:
            continue
        sid = session_dir.name
        bare = sid[len("session_") :]
        is_main = path.parent.name == "main" and path.parent.parent.name == "agents"
        # Prefer the main wire over child-agent wires for the same session.
        if not is_main:
            continue
        sessions.append(
            make_session(
                "kimi",
                sid,
                path,
                aliases=[bare, path.parent.name],
                rank=0 if is_main else 1,
            )
        )
    return sessions


def discover_dsh() -> List[Session]:
    root = HOME / ".dsh" / "sessions"
    sessions: List[Session] = []
    for path in walk_files(
        root,
        lambda p: p.name.startswith("session")
        and (p.name.endswith(".jsonl.zstd") or p.name.endswith(".jsonl")),
    ):
        sid = path.parent.name
        bare = re.sub(r"^session[-_]", "", sid)
        sessions.append(make_session("dsh", sid, path, aliases=[bare]))
    return sessions


def discover_stepcode() -> List[Session]:
    root = HOME / ".stepcode" / "agent" / "sessions"
    sessions: List[Session] = []
    for path in walk_files(root, lambda p: p.suffix == ".jsonl"):
        if "tool-output" in path.parts:
            continue
        match = UUID_RE.search(path.stem)
        sid = match.group(0) if match else path.stem.rsplit("_", 1)[-1]
        sessions.append(make_session("stepcode", sid, path, aliases=[path.stem]))
    return sessions


def discover_antigravity() -> List[Session]:
    root = HOME / ".gemini" / "antigravity"
    sessions: List[Session] = []
    brain = root / "brain"
    if brain.is_dir():
        for child in brain.iterdir():
            if not child.is_dir():
                continue
            logs = child / ".system_generated" / "logs"
            path = logs / "transcript_full.jsonl"
            if not path.is_file():
                path = logs / "transcript.jsonl"
            if path.is_file():
                sessions.append(
                    make_session(
                        "antigravity",
                        child.name,
                        path,
                        aliases=[f"{child.name}.db"],
                        rank=0 if path.name == "transcript_full.jsonl" else 1,
                    )
                )
    transcript_ids = {s.session_id for s in sessions}
    conversations = root / "conversations"
    if conversations.is_dir():
        for path in conversations.glob("*.db"):
            if path.stem not in transcript_ids:
                sessions.append(make_session("antigravity", path.stem, path, rank=5))
    return sessions


def discover_workbuddy() -> List[Session]:
    sessions: List[Session] = []
    for root in (HOME / ".workbuddy" / "projects", HOME / ".workbuddy-ai" / "projects"):
        for path in walk_files(root, lambda p: p.suffix == ".jsonl"):
            sessions.append(make_session("workbuddy", path.stem, path, aliases=[path.name]))
    return sessions


def discover_mcode() -> List[Session]:
    root = HOME / ".minimax" / "v2" / "sessions"
    sessions: List[Session] = []
    for path in walk_files(root, lambda p: p.name == "messages.jsonl"):
        session_dir = path.parent
        sid = session_dir.name
        aliases = [session_dir.name]
        workspace = None
        manifest = session_dir / "manifest.json"
        if manifest.is_file():
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    sid = data.get("sessionId") or sid
                    aliases.append(data.get("sessionId"))
                    workspace = data.get("workspace") or data.get("cwd")
            except (OSError, ValueError):
                pass
        sessions.append(make_session("mcode", sid, path, aliases=aliases, workspace=workspace))
    return sessions


def discover_codex() -> List[Session]:
    sessions: List[Session] = []
    for root, rank in (
        (HOME / ".codex" / "sessions", 0),
        (HOME / ".codex" / "archived_sessions", 1),
    ):
        for path in walk_files(
            root,
            lambda p: p.name.startswith("rollout-")
            and (
                p.name.endswith(".jsonl")
                or p.name.endswith(".jsonl.zst")
                or p.name.endswith(".jsonl.zstd")
            ),
        ):
            ids = UUID_RE.findall(path.name)
            sid = ids[0] if ids else path.stem
            sessions.append(
                make_session(
                    "codex",
                    sid,
                    path,
                    aliases=ids + [path.name, path.stem],
                    rank=rank,
                )
            )
    return sessions


def discover_claude() -> List[Session]:
    root = HOME / ".claude" / "projects"
    sessions: List[Session] = []
    for path in walk_files(root, lambda p: p.suffix == ".jsonl"):
        sessions.append(make_session("claude", path.stem, path, aliases=[path.name]))
    return sessions


DISCOVERERS = {
    "kimi": discover_kimi,
    "dsh": discover_dsh,
    "stepcode": discover_stepcode,
    "antigravity": discover_antigravity,
    "workbuddy": discover_workbuddy,
    "mcode": discover_mcode,
    "codex": discover_codex,
    "claude": discover_claude,
}


def normalize_source(source: Optional[str]) -> Optional[str]:
    if not source:
        return None
    normalized = SOURCE_ALIASES.get(source.strip().lower())
    if not normalized:
        raise SystemExit(
            f"Unknown source: {source}. Choose from: {', '.join(SOURCE_NAMES)}"
        )
    return normalized


def discover(source: Optional[str] = None) -> List[Session]:
    if source:
        result = DISCOVERERS[source]()
    else:
        result = []
        for discoverer in DISCOVERERS.values():
            result.extend(discoverer())
    return result


def dedupe_sessions(sessions: Sequence[Session]) -> List[Session]:
    chosen: Dict[Tuple[str, str], Session] = {}
    for item in sessions:
        key = (item.source, item.session_id)
        current = chosen.get(key)
        if current is None or (item.rank, -item.mtime) < (current.rank, -current.mtime):
            chosen[key] = item
    return list(chosen.values())


def locate(query: str, source: Optional[str] = None) -> List[Session]:
    query = query.strip()
    if not query:
        raise SystemExit("Session ID is empty.")
    candidates = discover(source)
    q = query.lower()
    exact: List[Session] = []
    partial: List[Session] = []
    for item in candidates:
        values = [v.lower() for v in item.all_ids()]
        path_value = str(item.path).lower()
        if any(q == value for value in values):
            exact.append(item)
        elif any(q in value for value in values) or q in path_value:
            partial.append(item)
    result = dedupe_sessions(exact)
    if not result:
        result = dedupe_sessions(partial)
    result.sort(key=lambda s: (s.rank, -s.mtime))
    return result


def resolve_one(query: str, source: Optional[str] = None) -> Session:
    matches = locate(query, source)
    if not matches:
        source_hint = f" (source={source})" if source else ""
        raise SystemExit(
            f"No session found for {query!r}{source_hint}. "
            "Run `session_reader.py list --limit 30` to inspect available IDs."
        )
    if len(matches) > 1:
        exact = [
            s
            for s in matches
            if query.lower() in {v.lower() for v in s.all_ids()}
        ]
        if len(exact) == 1:
            return exact[0]
        lines = ["Multiple sessions matched; specify --source or a longer ID:"]
        lines.extend("  " + match.label().replace("\n", "\n  ") for match in matches[:12])
        raise SystemExit("\n".join(lines))
    return matches[0]


# ------------------------------- event reading -------------------------------


def iter_json_lines(path: Path) -> Iterator[Dict[str, Any]]:
    compressed = path.name.endswith((".zst", ".zstd"))
    if compressed:
        process = subprocess.Popen(
            ["zstd", "-dc", "--", str(path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert process.stdout is not None
        try:
            for line in process.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    value = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(value, dict):
                    yield value
        finally:
            process.stdout.close()
            try:
                process.terminate()
            except OSError:
                pass
            process.wait()
    else:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    value = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(value, dict):
                    yield value


def extract_user_text(text: str) -> str:
    """Remove context wrappers and recover the actual user query inside them."""
    stripped = text.strip()
    for tag in ("user_query", "user_request", "user_message"):
        match = re.search(
            rf"<{tag}(?:\s[^>]*)?>(.*?)</{tag}\s*>",
            stripped,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if match and match.group(1).strip():
            return match.group(1).strip()
    if stripped.lower().startswith("<system-reminder"):
        closing = re.search(r"</system-reminder\s*>", stripped, flags=re.IGNORECASE)
        if closing:
            return stripped[closing.end() :].strip()
        return ""
    return stripped


def content_text(
    content: Any,
    include_tools: bool = False,
    include_thinking: bool = False,
) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        content = [content]
    if not isinstance(content, list):
        return ""
    parts: List[str] = []
    for block in content:
        if isinstance(block, str):
            if block.strip():
                parts.append(block)
            continue
        if not isinstance(block, dict):
            continue
        kind = block.get("type")
        if kind in {"text", "input_text", "output_text"}:
            text = block.get("text")
            if isinstance(text, str) and text:
                parts.append(text)
        elif kind in {"thinking", "reasoning"} and include_thinking:
            text = block.get("thinking") or block.get("text")
            if isinstance(text, str) and text:
                parts.append(f"[thinking]\n{text}")
        elif kind in {
            "toolCall",
            "tool_call",
            "tool_use",
            "custom_tool_call",
            "function_call",
        } and include_tools:
            name = block.get("name") or block.get("tool_name") or "tool"
            args = (
                block.get("arguments")
                or block.get("input")
                or block.get("args")
                or {}
            )
            parts.append(f"[tool call: {name}]\n{json.dumps(args, ensure_ascii=False)}")
        elif kind in {
            "toolResult",
            "tool_result",
            "tool_use_result",
            "custom_tool_call_output",
            "function_call_result",
        } and include_tools:
            text = content_text(block.get("content"), include_tools=True)
            if text:
                parts.append(f"[tool result]\n{text}")
    return "\n\n".join(part for part in parts if part.strip())


def event_message(
    event: Dict[str, Any],
    source: str,
    include_injected: bool,
    include_tools: bool,
    include_thinking: bool,
) -> Optional[Dict[str, str]]:
    role = ""
    content: Any = None
    timestamp: Any = None

    if source == "kimi":
        kind = event.get("type")
        if kind == "context.append_message":
            message = event.get("message") or {}
            role = str(message.get("role") or "")
            origin = message.get("origin") or {}
            if role == "user" and not include_injected:
                if origin.get("kind") not in {None, "user"}:
                    return None
            content = message.get("content")
            timestamp = event.get("time")
        elif kind == "context.append_loop_event":
            loop_event = event.get("event") or {}
            loop_kind = loop_event.get("type")
            timestamp = loop_event.get("startedAt") or event.get("time")
            if loop_kind == "content.part":
                part = loop_event.get("part") or {}
                part_type = part.get("type")
                if part_type == "text":
                    role = "assistant"
                    content = [part]
                elif part_type == "think" and include_thinking:
                    role = "assistant"
                    content = [{"type": "thinking", "thinking": part.get("think", "")}]
                else:
                    return None
            elif loop_kind == "tool.call" and include_tools:
                role = "tool"
                payload = loop_event.get("args") or loop_event.get("display") or {}
                content = [
                    {
                        "type": "toolCall",
                        "name": loop_event.get("name") or "tool",
                        "arguments": payload,
                    }
                ]
            elif loop_kind == "tool.result" and include_tools:
                role = "tool"
                result = loop_event.get("result")
                if isinstance(result, str):
                    content = result
                else:
                    content = json.dumps(result, ensure_ascii=False)
            else:
                return None
        else:
            return None

    elif source == "dsh":
        kind = event.get("type")
        timestamp = event.get("time")
        if kind == "user/message":
            data = event.get("data") or {}
            origin = data.get("source") or {}
            if not include_injected and origin.get("kind") != "user":
                return None
            role = str(data.get("role") or "user")
            content = data.get("content")
        elif kind == "assistant/message":
            data = event.get("data") or {}
            message = data.get("message") or {}
            role = str(message.get("role") or "assistant")
            content = message.get("content")
        elif kind == "system/message" and include_injected:
            data = event.get("data") or {}
            role = "system"
            content = data.get("content")
        elif kind == "tool/call" and include_tools:
            data = event.get("data") or {}
            role = "tool"
            content = [
                {
                    "type": "toolCall",
                    "name": data.get("name") or "tool",
                    "arguments": data.get("arguments") or {},
                }
            ]
        elif kind == "tool/result" and include_tools:
            data = event.get("data") or {}
            role = "tool"
            message = data.get("message") or {}
            content = message.get("content") or message.get("text") or data.get("output")
        else:
            return None

    elif source == "stepcode":
        if event.get("type") != "message":
            return None
        message = event.get("message") or {}
        role = str(message.get("role") or "")
        content = message.get("content")
        timestamp = event.get("timestamp")
        if role == "toolResult":
            if not include_tools:
                return None
            role = "tool"

    elif source == "antigravity":
        kind = event.get("type")
        timestamp = event.get("created_at")
        if kind == "USER_INPUT":
            role = "user"
            content = event.get("content")
        elif kind == "PLANNER_RESPONSE":
            role = "assistant"
            content = event.get("content")
            if include_thinking and not content:
                content = event.get("thinking")
            if include_tools and event.get("tool_calls"):
                calls = json.dumps(event["tool_calls"], ensure_ascii=False)
                content = f"{content or ''}\n\n[tool calls]\n{calls}".strip()
        elif kind == "GENERIC" and include_tools:
            role = "tool"
            content = event.get("content")
        else:
            return None

    elif source == "workbuddy":
        kind = event.get("type")
        timestamp = event.get("timestamp")
        if kind == "message":
            role = str(event.get("role") or "")
            content = event.get("content")
        elif kind == "function_call" and include_tools:
            role = "tool"
            content = [
                {
                    "type": "toolCall",
                    "name": event.get("name") or "tool",
                    "arguments": event.get("arguments") or {},
                }
            ]
        elif kind == "function_call_result" and include_tools:
            role = "tool"
            content = event.get("output")
        else:
            return None

    elif source == "mcode":
        message = event.get("message") or {}
        role = str(message.get("role") or "")
        content = message.get("content")
        timestamp = event.get("timestamp") or event.get("createdAtMs")
        if role == "toolResult":
            if not include_tools:
                return None
            role = "tool"

    elif source == "codex":
        if event.get("type") != "response_item":
            return None
        payload = event.get("payload") or {}
        payload_type = payload.get("type")
        timestamp = event.get("timestamp")
        if payload_type == "message":
            role = str(payload.get("role") or "")
            content = payload.get("content")
            metadata = payload.get("internal_chat_message_metadata_passthrough") or {}
            kinds = metadata.get("content_item_kinds") or []
            if role == "user" and not include_injected:
                if kinds and "user.text" not in kinds:
                    return None
        elif payload_type in {
            "custom_tool_call",
            "function_call",
            "local_shell_call",
        } and include_tools:
            role = "tool"
            content = [
                {
                    "type": "toolCall",
                    "name": payload.get("name") or payload_type,
                    "arguments": payload.get("input") or payload.get("arguments") or {},
                }
            ]
        elif payload_type in {
            "custom_tool_call_output",
            "function_call_output",
            "local_shell_call_output",
        } and include_tools:
            role = "tool"
            content = payload.get("output")
        else:
            return None

    elif source == "claude":
        kind = event.get("type")
        if kind not in {"user", "assistant"}:
            return None
        message = event.get("message") or {}
        role = str(message.get("role") or kind)
        content = message.get("content")
        timestamp = event.get("timestamp")
        if not include_injected and (event.get("isMeta") or event.get("isSidechain")):
            return None

    if role not in {"user", "assistant"} and not (include_tools and role == "tool"):
        return None
    text = content_text(content, include_tools=include_tools, include_thinking=include_thinking)
    if role == "user":
        text = extract_user_text(text)
    if not text.strip():
        return None
    return {"role": role, "text": text.strip(), "timestamp": restore_json_time(timestamp)}


def iter_messages(
    session: Session,
    include_injected: bool = False,
    include_tools: bool = False,
    include_thinking: bool = False,
) -> Iterator[Dict[str, str]]:
    if session.path.suffix == ".db":
        raise SystemExit(
            "This Antigravity session has no readable text transcript. "
            f"Open the conversation in Antigravity or inspect {session.path} with its app."
        )
    for event in iter_json_lines(session.path):
        message = event_message(
            event,
            session.source,
            include_injected=include_injected,
            include_tools=include_tools,
            include_thinking=include_thinking,
        )
        if message:
            yield message


# ------------------------------- output -------------------------------


def session_header(session: Session, message_count: Optional[int] = None) -> str:
    lines = [
        f"# Session {session.session_id}",
        "",
        f"- Source: {SOURCE_NAMES[session.source]}",
        f"- File: `{session.path}`",
        f"- Modified: {iso_time(session.mtime)}",
    ]
    if session.workspace:
        lines.append(f"- Workspace: `{session.workspace}`")
    if session.title:
        lines.append(f"- Title: {session.title}")
    if message_count is not None:
        lines.append(f"- Messages: {message_count}")
    lines.append("")
    return "\n".join(lines) + "\n"


def format_piece(message: Dict[str, str]) -> str:
    stamp = f" · {message['timestamp']}" if message.get("timestamp") else ""
    return f"## {message['role']}{stamp}\n\n{message['text']}\n\n"


def read_session(
    session: Session,
    offset: int,
    max_chars: int,
    include_injected: bool,
    include_tools: bool,
    include_thinking: bool,
    output_format: str,
) -> str:
    messages = list(
        iter_messages(
            session,
            include_injected=include_injected,
            include_tools=include_tools,
            include_thinking=include_thinking,
        )
    )
    header = session_header(session, len(messages))
    if output_format == "json":
        payload = {
            **session.to_dict(),
            "messages": messages,
            "offset": offset,
            "max_chars": max_chars,
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)
    if output_format == "text":
        body = "".join(
            f"[{m['role']}{' ' + m['timestamp'] if m.get('timestamp') else ''}]\n{m['text']}\n\n"
            for m in messages
        )
        header = ""
    else:
        body = "".join(format_piece(message) for message in messages)

    if max_chars <= 0:
        selected = body[offset:]
        truncated = False
    else:
        selected = body[offset : offset + max_chars]
        truncated = offset + len(selected) < len(body)

    output = header + selected
    if truncated:
        end = offset + len(selected)
        output += (
            f"\n\n---\n[truncated: showing characters {offset:,}–{end:,} "
            f"of {len(body):,}; continue with --offset {end}]\n"
        )
    if not messages:
        output += (
            "\nNo user/assistant messages were extracted. "
            "The session may use an unsupported variant; inspect the raw file with `jq`.\n"
        )
    return output


def search_session(
    session: Session,
    query: str,
    context: int,
    max_matches: int,
    include_injected: bool,
    include_tools: bool,
) -> str:
    needle = query.casefold()
    matches: List[str] = []
    total_messages = 0
    for index, message in enumerate(
        iter_messages(
            session,
            include_injected=include_injected,
            include_tools=include_tools,
            include_thinking=False,
        ),
        start=1,
    ):
        total_messages = index
        haystack = message["text"].casefold()
        start = 0
        while True:
            found = haystack.find(needle, start)
            if found < 0:
                break
            left = max(0, found - context)
            right = min(len(message["text"]), found + len(query) + context)
            snippet = message["text"][left:right].replace("\n", " ")
            stamp = f" · {message['timestamp']}" if message.get("timestamp") else ""
            matches.append(
                f"### Match {len(matches) + 1} — message {index}, "
                f"{message['role']}{stamp}\n\n...{snippet}..."
            )
            if len(matches) >= max_matches:
                break
            start = found + max(1, len(query))
        if len(matches) >= max_matches:
            break
    output = session_header(session)
    output += (
        f"Search: `{query}`\nMatches: {len(matches)}"
        + (" (limit reached)" if len(matches) >= max_matches else "")
        + f"\nMessages scanned: {total_messages}\n\n"
    )
    if not matches:
        output += "No matches in user/assistant text.\n"
    else:
        output += "\n\n".join(matches) + "\n"
    return output


def latest_sessions(source: Optional[str], limit: int) -> List[Session]:
    sessions = dedupe_sessions(discover(source))
    sessions.sort(key=lambda s: s.mtime, reverse=True)
    return sessions[:limit]


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read local AI-agent sessions by ID (read-only)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    list_parser = sub.add_parser("list", help="List recent sessions")
    list_parser.add_argument("--source", help="kimi|dsh|stepcode|antigravity|workbuddy|mcode|codex|claude")
    list_parser.add_argument("--limit", type=int, default=20)
    list_parser.add_argument("--json", action="store_true")

    find_parser = sub.add_parser("find", help="Locate session(s) by ID")
    find_parser.add_argument("session_id")
    find_parser.add_argument("--source", help="Optional source filter")
    find_parser.add_argument("--json", action="store_true")

    read_parser = sub.add_parser("read", help="Read normalized conversation text")
    read_parser.add_argument("session_id")
    read_parser.add_argument("--source", help="Optional source filter")
    read_parser.add_argument(
        "--format", choices=["markdown", "text", "json"], default="markdown"
    )
    read_parser.add_argument("--offset", type=int, default=0)
    read_parser.add_argument("--max-chars", type=int, default=80_000)
    read_parser.add_argument("--include-injected", action="store_true")
    read_parser.add_argument("--include-tools", action="store_true")
    read_parser.add_argument("--include-thinking", action="store_true")

    search_parser = sub.add_parser("search", help="Search within one session")
    search_parser.add_argument("session_id")
    search_parser.add_argument("query")
    search_parser.add_argument("--source", help="Optional source filter")
    search_parser.add_argument("--context", type=int, default=180)
    search_parser.add_argument("--max-matches", type=int, default=20)
    search_parser.add_argument("--include-injected", action="store_true")
    search_parser.add_argument("--include-tools", action="store_true")

    args = parser.parse_args(argv)
    source = normalize_source(getattr(args, "source", None))

    try:
        if args.command == "list":
            sessions = latest_sessions(source, max(1, args.limit))
            if args.json:
                print(json.dumps([s.to_dict() for s in sessions], ensure_ascii=False, indent=2))
            else:
                if not sessions:
                    print("No sessions found.")
                for session in sessions:
                    print(session.label())
                    print()
            return 0

        if args.command == "find":
            matches = locate(args.session_id, source)
            if not matches:
                print("No matching session.", file=sys.stderr)
                return 1
            if args.json:
                print(json.dumps([s.to_dict() for s in matches], ensure_ascii=False, indent=2))
            else:
                for match in matches:
                    print(match.label())
                    print()
            return 0

        session = resolve_one(args.session_id, source)

        if args.command == "read":
            if source and session.source != source:
                raise SystemExit("Resolved session does not match --source.")
            print(
                read_session(
                    session,
                    offset=max(0, args.offset),
                    max_chars=args.max_chars,
                    include_injected=args.include_injected,
                    include_tools=args.include_tools,
                    include_thinking=args.include_thinking,
                    output_format=args.format,
                )
            )
            return 0

        if args.command == "search":
            print(
                search_session(
                    session,
                    args.query,
                    context=max(0, args.context),
                    max_matches=max(1, args.max_matches),
                    include_injected=args.include_injected,
                    include_tools=args.include_tools,
                )
            )
            return 0
    except BrokenPipeError:
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
