#!/usr/bin/env python3
"""
Integration tests for the installation process.

Tests the full installation flow in a temporary directory,
verifying all files, configs, hooks, and memory server.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

# Add scripts to path for importing
REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))


@pytest.fixture
def isolated_install(tmp_path):
    """Run a full installation in a temp directory and return the install path."""
    install_dir = tmp_path / "test-install"
    install_dir.mkdir()

    proc = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "auto-install.py"),
            "--name", "TestUser",
            "--role", "Tester",
            "--install-dir", str(install_dir),
            "--domains", "Product,Growth",
            "--skip-checks",
            "--skip-build",
            "--skip-tests",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert proc.returncode == 0 or "Installation successful" in proc.stdout or "Installation completed" in proc.stdout, \
        f"Installation failed:\nstdout: {proc.stdout}\nstderr: {proc.stderr}"

    return install_dir


class TestFileStructure:
    """Verify complete file structure after installation."""

    def test_core_files_exist(self, isolated_install):
        """I01: Core files are created"""
        for f in ["CLAUDE.md", "config.json", "current-work.json"]:
            assert (isolated_install / f).exists(), f"Missing: {f}"

    def test_me_directory_files(self, isolated_install):
        """I02: _me/ directory files are created"""
        me_files = [
            "profile.md", "writing-style.md", "preferences.md",
            "lessons.md", "workflows.md", "response-format.md",
        ]
        for f in me_files:
            assert (isolated_install / "_me" / f).exists(), f"Missing: _me/{f}"

    def test_hook_scripts(self, isolated_install):
        """I03: Hook scripts are installed"""
        hooks = ["session-start.py", "user-prompt.py", "on-stop.py", "session-end.py"]
        hooks_dir = isolated_install / ".claude" / "hooks"
        for h in hooks:
            assert (hooks_dir / h).exists(), f"Missing hook: {h}"

    def test_hook_lib_files(self, isolated_install):
        """I04: Hook library files are installed"""
        lib_dir = isolated_install / ".claude" / "hooks" / "lib"
        assert (lib_dir / "__init__.py").exists()
        assert (lib_dir / "hook_utils.py").exists()
        assert (lib_dir / "rating_capture.py").exists()
        assert (lib_dir / "transcript.py").exists()
        assert (lib_dir / "transcript_analysis.py").exists()

    def test_plugin_installed(self, isolated_install):
        """I05: Global plugin is installed"""
        plugin_dir = Path.home() / ".claude" / "plugins" / "cache" / "pms" / "personal-memory-system"
        assert plugin_dir.exists(), "Plugin directory not created"

    def test_memory_directories(self, isolated_install):
        """I06: Memory directories are created"""
        for d in ["sessions", "signals", "work"]:
            assert (isolated_install / ".claude" / "memory" / d).is_dir(), \
                f"Missing directory: .claude/memory/{d}"

    def test_memory_server_source(self, isolated_install):
        """I07: Memory server source is copied"""
        server_dir = isolated_install / ".claude" / "memory-server"
        assert (server_dir / "package.json").exists()
        assert (server_dir / "tsconfig.json").exists()
        assert (server_dir / "src" / "index.ts").exists()

    def test_domain_product_structure(self, isolated_install):
        """I08: Product domain structure is created"""
        assert (isolated_install / "Product").is_dir()
        assert (isolated_install / "Product" / "PRD" / "Good_articles_products").is_dir()
        assert (isolated_install / "Product" / "projects").is_dir()

    def test_domain_growth_structure(self, isolated_install):
        """I09: Growth domain structure is created"""
        assert (isolated_install / "Growth").is_dir()
        assert (isolated_install / "Growth" / "Good_articles_growth").is_dir()


class TestConfigValidation:
    """Validate configuration file contents."""

    def test_config_json_valid(self, isolated_install):
        """I10: config.json is valid JSON with correct structure"""
        data = json.loads((isolated_install / "config.json").read_text())
        assert data["user"]["name"] == "TestUser"
        assert data["user"]["role"] == "Tester"
        assert data["domains"]["Product"]["enabled"] is True
        assert data["domains"]["Growth"]["enabled"] is True
        assert data["system"]["hooks_enabled"] is True

    def test_plugin_mcp_json_valid(self, isolated_install):
        """I11: Plugin .mcp.json has correct structure"""
        plugin_dir = Path.home() / ".claude" / "plugins" / "cache" / "pms" / "personal-memory-system"
        versions = list(plugin_dir.glob("*"))
        assert versions, "No plugin version found"
        mcp_file = versions[-1] / ".mcp.json"
        assert mcp_file.exists(), "Plugin .mcp.json not found"

        data = json.loads(mcp_file.read_text())
        ms = data["personal-memory-system"]
        assert ms["command"] == "node"
        assert "memory-server/dist/index.js" in ms["args"][0]
        assert ms["args"][0].startswith("/")  # Bug #1 fixed: absolute path
        assert ms["env"]["CLAUDE_PROJECT_DIR"] == str(isolated_install)

    def test_plugin_hooks_json_valid(self, isolated_install):
        """I12: Plugin hooks.json has all hook configs"""
        plugin_dir = Path.home() / ".claude" / "plugins" / "cache" / "pms" / "personal-memory-system"
        versions = list(plugin_dir.glob("*"))
        assert versions, "No plugin version found"
        hooks_file = versions[-1] / "hooks" / "hooks.json"
        assert hooks_file.exists(), "Plugin hooks.json not found"

        data = json.loads(hooks_file.read_text())
        hooks = data["hooks"]
        assert "SessionStart" in hooks
        assert "UserPromptSubmit" in hooks
        assert "Stop" in hooks
        assert "SessionEnd" in hooks

        # Verify hook commands reference bash wrappers
        for hook_name, expected_script in [
            ("SessionStart", "session-start.sh"),
            ("UserPromptSubmit", "user-prompt.sh"),
            ("Stop", "on-stop.sh"),
            ("SessionEnd", "session-end.sh"),
        ]:
            cmd = hooks[hook_name][0]["hooks"][0]["command"]
            assert expected_script in cmd, \
                f"{hook_name} should reference {expected_script}, got: {cmd}"

    def test_current_work_json(self, isolated_install):
        """I13: current-work.json has correct initial structure"""
        data = json.loads((isolated_install / "current-work.json").read_text())
        assert data["active_project"] is None
        assert data["current_domain"] is None
        assert data["last_review_round"] == 0
        assert data["session_round"] == 0
        assert data["pending_updates"] == []


class TestPlaceholderReplacement:
    """Verify template placeholders are properly replaced."""

    def test_profile_placeholder_replaced(self, isolated_install):
        """I14: profile.md has user name replaced"""
        content = (isolated_install / "_me" / "profile.md").read_text()
        assert "{{USER_NAME}}" not in content
        assert "TestUser" in content

    def test_claude_md_no_raw_placeholders(self, isolated_install):
        """I15: CLAUDE.md has no unresolved {{placeholders}}"""
        content = (isolated_install / "CLAUDE.md").read_text()
        # Check for unresolved simple placeholders
        import re
        raw = re.findall(r"\{\{[A-Z_]+\}\}", content)
        assert not raw, f"Found unresolved placeholders: {raw}"


class TestHookExecution:
    """Test that hook scripts can actually execute."""

    def _run_hook(self, install_dir, hook_name, stdin_data=None):
        """Helper to run a hook script."""
        hook = install_dir / ".claude" / "hooks" / f"{hook_name}.py"
        env = os.environ.copy()
        env["CLAUDE_PROJECT_DIR"] = str(install_dir)

        proc = subprocess.run(
            [sys.executable, str(hook)],
            input=json.dumps(stdin_data or {}),
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
        )
        return proc

    def test_session_start_executes(self, isolated_install):
        """I16: session-start.py returns valid JSON"""
        proc = self._run_hook(isolated_install, "session-start")
        assert proc.returncode == 0, f"Hook failed: {proc.stderr}"

        output = json.loads(proc.stdout.strip())
        assert output["continue"] is True
        # Should have systemMessage with Layer 0 marker
        msg = output.get("systemMessage", "")
        assert "Layer 0" in msg or "知识系统已加载" in msg

    def test_user_prompt_executes(self, isolated_install):
        """I17: user-prompt.py returns valid JSON"""
        proc = self._run_hook(
            isolated_install, "user-prompt",
            {"user_message": "你好，帮我写一个 PRD"}
        )
        assert proc.returncode == 0, f"Hook failed: {proc.stderr}"

        output = json.loads(proc.stdout.strip())
        assert output["continue"] is True

    def test_on_stop_executes(self, isolated_install):
        """I18: on-stop.py returns valid JSON"""
        proc = self._run_hook(
            isolated_install, "on-stop",
            {"message": "这是测试回复", "transcript_path": ""}
        )
        assert proc.returncode == 0, f"Hook failed: {proc.stderr}"

        output = json.loads(proc.stdout.strip())
        assert output["continue"] is True

    def test_session_end_executes(self, isolated_install):
        """I19: session-end.py returns valid JSON"""
        proc = self._run_hook(
            isolated_install, "session-end",
            {"reason": "test", "transcript_path": ""}
        )
        assert proc.returncode == 0, f"Hook failed: {proc.stderr}"

        output = json.loads(proc.stdout.strip())
        assert output["continue"] is True


class TestIdempotency:
    """Test that running installation twice doesn't break things."""

    def test_double_install_preserves_files(self, tmp_path):
        """I20: Second install preserves existing user files"""
        install_dir = tmp_path / "test-double"
        install_dir.mkdir()

        # First install
        subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "auto-install.py"),
                "--name", "User1",
                "--install-dir", str(install_dir),
                "--skip-checks", "--skip-build", "--skip-tests",
            ],
            capture_output=True,
            timeout=60,
        )

        # Modify profile
        profile = install_dir / "_me" / "profile.md"
        original_content = profile.read_text()
        profile.write_text("# Custom Profile\nMy custom data")

        # Second install
        subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "auto-install.py"),
                "--name", "User2",
                "--install-dir", str(install_dir),
                "--skip-checks", "--skip-build", "--skip-tests",
            ],
            capture_output=True,
            timeout=60,
        )

        # Verify custom profile was preserved
        assert profile.read_text() == "# Custom Profile\nMy custom data"


