#!/usr/bin/env python3
"""
SessionEnd Hook: 会话摘要 + 经验提取 + 索引同步

触发时机：每次 Claude Code 会话结束
功能：
1. 记录会话结束时间到 state.json
2. 维护最近会话记录（最多保留 20 条）
3. 生成结构化会话摘要 MD（写入 .claude/memory/sessions/）
4. 从 on-stop 检测到的 learning_candidates 生成 pending-learnings
5. 清理 current-work.json
6. 触发后台索引增量同步
"""
from __future__ import annotations
import sys
import os
import subprocess
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))

from lib.hook_utils import (
    PROJECT_DIR, SESSIONS_DIR, CURRENT_WORK_FILE, PENDING_LEARNINGS_FILE,
    INDEX_SYNC_LOG,
    read_stdin, output_result, fail_open,
    load_json, save_json, load_state, save_state,
)
from lib.transcript import (
    parse_transcript, count_turns,
    extract_user_requests, extract_assistant_outputs,
    get_recent_turns,
)


def detect_domain(text: str) -> str:
    """从对话内容推断领域"""
    if "PRD" in text or "产品" in text or "功能设计" in text:
        return "PRD"
    elif "增长" in text or "获客" in text or "SEO" in text or "KOL" in text:
        return "增长"
    elif "写作" in text or "文章" in text or "内容" in text:
        return "内容"
    return "通用"


def extract_decisions(transcript_path: str) -> list[str]:
    """从 assistant 消息中提取关键决策"""
    import re
    messages = parse_transcript(transcript_path)
    decisions = []
    pattern = re.compile(r"(?:决定|确定|选择|采用)(.{5,80})")

    for m in messages:
        if m["role"] != "assistant":
            continue
        for match in pattern.finditer(m["content"]):
            decision = match.group(0).strip()
            # 去掉尾部标点
            decision = decision.rstrip("。！？，、")
            if decision and decision not in decisions:
                decisions.append(decision)
                if len(decisions) >= 5:
                    return decisions
    return decisions


def extract_next_steps(transcript_path: str) -> list[str]:
    """从最后几轮对话中提取待办/下一步"""
    import re
    recent = get_recent_turns(transcript_path, n=3)
    steps = []
    pattern = re.compile(r"(?:下一步|接下来|待办|TODO|还需要)[:：]?\s*(.{5,100})")

    for m in recent:
        for match in pattern.finditer(m.get("content", "")):
            step = match.group(1).strip().rstrip("。！？，、")
            if step and step not in steps:
                steps.append(step)
                if len(steps) >= 5:
                    return steps
    return steps


def generate_session_summary(transcript_path: str, hook_input: dict) -> str | None:
    """生成结构化会话摘要 MD（增强版：含领域/决策/待办/文件变更）"""
    if not transcript_path:
        return None

    turns = count_turns(transcript_path)
    if turns < 1:
        return None

    user_requests = extract_user_requests(transcript_path, max_count=5)
    assistant_outputs = extract_assistant_outputs(transcript_path, last_n=3)

    # 推断领域
    all_text = " ".join(user_requests)
    domain = detect_domain(all_text)

    now = datetime.now()
    parts = [
        f"# 会话摘要 — {now.strftime('%Y-%m-%d %H:%M')}",
        "",
        f"- **日期**: {now.strftime('%Y-%m-%d')}",
        f"- **消息轮数**: {turns}",
        f"- **结束原因**: {hook_input.get('reason', 'unknown')}",
        f"- **领域**: {domain}",
        "",
        "## 用户需求",
        "",
    ]

    for i, req in enumerate(user_requests, 1):
        parts.append(f"{i}. {req}")

    # 关键决策
    decisions = extract_decisions(transcript_path)
    parts.extend(["", "## 关键决策", ""])
    if decisions:
        for d in decisions:
            parts.append(f"- {d}")
    else:
        parts.append("- （无显著决策）")

    # 关键产出
    parts.extend(["", "## 关键产出", ""])
    if assistant_outputs:
        for output in assistant_outputs:
            parts.append(f"- {output}")
    else:
        parts.append("- （无可提取的产出摘要）")

    # 修改文件
    work_data = load_json(CURRENT_WORK_FILE)
    files_changed = work_data.get("files_changed", [])
    parts.extend(["", "## 修改文件", ""])
    if files_changed:
        for f in files_changed[:15]:
            parts.append(f"- {f}")
    else:
        parts.append("- （无文件变更记录）")

    # 下一步/待办
    next_steps = extract_next_steps(transcript_path)
    parts.extend(["", "## 下一步/待办", ""])
    if next_steps:
        for step in next_steps:
            parts.append(f"- {step}")
    else:
        parts.append("- （无明确待办）")

    # 疑似经验（始终输出，双源）
    parts.extend(["", "## 疑似经验", ""])

    # Source 1: on-stop 模式匹配
    candidates = work_data.get("learning_candidates", [])
    parts.append("### 模式匹配")
    if candidates:
        for c in candidates:
            signal_type = c.get("type", "unknown")
            confidence = c.get("confidence", "?")
            parts.append(f"- [{signal_type}][{confidence}] {c.get('text', '（空）')}")
    else:
        parts.append("- 本次无模式匹配信号")

    # Source 2: 会话结构分析
    parts.append("")
    parts.append("### 会话结构分析")
    transcript_candidates = []
    if transcript_path:
        try:
            from lib.transcript_analysis import analyze_transcript_for_lessons
            all_messages = parse_transcript(transcript_path)
            transcript_candidates = analyze_transcript_for_lessons(all_messages)
        except Exception:
            pass

    if transcript_candidates:
        for tc in transcript_candidates:
            parts.append(
                f"- [{tc['type']}][{tc['confidence']}] {tc.get('summary', '（空）')}"
            )
    else:
        parts.append("- 本次无显著会话结构信号")

    # 收尾检查清单
    has_signals = bool(candidates) or bool(transcript_candidates)
    signal_count = len(candidates) + len(transcript_candidates)
    parts.extend(["", "## 收尾检查清单", ""])
    parts.append(f"- {'✅' if has_signals else '❌'} 经验捕获（{signal_count} 条信号）")
    files_changed_check = work_data.get("files_changed", [])
    parts.append(f"- {'✅' if files_changed_check else '⚪'} 文件变更记录")
    parts.append(f"- ⚪ 收尾协议执行")

    parts.append("")
    return "\n".join(parts)


