#!/usr/bin/env python3
"""
Explicit rating capture module.

Detects explicit ratings in user messages (e.g., "8/10", "give it a 7"),
while excluding false positives (e.g., "v8", "#8", dates).
Also detects implicit sentiment signals (frustration/satisfaction).
"""
import re
from typing import Optional

from lib.hook_utils import get_language
from lib.patterns import load_patterns


# Exclude prefixes (language-independent, shared across en/zh)
EXCLUDE_BEFORE = [
    r"\d{4}[-/]",   # Date: 2025-02
    r"[vV]",         # Version: v8
    r"[#]",          # Sequence: #8
    r"第",           # Ordinal (zh): 第8
]


def detect_rating(text: str, lang: Optional[str] = None) -> Optional[dict]:
    """
    Detect explicit rating in text.

    Returns:
        Match found: {"score": int, "raw_match": str}
        No match: None
    """
    if not text or len(text) > 500:
        pass

    if lang is None:
        lang = get_language()

    patterns = load_patterns(lang)
    score_patterns = patterns.get("score", [])
    exclude_after = patterns.get("score_exclude_after", [])

    for pattern in score_patterns:
        match = re.search(pattern, text)
        if match:
            # Find first capturing group with a value
            score_str = None
            for g in match.groups():
                if g is not None:
                    score_str = g
                    break
            if score_str is None:
                continue

            score = int(score_str)
            if score < 1 or score > 10:
                continue

            raw_match = match.group(0)

            # Context check
            start = max(0, match.start() - 5)
            end = min(len(text), match.end() + 3)
            context = text[start:end]

            if _is_false_positive(context, match, text, exclude_after):
                continue

            return {"score": score, "raw_match": raw_match}

    return None


def _is_false_positive(context: str, match, full_text: str, exclude_after: list) -> bool:
    """Check if the match is a false positive."""
    # Check prefix exclusions
    before_start = max(0, match.start() - 5)
    before_text = full_text[before_start:match.start()]

    for pattern in EXCLUDE_BEFORE:
        if re.search(pattern + r"\s*$", before_text):
            return True

    # Check suffix exclusions (language-specific)
    after_end = min(len(full_text), match.end() + 3)
    after_text = full_text[match.end():after_end].lstrip()

    for pattern in exclude_after:
        if re.match(pattern, after_text):
            return True

    return False


def detect_implicit_sentiment(text: str, lang: Optional[str] = None) -> Optional[dict]:
    """
    Detect implicit sentiment signals in user messages.

    Returns:
        Match found: {"sentiment": "frustration"|"satisfaction", "raw_match": str}
        No match: None
    """
    if not text or len(text) > 500:
        return None

    if lang is None:
        lang = get_language()

    patterns = load_patterns(lang)

    # Check frustration first (higher priority)
    for pattern in patterns.get("frustration", []):
        match = re.search(pattern, text)
        if match:
            return {"sentiment": "frustration", "raw_match": match.group()}

    # Then check satisfaction
    for pattern in patterns.get("satisfaction", []):
        match = re.search(pattern, text)
        if match:
            return {"sentiment": "satisfaction", "raw_match": match.group()}

    return None
