#!/usr/bin/env python3
"""
Shared pytest fixtures for personal-memory-system tests
"""
import pytest
import json
import subprocess
import os
from pathlib import Path
from datetime import datetime


@pytest.fixture
def repo_root():
    """Repository root directory"""
    return Path("/Users/user/Desktop/personal-memory-system")


@pytest.fixture
def tmp_install_dir(tmp_path):
    """Temporary installation directory"""
    install_dir = tmp_path / "test-install"
    install_dir.mkdir()
    return install_dir


@pytest.fixture
def mock_project_dir(tmp_path):
    """Minimal project structure for hook testing"""
    project = tmp_path / "project"

    # Create directory structure
    (project / "_me").mkdir(parents=True)
    (project / ".claude" / "hooks" / "lib").mkdir(parents=True)
    (project / ".claude" / "memory" / "sessions").mkdir(parents=True)
    (project / ".claude" / "memory" / "signals").mkdir(parents=True)
    (project / ".claude" / "memory" / "work").mkdir(parents=True)

    # Create minimal files
    (project / "_me" / "profile.md").write_text(
        "# 用户档案\n\n- 姓名：测试用户\n- 角色：测试角色"
    )
    (project / "_me" / "lessons.md").write_text(
        "# 经验教训库\n\n## 类别A\n\n"
        "| G1 | 经验内容1 | 来源 | 场景1 | keyword1,keyword2 |\n"
        "| G2 | 经验内容2 | 来源 | 场景2 | keyword3 |\n"
    )
    (project / "_me" / "writing-style.md").write_text(
        "# 写作风格\n\n**一句话概括**：简洁直给\n\n"
        "## 语气和态度\n\n- **规则1**：描述1\n- **规则2**：描述2\n\n"
        "## 避免的表达\n\n- **AI高频词**：此外、至关重要\n- **破折号**：不用破折号连接句子\n"
    )
    (project / "_me" / "response-format.md").write_text(
        "# 回复格式\n\n## 风格要求\n\n- 简洁\n- 直给\n"
    )
    (project / "_me" / "preferences.md").write_text(
        "# 用户偏好\n\n- 偏好1\n- 偏好2\n"
    )

    # Create state.json
    (project / ".claude" / "hooks" / "state.json").write_text(json.dumps({
        "last_scan": "1970-01-01T00:00:00",
        "processed_files": [],
        "recent_sessions": [],
    }))

    return project


@pytest.fixture
def sample_transcript_path(tmp_path):
    """Sample transcript JSONL file"""
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text(
        '{"type":"human","message":{"content":"hello"},"timestamp":"2024-01-01T10:00:00"}\n'
        '{"type":"assistant","message":{"content":"hi there"},"timestamp":"2024-01-01T10:00:01"}\n'
        '{"type":"human","message":{"content":"不是这样"},"timestamp":"2024-01-01T10:00:02"}\n'
        '{"type":"assistant","message":{"content":"好的我理解了"},"timestamp":"2024-01-01T10:00:03"}\n'
    )
    return transcript


def run_hook(hook_script: Path, stdin_data: dict, project_dir: Path) -> dict:
    """
    Run a hook script with given stdin and return parsed stdout.

    Args:
        hook_script: Path to the hook Python script
        stdin_data: Dictionary to send as JSON stdin
        project_dir: Project directory path (set as CLAUDE_PROJECT_DIR env var)

    Returns:
        Parsed JSON output from hook
    """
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

    if not result.stdout.strip():
        return {"continue": True}

    return json.loads(result.stdout)


@pytest.fixture
def run_hook_helper(repo_root):
    """Helper fixture that returns the run_hook function with repo_root bound"""
    def _run_hook(hook_name: str, stdin_data: dict, project_dir: Path) -> dict:
        hook_script = repo_root / "core" / "hooks" / f"{hook_name}.py"
        return run_hook(hook_script, stdin_data, project_dir)
    return _run_hook


@pytest.fixture
def sample_config():
    """Sample configuration for installation"""
    return {
        "version": "1.0.0",
        "user": {
            "name": "Test User",
            "role": "Test Role",
            "language": "en"
        },
        "domains": {
            "Product": {"enabled": True, "active_project": None},
            "Growth": {"enabled": True}
        },
        "system": {
            "hooks_enabled": True,
            "mcp_enabled": True,
            "memory_dir": ".claude/memory",
            "hooks_dir": ".claude/hooks",
            "me_dir": "_me",
            "system_prompt_max_chars": 15000,
            "heartbeat_interval": 7,
            "closing_warning_round": 15,
            "lesson_injection_enabled": False,
            "mandatory_search_enabled": True,
            "embedding_model": "text-embedding-3-small"
        }
    }


@pytest.fixture
def sample_replacements():
    """Sample placeholder replacements"""
    return {
        "USER_NAME": "Alice",
        "USER_ROLE": "Product Manager",
        "COMPANY_PRODUCT": "TestApp",
        "CURRENT_STAGE": "Growth",
        "RESPONSIBILITIES": "- Product design\n- User research",
        "WORK_FOCUS": "- Q1 roadmap\n- Feature prioritization",
        "STYLE_SUMMARY": "简洁直给",
        "INSTALL_DATE": "2024-01-01",
        "PRODUCT_ENABLED": True,
        "GROWTH_ENABLED": False,
    }


@pytest.fixture
def sample_plugin_dir(tmp_path):
    """Sample plugin directory structure for testing"""
    plugin_dir = tmp_path / "plugin"
    plugin_dir.mkdir()

    # .claude-plugin/
    (plugin_dir / ".claude-plugin").mkdir()
    (plugin_dir / ".claude-plugin" / "plugin.json").write_text(json.dumps({
        "name": "personal-memory-system",
        "description": "Test plugin",
        "author": {"name": "test"}
    }))

    # hooks/
    (plugin_dir / "hooks").mkdir()
    (plugin_dir / "hooks" / "hooks.json").write_text(json.dumps({
        "description": "Test hooks",
        "hooks": {
            "SessionStart": [{"hooks": [{"type": "command", "command": "bash ${CLAUDE_PLUGIN_ROOT}/scripts/session-start.sh", "timeout": 10}]}],
            "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "bash ${CLAUDE_PLUGIN_ROOT}/scripts/user-prompt.sh", "timeout": 5}]}],
            "Stop": [{"hooks": [{"type": "command", "command": "bash ${CLAUDE_PLUGIN_ROOT}/scripts/on-stop.sh", "timeout": 5}]}],
            "SessionEnd": [{"hooks": [{"type": "command", "command": "bash ${CLAUDE_PLUGIN_ROOT}/scripts/session-end.sh", "timeout": 10}]}],
        }
    }))

    # scripts/
    (plugin_dir / "scripts").mkdir()
    for name in ["session-start.sh", "user-prompt.sh", "on-stop.sh", "session-end.sh"]:
        script = plugin_dir / "scripts" / name
        script.write_text("#!/bin/bash\necho '{\"continue\": true}'")
        script.chmod(0o755)

    # config.json
    home_project = tmp_path / "home-project"
    home_project.mkdir()
    (plugin_dir / "config.json").write_text(json.dumps({
        "home_project": str(home_project)
    }))

    # .mcp.json
    (plugin_dir / ".mcp.json").write_text(json.dumps({
        "personal-memory-system": {
            "command": "node",
            "args": [str(home_project / ".claude" / "memory-server" / "dist" / "index.js")],
            "env": {"CLAUDE_PROJECT_DIR": str(home_project)}
        }
    }))

    return plugin_dir
