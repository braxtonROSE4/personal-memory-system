#!/usr/bin/env python3
"""
SessionEnd Hook: Session summary + learning extraction + index sync

Trigger: Every Claude Code session end
Functions:
1. Record session end time to state.json
2. Maintain recent session records (max 20)
3. Generate structured session summary MD (write to .claude/memory/sessions/)
4. Extract pending-learnings from on-stop learning_candidates
5. Clean up current-work.json
6. Trigger background index incremental sync
"""
from __future__ import annotations
import sys
import os
import re
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent))

from lib.hook_utils import (
    PROJECT_DIR, SESSIONS_DIR, CURRENT_WORK_FILE, PENDING_LEARNINGS_FILE,
    INDEX_SYNC_LOG,
    read_stdin, output_result, fail_open,
    load_json, save_json, load_state, save_state, get_language,
)
from lib.transcript import (
    parse_transcript, count_turns,
    extract_user_requests, extract_assistant_outputs,
    get_recent_turns,
)
from lib.messages import msg


def transcript_path_to_cc_ref(transcript_path: str) -> str:
    """Convert a transcript file path to cc:// reference format.

    Example:
        /Users/lisikai/.claude/projects/-Users-lisikai-Desktop-----/abc.jsonl
        → cc://-Users-lisikai-Desktop-----/abc.jsonl

    Returns empty string if path is empty or doesn't match expected pattern.
    """
    if not transcript_path:
        return ""
    try:
        p = Path(transcript_path)
        # Expected: .../.claude/projects/<project-dir-name>/<file>
        parts = p.parts
        # Find "projects" in the path
        for i, part in enumerate(parts):
            if part == "projects" and i + 2 < len(parts):
                project_dir = parts[i + 1]
                remaining = "/".join(parts[i + 2:])
                return f"cc://{project_dir}/{remaining}"
        return ""
    except Exception:
        return ""


# Domain detection keywords (bilingual)
DOMAIN_KEYWORDS_ZH = {
    "PRD": {"PRD": 3, "产品设计": 2, "功能设计": 2, "产品": 1},
    "增长": {"增长": 3, "获客": 3, "SEO": 3, "KOL": 3, "留存": 2, "转化": 2},
    "内容": {"写作": 2, "文章": 2, "内容": 1},
}

DOMAIN_KEYWORDS_EN = {
    "Product/PRD": {"PRD": 3, "product design": 2, "feature design": 2, "product": 1},
    "Growth": {"growth": 3, "acquisition": 3, "SEO": 3, "KOL": 3, "retention": 2, "conversion": 2},
    "Content": {"writing": 2, "article": 2, "content": 1},
}


def detect_domain(text: str, lang: str = "en") -> str:
    """Detect domain from conversation content (weighted scoring)."""
    keywords_map = DOMAIN_KEYWORDS_ZH if lang == "zh" else DOMAIN_KEYWORDS_EN
    scores = {}
    text_lower = text.lower()
    for domain, keywords in keywords_map.items():
        score = sum(weight for kw, weight in keywords.items() if kw.lower() in text_lower)
        if score > 0:
            scores[domain] = score
    if not scores:
        return msg("domain_general", lang)
    return max(scores, key=scores.get)


def extract_decisions(transcript_path: str) -> list[str]:
    """Extract key decisions from assistant messages."""
    messages = parse_transcript(transcript_path)
    decisions = []
    # Bilingual decision patterns
    pattern = re.compile(r"(?:决定|确定|选择|采用|decided|chose|selected|adopted)(.{5,80})")

    for m in messages:
        if m["role"] != "assistant":
            continue
        for match in pattern.finditer(m["content"]):
            decision = match.group(0).strip()
            decision = decision.rstrip("。！？，、.!?,")
            if decision and decision not in decisions:
                decisions.append(decision)
                if len(decisions) >= 5:
                    return decisions
    return decisions


