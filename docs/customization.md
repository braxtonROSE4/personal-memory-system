# Customization Guide

## Personal Profile

### profile.md

Edit `_me/profile.md` to fill in your basic information:

```markdown
- Name: Your name
- Role: Your role (PM, Engineer, etc.)
- Company/Product: What product you're working on
- Current stage: What stage the product is at
```

The more detailed the profile, the more targeted the Agent's assistance will be.

### writing-style.md

This is the most important file for influencing the Agent's output quality. Recommendations:

1. Use the system for a while and accumulate a few instances of "the Agent doesn't write like me" feedback
2. Record specifically "what doesn't feel right"
3. Paste in writing samples you're satisfied with

### lessons.md

The lessons learned library accumulates automatically during usage (the Hook prompts a review every 7 rounds). You can also add entries manually:

```markdown
| G1 | Lesson description | Source scenario | Impact |
```

## Domain Configuration

### Adding a New Domain

1. Create a new directory at the project root (e.g., `Engineering/`)
2. Create a `CLAUDE.md` (domain Agent instructions)
3. Create a `content-index.md` (knowledge index)
4. Update the root `CLAUDE.md`'s Layer 1 table and section navigation

### Adding a New Project (Product Domain)

1. Create a project directory under `Product/projects/`
2. Create a `product-context.md` (reference the existing format)
3. Add keywords tags at the top
4. Create a `PRDs/` subdirectory

## Hook Configuration

### Adjusting the Heartbeat Interval

Edit `config.json`:
```json
"system": {
  "heartbeat_interval": 7  // Default: triggers review every 7 rounds
}
```

### Disabling a Hook

Edit `.claude/settings.local.json` and delete or comment out the corresponding hook configuration.

## MCP Service

### Enabling Vector Search

Set the OpenAI API Key environment variable:
```bash
export OPENAI_API_KEY="sk-..."
```

Vector search uses the `text-embedding-3-small` model and is billed per token. When not set, it automatically falls back to FTS5 text search.

### Rebuilding the Index

```bash
cd .claude/memory-server
CLAUDE_PROJECT_DIR="$(pwd)/../.." node dist/indexer.js --rebuild
```

## Skill System

Global Skills are located at `~/.claude/skills/` and can be used across all projects.

Common Skills:
- `extract-insights-zh`: Extract insights from articles
- `first-principles-zh`: First-principles thinking
- `be-creative-zh`: Creative brainstorming
- `challenge-idea`: Adversarial review
- `humanizer-zh`: Remove AI-sounding tone

Create custom Skills using the `/create-learned-skill` command.

---

<details>
<summary>中文版 / Chinese Version</summary>

# 自定义指南

## 个人档案

### profile.md

编辑 `_me/profile.md` 填写你的基本信息：

```markdown
- 姓名：你的名字
- 角色：你的角色（PM、工程师等）
- 公司/产品：你在做什么产品
- 当前阶段：产品处于什么阶段
```

越详细的档案，Agent 越能给出有针对性的帮助。

### writing-style.md

这是影响 Agent 输出质量最重要的文件。建议：

1. 先用一段时间，积累几次"Agent 写得不像我"的反馈
2. 把具体的"哪里不像"记录下来
3. 贴入自己满意的写作样本

### lessons.md

经验教训库会在使用过程中自动积累（Hook 每 7 轮提醒回顾）。你也可以手动添加：

```markdown
| G1 | 经验描述 | 来源场景 | 影响 |
```

## 领域配置

### 添加新领域

1. 在项目根目录创建新目录（如 `Engineering/`）
2. 创建 `CLAUDE.md`（领域 Agent 指令）
3. 创建 `content-index.md`（知识索引）
4. 更新根目录 `CLAUDE.md` 的 Layer 1 表格和板块导航

### 添加新项目（Product 领域）

1. 在 `Product/projects/` 下创建项目目录
2. 创建 `product-context.md`（参考现有格式）
3. 在开头添加 keywords 标签
4. 创建 `PRDs/` 子目录

## Hook 配置

### 调整心跳间隔

编辑 `config.json`：
```json
"system": {
  "heartbeat_interval": 7  // 默认每 7 轮触发回顾
}
```

### 禁用 Hook

编辑 `.claude/settings.local.json`，删除或注释对应的 hook 配置。

## MCP 服务

### 启用向量搜索

设置 OpenAI API Key 环境变量：
```bash
export OPENAI_API_KEY="sk-..."
```

向量搜索使用 `text-embedding-3-small` 模型，按 token 计费。不设置时自动降级为 FTS5 文本搜索。

### 重建索引

```bash
cd .claude/memory-server
CLAUDE_PROJECT_DIR="$(pwd)/../.." node dist/indexer.js --rebuild
```

## Skill 系统

全局 Skill 位于 `~/.claude/skills/`，可在所有项目中使用。

常用 Skill：
- `extract-insights-zh`：从文章中提取洞察
- `first-principles-zh`：第一性原理思考
- `be-creative-zh`：创意发散
- `challenge-idea`：对抗性评审
- `humanizer-zh`：去 AI 味

创建自定义 Skill：使用 `/create-learned-skill` 命令。

</details>
