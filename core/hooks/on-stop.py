#!/usr/bin/env python3
"""
Stop Hook: Work state tracking + learning pattern detection + file change tracking

Trigger: After every AI reply
Functions:
1. Update current-work.json: increment message_count, record updated_at
2. Extract first user message as task_summary (first time only)
3. Six-category pattern detection → append to learning_candidates
4. Track file changes (mtime > session_start) → store in files_changed

Fail-open: Any exception → silent pass
"""
from __future__ import annotations
import sys
import re
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))

from lib.hook_utils import (
    PROJECT_DIR, CURRENT_WORK_FILE,
    read_stdin, output_result, fail_open,
    load_json, save_json, get_language,
    get_config_value, load_state, save_state,
)
from lib.patterns import load_patterns
from lib.messages import msg


# Per-group confidence mapping (language-independent)
GROUP_CONFIDENCE = {
    "correction": "high",
    "insight": "high",
    "error": "high",
    "cognitive_shift": "medium",
    "method_discovery": "medium",
    "anti_pattern": "medium",
    "profile_update": "medium",
}

# Signal type keys used for pattern detection
SIGNAL_TYPES = [
    "correction", "insight", "error",
    "cognitive_shift", "method_discovery", "anti_pattern",
    "profile_update",
]


def detect_learning_signals(text: str, lang: str = "en") -> list[dict]:
    """Detect learning signals in text (6 pattern categories).

    Returns: [{"type": str, "match": str, "confidence": str}]
    """
    if not text:
        return []

    patterns = load_patterns(lang)
    results = []
    for signal_type in SIGNAL_TYPES:
        for pattern in patterns.get(signal_type, []):
            m = re.search(pattern, text)
            if m:
                results.append({
                    "type": signal_type,
                    "match": m.group(),
                    "confidence": GROUP_CONFIDENCE.get(signal_type, "medium"),
                })
                break  # one hit per category

    return results


def extract_context_sentences(text: str, match_str: str, lang: str = "en", window: int = 1) -> str:
    """Extract matched sentence + surrounding context."""
    # Use language-appropriate sentence splitters
    if lang == "zh":
        sentences = re.split(r'[。！？\n]', text)
    else:
        sentences = re.split(r'[.!?\n]', text)
    sentences = [s.strip() for s in sentences if s.strip()]

    for i, sent in enumerate(sentences):
        if match_str in sent:
            start = max(0, i - window)
            end = min(len(sentences), i + window + 1)
            return " | ".join(sentences[start:end])[:300]

    return match_str[:200]


def track_file_changes(work: dict):
    """Track files modified during session (mtime > session_start)."""
    session_start = work.get("created_at", "")
    if not session_start:
        return

    try:
        start_dt = datetime.fromisoformat(session_start)
    except ValueError:
        return

    changed = []
    scan_dirs = [
        PROJECT_DIR / "_me",
        PROJECT_DIR / "Product",
        PROJECT_DIR / "Growth",
    ]

    for scan_dir in scan_dirs:
        if not scan_dir.exists():
            continue
        for file_path in scan_dir.rglob("*"):
            if file_path.is_dir() or file_path.name.startswith("."):
                continue
            try:
                mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
                if mtime > start_dt:
                    rel = str(file_path.relative_to(PROJECT_DIR))
                    changed.append(rel)
            except (OSError, ValueError):
                continue

    if changed:
        work["files_changed"] = list(set(changed))[:20]