def save_session_summary(summary: str):
    """保存会话摘要到 .claude/memory/sessions/"""
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    filename = f"{now.strftime('%Y%m%d-%H%M')}.md"
    filepath = SESSIONS_DIR / filename

    try:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(summary)
    except IOError:
        pass


def extract_pending_learnings(transcript_path: str) -> list[dict]:
    """从 learning_candidates 和 transcript 分析双源提取待处理经验

    Source 1: on-stop 的 pattern-matched candidates（现有逻辑）
    Source 2: transcript_analysis 的结构分析结果（新增）
    质量过滤：只保留 high/medium 置信度的候选。
    """
    work_data = load_json(CURRENT_WORK_FILE)

    # Source 1: on-stop candidates
    candidates = work_data.get("learning_candidates", [])
    all_candidates = []

    for c in candidates:
        c["source_type"] = "pattern_match"
        all_candidates.append(c)

    # Source 2: transcript analysis
    if transcript_path:
        try:
            from lib.transcript_analysis import analyze_transcript_for_lessons
            all_messages = parse_transcript(transcript_path)
            transcript_results = analyze_transcript_for_lessons(all_messages)
            for tc in transcript_results:
                if tc.get("confidence") == "low":
                    continue  # 只保留 high/medium
                all_candidates.append({
                    "type": tc["type"],
                    "match": tc.get("summary", "")[:50],
                    "text": tc.get("summary", ""),
                    "confidence": tc["confidence"],
                    "source_type": "transcript_analysis",
                    "evidence": tc.get("evidence", ""),
                })
        except Exception:
            pass

    if not all_candidates:
        return []

    # 质量过滤：只保留 high/medium 置信度
    quality_candidates = [
        c for c in all_candidates
        if c.get("confidence", "low") in ("high", "medium")
    ]

    if not quality_candidates:
        return []

    # 同一 match 去重，保留最高置信度
    seen_matches = {}
    confidence_rank = {"high": 2, "medium": 1, "low": 0}
    for c in quality_candidates:
        match_key = c.get("match", "") or c.get("text", "")[:50]
        existing = seen_matches.get(match_key)
        if not existing or confidence_rank.get(c.get("confidence", "low"), 0) > confidence_rank.get(existing.get("confidence", "low"), 0):
            seen_matches[match_key] = c
    quality_candidates = list(seen_matches.values())

    # 从 transcript 获取上下文
    context_msgs = get_recent_turns(transcript_path, n=5) if transcript_path else []
    context_text = " ".join(m.get("content", "") for m in context_msgs)

    # 判断 domain
    domain = "通用"
    if "PRD" in context_text or "产品" in context_text:
        domain = "产品/PRD"
    elif "增长" in context_text or "获客" in context_text or "SEO" in context_text:
        domain = "增长"

    learnings = []
    for c in quality_candidates:
        text = c.get("text", "")
        if not text:
            continue

        learning = {
            "lesson": text,
            "domain": domain,
            "confidence": c.get("confidence", "medium"),
            "source": f"会话自动提取 {datetime.now().strftime('%Y-%m-%d')}",
            "source_type": c.get("source_type", "pattern_match"),
            "keywords": c.get("keywords", []),
            "status": "pending",
            "extracted_at": datetime.now().isoformat(),
        }
        if c.get("evidence"):
            learning["evidence"] = c["evidence"]
        learnings.append(learning)

    return learnings


