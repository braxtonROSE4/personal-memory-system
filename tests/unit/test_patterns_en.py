#!/usr/bin/env python3
"""
Unit tests for core/hooks/lib/patterns/en.py

Tests English regex patterns for all signal types: on-stop learning signals,
transcript analysis patterns, and rating capture patterns.
"""
import pytest
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))

from lib.patterns import load_patterns
from lib.patterns import en


# Load all English patterns via the standard loader
EN_PATTERNS = load_patterns("en")


# ── on-stop signal detection patterns ────────────────────────────────


class TestEnglishCorrectionPatterns:
    """Test en.CORRECTION_PATTERNS against realistic English text."""

    def _match_any(self, text: str) -> bool:
        return any(re.search(p, text) for p in en.CORRECTION_PATTERNS)

    def test_youre_wrong(self):
        assert self._match_any("you're wrong about this")

    def test_thats_not_how(self):
        assert self._match_any("that's not how it works")

    def test_correct_way_is(self):
        assert self._match_any("the correct way is to validate first")

    def test_thats_incorrect(self):
        assert self._match_any("that's incorrect")

    def test_you_got_it_wrong(self):
        assert self._match_any("you got it wrong, the API returns JSON")

    def test_should_be_instead_of(self):
        assert self._match_any("it should be POST instead of GET")

    def test_let_me_correct(self):
        assert self._match_any("let me correct that assumption")

    def test_you_missed(self):
        assert self._match_any("you missed the edge case")

    def test_you_overlooked(self):
        assert self._match_any("you overlooked the error handling")

    def test_wrong_period(self):
        assert self._match_any("wrong.")

    def test_no_signal_in_normal_text(self):
        assert not self._match_any("can you help me write a function")

    def test_no_signal_in_praise(self):
        assert not self._match_any("great job, that looks good")


class TestEnglishInsightPatterns:
    """Test en.INSIGHT_PATTERNS against realistic English text."""

    def _match_any(self, text: str) -> bool:
        return any(re.search(p, text) for p in en.INSIGHT_PATTERNS)

    def test_lesson_here_is(self):
        assert self._match_any("the lesson here is: always check first")

    def test_from_now_on_always(self):
        assert self._match_any("from now on, always validate before deploying")

    def test_hit_a_gotcha(self):
        assert self._match_any("hit a gotcha with the API")

    def test_next_time_remember(self):
        assert self._match_any("next time, remember to check the config")

    def test_key_finding_is(self):
        assert self._match_any("key finding is that caching matters")

    def test_didnt_realize_before(self):
        assert self._match_any("didn't realize that before")

    def test_from_now_on_avoid(self):
        assert self._match_any("from now on, don't skip the tests")

    def test_in_retrospect(self):
        assert self._match_any("in retrospect, we should have tested earlier")

    def test_no_signal_in_normal_text(self):
        assert not self._match_any("please write unit tests for this module")


class TestEnglishErrorPatterns:
    """Test en.ERROR_PATTERNS against realistic English text."""

    def _match_any(self, text: str) -> bool:
        return any(re.search(p, text) for p in en.ERROR_PATTERNS)

    def test_i_got_it_wrong(self):
        assert self._match_any("I got it wrong")

    def test_i_shouldnt_have(self):
        assert self._match_any("I shouldn't have done that")

    def test_initial_approach_wrong(self):
        assert self._match_any("my initial approach was wrong")

    def test_earlier_thinking_flawed(self):
        assert self._match_any("my earlier thinking was flawed")

    def test_went_down_wrong_path(self):
        assert self._match_any("went down the wrong path on this one")

    def test_wasted_time_on(self):
        assert self._match_any("wasted time on the wrong implementation")

    def test_no_signal_in_normal_text(self):
        assert not self._match_any("let me try a different approach")


class TestEnglishCognitiveShiftPatterns:
    """Test en.COGNITIVE_SHIFT_PATTERNS against realistic English text."""

    def _match_any(self, text: str) -> bool:
        return any(re.search(p, text) for p in en.COGNITIVE_SHIFT_PATTERNS)

    def test_thought_x_but_actually_y(self):
        assert self._match_any("I thought it was a frontend issue but actually it's a backend bug")

    def test_understanding_changed(self):
        assert self._match_any("my understanding has changed")

    def test_perspective_shifted(self):
        assert self._match_any("my perspective has shifted after reading the docs")

    def test_this_changes_understanding(self):
        assert self._match_any("this changes my understanding of the architecture")

    def test_fundamental_misunderstanding(self):
        assert self._match_any("fundamental misunderstanding of how async works")

    def test_assumed_but_turns_out(self):
        assert self._match_any("I assumed the API was synchronous but it turns out it's not")

    def test_no_signal_in_normal_text(self):
        assert not self._match_any("I think we should use React for the frontend")


