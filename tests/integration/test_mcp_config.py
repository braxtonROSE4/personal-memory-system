#!/usr/bin/env python3
"""
Integration tests for plugin configuration

Tests plugin .mcp.json and hooks.json structure
"""
import pytest
import json
import sys
from pathlib import Path


class TestPluginConfig:
    """Test plugin configuration files"""

    def test_plugin_mcp_json_structure(self, tmp_path):
        """I28: Plugin .mcp.json has valid memory-search server config"""
        sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))
        from install import install_plugin

        repo_root = Path(__file__).parent.parent.parent
        install_dir = tmp_path / "install"
        install_dir.mkdir()

        plugin_dir = install_plugin(install_dir, repo_root)

        mcp_file = plugin_dir / ".mcp.json"
        assert mcp_file.exists()

        mcp = json.loads(mcp_file.read_text())
        assert "personal-memory-system" in mcp
        server = mcp["personal-memory-system"]
        assert server["command"] == "node"
        assert len(server["args"]) == 1
        assert "CLAUDE_PROJECT_DIR" in server["env"]
        assert server["env"]["CLAUDE_PROJECT_DIR"] == str(install_dir)

    def test_plugin_hooks_json_structure(self, tmp_path):
        """I29: Plugin hooks.json defines all 4 hook events"""
        sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))
        from install import install_plugin

        repo_root = Path(__file__).parent.parent.parent
        install_dir = tmp_path / "install"
        install_dir.mkdir()

        plugin_dir = install_plugin(install_dir, repo_root)

        hooks_file = plugin_dir / "hooks" / "hooks.json"
        assert hooks_file.exists()

        hooks_data = json.loads(hooks_file.read_text())
        hooks = hooks_data["hooks"]
        assert "SessionStart" in hooks
        assert "UserPromptSubmit" in hooks
        assert "Stop" in hooks
        assert "SessionEnd" in hooks

        # Each hook uses bash wrapper with ${CLAUDE_PLUGIN_ROOT}
        for event, configs in hooks.items():
            for config in configs:
                for hook in config["hooks"]:
                    assert "command" in hook
                    assert "bash" in hook["command"]
                    assert "${CLAUDE_PLUGIN_ROOT}" in hook["command"]

    def test_plugin_config_json_home_project(self, tmp_path):
        """I30: Plugin config.json has correct home_project path"""
        sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))
        from install import install_plugin

        repo_root = Path(__file__).parent.parent.parent
        install_dir = tmp_path / "install"
        install_dir.mkdir()

        plugin_dir = install_plugin(install_dir, repo_root)

        config_file = plugin_dir / "config.json"
        assert config_file.exists()

        config = json.loads(config_file.read_text())
        assert config["home_project"] == str(install_dir)

    def test_plugin_has_all_required_files(self, tmp_path):
        """I31: Plugin directory has all required files"""
        sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))
        from install import install_plugin

        repo_root = Path(__file__).parent.parent.parent
        install_dir = tmp_path / "install"
        install_dir.mkdir()

        plugin_dir = install_plugin(install_dir, repo_root)

        required = [
            ".claude-plugin/plugin.json",
            "hooks/hooks.json",
            "scripts/session-start.sh",
            "scripts/user-prompt.sh",
            "scripts/on-stop.sh",
            "scripts/session-end.sh",
            "config.json",
            ".mcp.json",
            "src/session-start.py",
            "src/user-prompt.py",
            "src/on-stop.py",
            "src/session-end.py",
            "src/lib/hook_utils.py",
            "src/lib/messages.py",
        ]
        for f in required:
            assert (plugin_dir / f).exists(), f"Missing: {f}"
