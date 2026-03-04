#!/usr/bin/env python3
"""
Unit tests for core/hooks/session-start.py

Tests Layer 0 context injection
"""
import pytest
import json
import sys
from pathlib import Path
from datetime import datetime, timedelta
import importlib.util

# We need to import functions directly from session-start.py
# Since the filename has a hyphen, we use importlib
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))


def _import_session_start():
    spec = importlib.util.spec_from_file_location(
        "session_start",
        Path(__file__).parent.parent.parent / "core" / "hooks" / "session-start.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

session_start = _import_session_start()


class TestScanForChanges:
    """Test scan_for_changes()"""

    def test_finds_new_files(self, tmp_path):
        """Detect files modified after last_scan"""
        (tmp_path / "_me").mkdir()
        test_file = tmp_path / "_me" / "test.md"
        test_file.write_text("content")

        # Last scan was yesterday
        last_scan = (datetime.now() - timedelta(days=1)).isoformat()
        result = session_start.scan_for_changes(tmp_path, last_scan)
        assert len(result) >= 1
        assert any("test.md" in f["path"] for f in result)

    def test_no_changes_since_scan(self, tmp_path):
        """No changes when last_scan is in the future"""
        (tmp_path / "_me").mkdir()
        (tmp_path / "_me" / "test.md").write_text("content")

        last_scan = (datetime.now() + timedelta(days=1)).isoformat()
        result = session_start.scan_for_changes(tmp_path, last_scan)
        assert len(result) == 0

    def test_skips_readme(self, tmp_path):
        """README.md files are skipped"""
        (tmp_path / "_me").mkdir()
        (tmp_path / "_me" / "readme.md").write_text("readme")

        last_scan = "1970-01-01T00:00:00"
        result = session_start.scan_for_changes(tmp_path, last_scan)
        assert not any("readme.md" in f["path"].lower() for f in result)

    def test_handles_missing_dirs(self, tmp_path):
        """Missing directories are silently skipped"""
        result = session_start.scan_for_changes(tmp_path, "1970-01-01T00:00:00")
        assert result == []


class TestLoadProfile:
    """Test load_profile()"""

    def test_loads_profile(self, mock_project_dir):
        """Load profile from _me/profile.md"""
        result = session_start.load_profile(mock_project_dir, lang="zh")
        assert "测试用户" in result

    def test_missing_profile(self, tmp_path):
        """Missing profile file"""
        (tmp_path / "_me").mkdir()
        result = session_start.load_profile(tmp_path, lang="zh")
        assert "尚未创建" in result

    def test_empty_profile(self, tmp_path):
        """Empty profile content"""
        (tmp_path / "_me").mkdir()
        (tmp_path / "_me" / "profile.md").write_text("")
        result = session_start.load_profile(tmp_path, lang="zh")
        assert "尚未创建" in result or "内容为空" in result

    def test_filters_title_and_layer0_marker(self, tmp_path):
        """Filters out # title and > Layer 0 marker"""
        (tmp_path / "_me").mkdir()
        (tmp_path / "_me" / "profile.md").write_text(
            "# 用户档案\n> 此文件是 Layer 0 核心注入源\n\n- 姓名：测试"
        )
        result = session_start.load_profile(tmp_path, lang="zh")
        assert "# 用户档案" not in result
        assert "Layer 0" not in result
        assert "姓名：测试" in result


class TestLoadStyleRules:
    """Test load_style_rules()"""

    def test_extracts_core_style(self, mock_project_dir):
        """Extract core style from writing-style.md"""
        result = session_start.load_style_rules(mock_project_dir, lang="zh")
        assert "简洁直给" in result

    def test_extracts_tone_rules(self, mock_project_dir):
        """Extract tone rules"""
        result = session_start.load_style_rules(mock_project_dir, lang="zh")
        assert "语气规则" in result

    def test_extracts_banned_expressions(self, mock_project_dir):
        """Extract banned expressions"""
        result = session_start.load_style_rules(mock_project_dir, lang="zh")
        assert "禁止的表达" in result

    def test_missing_style_file(self, tmp_path):
        """Missing writing-style.md"""
        (tmp_path / "_me").mkdir()
        result = session_start.load_style_rules(tmp_path, lang="zh")
        assert "尚未定义" in result

    def test_unfilled_style(self, tmp_path):
        """Style with too many 待补充"""
        (tmp_path / "_me").mkdir()
        (tmp_path / "_me" / "writing-style.md").write_text(
            "待补充\n待补充\n待补充\n待补充\n待补充"
        )
        result = session_start.load_style_rules(tmp_path, lang="zh")
        assert "尚未填充" in result


class TestLoadLessonsSummary:
    """Test load_lessons_summary()"""

    def test_valid_entries(self, mock_project_dir):
        """Summary with valid entries"""
        result = session_start.load_lessons_summary(mock_project_dir, lang="zh")
        assert "2 条有效经验" in result
        assert "memory_search" in result

    def test_no_entries(self, tmp_path):
        """No valid entries"""
        (tmp_path / "_me").mkdir()
        (tmp_path / "_me" / "lessons.md").write_text("# 经验教训库\n")
        result = session_start.load_lessons_summary(tmp_path, lang="zh")
        assert "尚无有效条目" in result

    def test_missing_file(self, tmp_path):
        """Missing lessons.md"""
        (tmp_path / "_me").mkdir()
        result = session_start.load_lessons_summary(tmp_path, lang="zh")
        assert "尚未创建" in result


class TestLoadPendingLearnings:
    """Test load_pending_learnings()"""

    def test_pending_items(self, tmp_path, monkeypatch):
        """Load pending learning items"""
        pending_file = tmp_path / "pending-learnings.json"
        data = [{
            "lesson": "Test lesson",
            "domain": "通用",
            "confidence": "high",
            "source_type": "pattern_match",
            "status": "pending",
            "extracted_at": datetime.now().isoformat(),
        }]
        pending_file.write_text(json.dumps(data))
        monkeypatch.setattr(session_start, 'PENDING_LEARNINGS_FILE', pending_file)

        result = session_start.load_pending_learnings(lang="zh")
        assert "Test lesson" in result
        assert "待处理经验" in result or "pending learnings" in result.lower()

    def test_expired_items_skipped(self, tmp_path, monkeypatch):
        """Items older than 7 days are expired"""
        pending_file = tmp_path / "pending-learnings.json"
        old_date = (datetime.now() - timedelta(days=10)).isoformat()
        data = [{
            "lesson": "Old lesson",
            "domain": "通用",
            "confidence": "high",
            "status": "pending",
            "extracted_at": old_date,
        }]
        pending_file.write_text(json.dumps(data))
        monkeypatch.setattr(session_start, 'PENDING_LEARNINGS_FILE', pending_file)

        result = session_start.load_pending_learnings(lang="zh")
        assert result == ""  # All expired, nothing to show

    def test_empty_pending(self, tmp_path, monkeypatch):
        """No pending items returns empty"""
        pending_file = tmp_path / "pending-learnings.json"
        pending_file.write_text("[]")
        monkeypatch.setattr(session_start, 'PENDING_LEARNINGS_FILE', pending_file)

        result = session_start.load_pending_learnings(lang="zh")
        assert result == ""


class TestFormatSystemMessage:
    """Test format_system_message()"""

    def test_layer0_marker(self):
        """Output contains Layer 0 marker"""
        result = session_start.format_system_message(
            profile="profile",
            style_rules="style",
            lessons="lessons",
            preferences="prefs",
            domain_summaries={"PRD": "summary"},
            new_files=[],
            lang="zh"
        )
        assert "[知识系统已加载 — Layer 0 核心身份]" in result

    def test_all_sections_present(self):
        """All sections are present"""
        result = session_start.format_system_message(
            profile="profile",
            style_rules="style",
            lessons="lessons",
            preferences="prefs",
            domain_summaries={"PRD": "summary"},
            new_files=[{"path": "test.md"}],
            lang="zh"
        )
        assert "== 用户档案 ==" in result
        assert "== 回复风格规范" in result
        assert "== 通用经验 ==" in result
        assert "== 用户偏好 ==" in result
        assert "== 领域知识概要 ==" in result
        assert "== 新增内容 ==" in result

    def test_search_rules_present_by_default(self):
        """Search rules section is present when mandatory_search_enabled defaults to true"""
        result = session_start.format_system_message(
            profile="profile",
            style_rules="style",
            lessons="lessons",
            preferences="prefs",
            domain_summaries={},
            new_files=[],
            lang="zh"
        )
        assert "搜索经验库" in result
        assert "memory_search" in result

    def test_search_rules_present_en(self):
        """Search rules section is present in English"""
        result = session_start.format_system_message(
            profile="profile",
            style_rules="style",
            lessons="lessons",
            preferences="prefs",
            domain_summaries={},
            new_files=[],
            lang="en"
        )
        assert "Search Lesson Library" in result or "memory_search" in result

    def test_pending_learnings_first(self):
        """Pending learnings appear before profile"""
        result = session_start.format_system_message(
            profile="profile",
            style_rules="style",
            lessons="lessons",
            preferences="prefs",
            domain_summaries={},
            new_files=[],
            pending_learnings="pending stuff",
            lang="zh"
        )
        pending_pos = result.find("待处理经验")
        profile_pos = result.find("用户档案")
        assert pending_pos < profile_pos


class TestTruncateSystemMessage:
    """Test truncate_system_message()"""

    def test_short_message_unchanged(self):
        """Short message is not truncated"""
        msg = "Short message"
        result = session_start.truncate_system_message(msg, lang="zh")
        assert result == msg

    def test_long_message_truncated(self):
        """Long message is truncated with marker"""
        msg = "A" * 20000
        result = session_start.truncate_system_message(msg, lang="zh")
        assert len(result) <= 15000
        assert "内容已截断" in result or "Content truncated" in result
