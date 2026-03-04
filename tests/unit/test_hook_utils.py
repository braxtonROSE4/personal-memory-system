#!/usr/bin/env python3
"""
Unit tests for core/hooks/lib/hook_utils.py

Tests all utility functions used by hooks
"""
import pytest
import json
import sys
from pathlib import Path
from io import StringIO

# Add hooks lib to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))
from lib import hook_utils


class TestProjectDirResolution:
    """Test PROJECT_DIR environment variable priority"""

    def test_pms_home_project_takes_priority(self, tmp_path, monkeypatch):
        """U40: PMS_HOME_PROJECT env var takes highest priority"""
        pms_dir = tmp_path / "pms-home"
        pms_dir.mkdir()
        claude_dir = tmp_path / "claude-project"
        claude_dir.mkdir()

        monkeypatch.setenv("PMS_HOME_PROJECT", str(pms_dir))
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(claude_dir))

        # Re-import to pick up new env vars
        import importlib
        importlib.reload(hook_utils)

        assert hook_utils.PROJECT_DIR == pms_dir

        # Clean up: restore original
        monkeypatch.delenv("PMS_HOME_PROJECT")
        importlib.reload(hook_utils)

    def test_claude_project_dir_used_without_pms(self, tmp_path, monkeypatch):
        """U41: CLAUDE_PROJECT_DIR used when PMS_HOME_PROJECT is not set"""
        claude_dir = tmp_path / "claude-project"
        claude_dir.mkdir()

        monkeypatch.delenv("PMS_HOME_PROJECT", raising=False)
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(claude_dir))

        import importlib
        importlib.reload(hook_utils)

        assert hook_utils.PROJECT_DIR == claude_dir

        # Clean up
        importlib.reload(hook_utils)

    def test_fallback_to_file_path(self, monkeypatch):
        """U42: Falls back to file-based path when no env vars set"""
        monkeypatch.delenv("PMS_HOME_PROJECT", raising=False)
        monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)

        import importlib
        importlib.reload(hook_utils)

        # Should resolve to repo root (4 levels up from hook_utils.py)
        expected = Path(hook_utils.__file__).parent.parent.parent.parent
        assert hook_utils.PROJECT_DIR == expected

        # Clean up
        importlib.reload(hook_utils)


class TestReadStdin:
    """Test read_stdin() function"""

    def test_valid_json(self, monkeypatch):
        """U11: Valid JSON input"""
        stdin_data = {"key": "value", "number": 42}
        monkeypatch.setattr('sys.stdin', StringIO(json.dumps(stdin_data)))
        result = hook_utils.read_stdin()
        assert result == stdin_data

    def test_invalid_json(self, monkeypatch):
        """U12: Invalid JSON returns empty dict"""
        monkeypatch.setattr('sys.stdin', StringIO("not json"))
        result = hook_utils.read_stdin()
        assert result == {}

    def test_empty_input(self, monkeypatch):
        """U13: Empty input returns empty dict"""
        monkeypatch.setattr('sys.stdin', StringIO(""))
        result = hook_utils.read_stdin()
        assert result == {}


class TestOutputResult:
    """Test output_result() function"""

    def test_continue_true_no_message(self, capsys):
        """U14: Output with continue=true, no systemMessage"""
        hook_utils.output_result(continue_=True)
        captured = capsys.readouterr()
        output = json.loads(captured.out)
        assert output == {"continue": True}

    def test_continue_with_system_message(self, capsys):
        """U15: Output with systemMessage"""
        hook_utils.output_result(continue_=True, system_message="Test message")
        captured = capsys.readouterr()
        output = json.loads(captured.out)
        assert output == {"continue": True, "systemMessage": "Test message"}

    def test_continue_false(self, capsys):
        """U16: Output with continue=false"""
        hook_utils.output_result(continue_=False)
        captured = capsys.readouterr()
        output = json.loads(captured.out)
        assert output == {"continue": False}


class TestFailOpen:
    """Test fail_open() function"""

    def test_fail_open_always_continues(self, capsys):
        """U17: fail_open() always returns continue=true"""
        hook_utils.fail_open()
        captured = capsys.readouterr()
        output = json.loads(captured.out)
        assert output == {"continue": True}


