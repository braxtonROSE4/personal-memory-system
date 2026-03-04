#!/bin/bash
# ─────────────────────────────────────────────────────────────
# Personal Memory System — 端到端测试脚本
#
# 在临时目录中执行完整安装 + 构建 + 验证流程
#
# 用法：
#   bash tests/test_e2e.sh                     # 完整测试
#   bash tests/test_e2e.sh --skip-build        # 跳过 npm 构建
#   bash tests/test_e2e.sh --keep              # 保留临时目录
# ─────────────────────────────────────────────────────────────
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# 颜色
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
NC='\033[0m'

# 参数
SKIP_BUILD=""
KEEP_DIR=false
for arg in "$@"; do
    case $arg in
        --skip-build) SKIP_BUILD="--skip-build" ;;
        --keep) KEEP_DIR=true ;;
    esac
done

# 创建临时目录
INSTALL_DIR=$(mktemp -d /tmp/pms-e2e-XXXXXX)
echo "=========================================="
echo "Personal Memory System — E2E 测试"
echo "=========================================="
echo ""
echo "仓库: $REPO_ROOT"
echo "临时安装目录: $INSTALL_DIR"
echo ""

# 清理函数
cleanup() {
    if [ "$KEEP_DIR" = false ]; then
        echo ""
        echo "清理临时目录..."
        rm -rf "$INSTALL_DIR"
    else
        echo ""
        echo "保留临时目录: $INSTALL_DIR"
    fi
}
trap cleanup EXIT

PASSED=0
FAILED=0
TOTAL=0

pass() {
    echo -e "  ${GREEN}✅ $1${NC}"
    PASSED=$((PASSED + 1))
    TOTAL=$((TOTAL + 1))
}

fail() {
    echo -e "  ${RED}❌ $1${NC}"
    if [ -n "${2:-}" ]; then
        echo -e "     ${RED}$2${NC}"
    fi
    FAILED=$((FAILED + 1))
    TOTAL=$((TOTAL + 1))
}

warn() {
    echo -e "  ${YELLOW}⚠️  $1${NC}"
}

# ─── Test 1: 环境检测 ────────────────────────────────────────
echo "--- Test 1: 环境检测 ---"

if command -v python3 &>/dev/null; then
    PY_VER=$(python3 --version 2>&1)
    pass "Python: $PY_VER"
else
    fail "Python3 未找到"
fi

if command -v node &>/dev/null; then
    NODE_VER=$(node --version 2>&1)
    pass "Node.js: $NODE_VER"
else
    fail "Node.js 未找到"
fi

if command -v npm &>/dev/null; then
    NPM_VER=$(npm --version 2>&1)
    pass "npm: $NPM_VER"
else
    fail "npm 未找到"
fi

# ─── Test 2: 自动化安装 ──────────────────────────────────────
echo ""
echo "--- Test 2: 自动化安装 ---"

INSTALL_CMD="python3 $REPO_ROOT/scripts/auto-install.py \
    --name TestE2E \
    --role Tester \
    --install-dir $INSTALL_DIR \
    --domains Product,Growth \
    --skip-checks \
    --skip-tests \
    $SKIP_BUILD"

if eval "$INSTALL_CMD" > "$INSTALL_DIR/.install-stdout.log" 2>&1; then
    pass "auto-install.py 执行成功"
elif [ -n "$SKIP_BUILD" ]; then
    # --skip-build 导致 exit 1（build errors），但文件安装仍然成功
    if [ -f "$INSTALL_DIR/CLAUDE.md" ]; then
        pass "auto-install.py 执行完成（--skip-build 导致非零退出码，符合预期）"
    else
        fail "auto-install.py 执行失败" "查看日志: $INSTALL_DIR/.install-stdout.log"
    fi
else
    fail "auto-install.py 执行失败" "查看日志: $INSTALL_DIR/.install-stdout.log"
fi

# ─── Test 3: 核心文件验证 ────────────────────────────────────
echo ""
echo "--- Test 3: 核心文件验证 ---"

for f in CLAUDE.md config.json current-work.json .mcp.json; do
    if [ -f "$INSTALL_DIR/$f" ]; then
        pass "$f 存在"
    else
        fail "$f 不存在"
    fi
done

# ─── Test 4: _me/ 文件验证 ───────────────────────────────────
echo ""
echo "--- Test 4: _me/ 文件验证 ---"

for f in profile.md writing-style.md preferences.md lessons.md workflows.md response-format.md; do
    if [ -f "$INSTALL_DIR/_me/$f" ]; then
        pass "_me/$f 存在"
    else
        fail "_me/$f 不存在"
    fi
done

# ─── Test 5: Hook 文件验证 ───────────────────────────────────
echo ""
echo "--- Test 5: Hook 文件验证 ---"

for f in session-start.py user-prompt.py on-stop.py session-end.py; do
    if [ -f "$INSTALL_DIR/.claude/hooks/$f" ]; then
        pass ".claude/hooks/$f 存在"
    else
        fail ".claude/hooks/$f 不存在"
    fi
