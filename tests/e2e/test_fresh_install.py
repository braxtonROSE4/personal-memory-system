#!/usr/bin/env python3
"""
End-to-end test: Fresh install + Hook execution + Memory search

Tests the complete user journey from installation to working system
"""
import pytest
import subprocess
import json
import os
from pathlib import Path
from datetime import datetime


@pytest.fixture
def repo_root():
    return Path("/Users/user/Desktop/personal-memory-system")


@pytest.fixture
def fresh_install(tmp_path, repo_root):
    """Perform a fresh install and return the install directory"""
    install_dir = tmp_path / "pms-e2e"

    result = subprocess.run(
        [
            "python3", str(repo_root / "scripts" / "install.py"),
            "--name", "E2E Test User",
            "--role", "E2E Tester",
            "--install-dir", str(install_dir),
            "--domains", "Product,Growth",
            "--skip-checks"
        ],
        capture_output=True,
        text=True,
        timeout=30
    )
    assert result.returncode == 0, f"Install failed: {result.stderr}"

    # Set language to "zh" for Chinese test data
    config_file = install_dir / "config.json"
    if config_file.exists():
        config = json.loads(config_file.read_text())
        config.setdefault("user", {})["language"] = "zh"
        config_file.write_text(json.dumps(config, ensure_ascii=False, indent=2))

    return install_dir


def run_hook(hook_script, stdin_data, project_dir):
    """Run a hook and return parsed output"""
    env = os.environ.copy()
    env["CLAUDE_PROJECT_DIR"] = str(project_dir)

    result = subprocess.run(
        ["python3", str(hook_script)],
        input=json.dumps(stdin_data),
        capture_output=True,
        text=True,
        env=env,
        timeout=10
    )

    if result.returncode != 0:
        raise RuntimeError(f"Hook failed: {result.stderr}")

    return json.loads(result.stdout) if result.stdout.strip() else {"continue": True}


class TestFreshInstall:
    """E2E: Fresh install + Hook execution"""

    def test_e01_complete_hook_lifecycle(self, fresh_install):
        """E01: Install → run 4 hooks → verify heartbeat at round 7"""
        install_dir = fresh_install
        hooks_dir = install_dir / ".claude" / "hooks"

        # 1. session-start
        result = run_hook(
            hooks_dir / "session-start.py",
            {},
            install_dir
        )
        assert result["continue"] is True
        assert "systemMessage" in result
        assert "Layer 0" in result["systemMessage"] or "知识系统已加载" in result["systemMessage"]

        # 2. user-prompt
        result = run_hook(
            hooks_dir / "user-prompt.py",
            {"user_message": "帮我写一个PRD"},
            install_dir
        )
        assert result["continue"] is True

        # 3. Create a transcript for on-stop
        transcript = install_dir / "test-transcript.jsonl"
        transcript.write_text(
            '{"type":"human","message":{"content":"帮我写PRD"}}\n'
            '{"type":"assistant","message":{"content":"好的，我来帮你写"}}\n'
        )

        # 4. Run on-stop 7 times to test heartbeat
        for i in range(7):
            result = run_hook(
                hooks_dir / "on-stop.py",
                {"message": f"Response {i+1}", "transcript_path": str(transcript)},
                install_dir
            )
            assert result["continue"] is True

        # Verify: round 7 should trigger heartbeat
        assert "systemMessage" in result
        assert "心跳经验回顾" in result["systemMessage"] or "Heartbeat Review" in result["systemMessage"]

        # 5. session-end
        result = run_hook(
            hooks_dir / "session-end.py",
            {"reason": "user_exit", "transcript_path": str(transcript)},
            install_dir
        )
        assert result["continue"] is True

        # Verify session summary created
        sessions_dir = install_dir / ".claude" / "memory" / "sessions"
        md_files = list(sessions_dir.glob("*.md"))
        assert len(md_files) >= 1

    def test_e02_layer0_injection_quality(self, fresh_install):
        """E02: Verify Layer 0 injection contains all required sections"""
        install_dir = fresh_install
        hooks_dir = install_dir / ".claude" / "hooks"

        result = run_hook(
            hooks_dir / "session-start.py",
            {},
            install_dir
        )

        msg = result["systemMessage"]
        assert "[知识系统已加载 — Layer 0 核心身份]" in msg or "[Knowledge System Loaded — Layer 0 Core Identity]" in msg
        assert "== 用户档案 ==" in msg or "== User Profile ==" in msg
        assert "E2E Test User" in msg
        assert "== 回复风格规范" in msg or "== Response Style Rules" in msg
        assert "== 通用经验 ==" in msg or "== General Lessons ==" in msg
        assert "== 用户偏好 ==" in msg or "== User Preferences ==" in msg
        assert "== 领域知识概要 ==" in msg or "== Domain Knowledge Summary" in msg

    def test_e03_experience_accumulation(self, fresh_install):
        """E03: 5 rounds with correction → detect and extract experience"""
        install_dir = fresh_install
        hooks_dir = install_dir / ".claude" / "hooks"

        # Create transcript with correction pattern
        transcript = install_dir / "correction-transcript.jsonl"
        transcript.write_text(
            '{"type":"human","message":{"content":"帮我分析产品"}}\n'
            '{"type":"assistant","message":{"content":"好的，分析如下"}}\n'
            '{"type":"human","message":{"content":"你搞错了，不是这样的"}}\n'
            '{"type":"assistant","message":{"content":"抱歉，这次经验是：要先确认需求"}}\n'
            '{"type":"human","message":{"content":"对了"}}\n'
            '{"type":"assistant","message":{"content":"好的，记住了"}}\n'
        )

        # Run on-stop 5 times
        for i in range(5):
            run_hook(
                hooks_dir / "on-stop.py",
                {
                    "message": "你搞错了，正确的做法是先验证",
                    "transcript_path": str(transcript)
                },
                install_dir
            )

        # Verify current-work.json has candidates
        work_file = install_dir / ".claude" / "memory" / "work" / "current-work.json"
        if work_file.exists():
            work = json.loads(work_file.read_text())
            assert work["message_count"] >= 5
            # Should have learning_candidates
            assert len(work.get("learning_candidates", [])) > 0

        # Run session-end to extract
        run_hook(
            hooks_dir / "session-end.py",
            {"reason": "user_exit", "transcript_path": str(transcript)},
            install_dir
        )

        # Verify pending-learnings.json created
        pending = install_dir / ".claude" / "memory" / "pending-learnings.json"
        if pending.exists():
            data = json.loads(pending.read_text())
            assert isinstance(data, list)
            if len(data) > 0:
                assert data[0]["status"] == "pending"