class TestEnglishMethodPatterns:
    """Test en.METHOD_DISCOVERY_PATTERNS against realistic English text."""

    def _match_any(self, text: str) -> bool:
        return any(re.search(p, text) for p in en.METHOD_DISCOVERY_PATTERNS)

    def test_correct_way_is(self):
        assert self._match_any("the correct way is to start with the data model")

    def test_approach_works_well(self):
        assert self._match_any("this approach works really well")

    def test_method_is_effective(self):
        assert self._match_any("this method is effective for large datasets")

    def test_from_now_on_first(self):
        assert self._match_any("from now on, always read the file first")

    def test_remember_before_then(self):
        assert self._match_any("remember: always backup the database before migrating, then verify")

    def test_no_signal_in_normal_text(self):
        assert not self._match_any("could you explain how this works")


class TestEnglishAntiPatternPatterns:
    """Test en.ANTI_PATTERN_PATTERNS against realistic English text."""

    def _match_any(self, text: str) -> bool:
        return any(re.search(p, text) for p in en.ANTI_PATTERN_PATTERNS)

    def test_dont_just_start(self):
        assert self._match_any("don't just start coding")

    def test_never_jump_into(self):
        assert self._match_any("never jump into implementation")

    def test_avoid_skip(self):
        assert self._match_any("avoid skipping the planning phase")

    def test_anti_pattern_keyword(self):
        assert self._match_any("this is a classic anti-pattern")

    def test_common_mistake(self):
        assert self._match_any("common mistake is to deploy without testing")

    def test_absolutely_never(self):
        assert self._match_any("absolutely never push to main directly")

    def test_no_signal_in_normal_text(self):
        assert not self._match_any("let's start building the feature")


class TestEnglishCompletionSignals:
    """Test en.COMPLETION_SIGNALS against realistic English text."""

    def _match_any(self, text: str) -> bool:
        return any(re.search(p, text) for p in en.COMPLETION_SIGNALS)

    def test_thats_everything(self):
        assert self._match_any("that's everything")

    def test_anything_else(self):
        assert self._match_any("anything else?")

    def test_all_done(self):
        assert self._match_any("all done")

    def test_wrapping_up(self):
        assert self._match_any("wrapping up for today")

    def test_that_should_cover(self):
        assert self._match_any("that should cover everything")

    def test_were_all_set(self):
        assert self._match_any("we're all set")

    def test_if_theres_nothing_else(self):
        assert self._match_any("if there's nothing else")

    def test_no_signal_in_normal_text(self):
        assert not self._match_any("let's move on to the next task")


# ── transcript_analysis.py patterns ──────────────────────────────────


