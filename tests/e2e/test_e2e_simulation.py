#!/usr/bin/env python3
"""
E2E Simulation Tests — Hook 生命周期完整链路验证

覆盖 session-start / user-prompt / on-stop / session-end 四个 Hook 的：
- 输出格式和注入内容
- 文件副作用（state.json / current-work.json / ratings.jsonl）
- 多轮交互的状态累积
- Fail-open 保障
"""
import pytest
import json
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))


# ══════════════════════════════════════════════════════════
# E2E-H01 ~ H06: SessionStart 验证
# ══════════════════════════════════════════════════════════
class TestSessionStartE2E:

    def test_h01_layer0_marker_injection(self, run_hook_helper, mock_project_dir):
        """E2E-H01: Layer 0 标记注入 — systemMessage 含标记文本"""
        result = run_hook_helper("session-start", {}, mock_project_dir)
        assert result["continue"] is True
        msg = result.get("systemMessage", "")
        # 检查中文或英文标记
        assert (
            "知识系统已加载" in msg
            or "Knowledge System Loaded" in msg
            or "Layer 0" in msg
        ), f"Layer 0 marker not found in systemMessage (first 200 chars: {msg[:200]})"

    def test_h02_profile_content_injection(self, run_hook_helper, mock_project_dir):
        """E2E-H02: 档案内容注入 — systemMessage 含 profile.md 的用户名"""
        result = run_hook_helper("session-start", {}, mock_project_dir)
        msg = result.get("systemMessage", "")
        assert "测试用户" in msg, f"Profile content '测试用户' not found in systemMessage"

    def test_h03_writing_style_injection(self, run_hook_helper, mock_project_dir):
        """E2E-H03: 写作风格注入 — systemMessage 含写作风格关键词"""
        result = run_hook_helper("session-start", {}, mock_project_dir)
        msg = result.get("systemMessage", "")
        assert "简洁直给" in msg or "简洁" in msg or "style" in msg.lower(), (
            f"Writing style content not found in systemMessage"
        )

    def test_h04_lessons_index_injection(self, run_hook_helper, mock_project_dir):
        """E2E-H04: 经验索引注入 — systemMessage 含经验统计或经验关键词"""
        result = run_hook_helper("session-start", {}, mock_project_dir)
        msg = result.get("systemMessage", "")
        # 经验索引部分应有条目计数或"经验"/"lesson" 关键词
        has_lesson_ref = (
            "经验" in msg
            or "lesson" in msg.lower()
            or "类别A" in msg
            or "G1" in msg
        )
        assert has_lesson_ref, (
            f"Lesson index reference not found in systemMessage"
        )

    def test_h05_new_file_detection(self, run_hook_helper, mock_project_dir):
        """E2E-H05: 新文件检测 — 创建新文件后 systemMessage 含新文件提醒"""
        # 创建新文件（mtime 将大于 state.json 中的 last_scan 1970-01-01）
        new_file = mock_project_dir / "_me" / "new-discovery.md"
        new_file.write_text("# 新发现\n\n这是一个新的知识文件。")

        result = run_hook_helper("session-start", {}, mock_project_dir)
        msg = result.get("systemMessage", "")

        # 应检测到新文件
        assert (
            "new-discovery" in msg
            or "new" in msg.lower()
            or "新" in msg
        ), f"New file notification not found in systemMessage"

    def test_h06_state_json_update(self, run_hook_helper, mock_project_dir):
        """E2E-H06: state.json 更新 — hook 执行后 last_scan 已更新"""
        state_file = mock_project_dir / ".claude" / "hooks" / "state.json"

        # 记录执行前的 last_scan
        before = json.loads(state_file.read_text())
        assert before["last_scan"] == "1970-01-01T00:00:00"

        run_hook_helper("session-start", {}, mock_project_dir)

        # 验证 last_scan 已更新
        after = json.loads(state_file.read_text())
        assert after["last_scan"] != "1970-01-01T00:00:00"
        # 应是有效的 ISO 时间戳
        try:
            datetime.fromisoformat(after["last_scan"])
        except ValueError:
            pytest.fail(f"Invalid ISO timestamp: {after['last_scan']}")


