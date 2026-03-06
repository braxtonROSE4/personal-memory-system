#!/usr/bin/env python3
"""
Unit tests for core/hooks/session-end.py

Tests session summary generation, learning extraction, and cleanup
"""
import pytest
import json
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))

import importlib.util

def _import_session_end():
    spec = importlib.util.spec_from_file_location(
        "session_end",
        Path(__file__).parent.parent.parent / "core" / "hooks" / "session-end.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

session_end = _import_session_end()


class TestDetectDomain:
    """Test detect_domain()"""

    def test_prd_domain(self):
        """Detect PRD domain"""
        assert session_end.detect_domain("写一个PRD", lang="zh") == "PRD"

    def test_product_domain(self):
        """Detect product domain"""
        assert session_end.detect_domain("产品设计", lang="zh") == "PRD"

    def test_growth_domain(self):
        """Detect growth domain"""
        assert session_end.detect_domain("增长策略", lang="zh") == "增长"

    def test_seo_growth_domain(self):
        """Detect SEO as growth domain"""
        assert session_end.detect_domain("SEO优化", lang="zh") == "增长"

    def test_content_domain(self):
        """Detect content domain"""
        assert session_end.detect_domain("写一篇文章", lang="zh") == "内容"

    def test_default_domain(self):
        """Default to 通用"""
        assert session_end.detect_domain("做点事情", lang="zh") == "通用"

    def test_bug8_domain_weighted_scoring(self):
        """Bug #8 fixed: Domain detection uses weighted scoring"""
        # "产品增长策略" contains both 产品 and 增长
        # Fixed: weighted scoring → 增长 wins (weight 3 vs 产品 weight 1)
        result = session_end.detect_domain("产品增长策略", lang="zh")
        assert result == "增长"


class TestExtractDecisions:
    """Test extract_decisions()"""

    def test_extract_from_transcript(self, tmp_path):
        """Extract decision statements"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"type":"assistant","message":{"content":"决定使用Redis作为缓存方案"}}\n'
        )
        result = session_end.extract_decisions(str(transcript))
        assert len(result) >= 1
        assert "Redis" in result[0]

    def test_no_decisions(self, tmp_path):
        """No decisions in transcript"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"type":"assistant","message":{"content":"好的，我来帮你"}}\n'
        )
        result = session_end.extract_decisions(str(transcript))
        assert len(result) == 0


class TestGenerateSessionSummary:
    """Test generate_session_summary()"""

    def test_generates_valid_md(self, sample_transcript_path):
        """Generate valid markdown summary"""
        summary = session_end.generate_session_summary(
            str(sample_transcript_path),
            {"reason": "user_exit"},
            lang="zh"
        )
        assert summary is not None
        # Can be either normal or degraded title
        assert "会话摘要" in summary
        assert "用户需求" in summary or "## 用户需求" in summary
        assert "关键决策" in summary or "## 关键决策" in summary

    def test_returns_none_for_empty(self, tmp_path):
        """Returns None for empty transcript"""
        empty = tmp_path / "empty.jsonl"
        empty.write_text("")
        result = session_end.generate_session_summary(str(empty), {}, lang="zh")
        assert result is None

    def test_returns_none_for_no_path(self):
        """Returns None for empty path"""
        result = session_end.generate_session_summary("", {}, lang="zh")
        assert result is None

    def test_degraded_title_when_no_agent_summary(self, sample_transcript_path):
        """Degraded path uses degraded title"""
        summary = session_end.generate_session_summary(
            str(sample_transcript_path),
            {"reason": "user_exit"},
            lang="zh"
        )
        assert summary is not None
        # Without agent summary block, should use degraded title
        assert "降级" in summary


class TestExtractAgentSummary:
    """Test extract_agent_summary()"""

    def test_parse_valid_summary(self, tmp_path):
        """Parse a valid ---session-summary--- block from transcript"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"type":"human","message":{"content":"hello"}}\n'
            '{"type":"assistant","message":{"content":"working on it"}}\n'
            '{"type":"assistant","message":{"content":"Done!\\n\\n---session-summary---\\nDomain: 产品/PRD\\nTask: 设计新功能\\nDecisions: 采用方案A\\nTODOs: 完善细节\\n---end-summary---"}}\n'
        )
        result = session_end.extract_agent_summary(str(transcript))
        assert result is not None
        assert result["domain"] == "产品/PRD"
        assert result["task"] == "设计新功能"
        assert result["decisions"] == "采用方案A"
        assert result["todos"] == "完善细节"

    def test_parse_english_summary(self, tmp_path):
        """Parse English field names"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"type":"assistant","message":{"content":"---session-summary---\\nDomain: Growth\\nTask: SEO optimization\\nDecisions: Use long-tail keywords\\nTODOs: Monitor rankings\\n---end-summary---"}}\n'
        )
        result = session_end.extract_agent_summary(str(transcript))
        assert result is not None
        assert result["domain"] == "Growth"
        assert result["task"] == "SEO optimization"

    def test_no_summary_block(self, tmp_path):
        """Returns None when no summary block present"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"type":"assistant","message":{"content":"Just a normal reply"}}\n'
        )
        result = session_end.extract_agent_summary(str(transcript))
        assert result is None

    def test_empty_path(self):
        """Returns None for empty path"""
        result = session_end.extract_agent_summary("")
        assert result is None

    def test_partial_summary(self, tmp_path):
        """Returns dict even with only some fields populated"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"type":"assistant","message":{"content":"---session-summary---\\nDomain: 通用\\n---end-summary---"}}\n'
        )
        result = session_end.extract_agent_summary(str(transcript))
        assert result is not None
        assert result["domain"] == "通用"
        assert "task" not in result


