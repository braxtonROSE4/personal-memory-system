#!/usr/bin/env python3
"""
Unit tests for core/hooks/lib/transcript_analysis.py

Tests 5 heuristic-based lesson detection methods
"""
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))
from lib.transcript_analysis import (
    analyze_transcript_for_lessons,
    _detect_correction_sequences,
    _detect_framework_creation,
    _detect_decision_rationale,
    _detect_retry_patterns,
    _detect_explicit_lessons_in_assistant,
)


def make_messages(texts: list[tuple[str, str]]) -> list[dict]:
    """Helper: create message list from (role, content) tuples"""
    return [{"role": role, "content": content} for role, content in texts]


class TestCorrectionSequences:
    """Test correction sequence detection"""

    def test_basic_correction(self):
        """Detect user correction followed by assistant adjustment"""
        messages = make_messages([
            ("assistant", "这个功能应该用方案A"),
            ("user", "不是这样，应该用方案B"),
            ("assistant", "好的，我理解了，用方案B"),
        ])
        results = _detect_correction_sequences(messages, lang="zh")
        assert len(results) >= 1
        assert results[0]["type"] == "correction_sequence"
        assert results[0]["confidence"] == "high"

    def test_no_correction(self):
        """No correction in normal conversation"""
        messages = make_messages([
            ("assistant", "这是分析结果"),
            ("user", "好的，继续"),
            ("assistant", "下一步是..."),
        ])
        results = _detect_correction_sequences(messages, lang="zh")
        assert len(results) == 0

    def test_requires_assistant_before_and_after(self):
        """Correction requires assistant messages before and after"""
        messages = make_messages([
            ("user", "不是这样"),
        ])
        results = _detect_correction_sequences(messages, lang="zh")
        assert len(results) == 0


class TestFrameworkCreation:
    """Test framework creation detection"""

    def test_methodology_with_numbered_list(self):
        """Detect methodology with numbered list"""
        messages = make_messages([
            ("assistant", "方法论：\n1. 第一步 分析需求和背景\n2. 第二步 设计方案和架构\n3. 第三步 实施和验证"),
        ])
        results = _detect_framework_creation(messages, lang="zh")
        assert len(results) >= 1
        assert results[0]["type"] == "framework_creation"
        assert results[0]["confidence"] == "medium"

    def test_no_framework_in_short_message(self):
        """Short message without framework"""
        messages = make_messages([
            ("assistant", "好的，我来做"),
        ])
        results = _detect_framework_creation(messages, lang="zh")
        assert len(results) == 0

    def test_user_messages_ignored(self):
        """Framework detection only looks at assistant messages"""
        messages = make_messages([
            ("user", "原则：\n1. 第一条 做好计划\n2. 第二条 执行到位\n3. 第三条 复盘总结"),
        ])
        results = _detect_framework_creation(messages, lang="zh")
        assert len(results) == 0


class TestDecisionRationale:
    """Test decision rationale detection"""

    def test_basic_decision(self):
        """Detect 选择X而不是Y因为... pattern"""
        messages = make_messages([
            ("assistant", "选择Redis而不是Memcached因为需要持久化"),
        ])
        results = _detect_decision_rationale(messages, lang="zh")
        assert len(results) >= 1
        assert results[0]["type"] == "decision_rationale"
        assert results[0]["confidence"] == "low"

    def test_zhisuoyi_pattern(self):
        """Detect 之所以...是因为 pattern"""
        messages = make_messages([
            ("assistant", "之所以采用这个方案是因为性能更好"),
        ])
        results = _detect_decision_rationale(messages, lang="zh")
        assert len(results) >= 1


class TestRetryPatterns:
    """Test retry pattern detection"""

    def test_multiple_retries(self):
        """Detect 2+ retry requests"""
        messages = make_messages([
            ("user", "重新来一遍"),
            ("assistant", "好的"),
            ("user", "再来一次"),
            ("assistant", "好的"),
        ])
        results = _detect_retry_patterns(messages, lang="zh")
        assert len(results) >= 1
        assert results[0]["type"] == "retry_pattern"
        assert results[0]["confidence"] == "medium"

    def test_single_retry_not_triggered(self):
        """Single retry does not trigger"""
        messages = make_messages([
            ("user", "重新来一遍"),
            ("assistant", "好的"),
        ])
        results = _detect_retry_patterns(messages, lang="zh")
        assert len(results) == 0


class TestExplicitLessons:
    """Test explicit lesson declaration detection"""

    def test_lesson_in_middle_turn(self):
        """Detect lesson declaration in middle assistant turn"""
        messages = make_messages([
            ("assistant", "这次经验是：需要先读文件再修改"),
            ("user", "好的"),
            ("assistant", "接下来..."),
        ])
        results = _detect_explicit_lessons_in_assistant(messages, lang="zh")
        assert len(results) >= 1
        assert results[0]["type"] == "explicit_lesson"
        assert results[0]["confidence"] == "high"

    def test_last_assistant_skipped(self):
        """Last assistant message is skipped (covered by on-stop)"""
        messages = make_messages([
            ("user", "问题"),
            ("assistant", "这次经验是：需要先读文件再修改"),
        ])
        results = _detect_explicit_lessons_in_assistant(messages, lang="zh")
        assert len(results) == 0


class TestAnalyzeTranscript:
    """Test main analyze_transcript_for_lessons()"""

    def test_empty_messages(self):
        """Empty messages returns empty list"""
        assert analyze_transcript_for_lessons([], lang="zh") == []

    def test_single_message(self):
        """Single message (< 2) returns empty list"""
        messages = make_messages([("user", "hello")])
        assert analyze_transcript_for_lessons(messages, lang="zh") == []

    def test_combines_all_detectors(self):
        """All 5 detectors are invoked"""
        messages = make_messages([
            ("assistant", "初始分析"),
            ("user", "不是这样，方向错了"),
            ("assistant", "好的，这次经验是：要先确认方向。\n\n方法论：\n1. 第一步 确认方向\n2. 第二步 收集信息\n3. 第三步 分析数据"),
            ("user", "重新做一下"),
            ("assistant", "好的"),
            ("user", "再来"),
            ("assistant", "选择方案A而不是方案B因为更简洁"),
        ])
        results = analyze_transcript_for_lessons(messages, lang="zh")
        types = [r["type"] for r in results]
        # Should detect at least correction and retry
        assert "correction_sequence" in types
        assert "retry_pattern" in types
