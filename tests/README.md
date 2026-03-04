# Personal Memory System — Test Documentation

This directory contains the complete test suite, covering the installation flow, Hook system, Memory Server, and end-to-end integration.

## Test Structure

```
tests/
├── unit/                      # Unit tests (existing)
│   ├── test_hook_utils.py
│   ├── test_rating_capture.py
│   ├── test_transcript.py
│   └── test_transcript_analysis.py
├── test_installation.py       # Integration tests (new)
├── test_e2e.sh               # End-to-end test script (new)
├── fixtures/                  # Test data
└── conftest.py               # pytest configuration

core/memory-server/src/
├── search.test.ts            # Search engine tests (existing)
├── indexer.test.ts           # Indexer tests (new)
└── mcp_server.test.ts        # MCP service tests (new)
```

## Running Tests

### Python Tests (Hook System + Installation Flow)

```bash
# Run all Python tests
cd /path/to/personal-memory-system
pytest tests/ -v

# Run unit tests
pytest tests/unit/ -v

# Run integration tests
pytest tests/test_installation.py -v

# Run a specific test
pytest tests/unit/test_hook_utils.py::TestParseLessons -v
```

### TypeScript Tests (Memory Server)

```bash
cd core/memory-server

# Run all tests
npm test

# Run a specific test file
npm test search.test.ts
npm test indexer.test.ts
npm test mcp_server.test.ts

# Watch mode
npm run test:watch
```

### End-to-End Tests

```bash
# Full test (includes npm build)
bash tests/test_e2e.sh

# Skip build (faster)
bash tests/test_e2e.sh --skip-build

# Keep temporary directory for debugging
bash tests/test_e2e.sh --keep
```

## Test Coverage

### Hook System Unit Tests (tests/unit/)

- **test_hook_utils.py**: Utility function tests
  - U11-U13: `read_stdin()` JSON parsing
  - U14-U17: `output_result()` and `fail_open()`
  - U18-U22: JSON file operations
  - U23-U25: Text file reading
  - U26-U31: `parse_lessons()` experience parsing
  - U32-U33: State operations

- **test_rating_capture.py**: Rating capture tests
- **test_transcript.py**: Transcript parsing tests
- **test_transcript_analysis.py**: Session analysis tests

### Installation Flow Integration Tests (tests/test_installation.py)

- **I01-I09**: File structure verification
- **I10-I13**: Configuration file verification
- **I14-I15**: Placeholder replacement verification
- **I16-I19**: Hook execution tests
- **I20**: Idempotency test
- **I21-I22**: Verification tool tests
- **I23-I25**: auto-install.py functionality tests

### Memory Server Tests (core/memory-server/src/)

**search.test.ts** (existing):
- CJK tokenization (hasCJK, bigramize, segmentCJK)
- Keyword search (keywordSearch)

**indexer.test.ts** (new):
- I-01 to I-03: File collection
- I-04 to I-06: Text chunking
- I-07 to I-10: Database operations
- I-11 to I-13: Incremental updates
- I-14 to I-15: Error handling

**mcp_server.test.ts** (new):
- M-01 to M-05: Search integration
- M-06 to M-09: File content reading
- M-10 to M-12: Tool response format

### End-to-End Tests (tests/test_e2e.sh)

- Test 1: Environment detection (Python, Node.js, npm)
- Test 2: Automated installation execution
- Test 3: Core file verification
- Test 4: `_me/` file verification
- Test 5: Hook file verification
- Test 6: Configuration file JSON validation
- Test 7: Hook syntax check
- Test 8: Hook execution tests (4 Hooks)
- Test 9: Memory Server check
- Test 10: Verification tool test
- Test 11: Installation report verification

## Test Data (fixtures/)

Mock data and configuration files used by tests are stored in the `fixtures/` directory.

## CI/CD Integration

### GitHub Actions Example

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: '3.11'
      - uses: actions/setup-node@v3
        with:
          node-version: '20'

      # Python tests
      - name: Install Python dependencies
        run: pip install pytest

      - name: Run Python tests
        run: pytest tests/ -v

      # TypeScript tests
      - name: Install Node dependencies
        run: cd core/memory-server && npm install

      - name: Run TypeScript tests
        run: cd core/memory-server && npm test

      # E2E tests
      - name: Run E2E tests
        run: bash tests/test_e2e.sh --skip-build
```

## Debugging Failed Tests

### Viewing Detailed Output

```bash
# pytest verbose mode
pytest tests/test_installation.py -vv -s

# vitest debug mode
cd core/memory-server
npm test -- --reporter=verbose
```

### Preserving the Test Environment

```bash
# E2E test: keep temporary directory
bash tests/test_e2e.sh --keep