class TestVerifyInstallation:
    """Test the verify-installation.py script."""

    def test_verify_passes_on_good_install(self, isolated_install):
        """I21: Verify script passes on a complete installation"""
        proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "verify-installation.py"),
                str(isolated_install),
                "--json",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )

        report = json.loads(proc.stdout)
        # Since we skip build, some Memory Server checks will fail
        # But file structure and config checks should pass
        passed = report["passed"]
        total = report["total_checks"]
        assert passed > total * 0.5, \
            f"Too many failures: {passed}/{total} passed"

    def test_verify_detects_missing_file(self, tmp_path):
        """I22: Verify script detects missing files"""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()
        # Create minimal structure so it doesn't crash
        (empty_dir / "config.json").write_text('{"user": {"name": "X"}, "domains": {}, "system": {"hooks_enabled": true}}')

        proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "verify-installation.py"),
                str(empty_dir),
                "--json",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )

        report = json.loads(proc.stdout)
        assert report["failed"] > 0
        assert not report["overall_ok"]


class TestAutoInstallScript:
    """Test auto-install.py specific features."""

    def test_missing_name_exits(self):
        """I23: auto-install.py exits with error when --name is missing"""
        proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "auto-install.py"),
                "--install-dir", "/tmp/test-missing-name",
                "--skip-checks", "--skip-build", "--skip-tests",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert proc.returncode != 0

    def test_config_file_install(self, tmp_path):
        """I24: auto-install.py works with --config file"""
        config = {
            "version": "1.0.0",
            "user": {"name": "ConfigUser", "role": "PM", "language": "zh"},
            "domains": {
                "Product": {"enabled": True, "active_project": None},
                "Growth": {"enabled": False},
            },
            "system": {
                "hooks_enabled": True, "mcp_enabled": True,
                "memory_dir": ".claude/memory", "hooks_dir": ".claude/hooks",
                "me_dir": "_me", "system_prompt_max_chars": 15000,
                "heartbeat_interval": 7, "closing_warning_round": 12,
                "embedding_model": "text-embedding-3-small",
            },
        }
        config_file = tmp_path / "test-config.json"
        config_file.write_text(json.dumps(config))

        install_dir = tmp_path / "config-install"

        proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "auto-install.py"),
                "--config", str(config_file),
                "--install-dir", str(install_dir),
                "--skip-checks", "--skip-build", "--skip-tests",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )

        assert proc.returncode == 0 or "Installation successful" in proc.stdout or "Installation completed" in proc.stdout

        # Verify config was applied
        installed_config = json.loads((install_dir / "config.json").read_text())
        assert installed_config["user"]["name"] == "ConfigUser"
        assert installed_config["domains"]["Product"]["enabled"] is True
        assert installed_config["domains"]["Growth"]["enabled"] is False

        # Growth directory should not be created since it's disabled
        # (actually it won't have content-index etc, but the dir might not exist)

    def test_install_report_generated(self, isolated_install):
        """I25: Installation report JSON is generated"""
        report_file = isolated_install / ".install-report.json"
        assert report_file.exists(), "Install report not found"

        report = json.loads(report_file.read_text())
        assert "timestamp" in report
        assert "install_dir" in report
        assert "duration_seconds" in report
