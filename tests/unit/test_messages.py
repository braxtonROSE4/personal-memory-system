#!/usr/bin/env python3
"""
Unit tests for core/hooks/lib/messages.py

Tests the msg() function: bilingual lookup, fallback, formatting, and
key completeness between 'en' and 'zh' dictionaries.
"""
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))

from lib.messages import msg, MESSAGES


class TestMsgFunction:
    """Test the msg() bilingual message lookup function."""

    # ── Basic lookup ─────────────────────────────────────────

    def test_english_layer0_marker(self):
        """msg('layer0_marker', 'en') returns the English marker."""
        result = msg("layer0_marker", "en")
        assert result == "[Knowledge System Loaded — Layer 0 Core Identity]"

    def test_chinese_layer0_marker(self):
        """msg('layer0_marker', 'zh') returns the Chinese marker."""
        result = msg("layer0_marker", "zh")
        assert result == "[知识系统已加载 — Layer 0 核心身份]"

    def test_english_section_profile(self):
        result = msg("section_profile", "en")
        assert "User Profile" in result

    def test_chinese_section_profile(self):
        result = msg("section_profile", "zh")
        assert "用户档案" in result

    # ── Format string substitution ───────────────────────────

    def test_heartbeat_title_en(self):
        """msg('heartbeat_title', 'en', round=7) returns formatted string."""
        result = msg("heartbeat_title", "en", round=7)
        assert "7" in result
        assert "Round" in result or "round" in result.lower()

    def test_heartbeat_title_zh(self):
        """msg('heartbeat_title', 'zh', round=14) returns formatted Chinese string."""
        result = msg("heartbeat_title", "zh", round=14)
        assert "14" in result
        assert "轮" in result

    def test_lessons_summary_en(self):
        """Format string with multiple kwargs."""
        result = msg("lessons_summary", "en", total=12, categories="debugging, product")
        assert "12" in result
        assert "debugging, product" in result

    def test_lessons_summary_zh(self):
        result = msg("lessons_summary", "zh", total=5, categories="调试, 产品")
        assert "5" in result
        assert "调试, 产品" in result

    def test_protocol3_warning_en(self):
        result = msg("protocol3_warning", "en", threshold=12)
        assert "12" in result

    def test_articles_indexed_en(self):
        result = msg("articles_indexed", "en", count=8)
        assert "8" in result

    # ── Missing key handling ─────────────────────────────────

    def test_nonexistent_key(self):
        """msg('nonexistent_key', 'en') returns '[missing: nonexistent_key]'."""
        result = msg("nonexistent_key", "en")
        assert result == "[missing: nonexistent_key]"

    def test_nonexistent_key_zh(self):
        """Missing key in zh falls back to en, then to [missing: ...]."""
        result = msg("totally_bogus_key", "zh")
        assert result == "[missing: totally_bogus_key]"

    # ── Language fallback ────────────────────────────────────

    def test_unknown_language_falls_back_to_en(self):
        """msg('layer0_marker', 'fr') falls back to English."""
        result = msg("layer0_marker", "fr")
        assert result == "[Knowledge System Loaded — Layer 0 Core Identity]"

    def test_unknown_language_falls_back_to_en_formatted(self):
        """Fallback with format kwargs."""
        result = msg("heartbeat_title", "de", round=3)
        assert "3" in result

    # ── Format kwargs with missing placeholders ──────────────

    def test_format_with_extra_kwargs_does_not_crash(self):
        """Extra kwargs beyond what the template uses should not raise."""
        # layer0_marker has no placeholders — extra kwargs are silently ignored
        result = msg("layer0_marker", "en", foo="bar")
        assert "[Knowledge System" in result

    def test_format_with_missing_kwargs_returns_template(self):
        """If required kwargs are missing, template is returned as-is."""
        result = msg("heartbeat_title", "en")
        # The template has {round} — without it, format() raises KeyError,
        # which is caught and the raw template is returned.
        assert "{round}" in result

    # ── Key completeness ─────────────────────────────────────

    def test_all_en_keys_exist_in_zh(self):
        """Every key in the 'en' dict must also exist in the 'zh' dict."""
        en_keys = set(MESSAGES["en"].keys())
        zh_keys = set(MESSAGES["zh"].keys())
        missing_in_zh = en_keys - zh_keys
        assert not missing_in_zh, f"Keys in 'en' missing from 'zh': {missing_in_zh}"

    def test_all_zh_keys_exist_in_en(self):
        """Every key in the 'zh' dict must also exist in the 'en' dict."""
        en_keys = set(MESSAGES["en"].keys())
        zh_keys = set(MESSAGES["zh"].keys())
        missing_in_en = zh_keys - en_keys
        assert not missing_in_en, f"Keys in 'zh' missing from 'en': {missing_in_en}"

    def test_key_count_matches(self):
        """Both language dicts should have the same number of keys."""
        assert len(MESSAGES["en"]) == len(MESSAGES["zh"])

    # ── Value type consistency ───────────────────────────────

    def test_all_values_are_strings(self):
        """All values in both language dicts should be strings."""
        for lang in ("en", "zh"):
            for key, value in MESSAGES[lang].items():
                assert isinstance(value, str), f"MESSAGES['{lang}']['{key}'] is {type(value).__name__}, expected str"

    # ── Specific message content checks ──────────────────────

    def test_completion_signal_en(self):
        result = msg("completion_signal", "en")
        assert "Protocol 3" in result or "closing" in result.lower()

    def test_completion_signal_zh(self):
        result = msg("completion_signal", "zh")
        assert "协议 3" in result or "收尾" in result

    def test_rating_warning_en(self):
        result = msg("rating_warning", "en", score=3, raw_match="3/10")
        assert "3" in result
        assert "3/10" in result

    def test_frustration_warning_zh(self):
        result = msg("frustration_warning", "zh", raw_match="又错了")
        assert "又错了" in result
        assert "不满" in result

    def test_format_reminder_prefix_en(self):
        result = msg("format_reminder_prefix", "en")
        assert "Format" in result or "format" in result.lower()

    def test_style_reminder_prefix_zh(self):
        result = msg("style_reminder_prefix", "zh")
        assert "风格" in result

    # ── New v1.1 message keys ────────────────────────────

    def test_search_rules_en(self):
        """New search rules messages exist in en."""
        result = msg("section_search_rules", "en")
        assert "Search" in result or "search" in result
        result = msg("search_rule_instruction", "en")
        assert "memory_search" in result
        result = msg("search_rule_topics", "en")
        assert "Product" in result or "product" in result.lower()
        result = msg("search_rule_method", "en")
        assert "keyword" in result.lower()
        result = msg("search_rule_exempt", "en")
        assert "code" in result.lower() or "git" in result.lower()

    def test_search_rules_zh(self):
        """New search rules messages exist in zh."""
        result = msg("section_search_rules", "zh")
        assert "搜索经验库" in result
        result = msg("search_rule_instruction", "zh")
        assert "memory_search" in result
        result = msg("search_rule_topics", "zh")
        assert "产品设计" in result
        result = msg("search_rule_method", "zh")
        assert "主题词" in result
        result = msg("search_rule_exempt", "zh")
        assert "代码" in result or "git" in result

    def test_session_summary_template_en(self):
        """Session summary template exists in en."""
        result = msg("session_summary_template", "en")
        assert "---session-summary---" in result
        assert "---end-summary---" in result

    def test_session_summary_template_zh(self):
        """Session summary template zh uses English field names (machine-parsed protocol)."""
        result = msg("session_summary_template", "zh")
        assert "---session-summary---" in result
        assert "Domain" in result

    def test_summary_degraded_title_en(self):
        result = msg("summary_degraded_title", "en", datetime="2024-01-01 12:00")
        assert "Degraded" in result

    def test_summary_degraded_title_zh(self):
        result = msg("summary_degraded_title", "zh", datetime="2024-01-01 12:00")
        assert "降级" in result

    def test_updated_lessons_summary_en(self):
        """Updated lessons_summary wording references memory_search."""
        result = msg("lessons_summary", "en", total=5, categories="test")
        assert "memory_search" in result

    def test_updated_lessons_summary_zh(self):
        """Updated lessons_summary wording references memory_search."""
        result = msg("lessons_summary", "zh", total=5, categories="测试")
        assert "memory_search" in result
