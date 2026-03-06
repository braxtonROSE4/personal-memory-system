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

## Phase 2: Collect User Information (Dynamic Cascade Onboarding Q0-Q10)

Use the AskUserQuestion tool to collect user information in **3 rounds**. Role selection in Round 1 drives all subsequent options.

### Round 1: Language + Name + Role + Work Background (Q0-Q3)

**Q0: Language** — Single-select
```
Options: English (en), 中文 (zh)
→ seeds field: "language"
```
All subsequent questions switch to selected language.

**Q1: Name** — Text input
```
→ seeds field: "name"
```

**Q2: Role** — Multi-select + supplement text
```
Options (use ROLES lookup table):
  A) Product Manager / 产品经理
  B) Engineer / Developer / 工程师/开发者
  C) Designer / 设计师
  D) Growth / Marketing / 增长/市场
  E) Sales / Business Dev / 销售/商务拓展
  F) Founder / CEO / 创始人/CEO
  G) Operations / 运营
  H) E-commerce / 电商
  I) Data Analyst / 数据分析师
  J) Researcher / 研究员
Supplement: "If the above isn't quite right, describe your actual role:"
→ seeds fields: "roles" (array of role keys), "roles_supplement"
```

**Q3: Work Background** — Text input with dynamic guide
```
Guide varies by selected roles (use ROLE_CONTEXT_GUIDE table):
  product_manager → "What product are you building? Team size?"
  founder_ceo → "Company name and stage? Team size?"
  engineer → "What are you building? What tech stack?"
  (combine guides if multiple roles selected)
→ seeds field: "role_context"
```

### Round 2: Stage + Domains + Activities + Tools (Q4-Q7)

**AI agent must dynamically generate these options** based on roles selected in Round 1.

**Q4: Current Stage** — Single-select + supplement
```
Options from ROLE_STAGES table (priority: founder > PM > others):
  Example for founder_ceo (zh): 天使/想法阶段, 种子轮/组建团队, A 轮/快速增长, 规模化扩张, 成熟公司
  Example for product_manager (en): Research / Ideation, MVP / Building, Launched / Iterating, Growth / Scaling, Mature product
Supplement: "Anything to add about your current status?"
→ seeds fields: "stage", "stage_supplement"
```

**Q5: Domains** — Multi-select + supplement
```
Show ALL 11 domains, mark role-recommended ones with ★ (use ROLE_DOMAIN_MAP):
  Product, Growth, Competitors, Sales, Fundraising, Hiring, Finance, Operations, Customers, Catalog, Advertising

ROLE_DOMAIN_MAP (for ★ marking):
  product_manager → Product, Competitors, Customers
  engineer → Product
  designer → Product, Customers
  growth_marketing → Growth, Advertising, Customers
  sales_bd → Sales, Customers, Competitors
  founder_ceo → Product, Growth, Fundraising, Hiring, Finance, Competitors
  operations → Operations, Customers
  ecommerce → Catalog, Advertising, Sales, Customers
  data_analyst → Product, Customers
  researcher → Product, Competitors
  (multi-role: take union)

Supplement: "Any other areas?"
→ seeds field: "domains" (array of domain names)
```

**Q6: Work Activities** — Multi-select + supplement
```
Options dynamically generated from DOMAIN_ACTIVITIES for selected domains + _general:
  Each domain provides 3-5 activity options. Combine and dedup.
  Example: PM selects Product + Competitors → 5 + 3 + 4 (general) = 12 options

DOMAIN_ACTIVITIES index (4-5 per domain):
  Product: PRD writing, user research, feature prioritization, product review, metrics definition
  Growth: growth strategy, content marketing/SEO, A/B testing, KOL/channels, community
  Competitors: competitive analysis, market research, positioning strategy
  Sales: pipeline management, proposals, negotiation, client visits, CRM
  Fundraising: fundraising strategy, BP/pitch deck, financial modeling, investor relations
  Hiring: recruiting, JD writing, team building, compensation
  Finance: financial analysis, cash flow, unit economics, financial reporting
  Operations: process optimization, OKR, project management, supply chain
  Customers: customer success, user feedback/NPS, lifecycle management, user segmentation
  Catalog: product selection, inventory/SKU, supplier management, pricing strategy
  Advertising: ad placement, creative/copy, ROAS optimization, asset management
  _general: engineering/coding, content creation, data analysis, documentation

Supplement: "Anything else you do regularly?"
→ seeds field: "work_activities" (comma-separated string: selected values + supplement)
```

