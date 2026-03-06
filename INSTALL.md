# Personal Memory System — AI Agent Installation Guide

> This document is written for AI Agents (Claude Code). In Claude Code, say: "Please read INSTALL.md and help me install this system."

## Prerequisites

Please confirm the following tools are installed:
- Claude Code CLI (`claude --version`)
- Python 3.8+ (`python3 --version`)
- Node.js 18+ (`node --version`)

---

## Phase 1: Environment Detection

Use the Bash tool to run the following checks:

```bash
claude --version
python3 --version
node --version
ls -la ~/.claude/
```

If an existing personal management system is found (CLAUDE.md + `_me/` directory exists), use AskUserQuestion to ask the user:
- Option A: Back up existing system and perform a fresh install
- Option B: Merge install (preserve existing user data)
- Option C: Cancel installation

---

## Phase 2: Collect User Information (Onboarding Q0-Q6)

Use the AskUserQuestion tool to collect **all** of the following information. Every question must be asked — do not skip or use defaults.

### Q0: Language Preference
```
Question: "What language do you prefer to work in?"
Type: Single-select
Options:
  - English (en)
  - 中文 (zh)
  - 日本語 (ja)
  - Other (custom)
→ seeds field: "language"
```

### Q1: Name
```
Question: "What is your name?"
Type: Text input
→ seeds field: "name"
```

### Q2: Role and Context
```
Question: "Tell me about your role and what you're working on."
Guide: Include your role (PM, developer, founder...), what product/project you're working on, team size.
Type: Text input
→ seeds field: "role_and_context"
```

### Q3: Work Activities
```
Question: "What does a typical work week look like for you?"
Guide: Select all that apply.
Type: Multi-select
Options:
  - Writing PRDs / product specs
  - Competitive analysis / market research
  - Growth strategy / user acquisition
  - Engineering / coding
  - Content writing / copywriting
  - Data analysis / reporting
  - Project / team management
  - Other (custom)
→ seeds field: "work_activities" (comma-separated string of selected items)
```

### Q4: Collaboration Style
```
Question: "How do you want Claude to help you?"
Type: Single-select
Options:
  - Direct — Give me answers directly, just execute. (direct)
  - Thorough — Ask clarifying questions first, then give thorough answers. (thorough)
  - Challenger — Challenge my ideas, push back when you see issues. (challenger)
  - Teacher — Teach me as we go, explain your reasoning. (teacher)
→ seeds field: "collaboration_style"
```

### Q5: Output Style
```
Question: "What output style do you prefer?"
Type: Single-select
Options:
  - Direct and efficient (Recommended) — concise, tables and bullets, no fluff. (default)
  - Detailed and thorough — comprehensive with examples and context. (detailed)
  - Casual and conversational — informal, like chatting with a colleague. (casual)
→ seeds field: "output_style"
```

### Q6: Preferences and Tools (optional)
```
Question: "Any specific preferences or things you want Claude to avoid?"
Guide: Language/tone, format preferences, things to avoid, tools you use.
Type: Text input (can be empty)
→ seeds field: "preferences_and_tools"
```

### Installation Path
```
Question: "Which directory should the system be installed to?"
Default: ~/Documents/personal-memory
→ CLI flag: --install-dir
```

### Domain Selection
```
Question: "Which domain workspaces would you like to use?"
Type: Multi-select
Options:
  - Product (Product/PRD) — Product design, PRD writing
  - Growth (Growth/Operations) — Growth strategy, KOL campaigns
→ CLI flag: --domains
```

---

## Phase 3: Execute Installation

After collecting all Q0-Q6 answers, write them to a temporary JSON file and run the install script:

```bash
# 1. Write onboarding seeds to a temporary JSON file
cat > /tmp/pms-seeds.json << 'EOF'
{
  "language": "en",
  "name": "Username",
  "role_and_context": "...",
  "work_activities": "PRD writing, product specs, competitive analysis, market research",
  "collaboration_style": "direct",
  "output_style": "default",
  "preferences_and_tools": "..."
}
EOF

# 2. Run installation with seeds file
cd /path/to/personal-memory-system
python3 scripts/auto-install.py \
  --name "Username" \
  --domains "Product,Growth" \
  --seeds /tmp/pms-seeds.json \
  --install-dir "install-path"
```

This script automatically completes Phases 3-5 (template installation + Hook installation + Memory Server build + onboarding seed application + verification).

If auto-install.py is not available, use the basic install script (but note: onboarding will need to be done interactively):

```bash
python3 scripts/install.py \
  --name "Username" \
  --role "Role" \
  --domains "Product,Growth" \
  --install-dir "install-path"
```