# Integration test: use --pdb to enter debugger
pytest tests/test_installation.py --pdb
```

### Viewing Installation Logs

E2E tests generate logs in the temporary directory:
- `.install-stdout.log`: Install script output
- `.install-report.json`: Installation report
- `.verify-output.json`: Verification report

## Adding New Tests

### Python Tests

1. Create a `test_*.py` file in `tests/unit/` or `tests/`
2. Write tests using pytest style
3. Use fixtures from `conftest.py`

```python
def test_my_feature(mock_project_dir):
    # Use fixture
    assert (mock_project_dir / "_me" / "profile.md").exists()
```

### TypeScript Tests

1. Create a `*.test.ts` file in `core/memory-server/src/`
2. Write tests using vitest style

```typescript
import { describe, it, expect } from "vitest";

describe("My Feature", () => {
  it("should work", () => {
    expect(true).toBe(true);
  });
});
```

## Testing Best Practices

1. **Isolation**: Each test uses an independent temporary directory or in-memory database
2. **Cleanup**: Use `afterEach` or `trap` to clean up test resources
3. **Reproducibility**: Tests should not depend on external state or network
4. **Speed**: Unit tests should complete in seconds, integration tests in minutes
5. **Clarity**: Test names should describe what is being tested, making failures easy to diagnose

## Troubleshooting

### pytest Cannot Find Module

```bash
# Make sure to run from the repository root
cd /path/to/personal-memory-system
pytest tests/
```

### vitest Cannot Find Module

```bash
# Make sure dependencies are installed
cd core/memory-server
npm install
npm test
```

### E2E Tests Failing

```bash
# Use --keep to preserve temporary directory
bash tests/test_e2e.sh --keep

# View logs
cat /tmp/pms-e2e-*/.install-stdout.log
```

## Performance Benchmarks

- Unit tests (Python): < 5 seconds
- Unit tests (TypeScript): < 10 seconds
- Integration tests: < 60 seconds (build skipped)
- E2E tests: < 120 seconds (including build)

## Contributing Guidelines

Before submitting a PR, please ensure:
1. All existing tests pass
2. New features include tests
3. Test coverage does not decrease
4. E2E tests pass

---

<details>
<summary>中文版 / Chinese Version</summary>

# Personal Memory System — 测试文档

本目录包含完整的测试套件，覆盖安装流程、Hook 系统、Memory Server 和端到端集成。

## 测试结构

```
tests/
├── unit/                      # 单元测试（已有）
│   ├── test_hook_utils.py
│   ├── test_rating_capture.py
│   ├── test_transcript.py
│   └── test_transcript_analysis.py
├── test_installation.py       # 集成测试（新增）
├── test_e2e.sh               # 端到端测试脚本（新增）
├── fixtures/                  # 测试数据
└── conftest.py               # pytest 配置

core/memory-server/src/
├── search.test.ts            # 搜索引擎测试（已有）
├── indexer.test.ts           # 索引器测试（新增）
└── mcp_server.test.ts        # MCP 服务测试（新增）
```

## 运行测试

### Python 测试（Hook 系统 + 安装流程）

```bash
# 运行所有 Python 测试
cd /path/to/personal-memory-system
pytest tests/ -v

# 运行单元测试
pytest tests/unit/ -v

# 运行集成测试
pytest tests/test_installation.py -v

# 运行特定测试
pytest tests/unit/test_hook_utils.py::TestParseLessons -v
```

### TypeScript 测试（Memory Server）

```bash
cd core/memory-server

# 运行所有测试
npm test

# 运行特定测试文件
npm test search.test.ts
npm test indexer.test.ts
npm test mcp_server.test.ts

# 监听模式
npm run test:watch
```

### 端到端测试

```bash
# 完整测试（包含 npm 构建）
bash tests/test_e2e.sh

# 跳过构建（更快）
bash tests/test_e2e.sh --skip-build

