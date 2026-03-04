#!/usr/bin/env python3
"""
Integration tests for complete installation flow

Tests the full install.py script execution
"""
import pytest
import subprocess
import json
import sys
from pathlib import Path


@pytest.fixture
def repo_root():
    return Path("/Users/user/Desktop/personal-memory-system")


class TestInstallFlow:
    """Test complete installation flow"""

    def test_fresh_install_product_growth(self, tmp_path, repo_root):
        """I01: Fresh install with Product + Growth domains"""
        install_dir = tmp_path / "install"

        result = subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Test User",
                "--role", "Test Role",
                "--install-dir", str(install_dir),
                "--domains", "Product,Growth",
                "--skip-checks"
            ],
            capture_output=True,
            text=True,
            timeout=30
        )

        assert result.returncode == 0, f"Install failed: {result.stderr}"

        # Verify directory structure
        assert (install_dir / "_me").exists()
        assert (install_dir / ".claude" / "hooks").exists()
        assert (install_dir / ".claude" / "memory").exists()
        assert (install_dir / "Product").exists()
        assert (install_dir / "Growth").exists()

        # Verify files created
        assert (install_dir / "_me" / "profile.md").exists()
        assert (install_dir / "_me" / "lessons.md").exists()
        assert (install_dir / "_me" / "writing-style.md").exists()
        assert (install_dir / "CLAUDE.md").exists()
        assert (install_dir / "config.json").exists()

        # Verify hook scripts
        assert (install_dir / ".claude" / "hooks" / "session-start.py").exists()
        assert (install_dir / ".claude" / "hooks" / "user-prompt.py").exists()
        assert (install_dir / ".claude" / "hooks" / "on-stop.py").exists()
        assert (install_dir / ".claude" / "hooks" / "session-end.py").exists()

    def test_install_product_only(self, tmp_path, repo_root):
        """I02: Install Product domain only"""
        install_dir = tmp_path / "install"

        result = subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Test User",
                "--install-dir", str(install_dir),
                "--domains", "Product",
                "--skip-checks"
            ],
            capture_output=True,
            text=True,
            timeout=30
        )

        assert result.returncode == 0
        assert (install_dir / "Product").exists()
        assert not (install_dir / "Growth").exists()

    def test_install_growth_only(self, tmp_path, repo_root):
        """I03: Install Growth domain only"""
        install_dir = tmp_path / "install"

        result = subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Test User",
                "--install-dir", str(install_dir),
                "--domains", "Growth",
                "--skip-checks"
            ],
            capture_output=True,
            text=True,
            timeout=30
        )

        assert result.returncode == 0
        assert (install_dir / "Growth").exists()
        assert not (install_dir / "Product").exists()

    def test_install_no_domains(self, tmp_path, repo_root):
        """I04: Install with no domains"""
        install_dir = tmp_path / "install"

        result = subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Test User",
                "--install-dir", str(install_dir),
                "--domains", "",
                "--skip-checks"
            ],
            capture_output=True,
            text=True,
            timeout=30
        )

        assert result.returncode == 0
        assert not (install_dir / "Product").exists()
        assert not (install_dir / "Growth").exists()

    def test_bug3_rerun_preserves_user_files(self, tmp_path, repo_root):
        """I05: Bug #3 fixed - Rerun install preserves user files but updates system files"""
        install_dir = tmp_path / "install"

        # First install
        subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Test User",
                "--install-dir", str(install_dir),
                "--skip-checks"
            ],
            capture_output=True,
            timeout=30
        )

        # Modify a user content file
        profile = install_dir / "_me" / "profile.md"
        original_content = profile.read_text()
        profile.write_text(original_content + "\n\n# User modification")

        # Second install
        result = subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Test User",
                "--install-dir", str(install_dir),
                "--skip-checks"
            ],
            capture_output=True,
            text=True,
            timeout=30
        )

        # Fixed: user content files are preserved
        assert "# User modification" in profile.read_text()
        assert "Skipped (exists)" in result.stdout

    def test_config_json_structure(self, tmp_path, repo_root):
        """I06: config.json has correct structure"""
        install_dir = tmp_path / "install"

        subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Alice",
                "--role", "PM",
                "--install-dir", str(install_dir),
                "--skip-checks"
            ],
            capture_output=True,
            timeout=30
        )

        config = json.loads((install_dir / "config.json").read_text())
        assert config["user"]["name"] == "Alice"
        assert config["user"]["role"] == "PM"
        assert "domains" in config
        assert "system" in config

    def test_plugin_config_json_structure(self, tmp_path, repo_root):
        """I07: Plugin config.json has correct home_project"""
        install_dir = tmp_path / "install"

        subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Test",
                "--install-dir", str(install_dir),
                "--skip-checks"
            ],
            capture_output=True,
            timeout=30
        )

        plugin_dir = Path.home() / ".claude" / "plugins" / "cache" / "pms" / "personal-memory-system"
        versions = list(plugin_dir.glob("*"))
        assert versions, "No plugin version found"
        config = json.loads((versions[-1] / "config.json").read_text())
        assert config["home_project"] == str(install_dir)

    def test_plugin_mcp_uses_absolute_path(self, tmp_path, repo_root):
        """I10: Plugin .mcp.json uses absolute path"""
        install_dir = tmp_path / "install"

        subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Test",
                "--install-dir", str(install_dir),
                "--skip-checks"
            ],
            capture_output=True,
            timeout=30
        )

        plugin_dir = Path.home() / ".claude" / "plugins" / "cache" / "pms" / "personal-memory-system"
        versions = list(plugin_dir.glob("*"))
        assert versions, "No plugin version found"
        mcp = json.loads((versions[-1] / ".mcp.json").read_text())
        args = mcp["personal-memory-system"]["args"]
        assert args[0].startswith("/"), f"Expected absolute path, got: {args[0]}"

    def test_plugin_hooks_json_created(self, tmp_path, repo_root):
        """I11: Plugin hooks.json is created with all 4 hook events"""
        install_dir = tmp_path / "install"

        subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Test",
                "--install-dir", str(install_dir),
                "--skip-checks"
            ],
            capture_output=True,
            timeout=30
        )

        plugin_dir = Path.home() / ".claude" / "plugins" / "cache" / "pms" / "personal-memory-system"
        versions = list(plugin_dir.glob("*"))
        assert versions, "No plugin version found"
        hooks_data = json.loads((versions[-1] / "hooks" / "hooks.json").read_text())
        hooks = hooks_data["hooks"]
        assert "SessionStart" in hooks
        assert "UserPromptSubmit" in hooks
        assert "Stop" in hooks
        assert "SessionEnd" in hooks

    def test_memory_server_copied(self, tmp_path, repo_root):
        """I12: Memory server files are copied"""
        install_dir = tmp_path / "install"

        subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Test",
                "--install-dir", str(install_dir),
                "--skip-checks"
            ],
            capture_output=True,
            timeout=30
        )

        server_dir = install_dir / ".claude" / "memory-server"
        assert (server_dir / "package.json").exists()
        assert (server_dir / "tsconfig.json").exists()
        assert (server_dir / "src").exists()
        assert (server_dir / "src" / "index.ts").exists()

    def test_bug2_no_unreplaced_placeholders(self, tmp_path, repo_root):
        """I13: Bug #2 fixed - No {{...}} placeholders in generated files"""
        install_dir = tmp_path / "install"

        subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Alice",
                "--role", "PM",
                "--install-dir", str(install_dir),
                "--skip-checks"
            ],
            capture_output=True,
            timeout=30
        )

        # Check all generated files for unreplaced placeholders
        import re
        for md_file in install_dir.rglob("*.md"):
            content = md_file.read_text()
            # Should not contain {{...}} patterns (excluding conditional tags)
            placeholders = re.findall(r'\{\{[A-Z_]+\}\}', content)
            assert not placeholders, f"Unreplaced placeholders in {md_file}: {placeholders}"