---

## Phase 4: Build Memory Server

> If you used `auto-install.py`, this step has already been completed and can be skipped.

```bash
cd install-path/.claude/memory-server
npm install
npm run build
```

Verify the build was successful:
```bash
ls -la dist/index.js
```

---

## Phase 5: Verify Installation

Use the automated verification tool (recommended):

```bash
python3 scripts/verify-installation.py install-path
```

Supports `--fix` for automatic repair of common issues, `--json` for JSON output.

Or manually follow the verification checklist in VERIFY.md. Key checks:

1. File structure integrity
```bash
ls -la install-path/CLAUDE.md
ls -la install-path/_me/profile.md
ls -la install-path/.claude/hooks/session-start.py
ls -la install-path/.claude/memory-server/dist/index.js
```

2. Hook scripts are executable
```bash
python3 install-path/.claude/hooks/session-start.py --help 2>/dev/null; echo "Exit: $?"
```

3. MCP configuration exists
```bash
cat install-path/.mcp.json
```

---

## Phase 6: Guide User Through Profile Setup

After installation, guide the user to edit the following files:

1. `_me/profile.md` — Fill in basic information, areas of responsibility, current focus
2. `_me/writing-style.md` — Configure writing style preferences
3. `_me/preferences.md` — Work and tool preferences (can be accumulated automatically over time)

Inform the user:
- Restart Claude Code to activate Hooks
- Run `claude chat` in the installation directory to test
- Hooks will automatically load your personal profile at the start of each session
- Lessons learned will be automatically captured during usage

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Hooks not triggering | Check hook configuration paths in `.claude/settings.local.json` |
| MCP search returns no results | Confirm `npm run build` succeeded, check paths in `.mcp.json` |
| Layer 0 not loaded | Check if `session-start.py` can execute normally |
| Vector search unavailable | Set `OPENAI_API_KEY` environment variable; FTS5 text search still works |

---

<details>
<summary>中文版 / Chinese Version</summary>

# Personal Memory System — AI Agent 安装向导

> 此文档为 AI Agent（Claude Code）编写。请在 Claude Code 中说："请阅读 INSTALL.md 并帮我安装这个系统"。

## 前置条件

请先确认以下工具已安装：
- Claude Code CLI（`claude --version`）
- Python 3.8+（`python3 --version`）
- Node.js 18+（`node --version`）

---

## Phase 1: 环境检测

使用 Bash 工具执行以下检查：

```bash
claude --version
python3 --version
node --version
ls -la ~/.claude/
```

如果发现已有个人管理系统（存在 CLAUDE.md + _me/ 目录），使用 AskUserQuestion 询问用户：
- 选项 A：备份现有系统并全新安装
- 选项 B：合并安装（保留现有用户数据）
- 选项 C：取消安装

---

## Phase 2: 收集用户信息（Onboarding Q0-Q6）

使用 AskUserQuestion 工具收集以下**全部**信息。每个问题都必须询问，不能跳过或使用默认值。

### Q0：语言偏好
```
问题: "你希望使用什么语言？"
类型: 单选
选项:
  - English (en)
  - 中文 (zh)
  - 日本語 (ja)
  - 其他（自定义）
→ seeds 字段: "language"
```

### Q1：名字
```
问题: "你的名字是什么？"
类型: 文本输入
→ seeds 字段: "name"
```

### Q2：角色与上下文
```
问题: "你的角色是什么？在做什么产品/项目？"
引导: 包含你的角色（产品经理、开发者、创始人…）、产品/项目、团队规模。
类型: 文本输入
→ seeds 字段: "role_and_context"
```

### Q3：每周工作内容
```
问题: "你每周的工作内容大概是什么样的？"
引导: 选择所有符合的选项。
类型: 多选
选项:
  - 写 PRD / 产品文档
  - 竞品分析 / 市场调研
  - 增长策略 / 用户获取
  - 写代码 / 技术开发
  - 内容创作 / 文案
  - 数据分析 / 报告
  - 项目管理 / 团队管理
  - 其他（自定义）
→ seeds 字段: "work_activities"（逗号分隔的选中项字符串）
```

### Q4：协作风格
```
问题: "你希望 Claude 怎么和你协作？"
类型: 单选
选项:
  - 直接高效 — 直接给方案，少问问题 (direct)
  - 先理解再产出 — 可以多问几个问题确保准确 (thorough)
  - 对等讨论 — 主动质疑我的想法，帮我发现盲点 (challenger)
  - 边做边教 — 解释你的思路，帮我学到新东西 (teacher)
→ seeds 字段: "collaboration_style"
```

