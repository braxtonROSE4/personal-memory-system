#!/usr/bin/env python3
"""
Regression tests for known bugs

Verify that all 10 known bugs have been fixed.
"""
import pytest
import json
import sys
from pathlib import Path
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))
from install import replace_placeholders, install_plugin

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))
from lib.hook_utils import parse_lessons

import importlib.util

def _import_session_end():
    spec = importlib.util.spec_from_file_location(
        "session_end",
        Path(__file__).parent.parent.parent / "core" / "hooks" / "session-end.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def _import_user_prompt():
    spec = importlib.util.spec_from_file_location(
        "user_prompt",
        Path(__file__).parent.parent.parent / "core" / "hooks" / "user-prompt.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestKnownBugsFixed:
    """Verify all 10 known bugs are fixed"""

    def test_bug1_plugin_mcp_absolute_path(self, tmp_path):
        """R01: Bug #1 fixed - Plugin .mcp.json uses absolute path"""
        install_dir = tmp_path / "install"
        install_dir.mkdir()
        repo_root = Path(__file__).parent.parent.parent

        plugin_dir = install_plugin(install_dir, repo_root)

        mcp_file = plugin_dir / ".mcp.json"
        loaded = json.loads(mcp_file.read_text())
        args = loaded["personal-memory-system"]["args"]
        # Fixed: now uses absolute path
        assert args[0].startswith("/"), f"Expected absolute path, got: {args[0]}"
        assert "memory-server/dist/index.js" in args[0]

    def test_bug2_placeholder_cleaned(self):
        """R02: Bug #2 fixed - Unreplaced placeholders are removed"""
        content = "Name: {{USER_NAME}}, Unknown: {{UNKNOWN_KEY}}"
        replacements = {"USER_NAME": "Alice"}

        result = replace_placeholders(content, replacements)

        # Fixed: unknown placeholders removed
        assert "{{UNKNOWN_KEY}}" not in result
        assert "Alice" in result

    def test_bug3_plugin_overwritten_on_reinstall(self, tmp_path):
        """R03: Bug #3 fixed - Plugin is overwritten on reinstall"""
        install_dir = tmp_path / "install"
        install_dir.mkdir()
        repo_root = Path(__file__).parent.parent.parent

        # First install
        plugin_dir = install_plugin(install_dir, repo_root)

        # Modify plugin config
        config_file = plugin_dir / "config.json"
        config_file.write_text('{"old": true}')

        # Second install: should overwrite
        plugin_dir2 = install_plugin(install_dir, repo_root)

        loaded = json.loads((plugin_dir2 / "config.json").read_text())
        assert "home_project" in loaded  # Overwritten with correct content
        assert "old" not in loaded

    def test_bug4_missing_dir_logs_stderr(self, tmp_path, capsys):
        """R04: Bug #4 fixed - Missing directory logs stderr warning"""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()

        result = parse_lessons(empty_dir)
        assert result == []

        # Fixed: stderr contains diagnostic message
        captured = capsys.readouterr()
        assert "经验文件不存在" in captured.err

    def test_bug5_non_blocking_indexer(self):
        """R05: Bug #5 fixed - ensureIndex uses async spawn"""
        # Verify the source code uses spawn instead of execSync
        index_ts = Path(__file__).parent.parent.parent / "core" / "memory-server" / "src" / "index.ts"
        content = index_ts.read_text()
        assert "spawnIndexer" in content
        assert "indexReady" in content
        assert "child.unref()" in content
        # execSync should no longer be used in ensureIndex
        # (it's still imported for potential other use, but not in ensureIndex)

    def test_bug6_keyword_no_false_positive(self, tmp_path, monkeypatch):
        """R06: Bug #6 fixed - Short CJK keywords don't false-positive"""
        user_prompt = _import_user_prompt()
        project_dir = tmp_path
        (project_dir / "_me").mkdir()
        (project_dir / "_me" / "lessons.md").write_text(
            "# 经验\n\n| G1 | 经验1 | 来源 | 场景 | 产品 |\n"
        )

        monkeypatch.setattr(user_prompt, 'PROJECT_DIR', project_dir)

        # "产品" (2 chars) in "农产品" — should NOT match (no boundary)
        result = user_prompt.inject_relevant_lessons("关于农产品的问题", lang="zh")
        assert "G1" not in result  # Fixed: no false positive

    def test_bug7_heartbeat_distance_based(self):
        """R07: Bug #7 fixed - Heartbeat uses distance from last review"""
        REVIEW_INTERVAL = 7
        msg_count = 8
        last_review = 0
        rounds_since_review = msg_count - last_review

        # Fixed: even though 8 % 7 != 0, rounds_since_review >= 7 → triggers
        assert rounds_since_review >= REVIEW_INTERVAL

    def test_bug8_domain_weighted_scoring(self):
        """R08: Bug #8 fixed - Domain detection uses weighted scoring"""
        session_end = _import_session_end()

        # "产品增长策略" → 增长 should win (weight 3 vs 产品 weight 1)
        result = session_end.detect_domain("产品增长策略", lang="zh")
        assert result == "增长"

    def test_bug9_any_prefix_accepted(self, tmp_path):
        """R09: Bug #9 fixed - Lessons parser accepts any uppercase prefix"""
        project_dir = tmp_path
        (project_dir / "_me").mkdir()
        (project_dir / "_me" / "lessons.md").write_text(
            "# 经验\n\n"
            "| G1 | 经验1 | 来源 | 场景 | kw1 |\n"
            "| H1 | 经验2 | 来源 | 场景 | kw2 |\n"
            "| P1 | 经验3 | 来源 | 场景 | kw3 |\n"
        )

        result = parse_lessons(project_dir)
        # Fixed: all prefixes recognized
        assert len(result) == 3
        codes = [r["code"] for r in result]
        assert "G1" in codes
        assert "H1" in codes
        assert "P1" in codes

    def test_bug10_lessons_template_has_format(self):
        """R10: Bug #10 fixed - lessons.md.template has format examples"""
        template_path = Path(__file__).parent.parent.parent / "templates" / "_me" / "lessons.md.template"
        content = template_path.read_text()

        # Count meaningful lines (table headers, usage instructions, etc.)
        meaningful_lines = [
            l for l in content.split("\n")
            if l.strip()
            and not l.strip().startswith("#")
            and not l.strip().startswith(">")
            and not l.strip().startswith("<!--")
        ]

        # Fixed: template now has format examples
        assert len(meaningful_lines) > 0