def extract_next_steps(transcript_path: str) -> list[str]:
    """Extract TODOs / next steps from recent conversation."""
    recent = get_recent_turns(transcript_path, n=3)
    steps = []
    # Bilingual next-step patterns
    pattern = re.compile(r"(?:下一步|接下来|待办|TODO|还需要|next step|next up|to do)[:：]?\s*(.{5,100})")

    for m in recent:
        for match in pattern.finditer(m.get("content", "")):
            step = match.group(1).strip().rstrip("。！？，、.!?,")
            if step and step not in steps:
                steps.append(step)
                if len(steps) >= 5:
                    return steps
    return steps


def extract_agent_summary(transcript_path: str) -> Optional[dict]:
    """Extract structured summary from agent's ---session-summary--- block.

    Searches the last 5 assistant messages in reverse order for a summary block.
    Field names are always English (machine-parsed protocol).

    Returns: dict with keys {domain, task, decisions, todos} or None.
    """
    if not transcript_path:
        return None

    try:
        recent = get_recent_turns(transcript_path, n=5)
    except Exception:
        return None

    assistant_msgs = [m for m in recent if m.get("role") == "assistant"]
    if not assistant_msgs:
        return None

    # Search in reverse (most recent first)
    for m in reversed(assistant_msgs):
        content = m.get("content", "")
        # Match the summary block
        match = re.search(
            r'---session-summary---\s*\n(.*?)---end-summary---',
            content, re.DOTALL
        )
        if not match:
            continue

        block = match.group(1)
        result = {}

        # Parse field names (English only — template always uses English keys)
        for line in block.split("\n"):
            line = line.strip()
            if not line:
                continue

            m_field = re.match(r'Domain\s*[:：]\s*(.+)', line, re.IGNORECASE)
            if m_field:
                result["domain"] = m_field.group(1).strip()
                continue

            m_field = re.match(r'Task\s*[:：]\s*(.+)', line, re.IGNORECASE)
            if m_field:
                result["task"] = m_field.group(1).strip()
                continue

            m_field = re.match(r'Decisions\s*[:：]\s*(.+)', line, re.IGNORECASE)
            if m_field:
                result["decisions"] = m_field.group(1).strip()
                continue

            m_field = re.match(r'TODOs\s*[:：]\s*(.+)', line, re.IGNORECASE)
            if m_field:
                result["todos"] = m_field.group(1).strip()
                continue

        # Only return if at least one field was populated
        if result:
            return result

    return None


def generate_session_summary(transcript_path: str, hook_input: dict, lang: str = "en") -> Optional[str]:
    """Generate structured session summary MD.

    Dual-path strategy:
    1. Try extract_agent_summary() for high-quality Agent-produced summary
    2. Fall back to regex-based extraction (degraded) if Agent summary not found
    """
    if not transcript_path:
        return None

    turns = count_turns(transcript_path)
    if turns < 1:
        return None

    now = datetime.now()
    work_data = load_json(CURRENT_WORK_FILE)

    # Path 1: Try Agent summary
    agent_summary = extract_agent_summary(transcript_path)
    if agent_summary:
        return _build_summary_from_agent(
            agent_summary, turns, hook_input, work_data,
            transcript_path, now, lang
        )

    # Path 2: Degraded — regex extraction
    return _build_summary_degraded(
        transcript_path, turns, hook_input, work_data, now, lang
    )