**Q7: Tools** — Multi-select + supplement
```
Options from ROLE_TOOLS for selected roles + _general:
  Role-specific examples:
    product_manager: Figma, Jira/Linear, Analytics (Mixpanel/Amplitude)
    engineer: GitHub/GitLab, VS Code/IDE, Docker/CI-CD
    growth_marketing: Google Analytics, SEO tools, Email marketing, Social media tools
    sales_bd: CRM (Salesforce/HubSpot)
    ecommerce: Shopify/platform tools, ERP/inventory
  General: Notion, 飞书/Lark, Slack/Discord, Google Workspace, Microsoft 365, 钉钉

Supplement: "Any other tools?"
→ seeds fields: "tools" (array), "tools_supplement"
```

### Round 3: Style + Preferences (Q8-Q10)

These are universal — not role-dependent.

**Q8: Collaboration Style** — Single-select
```
Options:
  - Direct — Give me answers directly, just execute. (direct)
  - Thorough — Ask clarifying questions first, then give thorough answers. (thorough)
  - Challenger — Challenge my ideas, push back when you see issues. (challenger)
  - Teacher — Teach me as we go, explain your reasoning. (teacher)
→ seeds field: "collaboration_style"
```

**Q9: Output Style** — Single-select
```
Options:
  - Direct and efficient (Recommended) — concise, tables and bullets, no fluff. (default)
  - Detailed and thorough — comprehensive with examples and context. (detailed)
  - Casual and conversational — informal, like chatting with a colleague. (casual)
→ seeds field: "output_style"
```

**Q10: Preferences and Taboos** (optional) — Text input
```
Guide: Language/tone, format preferences, things to avoid.
→ seeds field: "preferences_and_tools"
```

### Installation Path
```
Question: "Which directory should the system be installed to?"
Default: ~/Documents/personal-memory
→ CLI flag: --install-dir
```

---

## Phase 3: Execute Installation

After collecting Q0-Q10 answers, write a **v2 seeds JSON** file and run the install script:

```bash
# 1. Write onboarding seeds (v2 format) to a temporary JSON file
cat > /tmp/pms-seeds.json << 'EOF'
{
  "version": 2,
  "language": "en",
  "name": "Alice",
  "roles": ["product_manager", "founder_ceo"],
  "roles_supplement": "also do some growth experiments",
  "role_context": "Building an AI browser called ego, 5-person team",
  "stage": "MVP / Building",
  "stage_supplement": "just launched 2 weeks ago, still fixing bugs",
  "domains": ["Product", "Competitors", "Customers", "Growth", "Fundraising", "Hiring", "Finance"],
  "work_activities": "PRD writing, product specs, competitive analysis, market research, fundraising strategy, investor outreach",
  "tools": ["Figma", "Notion", "GitHub"],
  "tools_supplement": "Linear for project management",
  "collaboration_style": "challenger",
  "output_style": "default",
  "preferences_and_tools": "Don't use em dashes",
  "completed": true,
  "role_and_context": "Product Manager / Founder (also do some growth experiments), Building an AI browser called ego, 5-person team"
}
EOF

# 2. Run installation with seeds file
# --domains is auto-derived from seeds.domains, but can be overridden
cd /path/to/personal-memory-system
python3 scripts/auto-install.py \
  --name "Alice" \
  --seeds /tmp/pms-seeds.json \
  --install-dir ~/Documents/personal-memory
```

This script automatically completes Phases 3-5 (template installation + Hook installation + Memory Server build + onboarding seed application + verification).

The `--domains` flag is optional when using v2 seeds — domains are extracted from the seeds file automatically.

If auto-install.py is not available, use the basic install script (but note: onboarding will need to be done interactively):

```bash
python3 scripts/install.py \
  --name "Username" \
  --role "Role" \
  --domains "Product,Growth" \
  --install-dir ~/Documents/personal-memory
```

---

## Phase 4: Build Memory Server

> If you used `auto-install.py`, this step has already been completed and can be skipped.

```bash
cd ~/Documents/personal-memory/.claude/memory-server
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
python3 scripts/verify-installation.py ~/Documents/personal-memory
```

Supports `--fix` for automatic repair of common issues, `--json` for JSON output.

Or manually follow the verification checklist in VERIFY.md. Key checks:

1. File structure integrity
```bash
INSTALL_DIR=~/Documents/personal-memory  # adjust if you chose a different path
ls -la $INSTALL_DIR/CLAUDE.md
ls -la $INSTALL_DIR/_me/profile.md
ls -la $INSTALL_DIR/.claude/hooks/session-start.py
ls -la $INSTALL_DIR/.claude/memory-server/dist/index.js
```

