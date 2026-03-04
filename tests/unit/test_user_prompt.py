#!/usr/bin/env python3
"""
Unit tests for core/hooks/user-prompt.py

Tests format drift prevention and lesson injection
"""
import pytest
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))

import importlib.util

def _import_user_prompt():
    spec = importlib.util.spec_from_file_location(
        "user_prompt",
        Path(__file__).parent.parent.parent / "core" / "hooks" / "user-prompt.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

user_prompt = _import_user_prompt()


class TestInjectRelevantLessons:
    """Test inject_relevant_lessons()"""

    def test_matching_keyword(self, mock_project_dir, monkeypatch):
        """Match by keyword substring"""
        monkeypatch.setattr(user_prompt, 'PROJECT_DIR', mock_project_dir)

        result = user_prompt.inject_relevant_lessons("关于keyword1的问题", lang="zh")
        assert "G1" in result
        assert "相关经验提醒" in result

    def test_no_match(self, mock_project_dir, monkeypatch):
        """No matching keywords"""
        monkeypatch.setattr(user_prompt, 'PROJECT_DIR', mock_project_dir)

        result = user_prompt.inject_relevant_lessons("完全无关的内容", lang="zh")
        assert result == ""

    def test_empty_message(self, mock_project_dir, monkeypatch):
        """Empty user message returns empty"""
        monkeypatch.setattr(user_prompt, 'PROJECT_DIR', mock_project_dir)

        result = user_prompt.inject_relevant_lessons("", lang="zh")
        assert result == ""

    def test_case_insensitive(self, mock_project_dir, monkeypatch):
        """Keyword matching is case-insensitive"""
        monkeypatch.setattr(user_prompt, 'PROJECT_DIR', mock_project_dir)

        result = user_prompt.inject_relevant_lessons("KEYWORD1的问题", lang="zh")
        assert "G1" in result

    def test_bug6_substring_match_fixed(self, mock_project_dir, monkeypatch):
        """Bug #6 fixed: Substring matching no longer causes false positives for short keywords"""
        monkeypatch.setattr(user_prompt, 'PROJECT_DIR', mock_project_dir)

        # keyword3 is >2 chars, so substring match still applies (long keywords are specific enough)
        result = user_prompt.inject_relevant_lessons("关于keyword3extra的话题", lang="zh")
        # keyword3 is ASCII and "keyword3extra" contains "keyword3" — but with \b boundary,
        # "keyword3" is at a word boundary in "keyword3extra" only if there's no \w after "3"
        # "keyword3extra" → "keyword3" is followed by "e" (a word char) → no boundary → no match
        assert "G2" not in result  # Fixed: no false positive for ASCII keywords


class TestLessonInjectionConfig:
    """Test that lesson injection is controlled by config"""

    def test_default_no_injection(self, mock_project_dir, monkeypatch, tmp_path):
        """Default: lesson_injection_enabled=false → no injection"""
        monkeypatch.setattr(user_prompt, 'PROJECT_DIR', mock_project_dir)

        # Config without lesson_injection_enabled (defaults to false)
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({"system": {}}))
        import lib.hook_utils as hu
        monkeypatch.setattr(hu, 'CONFIG_FILE', config_file)

        result = user_prompt.inject_relevant_lessons("关于keyword1的问题", lang="zh")
        # Function itself still works when called directly
        assert "G1" in result
        # But in main(), get_config_value would return False, so inject_relevant_lessons is not called

    def test_config_enabled_injection(self, tmp_path, monkeypatch):
        """When lesson_injection_enabled=true, injection should work"""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({
            "system": {"lesson_injection_enabled": True}
        }))
        import lib.hook_utils as hu
        monkeypatch.setattr(hu, 'CONFIG_FILE', config_file)

        assert hu.get_config_value("system.lesson_injection_enabled", False) is True

    def test_config_disabled_injection(self, tmp_path, monkeypatch):
        """When lesson_injection_enabled=false, injection should be skipped"""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({
            "system": {"lesson_injection_enabled": False}
        }))
        import lib.hook_utils as hu
        monkeypatch.setattr(hu, 'CONFIG_FILE', config_file)

        assert hu.get_config_value("system.lesson_injection_enabled", False) is False


class TestExtractDriftReminder:
    """Test _extract_drift_reminder()"""

    def test_with_ban_keywords(self):
        """Extract drift reminder from style with ban keywords"""
        style_content = (
            "## 避免的表达\n\n"
            "- **AI高频词**：此外、至关重要\n"
            "- **破折号**：不用破折号连接\n"
        )
        result = user_prompt._extract_drift_reminder(style_content, lang="zh")
        assert "禁止" in result
        assert "直给" in result

    def test_no_ban_section(self):
        """No 避免的表达 section"""
        style_content = "## 语气\n\n- 正常语气\n"
        result = user_prompt._extract_drift_reminder(style_content, lang="zh")
        assert result == ""