class TestEnglishTranscriptPatterns:
    """Test English transcript analysis patterns."""

    def test_correction_sequence_thats_not_what(self):
        patterns = EN_PATTERNS["correction_sequence"]
        assert any(re.search(p, "that's not what I meant") for p in patterns)

    def test_correction_sequence_misunderstood(self):
        patterns = EN_PATTERNS["correction_sequence"]
        assert any(re.search(p, "you misunderstood my request") for p in patterns)

    def test_correction_sequence_i_didnt_ask(self):
        patterns = EN_PATTERNS["correction_sequence"]
        assert any(re.search(p, "I didn't ask you to do that") for p in patterns)

    def test_correction_sequence_start_over(self):
        patterns = EN_PATTERNS["correction_sequence"]
        assert any(re.search(p, "start over please") for p in patterns)

    def test_correction_sequence_youre_wrong(self):
        patterns = EN_PATTERNS["correction_sequence"]
        assert any(re.search(p, "you're wrong about this") for p in patterns)

    def test_correction_sequence_nope(self):
        patterns = EN_PATTERNS["correction_sequence"]
        assert any(re.search(p, "nope, that's off.") for p in patterns)

    def test_framework_signal_principles(self):
        patterns = EN_PATTERNS["framework_signal"]
        assert any(re.search(p, "principles:") for p in patterns)

    def test_framework_signal_methodology(self):
        patterns = EN_PATTERNS["framework_signal"]
        assert any(re.search(p, "methodology:") for p in patterns)

    def test_framework_signal_first_point(self):
        patterns = EN_PATTERNS["framework_signal"]
        assert any(re.search(p, "first important point is to plan ahead") for p in patterns)

    def test_framework_signal_step_1(self):
        patterns = EN_PATTERNS["framework_signal"]
        assert any(re.search(p, "step 1: gather requirements") for p in patterns)

    def test_decision_rationale_chose_because(self):
        patterns = EN_PATTERNS["decision_rationale"]
        assert any(re.search(p, "chose PostgreSQL instead of MongoDB because of ACID compliance") for p in patterns)

    def test_retry_redo(self):
        patterns = EN_PATTERNS["retry"]
        assert any(re.search(p, "redo this section") for p in patterns)

    def test_retry_try_again(self):
        patterns = EN_PATTERNS["retry"]
        assert any(re.search(p, "let's try again") for p in patterns)

    def test_retry_doesnt_work(self):
        patterns = EN_PATTERNS["retry"]
        assert any(re.search(p, "that doesn't work") for p in patterns)

    def test_retry_different_approach(self):
        patterns = EN_PATTERNS["retry"]
        assert any(re.search(p, "different approach maybe") for p in patterns)

    def test_explicit_lesson_is(self):
        patterns = EN_PATTERNS["explicit_lesson"]
        assert any(re.search(p, "the lesson here is: always test edge cases") for p in patterns)

    def test_explicit_lesson_from_now_on(self):
        patterns = EN_PATTERNS["explicit_lesson"]
        assert any(re.search(p, "from now on, make sure to validate inputs") for p in patterns)

    def test_explicit_lesson_gotcha(self):
        patterns = EN_PATTERNS["explicit_lesson"]
        assert any(re.search(p, "hit a gotcha with the deployment") for p in patterns)

    def test_no_false_positive_in_normal_text(self):
        """Normal conversation should not match correction_sequence patterns."""
        patterns = EN_PATTERNS["correction_sequence"]
        assert not any(re.search(p, "could you help me with this task") for p in patterns)


# ── rating_capture.py patterns ───────────────────────────────────────


class TestEnglishRatingPatterns:
    """Test en.SCORE_PATTERNS for explicit rating detection."""

    def _extract_score(self, text):
        """Extract score from text using English score patterns, returning the score or None."""
        for pattern in en.SCORE_PATTERNS:
            match = re.search(pattern, text)
            if match:
                for g in match.groups():
                    if g is not None:
                        score = int(g)
                        if 1 <= score <= 10:
                            return score
        return None

    def test_slash_10(self):
        """7/10 should match with score=7"""
        assert self._extract_score("7/10") == 7

    def test_give_it_a_8(self):
        """'I'd give it a 8' should match with score=8"""
        assert self._extract_score("I'd give it a 8") == 8

    def test_score_colon_9(self):
        """'score: 9' should match with score=9"""
        assert self._extract_score("score: 9") == 9

    def test_rating_5(self):
        """'rating: 5' should match with score=5"""
        assert self._extract_score("rating: 5") == 5

    def test_8_out_of_10(self):
        """'8 out of 10' should match with score=8"""
        assert self._extract_score("8 out of 10") == 8

    def test_id_say_6(self):
        """'I'd say 6' should match with score=6"""
        assert self._extract_score("I'd say 6") == 6

    def test_rate_it_7(self):
        """'rate it 7' should match with score=7"""
        assert self._extract_score("rate it 7") == 7

    def test_3_points(self):
        """'3 points' should match with score=3"""
        assert self._extract_score("3 points") == 3

    def test_exclude_version_v8(self):
        """'v8' should NOT match (version prefix excluded by SCORE_PATTERNS negative lookbehind)"""
        # v8 should not produce a score from the /10 pattern due to negative lookbehind
        # but let's check full false-positive detection via patterns only
        for pattern in en.SCORE_PATTERNS:
            match = re.search(pattern, "v8")
            if match:
                # If it matches, the lookbehind should prevent it
                pytest.fail(f"v8 should not match pattern: {pattern}")

    def test_exclude_hash_8(self):
        """'#8' should NOT match (hash prefix excluded by negative lookbehind)"""
        for pattern in en.SCORE_PATTERNS:
            match = re.search(pattern, "#8")
            if match:
                pytest.fail(f"#8 should not match pattern: {pattern}")

    def test_score_out_of_range(self):
        """Score > 10 should not be captured"""
        assert self._extract_score("15/10") is None

    def test_zero_not_valid(self):
        """0/10 should not be captured (range is 1-10)"""
        assert self._extract_score("0/10") is None

    def test_exclude_after_am(self):
        """'8am' should be excluded by SCORE_EXCLUDE_AFTER"""
        # This tests the pattern list, not the full detect_rating logic
        after_text = "am"
        assert any(re.match(p, after_text) for p in en.SCORE_EXCLUDE_AFTER)

    def test_exclude_after_pm(self):
        """'pm' should be excluded"""
        after_text = "pm"
        assert any(re.match(p, after_text) for p in en.SCORE_EXCLUDE_AFTER)

    def test_exclude_after_th(self):
        """'th' (ordinal) should be excluded"""
        after_text = "th"
        assert any(re.match(p, after_text) for p in en.SCORE_EXCLUDE_AFTER)

    def test_exclude_after_percent(self):
        """'%' should be excluded"""
        after_text = "%"
        assert any(re.match(p, after_text) for p in en.SCORE_EXCLUDE_AFTER)

    def test_exclude_after_px(self):
        """'px' (pixels) should be excluded"""
        after_text = "px"
        assert any(re.match(p, after_text) for p in en.SCORE_EXCLUDE_AFTER)