class TestJsonFileOperations:
    """Test JSON file operations"""

    def test_load_json_existing_file(self, tmp_path):
        """U18: Load existing JSON file"""
        test_file = tmp_path / "test.json"
        data = {"key": "value"}
        test_file.write_text(json.dumps(data))

        result = hook_utils.load_json(test_file)
        assert result == data

    def test_load_json_missing_file(self, tmp_path):
        """U19: Load missing file returns default"""
        test_file = tmp_path / "missing.json"
        result = hook_utils.load_json(test_file, default={"default": True})
        assert result == {"default": True}

    def test_load_json_corrupted_file(self, tmp_path):
        """U20: Load corrupted JSON returns default"""
        test_file = tmp_path / "corrupted.json"
        test_file.write_text("not json")
        result = hook_utils.load_json(test_file, default={})
        assert result == {}

    def test_save_json_creates_parent_dirs(self, tmp_path):
        """U21: save_json creates parent directories"""
        test_file = tmp_path / "nested" / "dir" / "test.json"
        data = {"key": "value"}

        hook_utils.save_json(test_file, data)

        assert test_file.exists()
        loaded = json.loads(test_file.read_text())
        assert loaded == data

    def test_append_jsonl(self, tmp_path):
        """U22: append_jsonl adds timestamped records"""
        test_file = tmp_path / "test.jsonl"
        record1 = {"event": "first"}
        record2 = {"event": "second"}

        hook_utils.append_jsonl(test_file, record1)
        hook_utils.append_jsonl(test_file, record2)

        lines = test_file.read_text().strip().split("\n")
        assert len(lines) == 2

        parsed1 = json.loads(lines[0])
        parsed2 = json.loads(lines[1])
        assert parsed1["event"] == "first"
        assert "timestamp" in parsed1
        assert parsed2["event"] == "second"


class TestReadText:
    """Test read_text() function"""

    def test_read_existing_file(self, tmp_path):
        """U23: Read existing text file"""
        test_file = tmp_path / "test.txt"
        content = "Hello World"
        test_file.write_text(content)

        result = hook_utils.read_text(test_file)
        assert result == content

    def test_read_missing_file(self, tmp_path):
        """U24: Read missing file returns fallback"""
        test_file = tmp_path / "missing.txt"
        result = hook_utils.read_text(test_file, fallback="default")
        assert result == "default"

    def test_read_empty_file(self, tmp_path):
        """U25: Read empty file"""
        test_file = tmp_path / "empty.txt"
        test_file.write_text("")
        result = hook_utils.read_text(test_file)
        assert result == ""


class TestParseLessons:
    """Test parse_lessons() function"""

    def test_parse_empty_file(self, tmp_path):
        """U26: Parse empty lessons file"""
        project_dir = tmp_path
        (project_dir / "_me").mkdir()
        (project_dir / "_me" / "lessons.md").write_text("")

        result = hook_utils.parse_lessons(project_dir)
        assert result == []

    def test_parse_valid_entries(self, tmp_path):
        """U27: Parse valid lesson entries"""
        project_dir = tmp_path
        (project_dir / "_me").mkdir()
        content = """# 经验教训库

## 类别A

| G1 | 经验内容1 | 来源 | 场景1 | keyword1,keyword2 |
| G2 | 经验内容2 | 来源 | 场景2 | keyword3 |
"""
        (project_dir / "_me" / "lessons.md").write_text(content)

        result = hook_utils.parse_lessons(project_dir)
        assert len(result) == 2
        assert result[0]["code"] == "G1"
        assert result[0]["lesson"] == "经验内容1"
        assert result[0]["keywords"] == ["keyword1", "keyword2"]
        assert result[0]["category"] == "类别A"

    def test_parse_skips_placeholders(self, tmp_path):
        """U28: Skip entries with 待补充"""
        project_dir = tmp_path
        (project_dir / "_me").mkdir()
        content = """# 经验教训库

| G1 | 经验内容1 | 来源 | 场景1 | keyword1 |
| G2 | 待补充 | 来源 | 场景2 | keyword2 |
| G3 | _待补充_ | 来源 | 场景3 | keyword3 |
"""
        (project_dir / "_me" / "lessons.md").write_text(content)

        result = hook_utils.parse_lessons(project_dir)
        assert len(result) == 1
        assert result[0]["code"] == "G1"

    def test_parse_custom_prefix_accepted(self, tmp_path):
        """U29: Bug #9 fixed - Custom prefix (H, P, etc.) is now accepted"""
        project_dir = tmp_path
        (project_dir / "_me").mkdir()
        content = """# 经验教训库

| G1 | 经验内容1 | 来源 | 场景1 | keyword1 |
| H1 | 经验内容2 | 来源 | 场景2 | keyword2 |
| P1 | 经验内容3 | 来源 | 场景3 | keyword3 |
"""
        (project_dir / "_me" / "lessons.md").write_text(content)

        result = hook_utils.parse_lessons(project_dir)
        # Fixed: all uppercase letter prefixes recognized
        assert len(result) == 3
        codes = [r["code"] for r in result]
        assert "G1" in codes
        assert "H1" in codes
        assert "P1" in codes

    def test_parse_tracks_categories(self, tmp_path):
        """U30: Parse tracks category headers"""
        project_dir = tmp_path
        (project_dir / "_me").mkdir()
        content = """# 经验教训库

## 类别A

| G1 | 经验A1 | 来源 | 场景 | kw1 |

## 类别B

| G2 | 经验B1 | 来源 | 场景 | kw2 |
"""
        (project_dir / "_me" / "lessons.md").write_text(content)

        result = hook_utils.parse_lessons(project_dir)
        assert len(result) == 2
        assert result[0]["category"] == "类别A"
        assert result[1]["category"] == "类别B"

    def test_parse_missing_file(self, tmp_path):
        """U31: Parse missing lessons file"""
        project_dir = tmp_path
        (project_dir / "_me").mkdir()

        result = hook_utils.parse_lessons(project_dir)
        assert result == []


