#!/usr/bin/env python3
"""
Unit tests for core/hooks/lib/patterns/zh.py

Verifies that the extracted Chinese patterns produce the same results as
the original inline patterns. Tests all signal types: on-stop learning signals,
transcript analysis patterns, and rating capture patterns.
"""
import pytest
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "core" / "hooks"))

from lib.patterns import load_patterns
from lib.patterns import zh


# Load all Chinese patterns via the standard loader
ZH_PATTERNS = load_patterns("zh")


# ── on-stop signal detection patterns ────────────────────────────────


class TestZhCorrectionPatterns:
    """Verify zh.CORRECTION_PATTERNS match the same phrases as the original inline patterns."""

    def _match_any(self, text: str) -> bool:
        return any(re.search(p, text) for p in zh.CORRECTION_PATTERNS)

    def test_ni_gaocuole(self):
        """你搞错了"""
        assert self._match_any("你搞错了，应该这样做")

    def test_zhengquede_zuofa(self):
        """正确的做法是"""
        assert self._match_any("正确的做法是先读文件")

    def test_bushi_zheyangde(self):
        """不是这样的"""
        assert self._match_any("不是这样的")

    def test_budui_comma(self):
        """不对，"""
        assert self._match_any("不对，你理解错了")

    def test_ni_xiede_youwenti(self):
        """你写的有问题"""
        assert self._match_any("你写的有问题")

    def test_yinggaishi_erbushi(self):
        """应该是...而不是..."""
        assert self._match_any("应该是GET请求而不是POST请求")

    def test_jiuzheng_yixia(self):
        """纠正一下"""
        assert self._match_any("纠正一下这个理解")

    def test_ni_loudiaole(self):
        """你漏掉了"""
        assert self._match_any("你漏掉了错误处理")

    def test_no_signal_in_normal_text(self):
        assert not self._match_any("好的，我来帮你写这个函数")


class TestZhInsightPatterns:
    """Verify zh.INSIGHT_PATTERNS match expected phrases."""

    def _match_any(self, text: str) -> bool:
        return any(re.search(p, text) for p in zh.INSIGHT_PATTERNS)

    def test_jingyan_shi(self):
        """经验是"""
        assert self._match_any("这次经验是：要先验证再修改")

    def test_yihou_yidingyao(self):
        """以后一定要"""
        assert self._match_any("以后一定要先读文件")

    def test_caile_keng(self):
        """踩了坑"""
        assert self._match_any("踩了个坑")

    def test_xiaci_yao(self):
        """下次要"""
        assert self._match_any("下次要记得检查配置")

    def test_guanjian_faxian(self):
        """关键发现是"""
        assert self._match_any("关键发现是缓存很重要")

    def test_zhiqian_mei_zhidao(self):
        """之前不知道"""
        assert self._match_any("之前一直不知道这个特性")

    def test_yihou_buyao(self):
        """以后不要"""
        assert self._match_any("以后不要跳过测试")

    def test_zongjie_yixia(self):
        """总结一下"""
        assert self._match_any("总结一下这次的收获")

    def test_no_signal_in_normal_text(self):
        assert not self._match_any("请帮我写单元测试")


class TestZhErrorPatterns:
    """Verify zh.ERROR_PATTERNS match expected phrases."""

    def _match_any(self, text: str) -> bool:
        return any(re.search(p, text) for p in zh.ERROR_PATTERNS)

    def test_wo_gaocuole(self):
        """我搞错了"""
        assert self._match_any("我搞错了，重新来")

    def test_wo_bu_yinggai(self):
        """我不应该"""
        assert self._match_any("我不应该直接修改")

    def test_zhiqian_fangxiang_cuo(self):
        """之前方向错"""
        assert self._match_any("我之前的方向错了")

    def test_zoule_wanlu(self):
        """走了弯路"""
        assert self._match_any("走了弯路")

    def test_no_signal_in_normal_text(self):
        assert not self._match_any("让我试试另一种方法")


class TestZhCognitiveShiftPatterns:
    """Verify zh.COGNITIVE_SHIFT_PATTERNS match expected phrases."""

    def _match_any(self, text: str) -> bool:
        return any(re.search(p, text) for p in zh.COGNITIVE_SHIFT_PATTERNS)

    def test_zhiqian_yiwei_qishi(self):
        """之前以为...其实"""
        assert self._match_any("之前以为这个方案是最优的方案，其实不是这样的")

    def test_renshi_gengxin(self):
        """认知更新了"""
        assert self._match_any("认知更新了")

    def test_gaibian_renshi(self):
        """改变了认知"""
        assert self._match_any("这改变了我的认知")

    def test_genbenxing_lijie_piancha(self):
        """根本性理解偏差"""
        assert self._match_any("根本性的理解偏差")

    def test_no_signal_in_normal_text(self):
        assert not self._match_any("我觉得我们应该用 React")


