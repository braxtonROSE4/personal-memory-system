#!/usr/bin/env python3
"""
共享工具库：所有 Hook 通用的 I/O、JSON、路径常量
"""
from __future__ import annotations
import json
import sys
import os
import re
from pathlib import Path
from datetime import datetime


# ── 路径常量 ──────────────────────────────────────────────
# Plugin 模式优先读 PMS_HOME_PROJECT，回退到 CLAUDE_PROJECT_DIR，最后从文件位置推导
PROJECT_DIR = Path(
    os.environ.get("PMS_HOME_PROJECT", "")
    or os.environ.get("CLAUDE_PROJECT_DIR", "")
    or str(Path(__file__).parent.parent.parent.parent)
)
HOOKS_DIR = PROJECT_DIR / ".claude" / "hooks"
MEMORY_DIR = PROJECT_DIR / ".claude" / "memory"
STATE_FILE = HOOKS_DIR / "state.json"
ME_DIR = PROJECT_DIR / "_me"

# 记忆子目录
SESSIONS_DIR = MEMORY_DIR / "sessions"
SIGNALS_DIR = MEMORY_DIR / "signals"
WORK_DIR = MEMORY_DIR / "work"
CURRENT_WORK_FILE = WORK_DIR / "current-work.json"
PENDING_LEARNINGS_FILE = MEMORY_DIR / "pending-learnings.json"
INDEX_SYNC_LOG = MEMORY_DIR / "index-sync.log"
RATINGS_FILE = SIGNALS_DIR / "ratings.jsonl"
CONFIG_FILE = PROJECT_DIR / "config.json"


# ── Language ──────────────────────────────────────────────
def get_language() -> str:
    """Get configured language from config.json. Defaults to 'en'."""
    try:
        if CONFIG_FILE.exists():
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                config = json.load(f)
            if isinstance(config, dict):
                return config.get("user", {}).get("language", "en")
    except (json.JSONDecodeError, IOError, KeyError):
        pass
    return "en"


def get_config_value(key_path: str, default=None):
    """Read a nested config value using dot notation (e.g., 'system.closing_warning_round').

    Fail-open: returns default on any error.
    """
    try:
        if not CONFIG_FILE.exists():
            return default
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            config = json.load(f)
        if not isinstance(config, dict):
            return default
        keys = key_path.split(".")
        current = config
        for key in keys:
            if not isinstance(current, dict):
                return default
            current = current.get(key)
            if current is None:
                return default
        return current
    except (json.JSONDecodeError, IOError, KeyError, TypeError):
        return default


# ── 安全 I/O ──────────────────────────────────────────────
def read_stdin() -> dict:
    """安全读取 Hook stdin JSON 输入"""
    try:
        return json.loads(sys.stdin.read())
    except (json.JSONDecodeError, IOError, ValueError):
        return {}


def output_result(continue_: bool = True, system_message: str = ""):
    """输出 Hook 结果 JSON 到 stdout"""
    result = {"continue": continue_}
    if system_message:
        result["systemMessage"] = system_message
    print(json.dumps(result, ensure_ascii=False))


def fail_open():
    """任何异常时的安全退出：不阻塞对话"""
    output_result(continue_=True)


# ── JSON 文件操作 ──────────────────────────────────────────
def load_json(path: Path, default=None) -> dict | list:
    """安全读取 JSON 文件"""
    if default is None:
        default = {}
    if not path.exists():
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return default


def save_json(path: Path, data):
    """安全写入 JSON 文件（自动创建父目录）"""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except IOError:
        pass


def append_jsonl(path: Path, record: dict):
    """追加一行 JSONL（自动创建父目录）"""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        record["timestamp"] = datetime.now().isoformat()
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except IOError:
        pass


def read_text(path: Path, fallback: str = "") -> str:
    """安全读取文本文件"""
    if not path.exists():
        return fallback
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except IOError:
        return fallback


# ── 经验解析 ──────────────────────────────────────────────
def parse_lessons(project_dir: Path | None = None) -> list[dict]:
    """解析 _me/lessons.md 中的有效经验条目（跳过 _待补充_ 行）

    返回: [{"code": "G4", "lesson": "...", "scenario": "...", "keywords": ["agent-browser", ...]}]
    """
    if project_dir is None:
        project_dir = PROJECT_DIR
    lessons_file = project_dir / "_me" / "lessons.md"

    if not lessons_file.exists():
        print(f"[hook_utils] 经验文件不存在: {lessons_file}", file=sys.stderr)
        return []

    content = read_text(lessons_file)
    if not content:
        return []

    entries = []
    current_category = ""
    for line in content.split("\n"):
        # 跟踪当前分类
        if line.startswith("## ") and not line.startswith("## 使用方式") and not line.startswith("## 如何更新"):
            current_category = line[3:].strip()
            continue

        # 只处理 | X数字 开头的行（G1, H1, P1 等），跳过待补充
        if not re.match(r'^\|\s*[A-Z]\d+', line):
            continue
        if "待补充" in line or "_待补充_" in line:
            continue

        cells = [c.strip() for c in line.split("|") if c.strip()]
        if len(cells) < 4:
            continue

        code = cells[0]        # G4
        lesson = cells[1]      # 经验内容
        scenario = cells[3] if len(cells) >= 4 else ""  # 适用场景

        # 关键词列（第5列，索引4）
        keywords_raw = cells[4] if len(cells) >= 5 else ""
        keywords = [kw.strip().lower() for kw in keywords_raw.split(",") if kw.strip()]

        entries.append({
            "code": code,
            "lesson": lesson,
            "scenario": scenario,
            "keywords": keywords,
            "category": current_category,
        })

    return entries


# ── State 操作（兼容现有 state.json）──────────────────────
def load_state() -> dict:
    """读取 state.json"""
    return load_json(STATE_FILE, {
        "last_scan": "1970-01-01T00:00:00",
        "processed_files": [],
        "recent_sessions": [],
    })


def save_state(state: dict):
    """保存 state.json"""
    save_json(STATE_FILE, state)
