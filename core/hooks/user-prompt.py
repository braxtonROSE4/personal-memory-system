#!/usr/bin/env python3
"""
UserPromptSubmit Hook: 格式防漂移 + 显式评分捕获

触发时机：每条用户消息提交时
功能：
A. 读取 response-format.md，通过 systemMessage 重新注入格式规则（防长对话漂移）
B. 检测用户消息中的评分，命中则记录到 ratings.jsonl
C. 低分告警：score < 6 时在 systemMessage 中加反思提醒

Fail-open：任何异常 → 静默忽略，输出 {"continue": true}
"""
from __future__ import annotations
import sys
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from lib.hook_utils import (
    PROJECT_DIR, ME_DIR, RATINGS_FILE,
    read_stdin, output_result, fail_open,
    append_jsonl, read_text, parse_lessons,
)
from lib.rating_capture import detect_rating, detect_implicit_sentiment


def load_format_rules() -> str:
    """读取 response-format.md 的核心规则 + writing-style.md 的防漂移摘要"""
    format_file = ME_DIR / "response-format.md"
    content = read_text(format_file)

    parts = []

    # 1. 从 response-format.md 提取格式规则
    if content:
        lines = content.split("\n")
        rules = []
        for line in lines:
            if line.startswith("- **") or line.startswith("- 简洁"):
                rules.append(line)
        if rules:
            parts.append("[格式提醒] " + " | ".join(r.lstrip("- ").strip() for r in rules[:5]))

    # 2. 从 writing-style.md 提取"避免的表达"防漂移摘要
    style_file = ME_DIR / "writing-style.md"
    style_content = read_text(style_file)
    if style_content:
        drift_reminder = _extract_drift_reminder(style_content)
        if drift_reminder:
            parts.append(drift_reminder)

    return "\n".join(parts) if parts else ""


def _extract_drift_reminder(style_content: str) -> str:
    """从 writing-style.md 的"避免的表达"中提取一行防漂移提醒"""
    import re

    lines = style_content.split("\n")
    in_section = False

    # 提取"避免的表达"章节中的规则关键词
    ban_keywords = []
    for line in lines:
        if re.match(r"^#{2,4}\s+", line) and "避免的表达" in line:
            in_section = True
            continue
        if in_section:
            if re.match(r"^#{2,3}\s+", line) and "避免的表达" not in line:
                break
            if line.startswith("- **"):
                # 提取 **xxx** 中的关键短语
                m = re.match(r"- \*\*(.+?)\*\*", line)
                if m:
                    ban_keywords.append(m.group(1))

    if not ban_keywords:
        return ""

    # 取最常犯的关键规则组成一行提醒
    # 优先级：AI 高频词、破折号、三段式、铺垫寒暄、空洞承接语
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

    # 去重保序
    seen = set()
    unique = []
    for kw in priority_keywords:
        if kw not in seen:
            seen.add(kw)
            unique.append(kw)

    if not unique:
        # 没匹配到优先级关键词，用前 5 个原始关键词
        unique = ban_keywords[:5]

    return "[风格提醒] 禁止：" + " | ".join(unique[:5]) + "。直给、因果驱动、判断先行。"


def inject_relevant_lessons(user_message: str) -> str:
    """根据用户消息关键词匹配，返回相关经验注入文本

    匹配逻辑：对每条经验的 keywords 做子串匹配（忽略大小写）。
    """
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
        if any(kw in msg_lower for kw in entry["keywords"]):
            matched.append(entry)

    if not matched:
        return ""

    lines = ["[相关经验提醒]"]
    for entry in matched:
        lines.append(f"- {entry['code']}: {entry['lesson']}")
    return "\n".join(lines)


def main():
    try:
        hook_input = read_stdin()
        user_message = hook_input.get("user_message", "")

        parts = []

        # A. 格式防漂移注入
        format_reminder = load_format_rules()
        if format_reminder:
            parts.append(format_reminder)

        # B. 评分检测（显式）
        if user_message:
            rating = detect_rating(user_message)
            if rating:
                # 记录到 ratings.jsonl
                append_jsonl(RATINGS_FILE, {
                    "type": "explicit",
                    "score": rating["score"],
                    "raw_match": rating["raw_match"],
                })

                # C. 低分告警
                if rating["score"] < 6:
                    parts.append(
                        f"[注意] 用户刚才给了 {rating['score']} 分（{rating['raw_match']}），"
                        "请反思上一次回复的问题，调整后续输出质量。"
                    )

        # B2. 隐式情绪检测
        if user_message:
            sentiment = detect_implicit_sentiment(user_message)
            if sentiment:
                append_jsonl(RATINGS_FILE, {
                    "type": "implicit",
                    "sentiment": sentiment["sentiment"],
                    "raw_match": sentiment["raw_match"],
                })

                # 不满时注入反思提醒
                if sentiment["sentiment"] == "frustration":
                    parts.append(
                        f"[注意] 用户表达了不满（\"{sentiment['raw_match']}\"），"
                        "请反思上一次回复的问题，确保理解用户真正的需求后再回复。"
                    )

        # D. 经验按需注入
        if user_message:
            lessons_block = inject_relevant_lessons(user_message)
            if lessons_block:
                parts.append(lessons_block)

        # 输出
        system_message = "\n".join(parts) if parts else ""
        output_result(continue_=True, system_message=system_message)

    except Exception:
        fail_open()


if __name__ == "__main__":
    main()
