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

## 回滚

如果升级出现问题：

```bash
cd your-install-dir
cp -r .backup/YYYYMMDD/hooks .claude/hooks
cp .backup/YYYYMMDD/CLAUDE.md CLAUDE.md
```