def _build_summary_from_agent(
    agent_summary: dict, turns: int, hook_input: dict,
    work_data: dict, transcript_path: str,
    now: datetime, lang: str,
) -> str:
    """Build session summary from Agent-provided structured data."""
    domain = agent_summary.get("domain", msg("domain_general", lang))

    cc_ref = transcript_path_to_cc_ref(transcript_path)
    parts = []
    if cc_ref:
        parts.extend(["---", f"transcript_ref: {cc_ref}", "---", ""])

    parts.extend([
        msg("summary_title", lang, datetime=now.strftime('%Y-%m-%d %H:%M')),
        "",
        msg("summary_date", lang, date=now.strftime('%Y-%m-%d')),
        msg("summary_turns", lang, turns=turns),
        msg("summary_reason", lang, reason=hook_input.get('reason', 'unknown')),
        msg("summary_domain", lang, domain=domain),
        "",
    ])

    # Task
    task = agent_summary.get("task", "")
    parts.append(msg("summary_user_requests", lang))
    parts.append("")
    if task:
        parts.append(f"1. {task}")
    else:
        user_requests = extract_user_requests(transcript_path, max_count=5)
        for i, req in enumerate(user_requests, 1):
            parts.append(f"{i}. {req}")

    # Decisions
    decisions_text = agent_summary.get("decisions", "")
    parts.extend(["", msg("summary_decisions", lang), ""])
    if decisions_text:
        parts.append(f"- {decisions_text}")
    else:
        parts.append(msg("summary_no_decisions", lang))

    # Modified files
    files_changed = work_data.get("files_changed", [])
    parts.extend(["", msg("summary_files", lang), ""])
    if files_changed:
        for f in files_changed[:15]:
            parts.append(f"- {f}")
    else:
        parts.append(msg("summary_no_files", lang))

    # TODOs
    todos_text = agent_summary.get("todos", "")
    parts.extend(["", msg("summary_next_steps", lang), ""])
    if todos_text:
        parts.append(f"- {todos_text}")
    else:
        parts.append(msg("summary_no_next", lang))

    # Suspected learnings + closing checklist (shared with degraded path)
    _append_learnings_and_checklist(parts, work_data, transcript_path, lang)

    parts.append("")
    return "\n".join(parts)


def _build_summary_degraded(
    transcript_path: str, turns: int, hook_input: dict,
    work_data: dict, now: datetime, lang: str,
) -> str:
    """Build session summary via regex extraction (degraded path)."""
    user_requests = extract_user_requests(transcript_path, max_count=5)
    assistant_outputs = extract_assistant_outputs(transcript_path, last_n=3)

    all_text = " ".join(user_requests)
    domain = detect_domain(all_text, lang)

    cc_ref = transcript_path_to_cc_ref(transcript_path)
    parts = []
    if cc_ref:
        parts.extend(["---", f"transcript_ref: {cc_ref}", "---", ""])

    parts.extend([
        msg("summary_degraded_title", lang, datetime=now.strftime('%Y-%m-%d %H:%M')),
        "",
        msg("summary_date", lang, date=now.strftime('%Y-%m-%d')),
        msg("summary_turns", lang, turns=turns),
        msg("summary_reason", lang, reason=hook_input.get('reason', 'unknown')),
        msg("summary_domain", lang, domain=domain),
        "",
        msg("summary_user_requests", lang),
        "",
    ])

    for i, req in enumerate(user_requests, 1):
        parts.append(f"{i}. {req}")

    # Key decisions
    decisions = extract_decisions(transcript_path)
    parts.extend(["", msg("summary_decisions", lang), ""])
    if decisions:
        for d in decisions:
            parts.append(f"- {d}")
    else:
        parts.append(msg("summary_no_decisions", lang))

    # Key outputs
    parts.extend(["", msg("summary_outputs", lang), ""])
    if assistant_outputs:
        for output in assistant_outputs:
            parts.append(f"- {output}")
    else:
        parts.append(msg("summary_no_outputs", lang))

    # Modified files
    files_changed = work_data.get("files_changed", [])
    parts.extend(["", msg("summary_files", lang), ""])
    if files_changed:
        for f in files_changed[:15]:
            parts.append(f"- {f}")
    else:
        parts.append(msg("summary_no_files", lang))

    # Next steps / TODOs
    next_steps = extract_next_steps(transcript_path)
    parts.extend(["", msg("summary_next_steps", lang), ""])
    if next_steps:
        for step in next_steps:
            parts.append(f"- {step}")
    else:
        parts.append(msg("summary_no_next", lang))

    # Suspected learnings + closing checklist
    _append_learnings_and_checklist(parts, work_data, transcript_path, lang)

    parts.append("")
    return "\n".join(parts)