class TestZhMethodDiscoveryPatterns:
    """Verify zh.METHOD_DISCOVERY_PATTERNS match expected phrases."""

    def _match_any(self, text: str) -> bool:
        return any(re.search(p, text) for p in zh.METHOD_DISCOVERY_PATTERNS)

    def test_zhengquede_zuofa(self):
        """正确的做法是"""
        assert self._match_any("正确的做法是先读文件再修改")

    def test_fangfa_hen_haoyong(self):
        """方法很好用"""
        assert self._match_any("这个方法很好用")

    def test_yihou_xian(self):
        """以后先"""
        assert self._match_any("以后都要先这样做")

    def test_jizhu_zai(self):
        """记住...再"""
        assert self._match_any("记住：先备份数据库，完成迁移后再验证")

    def test_no_signal_in_normal_text(self):
        assert not self._match_any("你能解释一下这个怎么工作的吗")


class TestZhAntiPatternPatterns:
    """Verify zh.ANTI_PATTERN_PATTERNS match expected phrases."""

    def _match_any(self, text: str) -> bool:
        return any(re.search(p, text) for p in zh.ANTI_PATTERN_PATTERNS)

    def test_buyao_zhijie(self):
        """不要直接修改文件"""
        assert self._match_any("不要直接修改文件")

    def test_fanmoshi(self):
        """反模式"""
        assert self._match_any("反模式")

    def test_qianwan_buyao(self):
        """千万不要"""
        assert self._match_any("千万不要直接推到 main")

    def test_no_signal_in_normal_text(self):
        assert not self._match_any("开始构建这个功能吧")


class TestZhCompletionSignals:
    """Verify zh.COMPLETION_SIGNALS match expected phrases."""

    def _match_any(self, text: str) -> bool:
        return any(re.search(p, text) for p in zh.COMPLETION_SIGNALS)

    def test_jiushixie(self):
        """就这些"""
        assert self._match_any("就这些")

    def test_wanchengle(self):
        """完成了"""
        assert self._match_any("完成了")

    def test_gaodingle(self):
        """搞定了"""
        assert self._match_any("搞定了")

    def test_hai_xuyao_ma(self):
        """还需要吗"""
        assert self._match_any("还需要吗")

    def test_gao_yiduanluo(self):
        """告一段落"""
        assert self._match_any("告一段落")


# ── transcript_analysis.py patterns ──────────────────────────────────


class TestZhTranscriptPatterns:
    """Test Chinese transcript analysis patterns."""

    def test_correction_sequence_bushi_zheyang(self):
        patterns = ZH_PATTERNS["correction_sequence"]
        assert any(re.search(p, "不是这样") for p in patterns)

    def test_correction_sequence_lijie_budui(self):
        patterns = ZH_PATTERNS["correction_sequence"]
        assert any(re.search(p, "理解不对") for p in patterns)

    def test_correction_sequence_meiyou_rangni(self):
        patterns = ZH_PATTERNS["correction_sequence"]
        assert any(re.search(p, "没有让你这样做") for p in patterns)

    def test_correction_sequence_chongxin_lai(self):
        patterns = ZH_PATTERNS["correction_sequence"]
        assert any(re.search(p, "重新来") for p in patterns)

    def test_framework_signal_yuanze(self):
        patterns = ZH_PATTERNS["framework_signal"]
        assert any(re.search(p, "原则：") for p in patterns)

    def test_framework_signal_fangfalun(self):
        patterns = ZH_PATTERNS["framework_signal"]
        assert any(re.search(p, "方法论：") for p in patterns)

    def test_framework_signal_diyibu(self):
        patterns = ZH_PATTERNS["framework_signal"]
        assert any(re.search(p, "第一个重要的要点是") for p in patterns)

    def test_framework_signal_buzhou_1(self):
        patterns = ZH_PATTERNS["framework_signal"]
        assert any(re.search(p, "步骤 1：收集需求") for p in patterns)

    def test_decision_rationale(self):
        patterns = ZH_PATTERNS["decision_rationale"]
        assert any(re.search(p, "选择PostgreSQL而不是MongoDB因为ACID合规") for p in patterns)

    def test_retry_chongxin(self):
        patterns = ZH_PATTERNS["retry"]
        assert any(re.search(p, "重新做一下") for p in patterns)

    def test_retry_zailai(self):
        patterns = ZH_PATTERNS["retry"]
        assert any(re.search(p, "再来一次") for p in patterns)

    def test_retry_buxing(self):
        patterns = ZH_PATTERNS["retry"]
        assert any(re.search(p, "不行，换一种方式") for p in patterns)

    def test_explicit_lesson_jingyan_shi(self):
        patterns = ZH_PATTERNS["explicit_lesson"]
        assert any(re.search(p, "这次经验是：总是先测试边界情况") for p in patterns)

    def test_explicit_lesson_yihou_yidingyao(self):
        patterns = ZH_PATTERNS["explicit_lesson"]
        assert any(re.search(p, "以后一定要先验证输入") for p in patterns)

    def test_explicit_lesson_caile_keng(self):
        patterns = ZH_PATTERNS["explicit_lesson"]
        assert any(re.search(p, "踩了个坑") for p in patterns)

    def test_no_false_positive_normal_text(self):
        patterns = ZH_PATTERNS["correction_sequence"]
        assert not any(re.search(p, "帮我写一个函数") for p in patterns)