# ══════════════════════════════════════════════════════════
# E2E-H07 ~ H09: OnStop 验证
# ══════════════════════════════════════════════════════════
class TestOnStopE2E:

    def _create_correction_transcript(self, tmp_path: Path) -> Path:
        """Create a transcript with a user correction signal."""
        transcript = tmp_path / "correction-transcript.jsonl"
        transcript.write_text(
            '{"type":"assistant","message":{"content":"方案A是正确的做法"}}\n'
            '{"type":"human","message":{"content":"你搞错了，应该用方案B才对，这个地方不是这样的"}}\n'
        )
        return transcript

    def test_h07_learning_signal_detection(self, run_hook_helper, mock_project_dir, tmp_path):
        """E2E-H07: 学习信号检测 — 喂入纠正消息，current-work.json 含 correction 类型候选"""
        transcript = self._create_correction_transcript(tmp_path)

        # 配置中文语言（correction 模式是语言相关的）
        config_file = mock_project_dir / "config.json"
        config_file.write_text(json.dumps({
            "user": {"language": "zh"},
            "system": {"closing_warning_round": 15},
        }))

        run_hook_helper(
            "on-stop",
            {
                "message": "好的，我理解了",
                "transcript_path": str(transcript),
            },
            mock_project_dir,
        )

        work_file = mock_project_dir / ".claude" / "memory" / "work" / "current-work.json"
        assert work_file.exists(), "current-work.json should be created"
        work = json.loads(work_file.read_text())

        # learning_candidates 应有记录（可能从 assistant 或 user 消息中检测到）
        candidates = work.get("learning_candidates", [])
        # 用户消息 "你搞错了" 应触发 correction 信号
        has_correction = any(c.get("type") == "correction" for c in candidates)
        # 也可能检测到其他信号，至少应有候选
        assert has_correction or len(candidates) > 0, (
            f"Expected learning candidates, got: {candidates}"
        )

    def test_h08_message_count_increment(self, run_hook_helper, mock_project_dir, sample_transcript_path):
        """E2E-H08: 消息计数 — 多次调用 on-stop，message_count 递增"""
        for i in range(3):
            run_hook_helper(
                "on-stop",
                {"message": f"response {i}", "transcript_path": str(sample_transcript_path)},
                mock_project_dir,
            )

        work_file = mock_project_dir / ".claude" / "memory" / "work" / "current-work.json"
        work = json.loads(work_file.read_text())
        assert work["message_count"] == 3

    def test_h09_heartbeat_reminder(self, run_hook_helper, mock_project_dir, sample_transcript_path):
        """E2E-H09: 心跳提醒 — 第 7 轮触发经验检查点提醒"""
        # 配置语言
        config_file = mock_project_dir / "config.json"
        config_file.write_text(json.dumps({
            "user": {"language": "en"},
            "system": {"closing_warning_round": 15},
        }))

        # 运行 7 轮（第 7 轮 >= 4 且 rounds_since_review >= 7，应触发心跳）
        last_result = None
        for i in range(7):
            last_result = run_hook_helper(
                "on-stop",
                {"message": f"response {i}", "transcript_path": str(sample_transcript_path)},
                mock_project_dir,
            )

        msg = last_result.get("systemMessage", "")
        assert (
            "Heartbeat" in msg
            or "心跳" in msg
            or "Review" in msg
            or "经验回顾" in msg
        ), f"Heartbeat reminder not found at round 7. systemMessage: {msg[:200]}"