2. Hook scripts are executable
```bash
python3 $INSTALL_DIR/.claude/hooks/session-start.py --help 2>/dev/null; echo "Exit: $?"
```

3. MCP configuration exists
```bash
cat $INSTALL_DIR/.mcp.json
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

## Phase 2: 收集用户信息（动态级联 Onboarding Q0-Q10）

使用 AskUserQuestion 工具分 **3 轮** 收集用户信息。第 1 轮的角色选择驱动后续所有选项。

### 第 1 轮：语言 + 名字 + 角色 + 工作背景（Q0-Q3）

**Q0：语言** — 单选
```
选项: English (en), 中文 (zh)
→ seeds 字段: "language"
```
后续所有问题切换为所选语言。

**Q1：名字** — 文本输入
```
→ seeds 字段: "name"
```

**Q2：角色** — 多选 + 补充文本
```
选项（使用 ROLES 映射表）：
  A) 产品经理
  B) 工程师/开发者
  C) 设计师
  D) 增长/市场
  E) 销售/商务拓展
  F) 创始人/CEO
  G) 运营
  H) 电商
  I) 数据分析师
  J) 研究员
补充: "如果以上不完全准确，描述你的实际角色："
→ seeds 字段: "roles"（角色 key 数组）, "roles_supplement"
```

**Q3：工作背景** — 文本输入，引导语随角色动态变化
```
引导语依据 ROLE_CONTEXT_GUIDE 表：
  产品经理 → "你在做什么产品？团队多大？"
  创始人 → "公司叫什么？什么阶段？团队多大？"
  工程师 → "你在做什么项目？用什么技术栈？"
  （多角色时合并引导语）
→ seeds 字段: "role_context"
```

### 第 2 轮：阶段 + 领域 + 工作内容 + 工具（Q4-Q7）

**AI agent 必须根据第 1 轮选择的角色动态生成选项。**

**Q4：当前阶段** — 单选 + 补充
```
选项来自 ROLE_STAGES 表（优先级：founder > PM > 其他）：
  创始人/CEO 示例: 天使/想法阶段, 种子轮/组建团队, A 轮/快速增长, 规模化扩张, 成熟公司
  产品经理 示例: 调研/构思, MVP 开发中, 已上线/迭代中, 增长/规模化, 成熟产品
补充: "补充当前状态："
→ seeds 字段: "stage", "stage_supplement"
```

**Q5：领域确认** — 多选 + 补充
```
展示全部 11 个领域，根据角色用 ★ 标记推荐领域（使用 ROLE_DOMAIN_MAP）：
  产品, 增长, 竞品, 销售, 融资, 招聘, 财务, 运营, 客户, 商品, 广告

ROLE_DOMAIN_MAP（用于 ★ 标记）：
  product_manager → Product, Competitors, Customers
  engineer → Product
  designer → Product, Customers
  growth_marketing → Growth, Advertising, Customers
  sales_bd → Sales, Customers, Competitors
  founder_ceo → Product, Growth, Fundraising, Hiring, Finance, Competitors
  operations → Operations, Customers
  ecommerce → Catalog, Advertising, Sales, Customers
  data_analyst → Product, Customers
  researcher → Product, Competitors
  （多角色取并集）

补充: "还有什么领域？"
→ seeds 字段: "domains"（领域名称数组）
```

**Q6：工作内容** — 多选 + 补充
```
选项从 DOMAIN_ACTIVITIES 动态生成（已选领域 + _general），合并去重：
  每个领域提供 3-5 个活动选项，例如：
  Product: 写 PRD、用户调研、功能优先级、产品评审、指标定义
  Growth: 增长策略、内容营销/SEO、A/B 测试、KOL/渠道合作、社区运营
  Competitors: 竞品分析、市场调研、定位策略
  _general: 写代码、内容创作、数据分析、文档整理

补充: "还有什么常做的事？"
→ seeds 字段: "work_activities"（逗号分隔字符串：选中项 + 补充文本）
```

**Q7：常用工具** — 多选 + 补充
```
选项从 ROLE_TOOLS 动态生成（已选角色 + _general）：
  角色工具示例：
    产品经理: Figma, Jira/Linear, 数据分析 (Mixpanel/Amplitude)
    工程师: GitHub/GitLab, VS Code/IDE, Docker/CI-CD
    增长/市场: Google Analytics, SEO 工具, 邮件营销, 社交媒体工具
  通用: Notion, 飞书, Slack/Discord, Google Workspace, Microsoft 365, 钉钉