class TestCleanupOldSessions:
    """Test cleanup_old_sessions()"""

    def test_keeps_recent_sessions(self, tmp_path, monkeypatch):
        """Only keeps the most recent N sessions"""
        sessions_dir = tmp_path / "sessions"
        sessions_dir.mkdir()
        monkeypatch.setattr(session_end, 'SESSIONS_DIR', sessions_dir)

        # Create 35 fake session files
        for i in range(35):
            (sessions_dir / f"202401{i+10:02d}-1200.md").write_text(f"session {i}")

        session_end.cleanup_old_sessions(keep_recent=30)

        remaining = list(sessions_dir.glob("*.md"))
        assert len(remaining) == 30

    def test_no_deletion_when_under_limit(self, tmp_path, monkeypatch):
        """No files deleted when count <= keep_recent"""
        sessions_dir = tmp_path / "sessions"
        sessions_dir.mkdir()
        monkeypatch.setattr(session_end, 'SESSIONS_DIR', sessions_dir)

        for i in range(5):
            (sessions_dir / f"2024010{i+1}-1200.md").write_text(f"session {i}")

        session_end.cleanup_old_sessions(keep_recent=30)

        remaining = list(sessions_dir.glob("*.md"))
        assert len(remaining) == 5

    def test_no_error_when_dir_missing(self, tmp_path, monkeypatch):
        """No error if sessions directory doesn't exist"""
        monkeypatch.setattr(session_end, 'SESSIONS_DIR', tmp_path / "nonexistent")
        session_end.cleanup_old_sessions()  # Should not raise


class TestExtractPendingLearnings:
    """Test extract_pending_learnings()"""

    def test_dual_source_extraction(self, tmp_path, monkeypatch):
        """Extract from both on-stop candidates and transcript analysis"""
        # Set up current-work.json with candidates
        work_file = tmp_path / ".claude" / "memory" / "work" / "current-work.json"
        work_file.parent.mkdir(parents=True)
        work_data = {
            "message_count": 5,
            "learning_candidates": [{
                "type": "correction",
                "match": "你搞错了",
                "text": "你搞错了，应该先验证",
                "confidence": "high",
                "detected_at": datetime.now().isoformat(),
            }]
        }
        work_file.write_text(json.dumps(work_data))
        monkeypatch.setattr(session_end, 'CURRENT_WORK_FILE', work_file)

        # Create transcript with correction sequence
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"type":"assistant","message":{"content":"方案A"}}\n'
            '{"type":"human","message":{"content":"不是这样，你理解不对"}}\n'
            '{"type":"assistant","message":{"content":"好的我调整了"}}\n'
        )

        result = session_end.extract_pending_learnings(str(transcript))
        assert len(result) >= 1
        # Check structure
        for r in result:
            assert "lesson" in r
            assert "domain" in r
            assert "status" in r
            assert r["status"] == "pending"

    def test_filters_low_confidence(self, tmp_path, monkeypatch):
        """Filter out low confidence candidates"""
        work_file = tmp_path / ".claude" / "memory" / "work" / "current-work.json"
        work_file.parent.mkdir(parents=True)
        work_data = {
            "learning_candidates": [{
                "type": "correction",
                "match": "match",
                "text": "low confidence text",
                "confidence": "low",
            }]
        }
        work_file.write_text(json.dumps(work_data))
        monkeypatch.setattr(session_end, 'CURRENT_WORK_FILE', work_file)

        result = session_end.extract_pending_learnings("")
        assert len(result) == 0


