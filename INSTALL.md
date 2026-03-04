# Personal Memory System — AI Agent Installation Guide

> This document is written for AI Agents (Claude Code). In Claude Code, say: "Please read INSTALL.md and help me install this system."

## Recommended: One-Click Automated Install

If the user wants a quick installation, **prefer the automated install script**:

```bash
cd /path/to/personal-memory-system
python3 scripts/auto-install.py --name "Username" --install-dir "install-path"
```

This script automatically completes all steps (environment detection → template installation → Hook installation → npm install → npm build → post-install tests → report generation).

If the automated install fails or the user needs more control, follow the step-by-step guide below.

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

## Phase 2: Collect User Information

Use the AskUserQuestion tool to collect information in the following order:

### Question 1: Basic Information
```
Question: "What is your name?"
Type: Text input
```

### Question 2: Role
```
Question: "What is your primary role?"
Options:
  - Product Manager
  - Engineer
  - Designer
  - Operations/Marketing
  - Other (custom)
```

### Question 3: Domain Selection
```
Question: "Which domain workspaces would you like to use?"
Type: Multi-select
Options:
  - Product (Product/PRD) — Product design, PRD writing
  - Growth (Growth/Operations) — Growth strategy, KOL campaigns
```

### Question 4: Installation Path
```
Question: "Which directory should the system be installed to?"
Default: ~/Documents/personal-memory
```

---

## Phase 3: Execute Installation

After collecting information, use the Bash tool to run the automated install script (recommended):

```bash
cd /path/to/personal-memory-system
python3 scripts/auto-install.py \
  --name "Username" \
  --role "Role" \
  --domains "Product,Growth" \
  --install-dir "install-path"
```

This script automatically completes Phases 3-5 (template installation + Hook installation + Memory Server build + verification).

If auto-install.py is not available, use the basic install script:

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

## 推荐方式：一键自动安装

如果用户希望快速安装，**优先使用自动化安装脚本**：

```bash
cd /path/to/personal-memory-system
python3 scripts/auto-install.py --name "用户名" --install-dir "安装路径"
```

此脚本自动完成所有步骤（环境检测 → 模板安装 → Hook 安装 → npm install → npm build → 安装后测试 → 生成报告）。

如果自动安装失败或用户需要更多控制，按以下分步指引操作。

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

## Phase 2: 收集用户信息

使用 AskUserQuestion 工具，按以下顺序收集信息：

### 问题 1：基本信息
```
问题: "你的名字是什么？"
类型: 文本输入
```

### 问题 2：角色
```
问题: "你的主要角色是什么？"
选项:
  - 产品经理
  - 工程师
  - 设计师
  - 运营/市场
  - 其他（自定义）
```

### 问题 3：领域选择
```
问题: "你希望使用哪些领域工作区？"
类型: 多选
选项:
  - Product（产品/PRD）— 产品设计、PRD 写作
  - Growth（增长/运营）— 增长策略、KOL 方案
```

### 问题 4：安装路径
```
问题: "系统安装到哪个目录？"
默认: ~/Documents/personal-memory
```

---

## Phase 3: 执行安装

收集完信息后，使用 Bash 工具执行自动化安装脚本（推荐）：

```bash
cd /path/to/personal-memory-system
python3 scripts/auto-install.py \
  --name "用户名" \
  --role "角色" \
  --domains "Product,Growth" \
  --install-dir "安装路径"
```

此脚本自动完成 Phase 3-5（模板安装 + Hook 安装 + Memory Server 构建 + 验证）。

如果 auto-install.py 不可用，使用基础安装脚本：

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