class TestEnglishSentimentPatterns:
    """Test en.FRUSTRATION_SIGNALS and en.SATISFACTION_SIGNALS."""

    def _match_frustration(self, text: str) -> bool:
        return any(re.search(p, text) for p in en.FRUSTRATION_SIGNALS)

    def _match_satisfaction(self, text: str) -> bool:
        return any(re.search(p, text) for p in en.SATISFACTION_SIGNALS)

    def test_frustration_didnt_read(self):
        assert self._match_frustration("you didn't read my message")

    def test_frustration_start_over(self):
        assert self._match_frustration("start over")

    def test_frustration_again_wrong(self):
        assert self._match_frustration("again wrong, please check")

    def test_frustration_didnt_understand(self):
        assert self._match_frustration("you don't get it")

    def test_frustration_thats_completely_wrong(self):
        assert self._match_frustration("this is completely wrong")

    def test_frustration_not_what_i_asked(self):
        assert self._match_frustration("that's not what I asked")

    def test_satisfaction_perfect(self):
        assert self._match_satisfaction("perfect, exactly what I wanted")

    def test_satisfaction_awesome(self):
        assert self._match_satisfaction("awesome work")

    def test_satisfaction_exactly_right(self):
        assert self._match_satisfaction("exactly right")

    def test_satisfaction_great_job(self):
        assert self._match_satisfaction("great job on this")

    def test_satisfaction_nailed_it(self):
        assert self._match_satisfaction("nailed it")

    def test_no_frustration_in_normal_text(self):
        assert not self._match_frustration("can you help me with this task")

    def test_no_satisfaction_in_normal_text(self):
        assert not self._match_satisfaction("let's move to the next feature")


# ── Pattern completeness / load_patterns integration ─────────────────


class TestEnglishPatternsViaLoader:
    """Test that load_patterns('en') returns all expected keys with non-empty lists."""

    EXPECTED_KEYS = [
        "correction", "insight", "error", "cognitive_shift",
        "method_discovery", "anti_pattern", "completion",
        "correction_sequence", "framework_signal", "decision_rationale",
        "retry", "explicit_lesson",
        "score", "score_exclude_after", "frustration", "satisfaction",
    ]

    def test_all_keys_present(self):
        patterns = load_patterns("en")
        for key in self.EXPECTED_KEYS:
            assert key in patterns, f"Missing key: {key}"

    def test_all_pattern_lists_non_empty(self):
        patterns = load_patterns("en")
        for key in self.EXPECTED_KEYS:
            assert len(patterns[key]) > 0, f"Empty pattern list for key: {key}"

    def test_all_patterns_are_valid_regex(self):
        """Every pattern string should compile without error."""
        patterns = load_patterns("en")
        for key, pattern_list in patterns.items():
            for i, pattern in enumerate(pattern_list):
                try:
                    re.compile(pattern)
                except re.error as e:
                    pytest.fail(f"Invalid regex in en.{key}[{i}]: {pattern!r} -> {e}")