class TestSavePendingLearnings:
    """Test save_pending_learnings()"""

    def test_dedup_by_substring(self, tmp_path, monkeypatch):
        """Deduplication by substring match"""
        pending_file = tmp_path / "pending-learnings.json"
        existing = [{"lesson": "这是一条经验", "status": "pending"}]
        pending_file.write_text(json.dumps(existing))
        monkeypatch.setattr(session_end, 'PENDING_LEARNINGS_FILE', pending_file)

        new_learnings = [{"lesson": "这是一条经验，补充细节", "status": "pending"}]
        session_end.save_pending_learnings(new_learnings)

        loaded = json.loads(pending_file.read_text())
        # Original text "这是一条经验" is substring of new text → dedup
        assert len(loaded) == 1


class TestCleanupCurrentWork:
    """Test cleanup_current_work()"""

    def test_deletes_file(self, tmp_path, monkeypatch):
        """Deletes current-work.json"""
        work_file = tmp_path / "current-work.json"
        work_file.write_text("{}")
        monkeypatch.setattr(session_end, 'CURRENT_WORK_FILE', work_file)

        session_end.cleanup_current_work()
        assert not work_file.exists()

    def test_no_error_if_missing(self, tmp_path, monkeypatch):
        """No error if file doesn't exist"""
        work_file = tmp_path / "nonexistent.json"
        monkeypatch.setattr(session_end, 'CURRENT_WORK_FILE', work_file)

        session_end.cleanup_current_work()  # Should not raise


class TestTranscriptToCcRef:
    """Test _transcript_to_cc_ref()"""

    def test_valid_path(self):
        """Normal path converts to cc:// format"""
        path = "/Users/x/.claude/projects/-Users-x-Desktop-project/abc.jsonl"
        result = session_end._transcript_to_cc_ref(path)
        assert result == "cc://-Users-x-Desktop-project/abc.jsonl"

    def test_non_jsonl(self):
        """Non-JSONL file returns empty string"""
        path = "/Users/x/.claude/projects/-Users-x-Desktop-project/abc.txt"
        result = session_end._transcript_to_cc_ref(path)
        assert result == ""

    def test_no_projects_dir(self):
        """Path without 'projects' returns empty string"""
        path = "/tmp/some-dir/abc.jsonl"
        result = session_end._transcript_to_cc_ref(path)
        assert result == ""

    def test_empty_path(self):
        """Empty path returns empty string"""
        result = session_end._transcript_to_cc_ref("")
        assert result == ""


class TestSummaryFrontmatter:
    """Test that session summaries include frontmatter with transcript_ref"""

    def test_agent_summary_has_frontmatter(self, tmp_path):
        """Agent path summary includes YAML frontmatter with transcript_ref"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"type":"human","message":{"content":"hello"}}\n'
            '{"type":"assistant","message":{"content":"Done!\\n\\n---session-summary---\\nDomain: 产品/PRD\\nTask: 测试任务\\nDecisions: 无\\nTODOs: 无\\n---end-summary---"}}\n'
        )
        # Simulate that transcript is in a projects dir
        projects_dir = tmp_path / ".claude" / "projects" / "-test-project"
        projects_dir.mkdir(parents=True)
        actual_transcript = projects_dir / "session.jsonl"
        actual_transcript.write_text(transcript.read_text())

        summary = session_end.generate_session_summary(
            str(actual_transcript),
            {"reason": "user_exit"},
            lang="zh"
        )
        assert summary is not None
        assert "---\ntranscript_ref: cc://-test-project/session.jsonl\n---" in summary

    def test_degraded_summary_has_frontmatter(self, tmp_path):
        """Degraded path summary includes YAML frontmatter with transcript_ref"""
        # Create transcript in projects dir structure (no agent summary block)
        projects_dir = tmp_path / ".claude" / "projects" / "-my-project"
        projects_dir.mkdir(parents=True)
        transcript = projects_dir / "session.jsonl"
        transcript.write_text(
            '{"type":"human","message":{"content":"hello world greeting"}}\n'
            '{"type":"assistant","message":{"content":"hi there how are you doing today"}}\n'
        )

        summary = session_end.generate_session_summary(
            str(transcript),
            {"reason": "user_exit"},
            lang="zh"
        )
        assert summary is not None
        assert "---\ntranscript_ref: cc://-my-project/session.jsonl\n---" in summary

    def test_no_frontmatter_without_projects_path(self, tmp_path):
        """No frontmatter when transcript is not in projects dir"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"type":"human","message":{"content":"hello world greeting"}}\n'
            '{"type":"assistant","message":{"content":"hi there how are you doing today"}}\n'
        )

        summary = session_end.generate_session_summary(
            str(transcript),
            {"reason": "user_exit"},
            lang="zh"
        )
        assert summary is not None
        # No frontmatter since path is not in projects dir
        assert "transcript_ref:" not in summary