def _append_learnings_and_checklist(
    parts: list, work_data: dict, transcript_path: str, lang: str,
):
    """Append suspected learnings and closing checklist sections (shared by both paths)."""
    # Suspected learnings (always output, dual-source)
    parts.extend(["", msg("summary_learnings", lang), ""])

    # Source 1: on-stop pattern-matched candidates
    candidates = work_data.get("learning_candidates", [])
    parts.append(msg("summary_pattern_match", lang))
    if candidates:
        for c in candidates:
            signal_type = c.get("type", "unknown")
            confidence = c.get("confidence", "?")
            parts.append(f"- [{signal_type}][{confidence}] {c.get('text', '—')}")
    else:
        parts.append(msg("summary_no_patterns", lang))

    # Source 2: transcript structure analysis
    parts.append("")
    parts.append(msg("summary_transcript", lang))
    transcript_candidates = []
    if transcript_path:
        try:
            from lib.transcript_analysis import analyze_transcript_for_lessons
            all_messages = parse_transcript(transcript_path)
            transcript_candidates = analyze_transcript_for_lessons(all_messages, lang)
        except Exception:
            pass

    if transcript_candidates:
        for tc in transcript_candidates:
            parts.append(
                f"- [{tc['type']}][{tc['confidence']}] {tc.get('summary', '—')}"
            )
    else:
        parts.append(msg("summary_no_transcript", lang))

    # Closing checklist
    has_signals = bool(candidates) or bool(transcript_candidates)
    signal_count = len(candidates) + len(transcript_candidates)
    parts.extend(["", msg("summary_checklist", lang), ""])
    parts.append(msg("summary_check_lessons", lang, icon='✅' if has_signals else '❌', count=signal_count))
    files_changed_check = work_data.get("files_changed", [])
    parts.append(msg("summary_check_files", lang, icon='✅' if files_changed_check else '⚪'))
    parts.append(msg("summary_check_closing", lang))


def save_session_summary(summary: str):
    """Save session summary to .claude/memory/sessions/."""
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    filename = f"{now.strftime('%Y%m%d-%H%M')}.md"
    filepath = SESSIONS_DIR / filename

    try:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(summary)
    except IOError:
        pass


def cleanup_old_sessions(keep_recent: int = 30):
    """Remove old session summaries, keeping only the most recent ones.

    Files are sorted by name (YYYYMMDD-HHMM.md format ensures chronological order).
    """
    if not SESSIONS_DIR.exists():
        return

    try:
        md_files = sorted(SESSIONS_DIR.glob("*.md"))
        if len(md_files) <= keep_recent:
            return

        to_delete = md_files[:-keep_recent]
        for f in to_delete:
            try:
                f.unlink()
            except IOError:
                pass
    except Exception:
        pass


