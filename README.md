# Personal Memory System

让 Claude Code 拥有持久记忆的个人知识管理系统。

## 它是什么

一套基于 Claude Code 的个人知识管理框架，包含：

- **三层上下文加载**：Layer 0（自动注入身份）→ Layer 1（领域知识）→ Layer 2（工作流上下文）
- **四个 Hook 脚本**：会话启动注入、格式防漂移、工作状态追踪、会话总结存档
- **记忆搜索 MCP**：基于 SQLite FTS5 + 可选向量搜索的知识库检索
- **用户档案系统**：`_me/` 目录存放个人档案、写作风格、偏好、经验教训
- **领域工作区**：Product（产品/PRD）、Growth（增长/运营）等可选领域模块
- **经验自动沉淀**：Hook 定期触发回顾，自动捕获并持久化工作中的经验教训

## 核心理念

1. **越用越懂你**：通过持久记忆和经验沉淀，Agent 对你的了解随使用时间增长
2. **用户/系统分离**：框架代码和个人数据严格分离，升级不覆盖你的数据
3. **模块化架构**：核心框架 + 可选领域包，按需启用
4. **AI-First 安装**：安装文档为 AI Agent 编写，Claude Code 可自主完成安装

## 快速开始

### 方式 1：AI 辅助安装（推荐）

```bash
git clone https://github.com/your-username/personal-memory-system.git
cd personal-memory-system
```

然后在 Claude Code 中说：

> "请阅读 INSTALL.md 并帮我安装这个系统"

### 方式 2：交互式向导

```bash
python3 scripts/init-wizard.py
```

### 方式 3：命令行安装

```bash
python3 scripts/install.py --name "你的名字" --domains "Product,Growth"
```

## 安装后

安装完成后，你的个人记忆系统目录结构如下：

```
your-memory-dir/
├── CLAUDE.md                      # Agent 指令（系统文件）
├── config.json                    # 系统配置
├── current-work.json              # 工作状态追踪
├── .mcp.json                      # MCP 服务配置
│
├── _me/                           # 个人档案（用户数据）
│   ├── profile.md                 # 用户档案
│   ├── writing-style.md           # 写作风格
│   ├── preferences.md             # 偏好记录
│   ├── lessons.md                 # 经验教训库
│   ├── workflows.md               # 工作流 SOP
│   └── response-format.md         # 回复格式规范
│
├── Product/                       # 产品领域（可选）
│   ├── PRD/                       # PRD 写作规范
│   └── projects/                  # 项目工作区
│
├── Growth/                        # 增长领域（可选）
│
└── .claude/                       # 系统运行时
    ├── hooks/                     # Hook 脚本
    ├── memory/                    # 记忆存储
    └── memory-server/             # MCP 搜索服务
```

## 系统要求

- Claude Code CLI
- Python 3.8+
- Node.js 18+（memory-server 需要）
- 可选：OpenAI API Key（启用向量搜索）

## 文档

- [INSTALL.md](INSTALL.md) — AI Agent 安装向导
- [VERIFY.md](VERIFY.md) — 安装验证清单
- [docs/architecture.md](docs/architecture.md) — 架构说明
- [docs/customization.md](docs/customization.md) — 自定义指南

## 灵感来源

参考了 [PAI](https://github.com/ykhli/PAI) 的产品化实践（AI-First 安装、用户/系统分离）。

## License

MIT
