#!/usr/bin/env python3
"""
Language-aware pattern loading for learning signal detection.

Usage:
    from lib.patterns import load_patterns
    patterns = load_patterns("en")  # or "zh"
    for pattern in patterns["correction"]:
        ...
"""


def load_patterns(lang: str = "en") -> dict:
    """Load regex patterns for the specified language.

    Args:
        lang: Language code ("en" or "zh"). Defaults to "en".

    Returns:
        Dictionary with pattern lists keyed by signal type.
    """
    if lang == "zh":
        from . import zh as mod
    else:
        from . import en as mod

    return {
        # on-stop signal detection (6 types)
        "correction": mod.CORRECTION_PATTERNS,
        "insight": mod.INSIGHT_PATTERNS,
        "error": mod.ERROR_PATTERNS,
        "cognitive_shift": mod.COGNITIVE_SHIFT_PATTERNS,
        "method_discovery": mod.METHOD_DISCOVERY_PATTERNS,
        "anti_pattern": mod.ANTI_PATTERN_PATTERNS,
        "completion": mod.COMPLETION_SIGNALS,
        # transcript analysis
        "correction_sequence": mod.CORRECTION_SEQUENCE_PATTERNS,
        "framework_signal": mod.FRAMEWORK_SIGNAL_PATTERNS,
        "decision_rationale": mod.DECISION_RATIONALE_PATTERNS,
        "retry": mod.RETRY_PATTERNS,
        "explicit_lesson": mod.EXPLICIT_LESSON_PATTERNS,
        # rating capture
        "score": mod.SCORE_PATTERNS,
        "score_exclude_after": mod.SCORE_EXCLUDE_AFTER,
        "frustration": mod.FRUSTRATION_SIGNALS,
        "satisfaction": mod.SATISFACTION_SIGNALS,
        "profile_update": mod.PROFILE_UPDATE_PATTERNS,
    }
