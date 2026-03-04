# 架构说明

## 系统概览

Personal Memory System 通过 Claude Code 的 Hook 机制和 MCP 协议，构建了一个持久的个人知识管理层。

```
用户 → Claude Code → Hook 系统 → 上下文加载/经验沉淀
                   → MCP 服务 → 记忆搜索
                   → CLAUDE.md → Agent 行为指令
```

## 三层上下文加载

### Layer 0: 自动注入（SessionStart Hook）

每次新会话启动时，`session-start.py` 自动执行：

1. 读取 `_me/profile.md`、`_me/writing-style.md`、`_me/preferences.md`
2. 扫描 `_me/lessons.md` 生成经验索引（条目数+分类统计）
3. 检查内容目录是否有新增文件
4. 组装为 systemMessage 注入到会话中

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
| `session-start.py` | 会话创建 | Layer 0 注入：档案+风格+偏好+经验索引 |
| `user-prompt.py` | 每条用户消息 | 格式防漂移：注入回复格式规范和写作风格提醒 |
| `on-stop.py` | 每轮 Agent 停止 | 工作状态追踪、心跳经验回顾（每 7 轮）、收尾预警 |
| `session-end.py` | 会话结束 | 生成会话总结、更新搜索索引 |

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
