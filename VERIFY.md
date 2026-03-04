# Personal Memory System — Installation Verification Checklist

After installation, follow this checklist item by item to verify the system is working correctly.

---

## 1. File Structure Verification

### Core Files
- [ ] `CLAUDE.md` exists
- [ ] `config.json` exists
- [ ] `current-work.json` exists
- [ ] `.mcp.json` exists

### User Data Directory
- [ ] `_me/profile.md` exists
- [ ] `_me/writing-style.md` exists
- [ ] `_me/preferences.md` exists
- [ ] `_me/lessons.md` exists
- [ ] `_me/workflows.md` exists
- [ ] `_me/response-format.md` exists

### System Runtime
- [ ] `.claude/hooks/session-start.py` exists
- [ ] `.claude/hooks/user-prompt.py` exists
- [ ] `.claude/hooks/on-stop.py` exists
- [ ] `.claude/hooks/session-end.py` exists
- [ ] `.claude/hooks/lib/hook_utils.py` exists
- [ ] `.claude/memory-server/dist/index.js` exists
- [ ] `.claude/settings.local.json` exists

### Domain Directories (if enabled)
- [ ] `Product/README.md` exists (if Product is enabled)
- [ ] `Product/PRD/CLAUDE.md` exists (if Product is enabled)
- [ ] `Growth/README.md` exists (if Growth is enabled)

---

## 2. Configuration Verification

### config.json Content Check
```bash
cat config.json | python3 -m json.tool
```
- [ ] `user.name` is filled in
- [ ] `domains` is configured correctly
- [ ] `system.hooks_enabled` is true

### .mcp.json Content Check
```bash
cat .mcp.json | python3 -m json.tool
```
- [ ] `mcpServers.memory-search` exists
- [ ] `command` is "node"
- [ ] `args` contains the correct dist/index.js path
- [ ] `env.CLAUDE_PROJECT_DIR` points to the installation directory

---

## 3. Hook Script Verification

### Script Executability
```bash
python3 .claude/hooks/session-start.py --help 2>&1 | head -5
python3 .claude/hooks/user-prompt.py --help 2>&1 | head -5
python3 .claude/hooks/on-stop.py --help 2>&1 | head -5
python3 .claude/hooks/session-end.py --help 2>&1 | head -5
```
- [ ] All scripts run without syntax errors

### Hook Configuration Check
```bash
cat .claude/settings.local.json | python3 -m json.tool
```
- [ ] `hooks.SessionStart` configuration exists
- [ ] `hooks.UserPromptSubmit` configuration exists
- [ ] `hooks.Stop` configuration exists
- [ ] `hooks.SessionEnd` configuration exists

---

## 4. Memory Server Verification

### Build Artifacts Check
```bash
ls -la .claude/memory-server/dist/
```
- [ ] `index.js` exists
- [ ] `search.js` exists
- [ ] `indexer.js` exists
- [ ] `embeddings.js` exists

### Dependency Installation Check
```bash
ls .claude/memory-server/node_modules/ | wc -l
```
- [ ] node_modules exists and contains dependencies (should have 100+ packages)

### Manual MCP Service Test
```bash
cd .claude/memory-server
CLAUDE_PROJECT_DIR="$(pwd)/../.." node dist/index.js
```
Press Ctrl+C to exit, then check:
- [ ] Service starts without errors
- [ ] Output contains "MCP server started"

---

## 5. Functional Verification

### Layer 0 Loading Test

Run in the installation directory:
```bash
claude chat
```

Say "Hello" in the conversation and check whether the Agent's response:
- [ ] Knows your name
- [ ] Knows your role
- [ ] Response style matches configuration

### Memory Search Test

Say "Search my profile" in the conversation and check:
- [ ] `memory_search` tool is called
- [ ] Returns relevant results (e.g., profile.md content)

### Hook Trigger Test

Check `.claude/hooks/state.json`:
```bash
cat .claude/hooks/state.json | python3 -m json.tool
```
- [ ] `last_scan` timestamp has been updated
- [ ] `processed_files` contains file list

---

## 6. Common Issue Troubleshooting

| Issue | What to Check | Solution |
|-------|--------------|----------|
| Hooks not triggering | `.claude/settings.local.json` paths | Ensure paths are absolute or relative to the project root |
| Layer 0 not loaded | `session-start.py` execution | Run the script manually to check for errors |
| MCP search returns no results | `dist/index.js` exists | Re-run `npm run build` |
| Vector search unavailable | `OPENAI_API_KEY` environment variable | Set the environment variable or use FTS5 text search |
| Lessons not being captured | `current-work.json` updates | Check if `on-stop.py` is executing normally |

---

## 7. Completeness Confirmation

After all verifications pass, confirm the following features work correctly:

- [ ] Personal profile is automatically loaded at each session start (Layer 0)
- [ ] Corresponding domain knowledge is automatically loaded after domain identification (Layer 1)
- [ ] Memory search is available (`memory_search` tool)
- [ ] Experience review triggers periodically (every 7 rounds)
- [ ] Session summary is automatically generated at session end

---

## Verification Complete

If all checks pass, the system has been successfully installed and is ready for use.

If you encounter issues, check:
- Hook script logs: `.claude/hooks/state.json`
- Memory Server logs: `.claude/memory/index-sync.log`
- Session summaries: `.claude/memory/sessions/`

---

<details>
<summary>中文版 / Chinese Version</summary>

# Personal Memory System — 安装验证清单

