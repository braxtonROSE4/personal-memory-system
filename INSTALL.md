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

收集完信息后，使用 Bash 工具执行安装脚本：

```bash
cd /path/to/personal-memory-system
python3 scripts/install.py \
  --name "用户名" \
  --role "角色" \
  --domains "Product,Growth" \
  --install-dir "安装路径"
```

---

## Phase 4: 构建 Memory Server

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

执行 VERIFY.md 中的验证清单。关键检查项：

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
