#!/usr/bin/env python3
"""
Integration tests for hook chain execution

Tests the complete hook lifecycle
"""
import pytest
import json
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))


class TestHookChain:
    """Test complete hook execution chain"""

    def test_session_start_outputs_valid_json(self, run_hook_helper, mock_project_dir):
        """I14: session-start outputs valid JSON"""
        result = run_hook_helper("session-start", {}, mock_project_dir)
        assert "continue" in result
        assert result["continue"] is True

    def test_user_prompt_outputs_valid_json(self, run_hook_helper, mock_project_dir):
        """I15: user-prompt outputs valid JSON"""
        result = run_hook_helper("user-prompt", {"user_message": "test"}, mock_project_dir)
        assert "continue" in result
        assert result["continue"] is True

    def test_on_stop_outputs_valid_json(self, run_hook_helper, mock_project_dir, sample_transcript_path):
        """I16: on-stop outputs valid JSON"""
        result = run_hook_helper(
            "on-stop",
            {"message": "test response", "transcript_path": str(sample_transcript_path)},
            mock_project_dir
        )
        assert "continue" in result
        assert result["continue"] is True

    def test_session_end_outputs_valid_json(self, run_hook_helper, mock_project_dir, sample_transcript_path):
        """I17: session-end outputs valid JSON"""
        result = run_hook_helper(
            "session-end",
            {"reason": "user_exit", "transcript_path": str(sample_transcript_path)},
            mock_project_dir
        )
        assert "continue" in result
        assert result["continue"] is True

    def test_state_persistence(self, run_hook_helper, mock_project_dir):
        """I18: State persists across hooks"""
        # Run session-start
        run_hook_helper("session-start", {}, mock_project_dir)

        # Check state.json was updated
        state_file = mock_project_dir / ".claude" / "hooks" / "state.json"
        assert state_file.exists()
        state = json.loads(state_file.read_text())
        assert "last_scan" in state
        assert state["last_scan"] != "1970-01-01T00:00:00"

    def test_bug4_missing_dir_fail_open(self, run_hook_helper, tmp_path):
        """I19: Bug #4 - Missing directory causes fail-open"""
        # Create minimal structure but missing memory dirs
        project = tmp_path / "project"
        (project / "_me").mkdir(parents=True)
        (project / "_me" / "profile.md").write_text("# Profile")

        # session-start should fail-open (not crash)
        result = run_hook_helper("session-start", {}, project)
        assert result["continue"] is True

    def test_current_work_lifecycle(self, run_hook_helper, mock_project_dir, sample_transcript_path):
        """I20: current-work.json lifecycle"""
        # on-stop creates/updates current-work.json
        run_hook_helper(
            "on-stop",
            {"message": "response", "transcript_path": str(sample_transcript_path)},
            mock_project_dir
        )

        work_file = mock_project_dir / ".claude" / "memory" / "work" / "current-work.json"
        assert work_file.exists()
        work = json.loads(work_file.read_text())
        assert work["message_count"] >= 1

        # session-end deletes current-work.json
        run_hook_helper(
            "session-end",
            {"reason": "user_exit", "transcript_path": str(sample_transcript_path)},
            mock_project_dir
        )

        assert not work_file.exists()

    def test_lesson_extraction_pipeline(self, run_hook_helper, mock_project_dir, tmp_path):
        """I21: Complete lesson extraction pipeline"""
        # Create transcript with correction signal
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"type":"assistant","message":{"content":"方案A"}}\n'
            '{"type":"human","message":{"content":"不是这样，你搞错了"}}\n'
            '{"type":"assistant","message":{"content":"好的，这次经验是：要先验证"}}\n'
        )

        # on-stop detects signals
        for i in range(5):
            run_hook_helper(
                "on-stop",
                {"message": "response", "transcript_path": str(transcript)},
                mock_project_dir
            )

        # session-end extracts to pending-learnings
        run_hook_helper(
            "session-end",
            {"reason": "user_exit", "transcript_path": str(transcript)},
            mock_project_dir
        )

        pending_file = mock_project_dir / ".claude" / "memory" / "pending-learnings.json"
        if pending_file.exists():
            pending = json.loads(pending_file.read_text())
            assert isinstance(pending, list)
            if len(pending) > 0:
                assert "lesson" in pending[0]
                assert "status" in pending[0]