# 保留临时目录用于调试
bash tests/test_e2e.sh --keep
```

## 测试覆盖率

### Hook 系统单元测试（tests/unit/）

- **test_hook_utils.py**: 工具函数测试
  - U11-U13: `read_stdin()` JSON 解析
  - U14-U17: `output_result()` 和 `fail_open()`
  - U18-U22: JSON 文件操作
  - U23-U25: 文本文件读取
  - U26-U31: `parse_lessons()` 经验解析
  - U32-U33: State 操作

- **test_rating_capture.py**: 评分捕获测试
- **test_transcript.py**: Transcript 解析测试
- **test_transcript_analysis.py**: 会话分析测试

### 安装流程集成测试（tests/test_installation.py）

- **I01-I09**: 文件结构验证
- **I10-I13**: 配置文件验证
- **I14-I15**: 占位符替换验证
- **I16-I19**: Hook 执行测试
- **I20**: 幂等性测试
- **I21-I22**: 验证工具测试
- **I23-I25**: auto-install.py 功能测试

### Memory Server 测试（core/memory-server/src/）

**search.test.ts**（已有）:
- 中文分词（hasCJK, bigramize, segmentCJK）
- 关键词搜索（keywordSearch）

**indexer.test.ts**（新增）:
- I-01 到 I-03: 文件收集
- I-04 到 I-06: 文本分块
- I-07 到 I-10: 数据库操作
- I-11 到 I-13: 增量更新
- I-14 到 I-15: 错误处理

**mcp_server.test.ts**（新增）:
- M-01 到 M-05: 搜索集成
- M-06 到 M-09: 文件内容读取
- M-10 到 M-12: 工具响应格式

### 端到端测试（tests/test_e2e.sh）

- Test 1: 环境检测（Python, Node.js, npm）
- Test 2: 自动化安装执行
- Test 3: 核心文件验证
- Test 4: _me/ 文件验证
- Test 5: Hook 文件验证
- Test 6: 配置文件 JSON 验证
- Test 7: Hook 语法检查
- Test 8: Hook 执行测试（4 个 Hook）
- Test 9: Memory Server 检查
- Test 10: 验证工具测试
- Test 11: 安装报告验证

## 测试数据（fixtures/）

测试使用的模拟数据和配置文件存放在 `fixtures/` 目录。

## CI/CD 集成

### GitHub Actions 示例

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: '3.11'
      - uses: actions/setup-node@v3
        with:
          node-version: '20'

      # Python 测试
      - name: Install Python dependencies
        run: pip install pytest

      - name: Run Python tests
        run: pytest tests/ -v

      # TypeScript 测试
      - name: Install Node dependencies
        run: cd core/memory-server && npm install

      - name: Run TypeScript tests
        run: cd core/memory-server && npm test

      # E2E 测试
      - name: Run E2E tests
        run: bash tests/test_e2e.sh --skip-build
```

## 调试失败的测试

### 查看详细输出

```bash
# pytest 详细模式
pytest tests/test_installation.py -vv -s

# vitest 调试模式
cd core/memory-server
npm test -- --reporter=verbose
```

### 保留测试环境

```bash
# E2E 测试保留临时目录
bash tests/test_e2e.sh --keep

# 集成测试使用 --pdb 进入调试器
pytest tests/test_installation.py --pdb
```

### 查看安装日志

E2E 测试会在临时目录生成日志：
- `.install-stdout.log`: 安装脚本输出
- `.install-report.json`: 安装报告
- `.verify-output.json`: 验证报告

## 添加新测试

### Python 测试

1. 在 `tests/unit/` 或 `tests/` 创建 `test_*.py` 文件
2. 使用 pytest 风格编写测试
3. 使用 `conftest.py` 中的 fixtures

```python
def test_my_feature(mock_project_dir):
    # 使用 fixture
    assert (mock_project_dir / "_me" / "profile.md").exists()
```

### TypeScript 测试

1. 在 `core/memory-server/src/` 创建 `*.test.ts` 文件
2. 使用 vitest 风格编写测试

```typescript
import { describe, it, expect } from "vitest";

describe("My Feature", () => {
  it("should work", () => {
    expect(true).toBe(true);
  });
});
```

## 测试最佳实践

1. **隔离性**: 每个测试使用独立的临时目录或内存数据库
2. **清理**: 使用 `afterEach` 或 `trap` 清理测试资源
3. **可重复性**: 测试不依赖外部状态或网络
4. **快速**: 单元测试应在秒级完成，集成测试在分钟级
5. **清晰**: 测试名称描述测试内容，失败时易于定位

## 故障排查

### pytest 找不到模块

```bash
# 确保在仓库根目录运行
cd /path/to/personal-memory-system
pytest tests/
```

### vitest 找不到模块

```bash
# 确保依赖已安装
cd core/memory-server
npm install
npm test
```

### E2E 测试失败

```bash
# 使用 --keep 保留临时目录
bash tests/test_e2e.sh --keep

# 查看日志
cat /tmp/pms-e2e-*/.install-stdout.log
```

## 性能基准

- 单元测试（Python）: < 5 秒
- 单元测试（TypeScript）: < 10 秒
- 集成测试: < 60 秒（跳过构建）
- E2E 测试: < 120 秒（包含构建）

## 贡献指南

提交 PR 前请确保：
1. 所有现有测试通过
2. 新功能包含测试
3. 测试覆盖率不降低
4. E2E 测试通过

</details>
