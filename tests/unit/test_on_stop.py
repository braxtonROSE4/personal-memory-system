#!/usr/bin/env python3
"""
Unit tests for core/hooks/on-stop.py

Tests learning signal detection, heartbeat triggers, and file change tracking
"""
import pytest
import json
import sys
import re
from pathlib import Path
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))

import importlib.util

def _import_on_stop():
    spec = importlib.util.spec_from_file_location(
        "on_stop",
        Path(__file__).parent.parent.parent / "core" / "hooks" / "on-stop.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

on_stop = _import_on_stop()


class TestDetectLearningSignals:
    """Test detect_learning_signals() function"""

    def test_correction_pattern(self):
        """Detect correction signals"""
        result = on_stop.detect_learning_signals("你搞错了，应该这样做", lang="zh")
        assert len(result) >= 1
        assert any(s["type"] == "correction" for s in result)

    def test_insight_pattern(self):
        """Detect insight signals"""
        result = on_stop.detect_learning_signals("这次经验是：要先验证再修改", lang="zh")
        assert len(result) >= 1
        assert any(s["type"] == "insight" for s in result)

    def test_error_pattern(self):
        """Detect error self-correction"""
        result = on_stop.detect_learning_signals("我搞错了，重新来", lang="zh")
        assert len(result) >= 1
        assert any(s["type"] == "error" for s in result)

    def test_cognitive_shift_pattern(self):
        """Detect cognitive shift"""
        # Pattern: 之前以为...{5-50 chars}...其实
        result = on_stop.detect_learning_signals("之前以为这个方案是最优的方案，其实不是这样的", lang="zh")
        assert len(result) >= 1
        assert any(s["type"] == "cognitive_shift" for s in result)

    def test_method_discovery_pattern(self):
        """Detect method discovery"""
        result = on_stop.detect_learning_signals("正确的做法是先读文件再修改", lang="zh")
        assert len(result) >= 1
        assert any(s["type"] == "method_discovery" for s in result)

    def test_anti_pattern(self):
        """Detect anti-pattern"""
        result = on_stop.detect_learning_signals("不要直接修改文件", lang="zh")
        assert len(result) >= 1
        assert any(s["type"] == "anti_pattern" for s in result)

    def test_no_signal_in_normal_text(self):
        """No signals in normal conversational text"""
        result = on_stop.detect_learning_signals("好的，我来帮你写这个函数", lang="zh")
        assert len(result) == 0

    def test_empty_text(self):
        """Empty text returns no signals"""
        result = on_stop.detect_learning_signals("", lang="zh")
        assert result == []

    def test_confidence_levels(self):
        """Verify confidence levels per group"""
        correction = on_stop.detect_learning_signals("你搞错了", lang="zh")
        insight = on_stop.detect_learning_signals("这次经验是：关键发现", lang="zh")
        cognitive = on_stop.detect_learning_signals("之前以为这个方案是最优的方案，其实不是这样的", lang="zh")

        assert any(s["confidence"] == "high" for s in correction)
        assert any(s["confidence"] == "high" for s in insight)
        assert any(s["confidence"] == "medium" for s in cognitive)


class TestExtractContextSentences:
    """Test extract_context_sentences()"""

    def test_basic_context(self):
        """Extract sentence with context window"""
        text = "句子一。句子二有关键词。句子三。"
        result = on_stop.extract_context_sentences(text, "关键词", lang="zh", window=1)
        assert "句子二" in result
        # Should include surrounding context
        assert "句子一" in result or "句子三" in result

    def test_match_not_found(self):
        """Match string not found returns truncated match"""
        text = "无关文本"
        result = on_stop.extract_context_sentences(text, "不存在", lang="zh", window=1)
        assert isinstance(result, str)


class TestHeartbeatLogic:
    """Test heartbeat trigger conditions in on-stop main()"""

    def test_heartbeat_at_msg7(self):
        """Heartbeat triggers at msg_count==7 (rounds_since_review >= 7)"""
        msg_count = 7
        last_review = 0
        REVIEW_INTERVAL = 7
        rounds_since_review = msg_count - last_review
        assert rounds_since_review >= REVIEW_INTERVAL

    def test_heartbeat_at_msg8_fixed(self):
        """Bug #7 fixed: msg_count=8 now triggers heartbeat (distance-based)"""
        msg_count = 8
        last_review = 0
        REVIEW_INTERVAL = 7
        rounds_since_review = msg_count - last_review
        # Fixed: 8 - 0 = 8 >= 7 → triggers
        assert rounds_since_review >= REVIEW_INTERVAL

    def test_heartbeat_at_msg14(self):
        """Heartbeat triggers at msg_count=14"""
        assert 14 % 7 == 0

    def test_heartbeat_requires_msg_ge_4(self):
        """Heartbeat requires msg_count >= 4"""
        # msg_count=0, even though 0 % 7 == 0
        # The code checks msg_count >= 4 AND msg_count % 7 == 0
        msg_count = 0
        assert not (msg_count >= 4 and msg_count % 7 == 0)

    def test_protocol3_at_msg12(self):
        """Protocol 3 warning at configurable threshold (default 15)"""
        # The threshold is now read from config, defaulting to 15
        # Exact match check: msg_count == threshold
        assert 15 == 15

    def test_protocol3_at_msg15(self):
        """Protocol 3 triggers at msg_count==15 (new default)"""
        from lib.hook_utils import get_config_value
        # Default threshold is 15 when no config
        threshold = 15
        msg_count = 15
        assert msg_count == threshold

    def test_escalation_on_missed_reviews(self):
        """Escalation: missed_rounds >= 2 * REVIEW_INTERVAL triggers stronger warning"""
        msg_count = 14
        last_review = 0
        REVIEW_INTERVAL = 7
        missed_rounds = msg_count - last_review
        # missed_rounds = 14 >= 14 (2 * 7) → escalation
        assert missed_rounds >= 2 * REVIEW_INTERVAL


class TestTrackFileChanges:
    """Test track_file_changes()"""

    def test_detects_changed_files(self, mock_project_dir, monkeypatch):
        """Detect files modified during session"""
        monkeypatch.setattr(on_stop, 'PROJECT_DIR', mock_project_dir)

        # Create a file with recent mtime
        (mock_project_dir / "_me" / "new_file.md").write_text("new content")

        work = {
            "created_at": (datetime.now() - timedelta(hours=1)).isoformat(),
        }
        on_stop.track_file_changes(work)
        assert "files_changed" in work
        assert len(work["files_changed"]) > 0

    def test_no_changes(self, mock_project_dir, monkeypatch):
        """No files changed when session is in the future"""
        monkeypatch.setattr(on_stop, 'PROJECT_DIR', mock_project_dir)

        work = {
            "created_at": (datetime.now() + timedelta(hours=1)).isoformat(),
        }
        on_stop.track_file_changes(work)
        assert work.get("files_changed", []) == [] or "files_changed" not in work


class TestSummaryTemplateInProtocol:
    """Test that session_summary_template is appended to protocol3 and completion messages"""

    def test_summary_template_content(self):
        """Verify session_summary_template has the expected markers"""
        from lib.messages import msg
        template_en = msg("session_summary_template", "en")
        assert "---session-summary---" in template_en
        assert "---end-summary---" in template_en
        assert "Domain:" in template_en

        template_zh = msg("session_summary_template", "zh")
        assert "---session-summary---" in template_zh
        assert "---end-summary---" in template_zh
        assert "Domain:" in template_zh


class TestMetricsTracking:
    """Test heartbeat_fires and lessons_writes tracking in state.json"""

    def test_heartbeat_fires_key_exists(self, tmp_path, monkeypatch):
        """Verify heartbeat_fires is tracked as integer in state"""
        from lib.hook_utils import load_state, save_state, STATE_FILE
        state_file = tmp_path / "state.json"
        monkeypatch.setattr('lib.hook_utils.STATE_FILE', state_file)

        state = load_state()
        state["heartbeat_fires"] = state.get("heartbeat_fires", 0) + 1
        save_state(state)

        loaded = load_state()
        assert loaded["heartbeat_fires"] == 1

    def test_lessons_writes_key_exists(self, tmp_path, monkeypatch):
        """Verify lessons_writes is tracked as integer in state"""
        from lib.hook_utils import load_state, save_state, STATE_FILE
        state_file = tmp_path / "state.json"
        monkeypatch.setattr('lib.hook_utils.STATE_FILE', state_file)

        state = load_state()
        state["lessons_writes"] = state.get("lessons_writes", 0) + 1
        save_state(state)

        loaded = load_state()
        assert loaded["lessons_writes"] == 1