补充: "还用什么工具？"
→ seeds 字段: "tools"（数组）, "tools_supplement"
```

### 第 3 轮：风格 + 偏好（Q8-Q10）

通用问题，不随角色变化。

**Q8：协作风格** — 单选
```
选项:
  - 直接高效 — 直接给方案，少问问题 (direct)
  - 先理解再产出 — 可以多问几个问题确保准确 (thorough)
  - 对等讨论 — 主动质疑我的想法，帮我发现盲点 (challenger)
  - 边做边教 — 解释你的思路，帮我学到新东西 (teacher)
→ seeds 字段: "collaboration_style"
```

**Q9：输出风格** — 单选
```
选项:
  - 直接高效（推荐）— 简洁，多用表格和要点，不废话 (default)
  - 详尽完整 — 详细解释，附带示例和上下文 (detailed)
  - 轻松随意 — 非正式，像跟同事聊天 (casual)
→ seeds 字段: "output_style"
```

**Q10：偏好与禁忌**（可选）— 文本输入
```
引导: 语言/语气、格式偏好、要避免的。
→ seeds 字段: "preferences_and_tools"
```

### 安装路径
```
问题: "系统安装到哪个目录？"
默认: ~/Documents/personal-memory
→ CLI 参数: --install-dir
```

---

## Phase 3: 执行安装

收集完 Q0-Q10 所有答案后，写入 **v2 格式** 的临时 JSON 文件并运行安装脚本：

```bash
# 1. 将 AskUserQuestion 收集的答案写入临时 JSON（v2 格式）
cat > /tmp/pms-seeds.json << 'EOF'
{
  "version": 2,
  "language": "zh",
  "name": "Alice",
  "roles": ["product_manager", "founder_ceo"],
  "roles_supplement": "也兼做一些增长实验",
  "role_context": "在一个 5 人创业团队做一个叫 ego 的 AI 浏览器",
  "stage": "MVP 开发中",
  "stage_supplement": "刚上线 2 周，还在修 bug",
  "domains": ["Product", "Competitors", "Customers", "Growth", "Fundraising", "Hiring", "Finance"],
  "work_activities": "写 PRD、产品文档, 竞品分析、市场调研, 融资策略、投资人沟通",
  "tools": ["Figma", "Notion", "飞书", "GitHub"],
  "tools_supplement": "内部用 Linear 做项目管理",
  "collaboration_style": "challenger",
  "output_style": "default",
  "preferences_and_tools": "不要用破折号",
  "completed": true,
  "role_and_context": "产品经理 / 创始人（也兼做一些增长实验），在一个 5 人创业团队做一个叫 ego 的 AI 浏览器"
}
EOF

# 2. 运行安装（传入 seeds 文件）
# --domains 可选，v2 seeds 会自动提取领域
cd /path/to/personal-memory-system
python3 scripts/auto-install.py \
  --name "Alice" \
  --seeds /tmp/pms-seeds.json \
  --install-dir ~/Documents/personal-memory
```

此脚本自动完成 Phase 3-5（模板安装 + Hook 安装 + Memory Server 构建 + Onboarding 种子写入 + 验证）。

使用 v2 seeds 时 `--domains` 参数可选 — 领域会自动从 seeds 文件中提取。

如果 auto-install.py 不可用，使用基础安装脚本（注意：onboarding 需要交互式完成）：

```bash
python3 scripts/install.py \
  --name "用户名" \
  --role "角色" \
  --domains "Product,Growth" \
  --install-dir ~/Documents/personal-memory
```

---

## Phase 4: 构建 Memory Server

> 如果使用了 `auto-install.py`，此步骤已自动完成，可跳过。

```bash
cd ~/Documents/personal-memory/.claude/memory-server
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
python3 scripts/verify-installation.py ~/Documents/personal-memory
```

支持 `--fix` 自动修复常见问题，`--json` 输出 JSON 格式。

或手动执行 VERIFY.md 中的验证清单。关键检查项：

1. 文件结构完整性
```bash
INSTALL_DIR=~/Documents/personal-memory  # 如果选了其他路径请修改
ls -la $INSTALL_DIR/CLAUDE.md
ls -la $INSTALL_DIR/_me/profile.md
ls -la $INSTALL_DIR/.claude/hooks/session-start.py
ls -la $INSTALL_DIR/.claude/memory-server/dist/index.js
```

2. Hook 脚本可执行
```bash
python3 $INSTALL_DIR/.claude/hooks/session-start.py --help 2>/dev/null; echo "Exit: $?"
```

3. MCP 配置存在
```bash
cat $INSTALL_DIR/.mcp.json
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
