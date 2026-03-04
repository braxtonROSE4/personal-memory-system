# Architecture Overview

## System Overview

Personal Memory System builds a persistent personal knowledge management layer on top of Claude Code through its Hook mechanism and MCP protocol.

```
User → Claude Code → Hook System → Context Loading / Experience Capture
                   → MCP Service → Memory Search (Agent-initiated)
                   → CLAUDE.md → Agent Behavior Instructions
```

## Three-Layer Context Loading

### Layer 0: Auto-Injection (SessionStart Hook)

At the start of each new session, `session-start.py` automatically executes:

1. Reads `_me/profile.md`, `_me/writing-style.md`, `_me/preferences.md`
2. Scans `_me/lessons.md` to generate an experience index (entry count + category statistics)
3. Checks content directories for newly added files
4. **Injects mandatory search rules** (when `mandatory_search_enabled` is true) — instructs Agent to search lessons via `memory_search` before answering substantive questions
5. Assembles everything into a systemMessage and injects it into the session

**Search-First Strategy (v1.1)**: Instead of injecting lesson content via Hook (passive), the system now instructs the Agent to actively search lessons via `memory_search` MCP tool. This produces higher-quality context retrieval because the Agent understands which lessons are relevant to the current question.

**Marker**: `[Knowledge system loaded — Layer 0 core identity]`

### Layer 1: Domain Loading (CLAUDE.md instruction-driven)

After the Agent identifies the domain from the user's message, it reads the corresponding files:

| Domain | Files Loaded |
|--------|-------------|
| Product | `Product/PRD/CLAUDE.md` + `Product/PRD/content-index.md` |
| Growth | `Growth/CLAUDE.md` + `Growth/content-index.md` |

### Layer 2: Workflow Loading

