#!/usr/bin/env python3
"""
Unit tests for core/hooks/lib/rating_capture.py

Tests explicit rating detection and implicit sentiment detection
"""
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))
from lib.rating_capture import detect_rating, detect_implicit_sentiment


class TestDetectRating:
    """Test explicit rating detection"""

    def test_da_x_fen(self):
        """Detect 打X分 pattern"""
        result = detect_rating("打8分", lang="zh")
        assert result is not None
        assert result["score"] == 8

    def test_gei_x_fen(self):
        """Detect 给X分 pattern"""
        result = detect_rating("给9分", lang="zh")
        assert result is not None
        assert result["score"] == 9

    def test_ping_x_fen(self):
        """Detect 评X分 pattern"""
        result = detect_rating("评7分", lang="zh")
        assert result is not None
        assert result["score"] == 7

    def test_slash_10(self):
        """Detect X/10 pattern"""
        result = detect_rating("这个回复 8/10", lang="zh")
        assert result is not None
        assert result["score"] == 8

    def test_pingfen_colon(self):
        """Detect 评分：X pattern"""
        result = detect_rating("评分：8", lang="zh")
        assert result is not None
        assert result["score"] == 8

    def test_x_fen_generic(self):
        """Detect generic X分 pattern"""
        result = detect_rating("这个值8分", lang="zh")
        assert result is not None
        assert result["score"] == 8

    def test_exclude_date(self):
        """Exclude date patterns like 2025-02"""
        result = detect_rating("2025-02分", lang="zh")
        assert result is None

    def test_exclude_version(self):
        """Exclude version patterns like v8"""
        result = detect_rating("v8分", lang="zh")
        assert result is None

    def test_exclude_measure_word_ge(self):
        """Exclude measure words: 8个文件"""
        result = detect_rating("8个文件", lang="zh")
        assert result is None

    def test_exclude_measure_word_tiao(self):
        """Exclude measure words: 8条"""
        result = detect_rating("8条记录", lang="zh")
        assert result is None

    def test_score_range(self):
        """Score outside 1-10 range is rejected"""
        result = detect_rating("打15分", lang="zh")
        assert result is None
        result = detect_rating("打0分", lang="zh")
        assert result is None

    def test_no_rating(self):
        """No rating in normal text"""
        result = detect_rating("这是一段普通文字", lang="zh")
        assert result is None

    def test_empty_text(self):
        """Empty text returns None"""
        result = detect_rating("", lang="zh")
        assert result is None


class TestDetectImplicitSentiment:
    """Test implicit sentiment detection"""

    def test_frustration_bushi_rangni(self):
        """Detect frustration: 不是让你"""
        result = detect_implicit_sentiment("不是让你改这个", lang="zh")
        assert result is not None
        assert result["sentiment"] == "frustration"

    def test_frustration_chonglai(self):
        """Detect frustration: 重新"""
        result = detect_implicit_sentiment("重新来过", lang="zh")
        assert result is not None
        assert result["sentiment"] == "frustration"

    def test_frustration_you_cuole(self):
        """Detect frustration: 又错了"""
        result = detect_implicit_sentiment("又错了", lang="zh")
        assert result is not None
        assert result["sentiment"] == "frustration"

    def test_satisfaction_wanmei(self):
        """Detect satisfaction: 完美"""
        result = detect_implicit_sentiment("完美", lang="zh")
        assert result is not None
        assert result["sentiment"] == "satisfaction"

    def test_satisfaction_jiuzhege(self):
        """Detect satisfaction: 就这个"""
        result = detect_implicit_sentiment("就这个", lang="zh")
        assert result is not None
        assert result["sentiment"] == "satisfaction"

    def test_no_sentiment(self):
        """No sentiment in neutral text"""
        result = detect_implicit_sentiment("帮我写一个函数", lang="zh")
        assert result is None

    def test_long_text_returns_none(self):
        """Text > 500 chars returns None"""
        result = detect_implicit_sentiment("a" * 501, lang="zh")
        assert result is None

    def test_frustration_priority_over_satisfaction(self):
        """Frustration is checked before satisfaction"""
        result = detect_implicit_sentiment("不是让你做这个，但总体还不错，完美", lang="zh")
        assert result is not None
        assert result["sentiment"] == "frustration"