# ── rating_capture.py patterns ───────────────────────────────────────


class TestZhRatingPatterns:
    """Test zh.SCORE_PATTERNS for explicit rating detection."""

    def _extract_score(self, text):
        """Extract score from text using Chinese score patterns."""
        for pattern in zh.SCORE_PATTERNS:
            match = re.search(pattern, text)
            if match:
                for g in match.groups():
                    if g is not None:
                        score = int(g)
                        if 1 <= score <= 10:
                            return score
        return None

    def test_da_8_fen(self):
        """打8分"""
        assert self._extract_score("打8分") == 8

    def test_gei_9_fen(self):
        """给9分"""
        assert self._extract_score("给9分") == 9

    def test_ping_7_fen(self):
        """评7分"""
        assert self._extract_score("评7分") == 7

    def test_slash_10(self):
        """8/10"""
        assert self._extract_score("这个回复 8/10") == 8

    def test_pingfen_colon(self):
        """评分：8"""
        assert self._extract_score("评分：8") == 8

    def test_defen_colon(self):
        """得分：6"""
        assert self._extract_score("得分：6") == 6

    def test_generic_x_fen(self):
        """这个值8分"""
        assert self._extract_score("这个值8分") == 8

    def test_exclude_version(self):
        """v8分 should not match"""
        assert self._extract_score("v8分") is None

    def test_score_out_of_range(self):
        """Score > 10 should not match"""
        assert self._extract_score("打15分") is None

    def test_exclude_after_ge(self):
        """'个' should be in SCORE_EXCLUDE_AFTER"""
        assert "个" in zh.SCORE_EXCLUDE_AFTER

    def test_exclude_after_tiao(self):
        """'条' should be in SCORE_EXCLUDE_AFTER"""
        assert "条" in zh.SCORE_EXCLUDE_AFTER

    def test_exclude_after_ci(self):
        """'次' should be in SCORE_EXCLUDE_AFTER"""
        assert "次" in zh.SCORE_EXCLUDE_AFTER


class TestZhSentimentPatterns:
    """Test zh.FRUSTRATION_SIGNALS and zh.SATISFACTION_SIGNALS."""

    def _match_frustration(self, text: str) -> bool:
        return any(re.search(p, text) for p in zh.FRUSTRATION_SIGNALS)

    def _match_satisfaction(self, text: str) -> bool:
        return any(re.search(p, text) for p in zh.SATISFACTION_SIGNALS)

    def test_frustration_bushi_rangni(self):
        """不是让你"""
        assert self._match_frustration("不是让你改这个")

    def test_frustration_chongxin(self):
        """重新"""
        assert self._match_frustration("重新来过")

    def test_frustration_you_cuole(self):
        """又错了"""
        assert self._match_frustration("又错了")

    def test_frustration_ni_mei_kan(self):
        """你没看"""
        assert self._match_frustration("你没看我的消息")

    def test_satisfaction_wanmei(self):
        """完美"""
        assert self._match_satisfaction("完美")

    def test_satisfaction_jiushizhege(self):
        """就这个"""
        assert self._match_satisfaction("就这个")

    def test_satisfaction_zuode_henhao(self):
        """做得很好"""
        assert self._match_satisfaction("做得很好")

    def test_no_frustration_in_normal_text(self):
        assert not self._match_frustration("帮我写一个函数")

    def test_no_satisfaction_in_normal_text(self):
        assert not self._match_satisfaction("我们开始下一个功能吧")


# ── Pattern completeness / load_patterns integration ─────────────────


