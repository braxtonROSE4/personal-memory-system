#!/usr/bin/env python3
"""
显式评分捕获模块

检测用户消息中的显式评分（如 "8分"、"8/10"、"打8分"），
同时排除误判（如 "8个文件"、"v8"、"#8"、日期 "2025-02"）。
"""
import re
from typing import Optional


# ── 评分模式 ────────────────────────────────────────────
# 支持的评分表达方式
SCORE_PATTERNS = [
    # "打X分" / "给X分" / "评X分"（更具体，优先匹配）
    r"(?:打|给|评)\s*(\d{1,2})\s*分",
    # "得分X" / "评分X"
    r"(?:得分|评分)\s*[:：]?\s*(\d{1,2})",
    # "8/10" / "8 / 10"
    r"(?<![v#\d\-])(\d{1,2})\s*/\s*10",
    # "8分" / "8 分"（通用模式，最后匹配）
    r"(?<![v#\d\-])(\d{1,2})\s*分(?!钟|钱|享|析|布|类|割|段|支|区|辨|别|散|裂|期|手|行|歧|配|担|水|泌|离|居|界|寸|量|贝)",
]

# 误判排除上下文（出现在评分数字前后的词，说明不是评分）
EXCLUDE_BEFORE = [
    r"\d{4}[-/]",   # 日期：2025-02
    r"[vV]",         # 版本号：v8
    r"[#]",          # 序号：#8
    r"第",           # 序数：第8
]

EXCLUDE_AFTER = [
    r"个",           # 量词：8个文件
    r"条",
    r"篇",
    r"张",
    r"行",
    r"项",
    r"次",
    r"天",
    r"月",
    r"年",
    r"号",
    r"步",
    r"种",
    r"倍",
    r"层",
    r"版",
    r"期",
    r"轮",
    r"位",
    r"组",
]


def detect_rating(text: str) -> Optional[dict]:
    """
    检测文本中的显式评分。

    返回:
        匹配到: {"score": int, "raw_match": str}
        未匹配: None
    """
    if not text or len(text) > 500:
        # 超过 500 字符的消息不太可能只是打分
        # 但仍然检查——只是长消息中的打分更可能是误判
        pass

    for pattern in SCORE_PATTERNS:
        match = re.search(pattern, text)
        if match:
            score = int(match.group(1))
            # 分数范围检查：1-10
            if score < 1 or score > 10:
                continue

            raw_match = match.group(0)

            # 上下文检查：获取匹配前后字符
            start = max(0, match.start() - 5)
            end = min(len(text), match.end() + 3)
            context = text[start:end]

            # 排除误判
            if _is_false_positive(context, match, text):
                continue

            return {"score": score, "raw_match": raw_match}

    return None


def _is_false_positive(context: str, match, full_text: str) -> bool:
    """检查是否为误判"""
    # 检查前文是否有排除标记
    before_start = max(0, match.start() - 5)
    before_text = full_text[before_start:match.start()]

    for pattern in EXCLUDE_BEFORE:
        if re.search(pattern + r"\s*$", before_text):
            return True

    # 检查后文是否有排除标记（量词等）
    after_end = min(len(full_text), match.end() + 3)
    after_text = full_text[match.end():after_end].lstrip()

    for pattern in EXCLUDE_AFTER:
        if re.match(pattern, after_text):
            return True

    return False


# ── 隐式情绪检测 ────────────────────────────────────────────
FRUSTRATION_SIGNALS = [
    r"(?:不是|没有)让你",
    r"重[新来]",
    r"(?:又|还是)(?:错了|不对)",
    r"你(?:没有?|没)(?:看|读|理解|听)",
    r"这(?:也太|完全不|根本不)",
    r"我说的(?:不是|是)这个",
]
SATISFACTION_SIGNALS = [
    r"(?:完美|太棒了|太好了|厉害)",
    r"就(?:这样|这个|是这样)",
    r"(?:做得|理解得)(?:很好|不错)",
]


def detect_implicit_sentiment(text: str) -> Optional[dict]:
    """
    检测用户消息中的隐式情绪信号。

    返回:
        匹配到: {"sentiment": "frustration"|"satisfaction", "raw_match": str}
        未匹配: None
    """
    if not text or len(text) > 500:
        return None

    # 先检测不满（优先级更高）
    for pattern in FRUSTRATION_SIGNALS:
        match = re.search(pattern, text)
        if match:
            return {"sentiment": "frustration", "raw_match": match.group()}

    # 再检测满意
    for pattern in SATISFACTION_SIGNALS:
        match = re.search(pattern, text)
        if match:
            return {"sentiment": "satisfaction", "raw_match": match.group()}

    return None