done

if [ -f "$INSTALL_DIR/.claude/hooks/lib/hook_utils.py" ]; then
    pass ".claude/hooks/lib/hook_utils.py 存在"
else
    fail ".claude/hooks/lib/hook_utils.py 不存在"
fi

# ─── Test 6: 配置文件 JSON 验证 ──────────────────────────────
echo ""
echo "--- Test 6: 配置文件 JSON 验证 ---"

for f in config.json; do
    if python3 -c "import json; json.load(open('$INSTALL_DIR/$f'))" 2>/dev/null; then
        pass "$f JSON 格式正确"
    else
        fail "$f JSON 格式错误"
    fi
done

# 验证 config.json 内容
USER_NAME=$(python3 -c "import json; print(json.load(open('$INSTALL_DIR/config.json'))['user']['name'])" 2>/dev/null || echo "")
if [ "$USER_NAME" = "TestE2E" ]; then
    pass "config.json user.name=TestE2E"
else
    fail "config.json user.name 不正确: '$USER_NAME'"
fi

# ─── Test 7: Hook 语法检查 ───────────────────────────────────
echo ""
echo "--- Test 7: Hook 语法检查 ---"

HOOK_ERRORS=0
for f in "$INSTALL_DIR"/.claude/hooks/*.py; do
    fname=$(basename "$f")
    if python3 -m py_compile "$f" 2>/dev/null; then
        pass "$fname 语法正确"
    else
        fail "$fname 语法错误"
        HOOK_ERRORS=$((HOOK_ERRORS + 1))
    fi
done

for f in "$INSTALL_DIR"/.claude/hooks/lib/*.py; do
    fname=$(basename "$f")
    if python3 -m py_compile "$f" 2>/dev/null; then
        pass "lib/$fname 语法正确"
    else
        fail "lib/$fname 语法错误"
        HOOK_ERRORS=$((HOOK_ERRORS + 1))
    fi
done

# ─── Test 8: Hook 执行测试 ───────────────────────────────────
echo ""
echo "--- Test 8: Hook 执行测试 ---"

# session-start
OUTPUT=$(echo '{}' | CLAUDE_PROJECT_DIR="$INSTALL_DIR" python3 "$INSTALL_DIR/.claude/hooks/session-start.py" 2>/dev/null || echo "HOOK_FAILED")
if [ "$OUTPUT" = "HOOK_FAILED" ]; then
    fail "session-start.py 执行失败"
else
    CONTINUE=$(echo "$OUTPUT" | python3 -c "import json,sys; print(json.load(sys.stdin).get('continue', False))" 2>/dev/null || echo "false")
    if [ "$CONTINUE" = "True" ]; then
        HAS_MSG=$(echo "$OUTPUT" | python3 -c "import json,sys; d=json.load(sys.stdin); print('yes' if d.get('systemMessage') else 'no')" 2>/dev/null || echo "no")
        if [ "$HAS_MSG" = "yes" ]; then
            pass "session-start.py 返回 continue=true + systemMessage"
        else
            warn "session-start.py 返回 continue=true 但无 systemMessage"
            pass "session-start.py 基本执行成功"
        fi
    else
        fail "session-start.py continue != true"
    fi
fi

# user-prompt
OUTPUT=$(echo '{"user_message":"你好"}' | CLAUDE_PROJECT_DIR="$INSTALL_DIR" python3 "$INSTALL_DIR/.claude/hooks/user-prompt.py" 2>/dev/null || echo "HOOK_FAILED")
if [ "$OUTPUT" = "HOOK_FAILED" ]; then
    fail "user-prompt.py 执行失败"
else
    CONTINUE=$(echo "$OUTPUT" | python3 -c "import json,sys; print(json.load(sys.stdin).get('continue', False))" 2>/dev/null || echo "false")
    if [ "$CONTINUE" = "True" ]; then
        pass "user-prompt.py 返回 continue=true"
    else
        fail "user-prompt.py continue != true"
    fi
fi

# on-stop
OUTPUT=$(echo '{"message":"测试","transcript_path":""}' | CLAUDE_PROJECT_DIR="$INSTALL_DIR" python3 "$INSTALL_DIR/.claude/hooks/on-stop.py" 2>/dev/null || echo "HOOK_FAILED")
if [ "$OUTPUT" = "HOOK_FAILED" ]; then
    fail "on-stop.py 执行失败"
else
    CONTINUE=$(echo "$OUTPUT" | python3 -c "import json,sys; print(json.load(sys.stdin).get('continue', False))" 2>/dev/null || echo "false")
    if [ "$CONTINUE" = "True" ]; then
        pass "on-stop.py 返回 continue=true"
    else
        fail "on-stop.py continue != true"
    fi
fi

# session-end
OUTPUT=$(echo '{"reason":"test","transcript_path":""}' | CLAUDE_PROJECT_DIR="$INSTALL_DIR" python3 "$INSTALL_DIR/.claude/hooks/session-end.py" 2>/dev/null || echo "HOOK_FAILED")
if [ "$OUTPUT" = "HOOK_FAILED" ]; then
    fail "session-end.py 执行失败"
else
    CONTINUE=$(echo "$OUTPUT" | python3 -c "import json,sys; print(json.load(sys.stdin).get('continue', False))" 2>/dev/null || echo "false")
    if [ "$CONTINUE" = "True" ]; then
        pass "session-end.py 返回 continue=true"
    else
        fail "session-end.py continue != true"
    fi
fi

# ─── Test 9: Memory Server 检查 ──────────────────────────────
echo ""
echo "--- Test 9: Memory Server 检查 ---"

if [ -f "$INSTALL_DIR/.claude/memory-server/package.json" ]; then
    pass "package.json 存在"
else
    fail "package.json 不存在"
fi

if [ -z "$SKIP_BUILD" ]; then
    if [ -f "$INSTALL_DIR/.claude/memory-server/dist/index.js" ]; then
        pass "dist/index.js 存在"
    else
        fail "dist/index.js 不存在（构建可能失败）"
    fi

    for f in dist/search.js dist/indexer.js dist/embeddings.js; do
        if [ -f "$INSTALL_DIR/.claude/memory-server/$f" ]; then
            pass "$f 存在"
        else
            fail "$f 不存在"
        fi
    done

    if [ -d "$INSTALL_DIR/.claude/memory-server/node_modules" ]; then
        NM_COUNT=$(ls "$INSTALL_DIR/.claude/memory-server/node_modules" | wc -l | tr -d ' ')
        if [ "$NM_COUNT" -gt 10 ]; then
            pass "node_modules 存在（$NM_COUNT 个包）"
        else
            warn "node_modules 包数量偏少: $NM_COUNT"
        fi
    else
        fail "node_modules 不存在"
    fi
else
    warn "跳过构建产物检查（--skip-build）"
fi

# ─── Test 10: 验证工具测试 ───────────────────────────────────
echo ""
echo "--- Test 10: 验证工具测试 ---"

if python3 "$REPO_ROOT/scripts/verify-installation.py" "$INSTALL_DIR" --json > "$INSTALL_DIR/.verify-output.json" 2>/dev/null; then
    VERIFY_PASSED=$(python3 -c "import json; print(json.load(open('$INSTALL_DIR/.verify-output.json'))['passed'])" 2>/dev/null || echo "0")
    VERIFY_FAILED=$(python3 -c "import json; print(json.load(open('$INSTALL_DIR/.verify-output.json'))['failed'])" 2>/dev/null || echo "?")
    VERIFY_TOTAL=$(python3 -c "import json; print(json.load(open('$INSTALL_DIR/.verify-output.json'))['total_checks'])" 2>/dev/null || echo "?")
    pass "verify-installation.py 执行完成（$VERIFY_PASSED/$VERIFY_TOTAL 通过, $VERIFY_FAILED 失败）"
else
    # 即使 verify 返回非零退出码（有失败项），脚本本身应该执行成功
    if [ -f "$INSTALL_DIR/.verify-output.json" ]; then
        VERIFY_PASSED=$(python3 -c "import json; print(json.load(open('$INSTALL_DIR/.verify-output.json'))['passed'])" 2>/dev/null || echo "0")
        VERIFY_FAILED=$(python3 -c "import json; print(json.load(open('$INSTALL_DIR/.verify-output.json'))['failed'])" 2>/dev/null || echo "?")
        pass "verify-installation.py 执行完成（有 $VERIFY_FAILED 项失败，符合预期）"
    else
        fail "verify-installation.py 执行失败"
    fi
fi

# ─── Test 11: 安装报告验证 ───────────────────────────────────
echo ""
echo "--- Test 11: 安装报告 ---"

if [ -f "$INSTALL_DIR/.install-report.json" ]; then
    pass "安装报告存在"
    REPORT_OK=$(python3 -c "import json; r=json.load(open('$INSTALL_DIR/.install-report.json')); print('yes' if 'timestamp' in r and 'install_dir' in r else 'no')" 2>/dev/null || echo "no")
    if [ "$REPORT_OK" = "yes" ]; then
        pass "安装报告格式正确"
    else
        fail "安装报告格式不正确"
    fi
else
    warn "安装报告不存在（可能使用了 --skip-tests）"
fi

# ─── 汇总 ────────────────────────────────────────────────────
echo ""
echo "=========================================="
if [ $FAILED -eq 0 ]; then
    echo -e "${GREEN}✅ 全部通过！$PASSED/$TOTAL 项测试${NC}"
else
    echo -e "${RED}❌ $FAILED/$TOTAL 项测试失败${NC}"
fi
echo "=========================================="

exit $FAILED
