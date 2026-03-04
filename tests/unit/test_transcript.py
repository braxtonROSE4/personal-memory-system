#!/usr/bin/env python3
"""
Unit tests for core/hooks/lib/transcript.py

Tests transcript JSONL parsing
"""
import pytest
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))
from lib.transcript import (
    parse_transcript,
    _extract_message,
    _extract_content,
    get_recent_turns,
    count_turns,
    extract_user_requests,
    extract_assistant_outputs,
)


class TestParseTranscript:
    """Test parse_transcript() function"""

    def test_format1_type_human_assistant(self, tmp_path):
        """Format 1: {"type": "human"/"assistant", "message": ...}"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"type":"human","message":{"content":"hello"}}\n'
            '{"type":"assistant","message":{"content":"hi"}}\n'
        )
        result = parse_transcript(transcript)
        assert len(result) == 2
        assert result[0]["role"] == "user"
        assert result[0]["content"] == "hello"
        assert result[1]["role"] == "assistant"

    def test_format2_role_content(self, tmp_path):
        """Format 2: {"role": "user"/"assistant", "content": ...}"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"role":"user","content":"hello"}\n'
            '{"role":"assistant","content":"hi"}\n'
        )
        result = parse_transcript(transcript)
        assert len(result) == 2
        assert result[0]["role"] == "user"
        assert result[0]["content"] == "hello"

    def test_content_blocks_array(self, tmp_path):
        """Content as array of blocks"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(json.dumps({
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "text", "text": "Hello"},
                    {"type": "text", "text": "World"},
                ]
            }
        }) + "\n")
        result = parse_transcript(transcript)
        assert len(result) == 1
        assert "Hello" in result[0]["content"]
        assert "World" in result[0]["content"]

    def test_empty_file(self, tmp_path):
        """Empty transcript returns empty list"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text("")
        result = parse_transcript(transcript)
        assert result == []

    def test_missing_file(self, tmp_path):
        """Missing file returns empty list"""
        result = parse_transcript(tmp_path / "nonexistent.jsonl")
        assert result == []

    def test_invalid_json_lines_skipped(self, tmp_path):
        """Invalid JSON lines are silently skipped"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"type":"human","message":{"content":"valid"}}\n'
            'invalid json line\n'
            '{"type":"assistant","message":{"content":"also valid"}}\n'
        )
        result = parse_transcript(transcript)
        assert len(result) == 2

    def test_tool_use_content_block(self, tmp_path):
        """Tool use blocks are extracted as [调用工具: name]"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(json.dumps({
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "text", "text": "Let me check"},
                    {"type": "tool_use", "name": "Read", "input": {}},
                ]
            }
        }) + "\n")
        result = parse_transcript(transcript)
        assert len(result) == 1
        assert "[调用工具: Read]" in result[0]["content"]


class TestGetRecentTurns:
    """Test get_recent_turns()"""

    def test_recent_n_turns(self, tmp_path):
        """Get last n turns"""
        transcript = tmp_path / "transcript.jsonl"
        lines = []
        for i in range(10):
            role = "human" if i % 2 == 0 else "assistant"
            lines.append(json.dumps({"type": role, "message": {"content": f"msg{i}"}}))
        transcript.write_text("\n".join(lines) + "\n")

        result = get_recent_turns(transcript, n=2)
        # 2 turns = last 2 user messages and their responses
        assert len(result) >= 2

    def test_n_larger_than_actual(self, tmp_path):
        """Request more turns than available"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"type":"human","message":{"content":"only one"}}\n'
            '{"type":"assistant","message":{"content":"response"}}\n'
        )
        result = get_recent_turns(transcript, n=10)
        assert len(result) == 2  # Returns all available


class TestCountTurns:
    """Test count_turns()"""

    def test_count_user_messages(self, tmp_path):
        """Count user messages"""
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            '{"type":"human","message":{"content":"msg1"}}\n'
            '{"type":"assistant","message":{"content":"resp1"}}\n'
            '{"type":"human","message":{"content":"msg2"}}\n'
            '{"type":"assistant","message":{"content":"resp2"}}\n'
        )
        assert count_turns(transcript) == 2

    def test_count_empty_transcript(self, tmp_path):
        """Empty transcript has 0 turns"""
        transcript = tmp_path / "empty.jsonl"
        transcript.write_text("")
        assert count_turns(transcript) == 0