After entering a specific workflow, additional context is loaded as needed (e.g., a project's product-context.md).

## Hook System

### Four Hooks and Their Responsibilities

| Hook | Trigger | Responsibility |
|------|---------|---------------|
| `session-start.py` | Session created | Layer 0 injection: profile + style + preferences + experience index + **mandatory search rules** |
| `user-prompt.py` | Each user message | Format drift prevention: inject response format specs and writing style reminders. Lesson injection is **opt-in** (`lesson_injection_enabled`) |
| `on-stop.py` | Each Agent stop | Work state tracking, heartbeat experience review (every 7 rounds), wrap-up warning (configurable round), **session summary template injection**, **metrics tracking** (heartbeat_fires, lessons_writes) |
| `session-end.py` | Session ends | Generate session summary (**Agent summary priority** with regex degraded fallback), update search index, **cleanup old sessions** |

### Shared Library

`lib/hook_utils.py` provides:
- Path constants (PROJECT_DIR, HOOKS_DIR, MEMORY_DIR, etc.)
- File read/write utilities
- State management (state.json)
- Logging

## MCP Memory Search

A TypeScript-based MCP Server providing two tools:

- `memory_search(query)`: Search the knowledge base
- `memory_get(path)`: Read knowledge base files in detail

### Search Mechanisms

1. **FTS5 full-text search**: Built into SQLite, with automatic CJK bigram tokenization for Chinese
2. **Vector search** (optional): Via OpenAI embedding API, supports semantic search
3. **Hybrid search**: FTS5 weight 0.3 + vector weight 0.7

### Index Scope

`indexer.ts` periodically scans the following directories:
- `_me/`
- `Product/PRD/`
- `Growth/`
- `.claude/memory/sessions/`

## Data Separation

### System Files (overwritten during upgrades)

- `CLAUDE.md`
- `.claude/hooks/*.py`
- `.claude/hooks/lib/`
- `.claude/memory-server/`

### User Files (preserved during upgrades)

- All files under `_me/`
- All projects under `Product/projects/`
- `Growth/Good_articles_growth/`
- `current-work.json`
- `config.json`
- `.claude/memory/` (index database and session summaries)

---

<details>
<summary>中文版 / Chinese Version</summary>

# 架构说明

## 系统概览

Personal Memory System 通过 Claude Code 的 Hook 机制和 MCP 协议，构建了一个持久的个人知识管理层。

```
用户 → Claude Code → Hook 系统 → 上下文加载/经验沉淀
                   → MCP 服务 → 记忆搜索（Agent 主动发起）
                   → CLAUDE.md → Agent 行为指令
```

## 三层上下文加载

### Layer 0: 自动注入（SessionStart Hook）

每次新会话启动时，`session-start.py` 自动执行：

1. 读取 `_me/profile.md`、`_me/writing-style.md`、`_me/preferences.md`
2. 扫描 `_me/lessons.md` 生成经验索引（条目数+分类统计）
3. 检查内容目录是否有新增文件
4. **注入强制搜索规则**（当 `mandatory_search_enabled` 为 true 时）— 指示 Agent 在回答实质性问题前通过 `memory_search` 搜索经验
5. 组装为 systemMessage 注入到会话中

**搜索优先策略（v1.1）**：不再通过 Hook 被动注入经验内容，而是指示 Agent 通过 `memory_search` MCP 工具主动搜索。Agent 能更好地理解哪些经验与当前问题相关，检索质量更高。

**标记**: `[知识系统已加载 — Layer 0 核心身份]`

### Layer 1: 领域加载（CLAUDE.md 指令驱动）

Agent 根据用户消息识别领域后，读取对应文件：

| 领域 | 加载文件 |
|------|---------|
| Product | `Product/PRD/CLAUDE.md` + `Product/PRD/content-index.md` |
| Growth | `Growth/CLAUDE.md` + `Growth/content-index.md` |

### Layer 2: 工作流加载

进入具体工作流后，按需加载更多上下文（如项目的 product-context.md）。

## Hook 系统

### 四个 Hook 及其职责

| Hook | 触发时机 | 职责 |
|------|---------|------|
| `session-start.py` | 会话创建 | Layer 0 注入：档案+风格+偏好+经验索引+**强制搜索规则** |
| `user-prompt.py` | 每条用户消息 | 格式防漂移：注入回复格式规范和写作风格提醒。经验注入改为**可选**（`lesson_injection_enabled`） |
| `on-stop.py` | 每轮 Agent 停止 | 工作状态追踪、心跳经验回顾（每 7 轮）、收尾预警（可配置轮次）、**会话摘要模板注入**、**指标追踪**（heartbeat_fires, lessons_writes） |
| `session-end.py` | 会话结束 | 生成会话总结（**Agent 摘要优先** + regex 降级回退）、更新搜索索引、**清理旧会话** |

### 共享库

`lib/hook_utils.py` 提供：
- 路径常量（PROJECT_DIR、HOOKS_DIR、MEMORY_DIR 等）
- 文件读写工具
- 状态管理（state.json）
- 日志记录

## MCP 记忆搜索

基于 TypeScript 实现的 MCP Server，提供两个工具：

- `memory_search(query)`: 搜索知识库
- `memory_get(path)`: 精读知识库文件

### 搜索机制

1. **FTS5 全文搜索**：SQLite 内置，中文自动分词（CJK bigram）
2. **向量搜索**（可选）：通过 OpenAI embedding API，支持语义搜索
3. **混合搜索**：FTS5 权重 0.3 + 向量权重 0.7

### 索引范围

`indexer.ts` 定期扫描以下目录：
- `_me/`
- `Product/PRD/`
- `Growth/`
- `.claude/memory/sessions/`

## 数据分离

### 系统文件（升级时会覆盖）

- `CLAUDE.md`
- `.claude/hooks/*.py`
- `.claude/hooks/lib/`
- `.claude/memory-server/`

### 用户文件（升级时保留）

- `_me/` 下所有文件
- `Product/projects/` 下所有项目
- `Growth/Good_articles_growth/`
- `current-work.json`
- `config.json`
- `.claude/memory/`（索引数据库和会话总结）

</details>