def extract_pending_learnings(transcript_path: str, lang: str = "en") -> list[dict]:
    """Extract pending learnings from dual sources (on-stop candidates + transcript analysis)."""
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
            transcript_results = analyze_transcript_for_lessons(all_messages, lang)
            for tc in transcript_results:
                if tc.get("confidence") == "low":
                    continue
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

    # Quality filter: only high/medium confidence
    quality_candidates = [
        c for c in all_candidates
        if c.get("confidence", "low") in ("high", "medium")
    ]

    if not quality_candidates:
        return []

    # Dedup by match text
    seen_matches = {}
    confidence_rank = {"high": 2, "medium": 1, "low": 0}
    for c in quality_candidates:
        match_key = c.get("match", "") or c.get("text", "")[:50]
        existing = seen_matches.get(match_key)
        if not existing or confidence_rank.get(c.get("confidence", "low"), 0) > confidence_rank.get(existing.get("confidence", "low"), 0):
            seen_matches[match_key] = c
    quality_candidates = list(seen_matches.values())

    # Domain detection from context
    context_msgs = get_recent_turns(transcript_path, n=5) if transcript_path else []
    context_text = " ".join(m.get("content", "") for m in context_msgs)

    domain = msg("domain_general", lang)
    if "PRD" in context_text or "产品" in context_text or "product" in context_text.lower():
        domain = msg("domain_prd", lang)
    elif any(kw in context_text.lower() for kw in ["增长", "获客", "SEO", "growth", "acquisition"]):
        domain = msg("domain_growth", lang)

    learnings = []
    for c in quality_candidates:
        text = c.get("text", "")
        if not text:
            continue

        learning = {
            "lesson": text,
            "domain": domain,
            "confidence": c.get("confidence", "medium"),
            "source": msg("learning_source", lang, date=datetime.now().strftime('%Y-%m-%d')),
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
    """Append to pending-learnings.json (with dedup: substring containment → skip)."""
    existing = load_json(PENDING_LEARNINGS_FILE, [])
    if not isinstance(existing, list):
        existing = []

    existing_texts = [item.get("lesson", "") for item in existing]

    for learning in new_learnings:
        new_text = learning.get("lesson", "")
        if not new_text:
            continue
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
    """Clean up current-work.json on normal exit."""
    try:
        if CURRENT_WORK_FILE.exists():
            CURRENT_WORK_FILE.unlink()
    except IOError:
        pass


def trigger_index_sync():
    """Trigger background index incremental sync (non-blocking)."""
    indexer_path = PROJECT_DIR / ".claude" / "memory-server" / "dist" / "indexer.js"
    if not indexer_path.exists():
        return

    try:
        INDEX_SYNC_LOG.parent.mkdir(parents=True, exist_ok=True)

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
    """Check if session executed closing protocol, return missing items."""
    if msg_count < 4 or not transcript_path:
        return []

    import re
    lang = get_language()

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

    has_lesson_action = bool(re.search(
        r"(?:已更新|已写入|已追加|updated|wrote|appended).*(?:lessons|经验|CLAUDE\.md|writing-style|preferences)",
        combined, re.IGNORECASE
    ))
    has_summary = bool(re.search(
        r"(?:本次.*(?:产出|总结|完成)|以上.*(?:就是|完成)|that's (?:everything|all)|summary|wrap(?:ping)? up)",
        combined, re.IGNORECASE
    ))

    if not has_lesson_action:
        gaps.append(msg("closing_no_lessons", lang))
    if not has_summary:
        gaps.append(msg("closing_no_summary", lang))

    return gaps


def main():
    try:
        hook_input = read_stdin()
        lang = get_language()

        state = load_state()

        session_record = {
            "end_time": datetime.now().isoformat(),
            "reason": hook_input.get("reason", "unknown"),
        }

        if "recent_sessions" not in state:
            state["recent_sessions"] = []
        state["recent_sessions"].append(session_record)

        if len(state["recent_sessions"]) > 20:
            state["recent_sessions"] = state["recent_sessions"][-20:]

        transcript_path = hook_input.get("transcript_path", "")
        turns = count_turns(transcript_path) if transcript_path else 0

        summary = generate_session_summary(transcript_path, hook_input, lang)
        if summary:
            save_session_summary(summary)
            cleanup_old_sessions()

        work_data = load_json(CURRENT_WORK_FILE)
        msg_count = work_data.get("message_count", 0)
        if msg_count >= 3:
            learnings = extract_pending_learnings(transcript_path, lang)
            if learnings:
                save_pending_learnings(learnings)

        cleanup_current_work()

        closing_gaps = check_closing_protocol_execution(transcript_path, msg_count)
        if closing_gaps:
            state["last_closing_gaps"] = closing_gaps

        save_state(state)
        trigger_index_sync()

        output_result(continue_=True)

    except Exception:
        fail_open()


if __name__ == "__main__":
    main()
