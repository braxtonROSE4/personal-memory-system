# Personal Memory System

Enable Claude Code cross-project persistent memory. After a one-time installation, there will be globally effective identity injection. Memories, experiences, and lessons learned from various projects can be accumulated in a shared file repository, and this content can be created, read, updated, and deleted (CRUD) in any session of any project.

## What It Is

A personal knowledge management framework built on Claude Code, featuring:

- **Three-layer context loading**: Layer 0 (auto-inject identity) → Layer 1 (domain knowledge) → Layer 2 (workflow context)
- **Four Hook scripts**: Session start injection, format drift prevention, work state tracking, session summary archiving
- **Memory search MCP**: Knowledge base retrieval powered by SQLite FTS5 + optional vector search
- **User profile system**: `_me/` directory stores personal profile, writing style, preferences, and lessons learned
- **11 domain workspaces**: Product, Growth, Competitors, Sales, Fundraising, Hiring, Finance, Operations, Customers, Catalog, Advertising — enabled based on your role
- **LLM-powered bootstrap**: Automatically analyzes your Claude Code conversation history to enrich your profile with intelligent merge
- **Automatic experience capture**: Hooks periodically trigger reviews, automatically capturing and persisting lessons learned during work

## Core Philosophy

1. **Gets smarter over time**: Through persistent memory and experience capture, the Agent's understanding of you grows with usage
2. **User/system separation**: Framework code and personal data are strictly separated — upgrades never overwrite your data
3. **Modular architecture**: Core framework + optional domain packages, enabled as needed
4. **AI-First installation**: Installation docs are written for AI Agents — Claude Code can complete the installation autonomously

## Quick Start

### Option 1: One-click automated install (recommended)

```bash
git clone https://github.com/your-username/personal-memory-system.git
cd personal-memory-system
python3 scripts/auto-install.py --name "Your Name"
```

Automatically completes: environment detection → profile setup → template installation → Hook installation → domain setup → Memory Server build → bootstrap analysis → post-install tests.

### Option 2: AI-assisted installation

In Claude Code, say:

> "Please read INSTALL.md and help me install this system"

### Option 3: Interactive wizard

```bash
python3 scripts/init-wizard.py
```

### Option 4: Command-line installation (manual build)

```bash
python3 scripts/install.py --name "Your Name" --domains "Product,Growth"
cd ~/.../memory-server && npm install && npm run build  # Manual build required
```

## Post-Installation

After installation, your personal memory system directory structure looks like this:

```
your-memory-dir/
├── CLAUDE.md                      # Agent instructions (system file)
├── config.json                    # System configuration
├── current-work.json              # Work state tracking
├── .interview-seeds.json          # Profile setup answers (for bootstrap)
│
├── _me/                           # Personal profile (user data)
│   ├── profile.md                 # User profile (name, role, stage, projects)
│   ├── writing-style.md           # Writing style and expression preferences
│   ├── preferences.md             # Work, content, and tool preferences
│   ├── lessons.md                 # Lessons learned library
│   ├── workflows.md               # Workflow SOPs
│   └── response-format.md         # Response format specifications
│
├── Product/                       # Product domain (optional)
│   ├── PRD/                       # PRD writing standards
│   └── projects/                  # Project workspace
│
├── Growth/                        # Growth domain (optional)
│   └── projects/
├── Competitors/                   # Competitive analysis (optional)
│   └── projects/
├── Sales/                         # Sales domain (optional)
│   └── projects/
├── Fundraising/                   # Fundraising domain (optional)
│   └── projects/
├── Hiring/                        # Hiring domain (optional)
│   └── projects/
├── Finance/                       # Finance domain (optional)
│   └── projects/
├── Operations/                    # Operations domain (optional)
│   └── projects/
├── Customers/                     # Customer success domain (optional)
│   └── projects/
├── Catalog/                       # Catalog/e-commerce domain (optional)
│   └── projects/
├── Advertising/                   # Advertising domain (optional)
│   └── projects/
│
└── .claude/                       # System runtime
    ├── hooks/                     # Hook scripts
    ├── memory/                    # Memory storage
    └── memory-server/             # MCP search service
```

Domains are installed based on your role — only the ones relevant to you are enabled.

## System Requirements

- Claude Code CLI
- Python 3.8+
- Node.js 18+ (required for memory-server)
- Optional: OpenAI API Key (to enable vector search)

## Installation Verification

After installation, run the verification tool to confirm everything is working:

```bash
python3 scripts/verify-installation.py /path/to/install-dir
```

Supports `--fix` for automatic repair of common issues, `--json` for JSON output.

## Testing

```bash
# Python tests
pytest tests/ -v

# TypeScript tests
cd core/memory-server && npm test

# End-to-end tests
bash tests/test_e2e.sh
```

See [tests/README.md](tests/README.md) for details.

## Documentation

- [INSTALL.md](INSTALL.md) — AI Agent installation guide
- [VERIFY.md](VERIFY.md) — Installation verification checklist
- [tests/README.md](tests/README.md) — Test documentation
- [docs/architecture.md](docs/architecture.md) — Architecture overview
- [docs/customization.md](docs/customization.md) — Customization guide
- [docs/upgrade.md](docs/upgrade.md) — Upgrade guide

## Inspiration