class TestStateOperations:
    """Test state.json operations"""

    def test_load_state_creates_default(self, tmp_path, monkeypatch):
        """U32: load_state creates default structure"""
        monkeypatch.setattr(hook_utils, 'PROJECT_DIR', tmp_path)
        monkeypatch.setattr(hook_utils, 'STATE_FILE', tmp_path / ".claude" / "hooks" / "state.json")

        state = hook_utils.load_state()
        assert "last_scan" in state
        assert "processed_files" in state
        assert "recent_sessions" in state

    def test_save_and_load_state(self, tmp_path, monkeypatch):
        """U33: Save and load state roundtrip"""
        state_file = tmp_path / ".claude" / "hooks" / "state.json"
        state_file.parent.mkdir(parents=True)

        monkeypatch.setattr(hook_utils, 'STATE_FILE', state_file)

        test_state = {
            "last_scan": "2024-01-01T00:00:00",
            "processed_files": ["file1.md"],
            "recent_sessions": []
        }

        hook_utils.save_state(test_state)
        loaded = hook_utils.load_state()

        assert loaded == test_state


class TestGetConfigValue:
    """Test get_config_value() function"""

    def test_reads_nested_value(self, tmp_path, monkeypatch):
        """U34: Read nested config value using dot notation"""
        config_file = tmp_path / "config.json"
        config = {
            "system": {
                "closing_warning_round": 15,
                "lesson_injection_enabled": False,
            }
        }
        config_file.write_text(json.dumps(config))
        monkeypatch.setattr(hook_utils, 'CONFIG_FILE', config_file)

        assert hook_utils.get_config_value("system.closing_warning_round") == 15
        assert hook_utils.get_config_value("system.lesson_injection_enabled") is False

    def test_returns_default_on_missing_key(self, tmp_path, monkeypatch):
        """U35: Missing key returns default"""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({"system": {}}))
        monkeypatch.setattr(hook_utils, 'CONFIG_FILE', config_file)

        result = hook_utils.get_config_value("system.nonexistent", "fallback")
        assert result == "fallback"

    def test_returns_default_on_missing_file(self, tmp_path, monkeypatch):
        """U36: Missing config file returns default"""
        monkeypatch.setattr(hook_utils, 'CONFIG_FILE', tmp_path / "missing.json")

        result = hook_utils.get_config_value("system.key", 42)
        assert result == 42

    def test_returns_default_on_invalid_json(self, tmp_path, monkeypatch):
        """U37: Invalid JSON returns default"""
        config_file = tmp_path / "config.json"
        config_file.write_text("not json")
        monkeypatch.setattr(hook_utils, 'CONFIG_FILE', config_file)

        result = hook_utils.get_config_value("system.key", "default")
        assert result == "default"

    def test_top_level_key(self, tmp_path, monkeypatch):
        """U38: Single key (no dot) reads top-level value"""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({"version": "1.0.0"}))
        monkeypatch.setattr(hook_utils, 'CONFIG_FILE', config_file)

        assert hook_utils.get_config_value("version") == "1.0.0"

    def test_deep_nesting(self, tmp_path, monkeypatch):
        """U39: Deeply nested values work correctly"""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({"a": {"b": {"c": "deep"}}}))
        monkeypatch.setattr(hook_utils, 'CONFIG_FILE', config_file)

        assert hook_utils.get_config_value("a.b.c") == "deep"
        assert hook_utils.get_config_value("a.b.missing", "nope") == "nope"