### Q5：输出风格
```
问题: "你希望 Claude 用什么风格输出内容？"
类型: 单选
选项:
  - 直接高效（推荐）— 简洁，多用表格和要点，不废话 (default)
  - 详尽完整 — 详细解释，附带示例和上下文 (detailed)
  - 轻松随意 — 非正式，像跟同事聊天 (casual)
→ seeds 字段: "output_style"
```

### Q6：偏好与禁忌（可选）
```
问题: "你有什么特别的偏好或禁忌？"
引导: 语言/语气、格式偏好、要避免的、常用工具。
类型: 文本输入（可为空）
→ seeds 字段: "preferences_and_tools"
```

### 安装路径
```
问题: "系统安装到哪个目录？"
默认: ~/Documents/personal-memory
→ CLI 参数: --install-dir
```

### 领域选择
```
问题: "你希望使用哪些领域工作区？"
类型: 多选
选项:
  - Product（产品/PRD）— 产品设计、PRD 写作
  - Growth（增长/运营）— 增长策略、KOL 方案
→ CLI 参数: --domains
```

---

## Phase 3: 执行安装

收集完 Q0-Q6 所有答案后，写入临时 JSON 文件并运行安装脚本：

```bash
# 1. 将 AskUserQuestion 收集的答案写入临时 JSON
cat > /tmp/pms-seeds.json << 'EOF'
{
  "language": "zh",
  "name": "用户名",
  "role_and_context": "...",
  "work_activities": "写 PRD、产品文档, 竞品分析、市场调研",
  "collaboration_style": "direct",
  "output_style": "default",
  "preferences_and_tools": "..."
}
EOF

# 2. 运行安装（传入 seeds 文件）
cd /path/to/personal-memory-system
python3 scripts/auto-install.py \
  --name "用户名" \
  --domains "Product,Growth" \
  --seeds /tmp/pms-seeds.json \
  --install-dir "安装路径"
```

此脚本自动完成 Phase 3-5（模板安装 + Hook 安装 + Memory Server 构建 + Onboarding 种子写入 + 验证）。

如果 auto-install.py 不可用，使用基础安装脚本（注意：onboarding 需要交互式完成）：

```bash
python3 scripts/install.py \
  --name "用户名" \
  --role "角色" \
  --domains "Product,Growth" \
  --install-dir "安装路径"
```

---

## Phase 4: 构建 Memory Server

> 如果使用了 `auto-install.py`，此步骤已自动完成，可跳过。

```bash
cd 安装路径/.claude/memory-server
npm install
npm run build
```

验证构建成功：
```bash
ls -la dist/index.js
```

---

## Phase 5: 验证安装

使用自动化验证工具（推荐）：

```bash
python3 scripts/verify-installation.py 安装路径
```

支持 `--fix` 自动修复常见问题，`--json` 输出 JSON 格式。

或手动执行 VERIFY.md 中的验证清单。关键检查项：

1. 文件结构完整性
```bash
ls -la 安装路径/CLAUDE.md
ls -la 安装路径/_me/profile.md
ls -la 安装路径/.claude/hooks/session-start.py
ls -la 安装路径/.claude/memory-server/dist/index.js
```

2. Hook 脚本可执行
```bash
python3 安装路径/.claude/hooks/session-start.py --help 2>/dev/null; echo "Exit: $?"
```

3. MCP 配置存在
```bash
cat 安装路径/.mcp.json
```

---

## Phase 6: 引导用户完善档案

安装完成后，引导用户编辑以下文件：

1. `_me/profile.md` — 填写基本信息、负责板块、工作重心
2. `_me/writing-style.md` — 配置写作风格偏好
3. `_me/preferences.md` — 工作和工具偏好（可后续自动积累）

告知用户：
- 重启 Claude Code 以激活 Hook
- 在安装目录中运行 `claude chat` 测试
- Hook 会在每次会话自动加载个人档案
- 经验教训会在使用过程中自动沉淀

---

## 故障排除

| 问题 | 解决方案 |
|------|---------|
| Hook 不触发 | 检查 `.claude/settings.local.json` 中的 hook 配置路径 |
| MCP 搜索无结果 | 确认 `npm run build` 成功，检查 `.mcp.json` 中的路径 |
| Layer 0 未加载 | 检查 `session-start.py` 是否能正常执行 |
| 向量搜索不可用 | 设置 `OPENAI_API_KEY` 环境变量，FTS5 文本搜索仍可使用 |

</details>