安装完成后，按此清单逐项验证系统是否正常工作。

---

## 1. 文件结构验证

### 核心文件
- [ ] `CLAUDE.md` 存在
- [ ] `config.json` 存在
- [ ] `current-work.json` 存在
- [ ] `.mcp.json` 存在

### 用户数据目录
- [ ] `_me/profile.md` 存在
- [ ] `_me/writing-style.md` 存在
- [ ] `_me/preferences.md` 存在
- [ ] `_me/lessons.md` 存在
- [ ] `_me/workflows.md` 存在
- [ ] `_me/response-format.md` 存在

### 系统运行时
- [ ] `.claude/hooks/session-start.py` 存在
- [ ] `.claude/hooks/user-prompt.py` 存在
- [ ] `.claude/hooks/on-stop.py` 存在
- [ ] `.claude/hooks/session-end.py` 存在
- [ ] `.claude/hooks/lib/hook_utils.py` 存在
- [ ] `.claude/memory-server/dist/index.js` 存在
- [ ] `.claude/settings.local.json` 存在

### 领域目录（如果启用）
- [ ] `Product/README.md` 存在（如果启用 Product）
- [ ] `Product/PRD/CLAUDE.md` 存在（如果启用 Product）
- [ ] `Growth/README.md` 存在（如果启用 Growth）

---

## 2. 配置验证

### config.json 内容检查
```bash
cat config.json | python3 -m json.tool
```
- [ ] `user.name` 已填写
- [ ] `domains` 配置正确
- [ ] `system.hooks_enabled` 为 true

### .mcp.json 内容检查
```bash
cat .mcp.json | python3 -m json.tool
```
- [ ] `mcpServers.memory-search` 存在
- [ ] `command` 为 "node"
- [ ] `args` 包含正确的 dist/index.js 路径
- [ ] `env.CLAUDE_PROJECT_DIR` 指向安装目录

---

## 3. Hook 脚本验证

### 脚本可执行性
```bash
python3 .claude/hooks/session-start.py --help 2>&1 | head -5
python3 .claude/hooks/user-prompt.py --help 2>&1 | head -5
python3 .claude/hooks/on-stop.py --help 2>&1 | head -5
python3 .claude/hooks/session-end.py --help 2>&1 | head -5
```
- [ ] 所有脚本无语法错误

### Hook 配置检查
```bash
cat .claude/settings.local.json | python3 -m json.tool
```
- [ ] `hooks.SessionStart` 配置存在
- [ ] `hooks.UserPromptSubmit` 配置存在
- [ ] `hooks.Stop` 配置存在
- [ ] `hooks.SessionEnd` 配置存在

---

## 4. Memory Server 验证

### 构建产物检查
```bash
ls -la .claude/memory-server/dist/
```
- [ ] `index.js` 存在
- [ ] `search.js` 存在
- [ ] `indexer.js` 存在
- [ ] `embeddings.js` 存在

### 依赖安装检查
```bash
ls .claude/memory-server/node_modules/ | wc -l
```
- [ ] node_modules 存在且包含依赖（应有 100+ 个包）

### 手动测试 MCP 服务
```bash
cd .claude/memory-server
CLAUDE_PROJECT_DIR="$(pwd)/../.." node dist/index.js
```
按 Ctrl+C 退出，检查：
- [ ] 服务启动无错误
- [ ] 输出包含 "MCP server started"

---

## 5. 功能验证

### Layer 0 加载测试

在安装目录中运行：
```bash
claude chat
```

在对话中说："你好"，检查 Agent 回复是否：
- [ ] 知道你的名字
- [ ] 知道你的角色
- [ ] 回复风格符合配置

### 记忆搜索测试

在对话中说："搜索一下我的档案"，检查：
- [ ] `memory_search` 工具被调用
- [ ] 返回了相关结果（如 profile.md 内容）

### Hook 触发测试

查看 `.claude/hooks/state.json`：
```bash
cat .claude/hooks/state.json | python3 -m json.tool
```
- [ ] `last_scan` 时间戳已更新
- [ ] `processed_files` 包含文件列表

---

## 6. 常见问题排查

| 问题 | 检查项 | 解决方案 |
|------|--------|---------|
| Hook 不触发 | `.claude/settings.local.json` 路径 | 确认路径为绝对路径或相对于项目根目录 |
| Layer 0 未加载 | `session-start.py` 执行 | 手动运行脚本检查错误 |
| MCP 搜索无结果 | `dist/index.js` 存在 | 重新运行 `npm run build` |
| 向量搜索不可用 | `OPENAI_API_KEY` 环境变量 | 设置环境变量或使用 FTS5 文本搜索 |
| 经验未沉淀 | `current-work.json` 更新 | 检查 `on-stop.py` 是否正常执行 |

---

## 7. 完整性确认

全部验证通过后，确认以下功能正常：

- [ ] 每次会话自动加载个人档案（Layer 0）
- [ ] 识别领域后自动加载对应知识（Layer 1）
- [ ] 记忆搜索可用（`memory_search` 工具）
- [ ] 经验回顾定期触发（每 7 轮）
- [ ] 会话结束自动生成总结

---

## 验证完成

如果所有检查项通过，系统已成功安装并可正常使用。

如有问题，请查看：
- Hook 脚本日志：`.claude/hooks/state.json`
- Memory Server 日志：`.claude/memory/index-sync.log`
- 会话总结：`.claude/memory/sessions/`

</details>
