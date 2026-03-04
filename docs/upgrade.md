# Upgrade Guide

## Upgrade Strategy

The system follows the "user/system separation" principle:

- **System files** (Hooks, MCP service, CLAUDE.md templates) will be overwritten
- **User files** (`_me/`, project data, memory data) are never overwritten

## Upgrade Steps

### 1. Backup (automatic)

```bash
cd your-install-dir
mkdir -p .backup/$(date +%Y%m%d)
cp -r .claude/hooks .backup/$(date +%Y%m%d)/hooks
cp CLAUDE.md .backup/$(date +%Y%m%d)/CLAUDE.md
```

### 2. Pull the Latest Version

```bash
cd /path/to/personal-memory-system
git pull
```

### 3. Run the Upgrade

```bash
python3 scripts/install.py \
  --config your-install-dir/config.json \
  --install-dir your-install-dir
```

The install script will:
- Overwrite system files (Hooks, MCP service)
- Skip existing user files
- Update CLAUDE.md (if the user has not manually modified it)

### 4. Rebuild Memory Server

```bash
cd your-install-dir/.claude/memory-server
npm install
npm run build
```

### 5. Verify

Run the verification checklist in VERIFY.md.

## Version Compatibility

| Version | Changes | Compatibility |
|---------|---------|---------------|
| 1.0.0 | Initial release | — |
| 1.1.0 | Search-first strategy, configurable thresholds, Agent summary, old session cleanup | Fully backward compatible. New config fields have safe defaults. |

### v1.1.0 Upgrade Notes

**New config fields** (add to your existing `config.json`):
```json
{
  "system": {
    "lesson_injection_enabled": false,
    "mandatory_search_enabled": true,
    "closing_warning_round": 15
  }
}
```

**What changed**:
- `lesson_injection_enabled` (default: `false`): Lesson injection in `user-prompt.py` is now **opt-in**. The system relies on the Agent using `memory_search` to find relevant lessons instead.
- `mandatory_search_enabled` (default: `true`): Injects a "search before answering" rule into Layer 0.
- `closing_warning_round` changed from `12` to `15` (more practical based on real-world usage).
- Session summaries now prefer Agent-produced `---session-summary---` blocks; falls back to regex extraction (marked as "Degraded").
- Old session files beyond 30 are auto-cleaned.
- New metrics tracked in `state.json`: `heartbeat_fires`, `lessons_writes`.

**No action needed if upgrading**: All new config fields have safe defaults. Existing behavior is preserved.

## Rollback

If an upgrade causes issues:

```bash
cd your-install-dir
cp -r .backup/YYYYMMDD/hooks .claude/hooks
cp .backup/YYYYMMDD/CLAUDE.md CLAUDE.md
```

---

<details>
<summary>中文版 / Chinese Version</summary>

# 升级指南

## 升级策略

系统遵循"用户/系统分离"原则：

- **系统文件**（Hook、MCP 服务、CLAUDE.md 模板）会被覆盖
- **用户文件**（_me/、项目数据、记忆数据）永远不会被覆盖

## 升级步骤

### 1. 备份（自动）

```bash
cd your-install-dir
mkdir -p .backup/$(date +%Y%m%d)
cp -r .claude/hooks .backup/$(date +%Y%m%d)/hooks
cp CLAUDE.md .backup/$(date +%Y%m%d)/CLAUDE.md
```

### 2. 拉取最新版本

```bash
cd /path/to/personal-memory-system
git pull
```

### 3. 运行升级

```bash
python3 scripts/install.py \
  --config your-install-dir/config.json \
  --install-dir your-install-dir
```

安装脚本会：
- 覆盖系统文件（Hook、MCP 服务）
- 跳过已存在的用户文件
- 更新 CLAUDE.md（如果用户未手动修改）

### 4. 重建 Memory Server

```bash
cd your-install-dir/.claude/memory-server
npm install
npm run build
```

### 5. 验证

运行 VERIFY.md 中的验证清单。

## 版本兼容性

| 版本 | 变更 | 兼容性 |
|------|------|--------|
| 1.0.0 | 初始版本 | — |
| 1.1.0 | 搜索优先策略、可配置阈值、Agent 摘要、旧会话清理 | 完全向后兼容。新配置字段有安全默认值。 |

### v1.1.0 升级说明

**新配置字段**（添加到现有 `config.json`）：
```json
{
  "system": {
    "lesson_injection_enabled": false,
    "mandatory_search_enabled": true,
    "closing_warning_round": 15
  }
}
```

**变更内容**：
- `lesson_injection_enabled`（默认 `false`）：`user-prompt.py` 中的经验注入改为**可选**。系统改为依赖 Agent 通过 `memory_search` 主动搜索。
- `mandatory_search_enabled`（默认 `true`）：在 Layer 0 注入"回答前搜索"规则。
- `closing_warning_round` 从 `12` 调整为 `15`（实战反馈更合理）。
- 会话摘要优先使用 Agent 产出的 `---session-summary---` 块；找不到时降级为 regex 提取（标注"降级"）。
- 超过 30 份的旧会话文件自动清理。
- `state.json` 新增指标追踪：`heartbeat_fires`、`lessons_writes`。

**升级无需额外操作**：所有新配置字段都有安全默认值，现有行为得以保留。

## 回滚

如果升级出现问题：

```bash
cd your-install-dir
cp -r .backup/YYYYMMDD/hooks .claude/hooks
cp .backup/YYYYMMDD/CLAUDE.md CLAUDE.md
```

</details>