Inspired by [PAI](https://github.com/ykhli/PAI)'s productization practices (AI-First installation, user/system separation).

## License

[MIT](LICENSE)

---

<details>
<summary>中文版 / Chinese Version</summary>

# Personal Memory System

让 Claude Code 拥有持久记忆的个人知识管理系统。

## 它是什么

一套基于 Claude Code 的个人知识管理框架，包含：

- **三层上下文加载**：Layer 0（自动注入身份）→ Layer 1（领域知识）→ Layer 2（工作流上下文）
- **四个 Hook 脚本**：会话启动注入、格式防漂移、工作状态追踪、会话总结存档
- **记忆搜索 MCP**：基于 SQLite FTS5 + 可选向量搜索的知识库检索
- **用户档案系统**：`_me/` 目录存放个人档案、写作风格、偏好、经验教训
- **11 个领域工作区**：产品、增长、竞品、销售、融资、招聘、财务、运营、客户、商品、广告 — 根据角色按需启用
- **LLM 驱动的 Bootstrap**：自动分析 Claude Code 会话历史，通过智能合并丰富你的档案
- **经验自动沉淀**：Hook 定期触发回顾，自动捕获并持久化工作中的经验教训

## 核心理念

1. **越用越懂你**：通过持久记忆和经验沉淀，Agent 对你的了解随使用时间增长
2. **用户/系统分离**：框架代码和个人数据严格分离，升级不覆盖你的数据
3. **模块化架构**：核心框架 + 可选领域包，按需启用
4. **AI-First 安装**：安装文档为 AI Agent 编写，Claude Code 可自主完成安装

## 快速开始

### 方式 1：一键自动安装（推荐）

```bash
git clone https://github.com/your-username/personal-memory-system.git
cd personal-memory-system
python3 scripts/auto-install.py --name "你的名字"
```

自动完成：环境检测 → 档案设置 → 模板安装 → Hook 安装 → 领域配置 → Memory Server 构建 → Bootstrap 分析 → 安装后测试。

### 方式 2：AI 辅助安装

在 Claude Code 中说：

> "请阅读 INSTALL.md 并帮我安装这个系统"

### 方式 3：交互式向导

```bash
python3 scripts/init-wizard.py
```

### 方式 4：命令行安装（手动构建）

```bash
python3 scripts/install.py --name "你的名字" --domains "Product,Growth"
cd ~/.../memory-server && npm install && npm run build  # 需手动构建
```

## 安装后

安装完成后，你的个人记忆系统目录结构如下：

```
your-memory-dir/
├── CLAUDE.md                      # Agent 指令（系统文件）
├── config.json                    # 系统配置
├── current-work.json              # 工作状态追踪
├── .interview-seeds.json          # 档案设置答案（供 bootstrap 使用）
│
├── _me/                           # 个人档案（用户数据）
│   ├── profile.md                 # 用户档案（姓名、角色、阶段、项目）
│   ├── writing-style.md           # 写作风格和表达偏好
│   ├── preferences.md             # 工作、内容和工具偏好
│   ├── lessons.md                 # 经验教训库
│   ├── workflows.md               # 工作流 SOP
│   └── response-format.md         # 回复格式规范
│
├── Product/                       # 产品领域（可选）
│   ├── PRD/                       # PRD 写作规范
│   └── projects/                  # 项目工作区
│
├── Growth/                        # 增长领域（可选）
│   └── projects/
├── Competitors/                   # 竞品分析（可选）
│   └── projects/
├── Sales/                         # 销售领域（可选）
│   └── projects/
├── Fundraising/                   # 融资领域（可选）
│   └── projects/
├── Hiring/                        # 招聘领域（可选）
│   └── projects/
├── Finance/                       # 财务领域（可选）
│   └── projects/
├── Operations/                    # 运营领域（可选）
│   └── projects/
├── Customers/                     # 客户成功（可选）
│   └── projects/
├── Catalog/                       # 商品/电商（可选）
│   └── projects/
├── Advertising/                   # 广告领域（可选）
│   └── projects/
│
└── .claude/                       # 系统运行时
    ├── hooks/                     # Hook 脚本
    ├── memory/                    # 记忆存储
    └── memory-server/             # MCP 搜索服务
```

领域根据你的角色安装 — 只启用与你相关的领域。

## 系统要求

- Claude Code CLI
- Python 3.8+
- Node.js 18+（memory-server 需要）
- 可选：OpenAI API Key（启用向量搜索）

## 安装验证

安装完成后，运行验证工具确认一切正常：

```bash
python3 scripts/verify-installation.py /path/to/install-dir
```

支持 `--fix` 自动修复常见问题，`--json` 输出 JSON 格式。

## 测试

```bash
# Python 测试
pytest tests/ -v

# TypeScript 测试
cd core/memory-server && npm test

# 端到端测试
bash tests/test_e2e.sh
```

详见 [tests/README.md](tests/README.md)。

## 文档

- [INSTALL.md](INSTALL.md) — AI Agent 安装向导
- [VERIFY.md](VERIFY.md) — 安装验证清单
- [tests/README.md](tests/README.md) — 测试文档
- [docs/architecture.md](docs/architecture.md) — 架构说明
- [docs/customization.md](docs/customization.md) — 自定义指南

## 灵感来源

参考了 [PAI](https://github.com/ykhli/PAI) 的产品化实践（AI-First 安装、用户/系统分离）。

## License

[MIT](LICENSE)

</details>
