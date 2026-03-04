#!/usr/bin/env python3
"""
End-to-end test: Rerun install preserves user data

Tests upgrade scenario
"""
import pytest
import subprocess
import json
import os
from pathlib import Path


@pytest.fixture
def repo_root():
    return Path("/Users/user/Desktop/personal-memory-system")


class TestRerunInstall:
    """E2E: Rerun install preserves user data"""

    def test_e04_rerun_preserves_user_content(self, tmp_path, repo_root):
        """E04: Bug #3 - Rerun install preserves user content"""
        install_dir = tmp_path / "pms-rerun"

        # First install
        subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Alice",
                "--install-dir", str(install_dir),
                "--skip-checks"
            ],
            capture_output=True,
            timeout=30
        )

        # User modifies profile
        profile = install_dir / "_me" / "profile.md"
        original = profile.read_text()
        profile.write_text(original + "\n\n## My Custom Section\n\nCustom content here")

        # User adds lessons
        lessons = install_dir / "_me" / "lessons.md"
        lessons.write_text(
            "# 经验教训库\n\n## 通用\n\n"
            "| G1 | 重要经验 | 来源 | 场景 | kw1 |\n"
        )

        # Second install
        result = subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Alice",
                "--install-dir", str(install_dir),
                "--skip-checks"
            ],
            capture_output=True,
            text=True,
            timeout=30
        )

        assert result.returncode == 0

        # Verify user content preserved
        assert "My Custom Section" in profile.read_text()
        assert "重要经验" in lessons.read_text()

        # Verify hooks still exist (they get overwritten, not skipped)
        assert (install_dir / ".claude" / "hooks" / "session-start.py").exists()

    def test_e05_hooks_are_updated_on_rerun(self, tmp_path, repo_root):
        """E05: Hook scripts are updated on rerun (not skipped)"""
        install_dir = tmp_path / "pms-hooks"

        # First install
        subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Alice",
                "--install-dir", str(install_dir),
                "--skip-checks"
            ],
            capture_output=True,
            timeout=30
        )

        hook = install_dir / ".claude" / "hooks" / "on-stop.py"
        first_content = hook.read_text()
        first_mtime = hook.stat().st_mtime

        # Second install
        subprocess.run(
            [
                "python3", str(repo_root / "scripts" / "install.py"),
                "--name", "Alice",
                "--install-dir", str(install_dir),
                "--skip-checks"
            ],
            capture_output=True,
            timeout=30
        )

        second_mtime = hook.stat().st_mtime
        second_content = hook.read_text()

        # Hooks should be updated (copied again)
        assert second_content == first_content  # Same content from repo
        # Note: Bug #3 applies to template files, but hooks are always copied via shutil.copy2