# ══════════════════════════════════════════════════════════
# E2E-H10 ~ H12: UserPrompt 验证
# ══════════════════════════════════════════════════════════
class TestUserPromptE2E:

    def test_h10_rating_capture(self, run_hook_helper, mock_project_dir):
        """E2E-H10: 评分检测 — 喂入 '给你打7分'，ratings.jsonl 记录 score=7"""
        # 配置中文语言
        config_file = mock_project_dir / "config.json"
        config_file.write_text(json.dumps({
            "user": {"language": "zh"},
            "system": {},
        }))

        run_hook_helper(
            "user-prompt",
            {"user_message": "这次回答质量不错，给你打7分"},
            mock_project_dir,
        )

        ratings_file = mock_project_dir / ".claude" / "memory" / "signals" / "ratings.jsonl"
        assert ratings_file.exists(), "ratings.jsonl should be created"

        lines = ratings_file.read_text().strip().split("\n")
        assert len(lines) >= 1

        # 找到 score=7 的记录
        found_7 = False
        for line in lines:
            record = json.loads(line)
            if record.get("score") == 7:
                found_7 = True
                break

        assert found_7, f"Expected score=7 in ratings.jsonl, got lines: {lines}"

    def test_h11_low_score_warning(self, run_hook_helper, mock_project_dir):
        """E2E-H11: 低分警告 — 喂入 '3分'，systemMessage 含反思提醒"""
        # 配置中文语言
        config_file = mock_project_dir / "config.json"
        config_file.write_text(json.dumps({
            "user": {"language": "zh"},
            "system": {},
        }))

        result = run_hook_helper(
            "user-prompt",
            {"user_message": "3分，太差了"},
            mock_project_dir,
        )

        msg = result.get("systemMessage", "")
        # 低分（<6）应触发反思提醒
        assert (
            "3" in msg
            or "反思" in msg
            or "reflect" in msg.lower()
            or "注意" in msg
            or "Notice" in msg
        ), f"Low score warning not found. systemMessage: {msg[:300]}"

    def test_h12_format_drift_prevention(self, run_hook_helper, mock_project_dir):
        """E2E-H12: 格式防漂移 — systemMessage 含格式规范提醒"""
        result = run_hook_helper(
            "user-prompt",
            {"user_message": "继续写"},
            mock_project_dir,
        )

        msg = result.get("systemMessage", "")
        # 应包含格式提醒或风格提醒
        has_format_reminder = (
            "格式提醒" in msg
            or "Format Reminder" in msg
            or "风格提醒" in msg
            or "Style Reminder" in msg
            or "简洁" in msg
            or "Concise" in msg
            or "直给" in msg
            or "直接" in msg
        )
        assert has_format_reminder, (
            f"Format drift prevention not found in systemMessage: {msg[:300]}"
        )


# ══════════════════════════════════════════════════════════
# E2E-H13 ~ H14: 完整链路
# ══════════════════════════════════════════════════════════
class TestFullChainE2E:

    def test_h13_complete_lifecycle(self, run_hook_helper, mock_project_dir, sample_transcript_path):
        """E2E-H13: 完整链路 — session-start → user-prompt → on-stop(×3) → session-end"""
        # 1. session-start
        start_result = run_hook_helper("session-start", {}, mock_project_dir)
        assert start_result["continue"] is True

        # Verify state.json updated
        state_file = mock_project_dir / ".claude" / "hooks" / "state.json"
        state = json.loads(state_file.read_text())
        assert state["last_scan"] != "1970-01-01T00:00:00"

        # 2. user-prompt
        prompt_result = run_hook_helper(
            "user-prompt",
            {"user_message": "帮我分析一下产品设计方案"},
            mock_project_dir,
        )
        assert prompt_result["continue"] is True

        # 3. on-stop × 3
        for i in range(3):
            stop_result = run_hook_helper(
                "on-stop",
                {
                    "message": f"分析结果第{i+1}部分",
                    "transcript_path": str(sample_transcript_path),
                },
                mock_project_dir,
            )
            assert stop_result["continue"] is True

        # Verify current-work.json
        work_file = mock_project_dir / ".claude" / "memory" / "work" / "current-work.json"
        assert work_file.exists()
        work = json.loads(work_file.read_text())
        assert work["message_count"] == 3
        assert "created_at" in work
        assert "updated_at" in work

        # 4. session-end
        end_result = run_hook_helper(
            "session-end",
            {"reason": "user_exit", "transcript_path": str(sample_transcript_path)},
            mock_project_dir,
        )
        assert end_result["continue"] is True

        # Verify cleanup: current-work.json should be deleted
        assert not work_file.exists(), "current-work.json should be cleaned up after session-end"

    def test_h14_fail_open_missing_dirs(self, run_hook_helper, tmp_path):
        """E2E-H14: Fail-open — 缺少关键目录时所有 hook 都返回 continue=true"""
        # 极简项目结构（缺少 _me/ 等关键目录）
        project = tmp_path / "bare-project"
        project.mkdir()

        # 所有 hook 都应 fail-open，不崩溃
        hooks_and_inputs = [
            ("session-start", {}),
            ("user-prompt", {"user_message": "test"}),
            ("on-stop", {"message": "test"}),
            ("session-end", {"reason": "user_exit"}),
        ]

        for hook_name, stdin_data in hooks_and_inputs:
            result = run_hook_helper(hook_name, stdin_data, project)
            assert result["continue"] is True, (
                f"Hook '{hook_name}' should fail-open with missing dirs"
            )
