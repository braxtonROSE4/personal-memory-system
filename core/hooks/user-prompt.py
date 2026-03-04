#!/usr/bin/env python3
"""
UserPromptSubmit Hook: Format drift prevention + explicit rating capture

Trigger: Every user message submission
Functions:
A. Read response-format.md, re-inject format rules via systemMessage (prevent drift in long conversations)
B. Detect ratings in user messages, log to ratings.jsonl
C. Low score alert: score < 6 → reflection reminder in systemMessage

Fail-open: Any exception → silent pass, output {"continue": true}
"""
from __future__ import annotations
import sys
import os
import re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from lib.hook_utils import (
    PROJECT_DIR, ME_DIR, RATINGS_FILE,
    read_stdin, output_result, fail_open,
    append_jsonl, read_text, parse_lessons, get_language,
    get_config_value,
)
from lib.rating_capture import detect_rating, detect_implicit_sentiment
from lib.messages import msg


def load_format_rules(lang: str = "en") -> str:
    """Load response-format.md core rules + writing-style.md drift prevention summary."""
    format_file = ME_DIR / "response-format.md"
    content = read_text(format_file)

    parts = []

    # 1. Format rules from response-format.md
    if content:
        lines = content.split("\n")
        rules = []
        for line in lines:
            if line.startswith("- **") or line.startswith("- 简洁") or line.startswith("- Concise"):
                rules.append(line)
        if rules:
            parts.append(
                msg("format_reminder_prefix", lang)
                + " | ".join(r.lstrip("- ").strip() for r in rules[:5])
            )

    # 2. Drift prevention from writing-style.md banned expressions
    style_file = ME_DIR / "writing-style.md"
    style_content = read_text(style_file)
    if style_content:
        drift_reminder = _extract_drift_reminder(style_content, lang)
        if drift_reminder:
            parts.append(drift_reminder)

    return "\n".join(parts) if parts else ""


def _extract_drift_reminder(style_content: str, lang: str = "en") -> str:
    """Extract one-line drift prevention reminder from banned expressions."""
    lines = style_content.split("\n")
    in_section = False

    ban_keywords = []
    # Try both section names
    for line in lines:
        if re.match(r"^#{2,4}\s+", line) and ("避免的表达" in line or "Avoid" in line):
            in_section = True
            continue
        if in_section:
            if re.match(r"^#{2,3}\s+", line) and "避免" not in line and "Avoid" not in line:
                break
            if line.startswith("- **"):
                m = re.match(r"- \*\*(.+?)\*\*", line)
                if m:
                    ban_keywords.append(m.group(1))

    if not ban_keywords:
        return ""

    if lang == "zh":
        # Chinese priority keywords
        priority_keywords = []
        for kw in ban_keywords:
            if "AI" in kw or "高频" in kw:
                priority_keywords.append("AI 高频词（此外/至关重要）")
            elif "破折号" in kw:
                priority_keywords.append("破折号连接句子")
            elif "三段" in kw:
                priority_keywords.append("三段式")
            elif "铺垫" in kw or "寒暄" in kw:
                priority_keywords.append("铺垫寒暄")
            elif "承接" in kw:
                priority_keywords.append("空洞承接语")
    else:
        # English priority keywords
        priority_keywords = []
        for kw in ban_keywords:
            if "AI" in kw or "frequent" in kw.lower() or "高频" in kw:
                priority_keywords.append("AI filler words (furthermore/crucial)")
            elif "dash" in kw.lower() or "破折号" in kw:
                priority_keywords.append("em-dash sentences")
            elif "three" in kw.lower() or "三段" in kw:
                priority_keywords.append("three-part structure")
            elif "preamble" in kw.lower() or "铺垫" in kw or "寒暄" in kw:
                priority_keywords.append("preamble/pleasantries")
            elif "filler" in kw.lower() or "承接" in kw:
                priority_keywords.append("empty transitions")

    # Dedup preserving order
    seen = set()
    unique = []
    for kw in priority_keywords:
        if kw not in seen:
            seen.add(kw)
            unique.append(kw)

    if not unique:
        unique = ban_keywords[:5]

    return (
        msg("style_reminder_prefix", lang)
        + " | ".join(unique[:5])
        + msg("style_reminder_suffix", lang)
    )


def _keyword_matches(kw: str, text: str) -> bool:
    """Context-aware matching: word boundaries for English, punctuation boundaries for short CJK."""
    if not kw or kw not in text:
        return False
    if kw.isascii():
        for m in re.finditer(re.escape(kw), text, re.IGNORECASE):
            before_ok = m.start() == 0 or not text[m.start() - 1].isascii() or not text[m.start() - 1].isalnum()
            after_ok = m.end() >= len(text) or not text[m.end()].isascii() or not text[m.end()].isalnum()
            if before_ok and after_ok:
                return True
        return False
    if len(kw) <= 2:
        pattern = rf'(?:^|[\s，。！？、；：\u201c\u201d\u2018\u2019（）\[\]【】]){re.escape(kw)}(?:[\s，。！？、；：\u201c\u201d\u2018\u2019（）\[\]【】]|$)'
        return bool(re.search(pattern, text))
    return kw in text


def inject_relevant_lessons(user_message: str, lang: str = "en") -> str:
    """Match user message keywords to lessons and return injection text."""
    if not user_message:
        return ""

    entries = parse_lessons(PROJECT_DIR)
    if not entries:
        return ""

    msg_lower = user_message.lower()
    matched = []
    for entry in entries:
        if not entry["keywords"]:
            continue
        if any(_keyword_matches(kw, msg_lower) for kw in entry["keywords"]):
            matched.append(entry)

    if not matched:
        return ""

    lines = [msg("relevant_lessons_header", lang)]
    for entry in matched:
        lines.append(f"- {entry['code']}: {entry['lesson']}")
    return "\n".join(lines)


def main():
    try:
        hook_input = read_stdin()
        user_message = hook_input.get("user_message", "")
        lang = get_language()

        parts = []

        # A. Format drift prevention
        format_reminder = load_format_rules(lang)
        if format_reminder:
            parts.append(format_reminder)

        # B. Explicit rating detection
        if user_message:
            rating = detect_rating(user_message, lang)
            if rating:
                append_jsonl(RATINGS_FILE, {
                    "type": "explicit",
                    "score": rating["score"],
                    "raw_match": rating["raw_match"],
                })

                # C. Low score alert
                if rating["score"] < 6:
                    parts.append(
                        msg("rating_warning", lang,
                            score=rating['score'],
                            raw_match=rating['raw_match'])
                    )

        # B2. Implicit sentiment detection
        if user_message:
            sentiment = detect_implicit_sentiment(user_message, lang)
            if sentiment:
                append_jsonl(RATINGS_FILE, {
                    "type": "implicit",
                    "sentiment": sentiment["sentiment"],
                    "raw_match": sentiment["raw_match"],
                })

                if sentiment["sentiment"] == "frustration":
                    parts.append(
                        msg("frustration_warning", lang,
                            raw_match=sentiment['raw_match'])
                    )

        # D. On-demand lesson injection (opt-in via config)
        inject_enabled = get_config_value("system.lesson_injection_enabled", False)
        if inject_enabled and user_message:
            lessons_block = inject_relevant_lessons(user_message, lang)
            if lessons_block:
                parts.append(lessons_block)

        system_message = "\n".join(parts) if parts else ""
        output_result(continue_=True, system_message=system_message)

    except Exception:
        fail_open()


if __name__ == "__main__":
    main()