def main():
    try:
        hook_input = read_stdin()
        lang = get_language()

        assistant_message = hook_input.get("message", "")
        transcript_path = hook_input.get("transcript_path", "")

        # Load or create current-work.json
        work = load_json(CURRENT_WORK_FILE, {
            "message_count": 0,
            "created_at": datetime.now().isoformat(),
            "learning_candidates": [],
            "last_review_round": 0,
            "review_findings_count": 0,
        })

        work["message_count"] = work.get("message_count", 0) + 1
        work["updated_at"] = datetime.now().isoformat()

        # First-time task_summary extraction
        if not work.get("task_summary") and transcript_path:
            try:
                from lib.transcript import extract_user_requests
                requests = extract_user_requests(transcript_path, max_count=1)
                if requests:
                    work["task_summary"] = requests[0]
            except Exception:
                pass

        # Detect learning patterns (dual-source: assistant + user)
        candidates_to_add = []

        # 1. Assistant message signals
        if assistant_message:
            signals = detect_learning_signals(assistant_message, lang)
            for signal in signals:
                context = extract_context_sentences(
                    assistant_message, signal["match"], lang
                )
                candidates_to_add.append({
                    "type": signal["type"],
                    "match": signal["match"],
                    "text": context,
                    "source": "assistant",
                    "confidence": signal.get("confidence", "medium"),
                    "detected_at": datetime.now().isoformat(),
                })

        # 2. User message correction signals (high confidence)
        if transcript_path:
            try:
                from lib.transcript import get_recent_turns
                recent = get_recent_turns(transcript_path, n=1)
                user_msgs = [m for m in recent if m["role"] == "user"]
                if user_msgs:
                    user_signals = detect_learning_signals(user_msgs[-1]["content"], lang)
                    for signal in user_signals:
                        context = extract_context_sentences(
                            user_msgs[-1]["content"], signal["match"], lang
                        )
                        candidates_to_add.append({
                            "type": signal["type"],
                            "match": signal["match"],
                            "text": context,
                            "source": "user",
                            "confidence": "high",
                            "detected_at": datetime.now().isoformat(),
                        })
            except Exception:
                pass

        if candidates_to_add:
            work.setdefault("learning_candidates", []).extend(candidates_to_add)

        track_file_changes(work)
        save_json(CURRENT_WORK_FILE, work)

        # Periodic protocol reminders + heartbeat review + completion detection
        msg_count = work.get("message_count", 0)
        last_review = work.get("last_review_round", 0)
        reminders = []

        REVIEW_INTERVAL = 7
        PROTOCOL3_THRESHOLD = get_config_value("system.closing_warning_round", 15)

        # Heartbeat review
        heartbeat_triggered = False
        rounds_since_review = msg_count - last_review
        if msg_count >= 4 and rounds_since_review >= REVIEW_INTERVAL:
            missed_rounds = msg_count - last_review
            if missed_rounds >= 2 * REVIEW_INTERVAL:
                # Escalated: multiple cycles missed
                reminders.append(
                    msg("heartbeat_escalated_title", lang, round=msg_count) + "\n\n"
                    + msg("heartbeat_escalated_body", lang)
                    + msg("heartbeat_items", lang)
                    + msg("heartbeat_execution", lang)
                )
            else:
                reminders.append(
                    msg("heartbeat_title", lang, round=msg_count) + "\n\n"
                    + msg("heartbeat_standard_body", lang)
                    + msg("heartbeat_items", lang)
                    + msg("heartbeat_execution", lang)
                )
            heartbeat_triggered = True

            # Track heartbeat fires
            state = load_state()
            state["heartbeat_fires"] = state.get("heartbeat_fires", 0) + 1
            save_state(state)

        # Track lessons_writes when _me/lessons.md is modified
        files_changed = work.get("files_changed", [])
        lessons_rel = "_me/lessons.md"
        if lessons_rel in files_changed:
            state = load_state()
            state["lessons_writes"] = state.get("lessons_writes", 0) + 1
            save_state(state)

        # Protocol 3: threshold round
        if msg_count == PROTOCOL3_THRESHOLD:
            protocol3_msg = msg("protocol3_warning", lang, threshold=PROTOCOL3_THRESHOLD)
            protocol3_msg += msg("session_summary_template", lang)
            reminders.append(protocol3_msg)

        # Task completion signal detection
        patterns = load_patterns(lang)
        completion_patterns = patterns.get("completion", [])
        if msg_count >= 4 and assistant_message:
            for pattern in completion_patterns:
                if re.search(pattern, assistant_message):
                    completion_reminder = msg("completion_signal", lang)
                    if not heartbeat_triggered:
                        completion_reminder += msg("completion_review", lang)
                    completion_reminder += msg("session_summary_template", lang)
                    reminders.append(completion_reminder)
                    break

        system_message = "\n".join(reminders) if reminders else ""
        output_result(continue_=True, system_message=system_message)

    except Exception:
        fail_open()


if __name__ == "__main__":
    main()
