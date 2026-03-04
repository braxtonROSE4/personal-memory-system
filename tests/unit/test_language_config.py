#!/usr/bin/env python3
"""
Unit tests for the get_language() function in core/hooks/lib/hook_utils.py

Tests language detection from config.json with various valid, missing,
and malformed configurations.
"""
import pytest
import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))

from lib import hook_utils


class TestGetLanguage:
    """Test get_language() reads language from config.json correctly."""

    def test_returns_zh_when_configured(self, tmp_path):
        """config.json with language='zh' returns 'zh'."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({
            "user": {"language": "zh"}
        }))

        with patch.object(hook_utils, "CONFIG_FILE", config_file):
            assert hook_utils.get_language() == "zh"

    def test_returns_en_when_configured(self, tmp_path):
        """config.json with language='en' returns 'en'."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({
            "user": {"language": "en"}
        }))

        with patch.object(hook_utils, "CONFIG_FILE", config_file):
            assert hook_utils.get_language() == "en"

    def test_returns_en_default_when_language_missing(self, tmp_path):
        """config.json with user dict but no language key returns 'en'."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({
            "user": {}
        }))

        with patch.object(hook_utils, "CONFIG_FILE", config_file):
            assert hook_utils.get_language() == "en"

    def test_returns_en_default_when_user_missing(self, tmp_path):
        """config.json with no 'user' key returns 'en'."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({
            "version": "1.0.0"
        }))

        with patch.object(hook_utils, "CONFIG_FILE", config_file):
            assert hook_utils.get_language() == "en"

    def test_returns_en_default_when_no_config_file(self, tmp_path):
        """No config.json file returns 'en'."""
        config_file = tmp_path / "nonexistent_config.json"

        with patch.object(hook_utils, "CONFIG_FILE", config_file):
            assert hook_utils.get_language() == "en"

    def test_returns_en_default_when_malformed_json(self, tmp_path):
        """Malformed JSON in config.json returns 'en'."""
        config_file = tmp_path / "config.json"
        config_file.write_text("{ this is not valid json !!!")

        with patch.object(hook_utils, "CONFIG_FILE", config_file):
            assert hook_utils.get_language() == "en"

    def test_returns_en_default_when_empty_file(self, tmp_path):
        """Empty config.json returns 'en'."""
        config_file = tmp_path / "config.json"
        config_file.write_text("")

        with patch.object(hook_utils, "CONFIG_FILE", config_file):
            assert hook_utils.get_language() == "en"

    def test_returns_en_default_when_config_is_array(self, tmp_path):
        """config.json that is a JSON array returns 'en' (expects dict)."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps([1, 2, 3]))

        with patch.object(hook_utils, "CONFIG_FILE", config_file):
            assert hook_utils.get_language() == "en"

    def test_preserves_arbitrary_language_code(self, tmp_path):
        """An arbitrary language code like 'ja' is returned as-is."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({
            "user": {"language": "ja"}
        }))

        with patch.object(hook_utils, "CONFIG_FILE", config_file):
            assert hook_utils.get_language() == "ja"

    def test_full_config_structure(self, tmp_path):
        """Realistic full config.json structure correctly extracts language."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({
            "version": "1.0.0",
            "user": {
                "name": "Test User",
                "role": "Developer",
                "language": "zh"
            },
            "domains": {
                "Product": {"enabled": True}
            },
            "system": {
                "hooks_enabled": True,
                "heartbeat_interval": 7
            }
        }))

        with patch.object(hook_utils, "CONFIG_FILE", config_file):
            assert hook_utils.get_language() == "zh"