def save_pending_learnings(new_learnings: list[dict]):
    """追加到 pending-learnings.json（带去重：子串包含则跳过）"""
    existing = load_json(PENDING_LEARNINGS_FILE, [])
    if not isinstance(existing, list):
        existing = []

    existing_texts = [item.get("lesson", "") for item in existing]

    for learning in new_learnings:
        new_text = learning.get("lesson", "")
        if not new_text:
            continue
        # 去重：新文本是已有的子串，或已有是新文本的子串 → 跳过
        is_dup = any(
            new_text in et or et in new_text
            for et in existing_texts
            if et
        )
        if not is_dup:
            existing.append(learning)
            existing_texts.append(new_text)

    save_json(PENDING_LEARNINGS_FILE, existing)


def cleanup_current_work():
    """清理 current-work.json（正常结束时删除）"""
    try:
        if CURRENT_WORK_FILE.exists():
            CURRENT_WORK_FILE.unlink()
    except IOError:
        pass


def trigger_index_sync():
    """后台触发索引增量同步（非阻塞），stderr 写入日志文件"""
    indexer_path = PROJECT_DIR / ".claude" / "memory-server" / "dist" / "indexer.js"
    if not indexer_path.exists():
        return

    try:
        # 确保日志目录存在
        INDEX_SYNC_LOG.parent.mkdir(parents=True, exist_ok=True)

        # 日志文件超过 100 行时瘦身到最后 50 行
        if INDEX_SYNC_LOG.exists():
            try:
                lines = INDEX_SYNC_LOG.read_text(encoding="utf-8").strip().split("\n")
                if len(lines) > 100:
                    INDEX_SYNC_LOG.write_text(
                        "\n".join(lines[-50:]) + "\n", encoding="utf-8"
                    )
            except IOError:
                pass

        env = os.environ.copy()
        env["CLAUDE_PROJECT_DIR"] = str(PROJECT_DIR)
        log_handle = open(INDEX_SYNC_LOG, "a", encoding="utf-8")
        subprocess.Popen(
            ["node", str(indexer_path)],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=log_handle,
            start_new_session=True,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def check_closing_protocol_execution(transcript_path: str, msg_count: int) -> list[str]:
    """检查会话是否执行了收尾协议，返回缺失项列表

    对 msg_count >= 4 的会话，检查 assistant 最后 3 条消息是否包含经验沉淀/总结的标志。
    """
    if msg_count < 4 or not transcript_path:
        return []

    import re
    try:
        recent = get_recent_turns(transcript_path, n=6)
    except Exception:
        return []

    assistant_msgs = [m for m in recent if m.get("role") == "assistant"]
    if not assistant_msgs:
        return []

    last_3 = assistant_msgs[-3:] if len(assistant_msgs) >= 3 else assistant_msgs
    combined = " ".join(m.get("content", "") for m in last_3)

    gaps = []

    # 检查经验沉淀标志
    has_lesson_action = bool(re.search(
        r"(?:已更新|已写入|已追加).*(?:lessons|经验|CLAUDE\.md|writing-style|preferences)",
        combined
    ))
    has_summary = bool(re.search(
        r"(?:本次.*(?:产出|总结|完成)|以上.*(?:就是|完成))",
        combined
    ))

    if not has_lesson_action:
        gaps.append("未检测到经验沉淀动作")
    if not has_summary:
        gaps.append("未检测到收尾总结")

    return gaps


def main():
    try:
        hook_input = read_stdin()

        # 读取当前状态
        state = load_state()

        # 记录会话结束
        session_record = {
            "end_time": datetime.now().isoformat(),
            "reason": hook_input.get("reason", "unknown"),
        }

        if "recent_sessions" not in state:
            state["recent_sessions"] = []
        state["recent_sessions"].append(session_record)

        if len(state["recent_sessions"]) > 20:
            state["recent_sessions"] = state["recent_sessions"][-20:]

        # 生成会话摘要
        transcript_path = hook_input.get("transcript_path", "")
        turns = count_turns(transcript_path) if transcript_path else 0

        summary = generate_session_summary(transcript_path, hook_input)
        if summary:
            save_session_summary(summary)

        # 经验提取（transcript 分析不依赖 on-stop 候选）
        work_data = load_json(CURRENT_WORK_FILE)
        msg_count = work_data.get("message_count", 0)
        if msg_count >= 3:
            learnings = extract_pending_learnings(transcript_path)
            if learnings:
                save_pending_learnings(learnings)

        # 清理 current-work.json
        cleanup_current_work()

        # 收尾协议检查：记录缺失项到 state
        closing_gaps = check_closing_protocol_execution(transcript_path, msg_count)
        if closing_gaps:
            state["last_closing_gaps"] = closing_gaps

        # 保存状态
        save_state(state)

        # 后台触发索引同步
        trigger_index_sync()

        output_result(continue_=True)

    except Exception:
        fail_open()


if __name__ == "__main__":
    main()
