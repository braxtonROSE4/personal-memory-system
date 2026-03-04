#!/usr/bin/env python3
"""
Transcript structure analysis module — identify learning signals from complete transcripts.

on-stop can only do per-message regex. This module analyzes complete transcripts
at session-end using 5 heuristics:

1. Correction sequences: user corrects → assistant adjusts
2. Framework creation: assistant outputs structured methodology
3. Decision rationale: chose X instead of Y because...
4. Retry patterns: user requests redo multiple times
5. Explicit lesson declarations: assistant declares lessons in middle turns
"""
from __future__ import annotations
import re
from typing import Optional

from lib.hook_utils import get_language
from lib.patterns import load_patterns
from lib.messages import msg as _msg


# Numbered list pattern (language-independent)
NUMBERED_LIST_PATTERN = re.compile(
    r"(?:^|\n)\s*(?:\d+[\.\)、]|[一二三四五六七八九十]+[、.])\s*.{5,}",
)


def _detect_correction_sequences(messages: list[dict], lang: str = "en") -> list[dict]:
    """Detect user correction → assistant adjustment sequences."""
    patterns = load_patterns(lang)
    correction_patterns = patterns.get("correction_sequence", [])

    results = []
    for i, m in enumerate(messages):
        if m["role"] != "user":
            continue

        content = m.get("content", "")
        for pattern in correction_patterns:
            if re.search(pattern, content):
                has_prev_assistant = any(
                    msg["role"] == "assistant" for msg in messages[:i]
                )
                has_next_assistant = any(
                    msg["role"] == "assistant" for msg in messages[i + 1:]
                )
                if has_prev_assistant and has_next_assistant:
                    next_assistant = ""
                    for msg in messages[i + 1:]:
                        if msg["role"] == "assistant":
                            next_assistant = msg.get("content", "")[:100]
                            break
                    results.append({
                        "type": "correction_sequence",
                        "summary": _msg("correction_summary", lang, content=content[:100]),
                        "confidence": "high",
                        "evidence": _msg("correction_summary", lang, content=content[:80])
                            + " → " + next_assistant[:80],
                        "turn_index": i,
                    })
                    break

        if len(results) >= 3:
            break

    return results


def _detect_framework_creation(messages: list[dict], lang: str = "en") -> list[dict]:
    """Detect structured methodology creation in assistant messages."""
    patterns = load_patterns(lang)
    framework_patterns = patterns.get("framework_signal", [])

    results = []
    for i, m in enumerate(messages):
        if m["role"] != "assistant":
            continue

        content = m.get("content", "")
        has_signal = any(
            re.search(p, content) for p in framework_patterns
        )
        if not has_signal:
            continue

        numbered_items = NUMBERED_LIST_PATTERN.findall(content)
        if len(numbered_items) < 3:
            continue

        title = ""
        for p in framework_patterns:
            match = re.search(p, content)
            if match:
                line_start = content.rfind("\n", 0, match.start()) + 1
                line_end = content.find("\n", match.end())
                if line_end == -1:
                    line_end = len(content)
                title = content[line_start:line_end].strip()[:80]
                break

        results.append({
            "type": "framework_creation",
            "summary": _msg("framework_summary", lang, title=title),
            "confidence": "medium",
            "evidence": _msg("framework_evidence", lang, title=title, count=len(numbered_items)),
            "turn_index": i,
        })

        if len(results) >= 2:
            break

    return results


def _detect_decision_rationale(messages: list[dict], lang: str = "en") -> list[dict]:
    """Detect decision rationale: chose X instead of Y because..."""
    patterns = load_patterns(lang)
    decision_patterns = patterns.get("decision_rationale", [])

    results = []
    for i, m in enumerate(messages):
        if m["role"] != "assistant":
            continue

        content = m.get("content", "")
        for pattern in decision_patterns:
            match = re.search(pattern, content)
            if match:
                results.append({
                    "type": "decision_rationale",
                    "summary": _msg("decision_summary", lang, content=match.group()[:80]),
                    "confidence": "low",
                    "evidence": match.group()[:120],
                    "turn_index": i,
                })
                break

        if len(results) >= 2:
            break

    return results


def _detect_retry_patterns(messages: list[dict], lang: str = "en") -> list[dict]:
    """Detect user requesting redo multiple times (>=2)."""
    patterns = load_patterns(lang)
    retry_patterns = patterns.get("retry", [])

    retry_indices = []
    for i, m in enumerate(messages):
        if m["role"] != "user":
            continue

        content = m.get("content", "")
        if any(re.search(p, content) for p in retry_patterns):
            retry_indices.append(i)

    if len(retry_indices) >= 2:
        turns_str = ", ".join(str(i) for i in retry_indices)
        return [{
            "type": "retry_pattern",
            "summary": _msg("retry_summary", lang, count=len(retry_indices)),
            "confidence": "medium",
            "evidence": _msg("retry_evidence", lang, turns=turns_str),
            "turn_index": retry_indices[-1],
        }]

    return []


def _detect_explicit_lessons_in_assistant(messages: list[dict], lang: str = "en") -> list[dict]:
    """Detect lesson declarations in non-final assistant messages.

    on-stop only sees the last assistant message; middle-turn lessons are missed.
    """
    patterns = load_patterns(lang)
    lesson_patterns = patterns.get("explicit_lesson", [])

    results = []

    last_assistant_idx = -1
    for i in range(len(messages) - 1, -1, -1):
        if messages[i]["role"] == "assistant":
            last_assistant_idx = i
            break

    for i, m in enumerate(messages):
        if m["role"] != "assistant":
            continue
        if i == last_assistant_idx:
            continue

        content = m.get("content", "")
        for pattern in lesson_patterns:
            match = re.search(pattern, content)
            if match:
                match_pos = match.start()
                context_start = max(0, content.rfind("\n", 0, match_pos))
                context_end = content.find("\n", match.end())
                if context_end == -1:
                    context_end = min(len(content), match.end() + 100)
                context = content[context_start:context_end].strip()[:150]

                results.append({
                    "type": "explicit_lesson",
                    "summary": _msg("lesson_summary", lang, content=context),
                    "confidence": "high",
                    "evidence": context,
                    "turn_index": i,
                })
                break

        if len(results) >= 3:
            break

    return results


def analyze_transcript_for_lessons(messages: list[dict], lang: Optional[str] = None) -> list[dict]:
    """Analyze complete transcript and return learning signal list.

    Args:
        messages: [{"role": "user"|"assistant", "content": str, ...}]
        lang: Language code. If None, reads from config.

    Returns:
        [{"type": str, "summary": str, "confidence": str, "evidence": str, "turn_index": int}]
    """
    if not messages or len(messages) < 2:
        return []

    if lang is None:
        lang = get_language()

    results = []
    results.extend(_detect_correction_sequences(messages, lang))
    results.extend(_detect_framework_creation(messages, lang))
    results.extend(_detect_decision_rationale(messages, lang))
    results.extend(_detect_retry_patterns(messages, lang))
    results.extend(_detect_explicit_lessons_in_assistant(messages, lang))

    return results
