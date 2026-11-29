# Agent Session Reader Skill

[English](README.md) | 简体中文

只凭一个 session ID，读取、搜索和对照本机不同 AI Agent 的历史会话。

各家 Agent 使用互不兼容的 JSONL、压缩 JSONL、SQLite 和 Protobuf 格式保存对话。
Agent Session Reader 把它们统一转换成只读的用户/助手对话记录，避免为每一种格式重复编写解析脚本。

## 支持的 Agent

| 来源标识 | Agent | 存储形式 |
|---|---|---|
| `kimi` | Kimi Code | JSONL 事件日志 |
| `dsh` | DSH / DeepSeek Harness | Zstandard 压缩 JSONL |
| `stepcode` | StepCode | JSONL |
| `antigravity` | Antigravity | JSONL 转录或 SQLite 应用数据 |
| `workbuddy` | WorkBuddy | JSONL |
| `mcode` | mcode / MiniMax Code | JSONL |
| `codex` | Codex | JSONL 或 Zstandard 压缩 JSONL |
| `claude` | Claude Code | JSONL |

## 主要能力

- 不用预先知道来自哪个 Agent，按完整 ID 或唯一前缀定位会话。
- 输出统一的 Markdown 对话，区分用户和助手。
- 在超长会话中搜索关键词，并显示上下文。
- 按字符分页继续读取被截断的长对话。
- 默认排除系统提示、环境注入、工具调用和模型思考过程。
- 从各家不同的上下文包装中提取真正的用户请求。
- 跨 Agent 对照同一任务的历史处理过程。
- 全程只读，不修改、移动、压缩或重建源会话。

## 环境要求

- macOS
- Python 3
- `zstd`，用于解压 DSH/Codex 的压缩会话

## 安装为 Agent Skill

规范的安装位置是：

```text
~/.agents/skills/agent-session-reader/
```

把仓库克隆到该位置：

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/YunfanGoForIt/agent-session-reader-skill.git \
  ~/.agents/skills/agent-session-reader
```

> GitHub 仓库名是 `agent-session-reader-skill`，Skill 标识和规范目录名仍为
> `agent-session-reader`，因此克隆时显式指定了目标目录。

部分 Agent 会直接发现 `~/.agents/skills`。使用独立 Skill 目录的 Agent 可以建立软链接：

```bash
ln -s ../../.agents/skills/agent-session-reader ~/.claude/skills/agent-session-reader
ln -s ../../.agents/skills/agent-session-reader ~/.codex/skills/agent-session-reader
ln -s ../../.agents/skills/agent-session-reader ~/.workbuddy/skills/agent-session-reader
ln -s ../../../.agents/skills/agent-session-reader ~/.gemini/config/skills/agent-session-reader
ln -s ../../.agents/skills/agent-session-reader ~/.minimax/skills/agent-session-reader
```

DSH 和 StepCode 可以显式加载：

```bash
dsh --skill ~/.agents/skills/agent-session-reader
step --skill ~/.agents/skills/agent-session-reader
```

## 使用方法

```bash
SCRIPT=~/.agents/skills/agent-session-reader/scripts/session_reader.py

# 列出所有 Agent 最近的会话
python3 "$SCRIPT" list --limit 20

# 按完整 ID 或唯一前缀定位
python3 "$SCRIPT" find "<SESSION_ID>"

# 读取统一格式的对话
python3 "$SCRIPT" read "<SESSION_ID>" --max-chars 60000

# 从截断处继续
python3 "$SCRIPT" read "<SESSION_ID>" --offset 60000 --max-chars 60000

# 在单个会话中搜索
python3 "$SCRIPT" search "<SESSION_ID>" "关键词" --context 180

# 按需包含系统上下文、工具过程或模型思考
python3 "$SCRIPT" read "<SESSION_ID>" --include-injected
python3 "$SCRIPT" read "<SESSION_ID>" --include-tools
python3 "$SCRIPT" read "<SESSION_ID>" --include-thinking

# 限定只扫描某一个 Agent
python3 "$SCRIPT" list --source codex --limit 10
python3 "$SCRIPT" read "<SESSION_ID>" --source claude
```

输出开头是来源信息：

```text
# Session <id>
- Source: Codex
- File: `/path/to/session.jsonl`
- Modified: 2026-11-29T00:00:00+08:00
- Messages: 24
```

在已经接入 Skill 的 Agent 中，可以直接说：

> 读一下 Codex 的 session `01a0b399-853c-75e2-93df-964ab3067ed4`，总结当时做了什么。

## 默认过滤机制

默认只输出真实的用户与助手正文：

- Codex 通过 `content_item_kinds=user.text` 排除插件推荐、AGENTS.md 和环境上下文。
- WorkBuddy 与 mcode 会从 `<system-reminder>` 包装中提取真正的用户请求。
- Antigravity 会解开 `<USER_REQUEST>` 包装。
- Kimi Code 会从 `content.part` 事件重建助手回复。
- 工具调用、工具结果、元数据和系统上下文需要显式参数才会显示。

## 安全说明

历史会话可能包含源代码、本地路径、私有 URL，以及过去对话中出现过的密钥。分享转录内容前应先检查并脱敏。

本工具只读取会话文件，不读取认证凭据，也不会修改原始会话。

## 仓库结构

```text
SKILL.md                       Agent Skill 指令
README.md                      英文说明
README.zh-CN.md                中文说明
scripts/session_reader.py      跨 Agent 解析器与命令行入口
references/storage-map.md      存储格式与适配器维护说明
```

## 增加新的 Agent 支持

参见 [references/storage-map.md](references/storage-map.md)。每个适配器需要：

1. 返回会话候选列表的发现函数。
2. 输出角色、正文和时间戳的事件规范化函数。
3. 来源标识和显示名称。