class TestZhPatternsViaLoader:
    """Test that load_patterns('zh') returns all expected keys with non-empty lists."""

    EXPECTED_KEYS = [
        "correction", "insight", "error", "cognitive_shift",
        "method_discovery", "anti_pattern", "completion",
        "correction_sequence", "framework_signal", "decision_rationale",
        "retry", "explicit_lesson",
        "score", "score_exclude_after", "frustration", "satisfaction",
    ]

    def test_all_keys_present(self):
        patterns = load_patterns("zh")
        for key in self.EXPECTED_KEYS:
            assert key in patterns, f"Missing key: {key}"

    def test_all_pattern_lists_non_empty(self):
        patterns = load_patterns("zh")
        for key in self.EXPECTED_KEYS:
            assert len(patterns[key]) > 0, f"Empty pattern list for key: {key}"

    def test_all_patterns_are_valid_regex(self):
        """Every pattern string should compile without error."""
        patterns = load_patterns("zh")
        for key, pattern_list in patterns.items():
            for i, pattern in enumerate(pattern_list):
                try:
                    re.compile(pattern)
                except re.error as e:
                    pytest.fail(f"Invalid regex in zh.{key}[{i}]: {pattern!r} -> {e}")

    def test_zh_and_en_have_same_keys(self):
        """Both languages should expose the same set of pattern keys."""
        en_patterns = load_patterns("en")
        zh_patterns = load_patterns("zh")
        assert set(en_patterns.keys()) == set(zh_patterns.keys())


# ── Cross-check: zh patterns still match what on-stop used to test ───


class TestZhPatternsMatchExistingTestCases:
    """
    Ensure that the extracted zh.py patterns produce identical results
    to the test cases in the existing test_on_stop.py.
    """

    def test_correction_same_as_on_stop(self):
        """The on-stop test uses: '你搞错了，应该这样做' → should match correction."""
        patterns = load_patterns("zh")
        text = "你搞错了，应该这样做"
        assert any(re.search(p, text) for p in patterns["correction"])

    def test_insight_same_as_on_stop(self):
        """The on-stop test uses: '这次经验是：要先验证再修改' → should match insight."""
        patterns = load_patterns("zh")
        text = "这次经验是：要先验证再修改"
        assert any(re.search(p, text) for p in patterns["insight"])

    def test_error_same_as_on_stop(self):
        """The on-stop test uses: '我搞错了，重新来' → should match error."""
        patterns = load_patterns("zh")
        text = "我搞错了，重新来"
        assert any(re.search(p, text) for p in patterns["error"])

    def test_cognitive_shift_same_as_on_stop(self):
        """The on-stop test uses: '之前以为这个方案是最优的方案，其实不是这样的'"""
        patterns = load_patterns("zh")
        text = "之前以为这个方案是最优的方案，其实不是这样的"
        assert any(re.search(p, text) for p in patterns["cognitive_shift"])

    def test_method_discovery_same_as_on_stop(self):
        """The on-stop test uses: '正确的做法是先读文件再修改'"""
        patterns = load_patterns("zh")
        text = "正确的做法是先读文件再修改"
        assert any(re.search(p, text) for p in patterns["method_discovery"])

    def test_anti_pattern_same_as_on_stop(self):
        """The on-stop test uses: '不要直接修改文件'"""
        patterns = load_patterns("zh")
        text = "不要直接修改文件"
        assert any(re.search(p, text) for p in patterns["anti_pattern"])

    def test_normal_text_still_no_match(self):
        """The on-stop test uses: '好的，我来帮你写这个函数' → no signal."""
        patterns = load_patterns("zh")
        text = "好的，我来帮你写这个函数"
        signal_types = [
            "correction", "insight", "error",
            "cognitive_shift", "method_discovery", "anti_pattern",
        ]
        for signal_type in signal_types:
            assert not any(re.search(p, text) for p in patterns[signal_type]), \
                f"False positive in {signal_type} for: {text}"

    def test_rating_da_8_fen_same_as_existing(self):
        """The existing test_rating_capture uses: '打8分' → score=8."""
        patterns = load_patterns("zh")
        text = "打8分"
        matched = False
        for pattern in patterns["score"]:
            m = re.search(pattern, text)
            if m:
                for g in m.groups():
                    if g is not None:
                        assert int(g) == 8
                        matched = True
                        break
            if matched:
                break
        assert matched, "打8分 did not match any zh score pattern"

    def test_frustration_bushi_rangni_same_as_existing(self):
        """The existing test uses: '不是让你改这个' → frustration."""
        patterns = load_patterns("zh")
        text = "不是让你改这个"
        assert any(re.search(p, text) for p in patterns["frustration"])

    def test_satisfaction_wanmei_same_as_existing(self):
        """The existing test uses: '完美' → satisfaction."""
        patterns = load_patterns("zh")
        text = "完美"
        assert any(re.search(p, text) for p in patterns["satisfaction"])
