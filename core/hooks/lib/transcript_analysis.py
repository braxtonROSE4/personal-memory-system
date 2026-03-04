#!/usr/bin/env python3
"""
会话结构分析模块 — 从完整 transcript 中识别经验信号

on-stop 只能逐条消息做正则，无法捕获对话动态。
本模块在 session-end 时分析完整 transcript，用 5 种启发式识别经验信号：

1. 纠正序列：user 反驳/纠正 → assistant 调整
2. 框架创建：assistant 输出结构化方法论
3. 决策原因：选择 X 而不是 Y 因为...
4. 重试模式：user 多次要求重做
5. 显式经验声明：assistant 中间轮次声明了经验/教训
"""
from __future__ import annotations
import re


# ── 1. 纠正序列检测 ──────────────────────────────────────

CORRECTION_SEQUENCE_PATTERNS = [
    r"不是这样",
    r"理解不对",
    r"我的意思是",
    r"没有让你",
    r"重新来",
    r"你误解了",
    r"不是我要的",
    r"(?:你|这)(?:搞|弄|理解)错了",
    r"(?:不对|错了)[，。]",
    r"(?:你|这)(?:理解|说的|写的)(?:不对|有误|有问题)",
]


def _detect_correction_sequences(messages: list[dict]) -> list[dict]:
    """检测 user 纠正 → assistant 调整序列

    模式：assistant 输出 → user 反驳/纠正 → assistant 调整
    """
    results = []
    for i, msg in enumerate(messages):
        if msg["role"] != "user":
            continue

        content = msg.get("content", "")
        for pattern in CORRECTION_SEQUENCE_PATTERNS:
            if re.search(pattern, content):
                # 确认前面有 assistant、后面也有 assistant（形成纠正序列）
                has_prev_assistant = any(
                    m["role"] == "assistant" for m in messages[:i]
                )
                has_next_assistant = any(
                    m["role"] == "assistant" for m in messages[i + 1:]
                )
                if has_prev_assistant and has_next_assistant:
                    # 提取上下文：user 纠正内容 + 后续 assistant 的回应前 100 字
                    next_assistant = ""
                    for m in messages[i + 1:]:
                        if m["role"] == "assistant":
                            next_assistant = m.get("content", "")[:100]
                            break
                    results.append({
                        "type": "correction_sequence",
                        "summary": f"用户纠正：{content[:100]}",
                        "confidence": "high",
                        "evidence": f"纠正：{content[:80]} → 调整：{next_assistant[:80]}",
                        "turn_index": i,
                    })
                    break  # 每条 user 消息只匹配一次

        if len(results) >= 3:
            break

    return results


# ── 2. 框架创建检测 ──────────────────────────────────────

FRAMEWORK_SIGNAL_PATTERNS = [
    r"(?:原则|法则|规则)[：:]",
    r"方法论[：:]",
    r"(?:第一|第二|第三|第四|第五).{2,20}(?:要点|原则|步骤)",
    r"正确的流程[：:]",
    r"反模式[：:]",
    r"(?:步骤|阶段)\s*[1-5][：:．.]",
]

NUMBERED_LIST_PATTERN = re.compile(
    r"(?:^|\n)\s*(?:\d+[\.\)、]|[一二三四五六七八九十]+[、.])\s*.{5,}",
)


def _detect_framework_creation(messages: list[dict]) -> list[dict]:
    """检测 assistant 消息中的结构化方法论创建"""
    results = []
    for i, msg in enumerate(messages):
        if msg["role"] != "assistant":
            continue

        content = msg.get("content", "")
        has_signal = any(
            re.search(p, content) for p in FRAMEWORK_SIGNAL_PATTERNS
        )
        if not has_signal:
            continue

        # 验证有编号列表（至少 3 项）
        numbered_items = NUMBERED_LIST_PATTERN.findall(content)
        if len(numbered_items) < 3:
            continue

        # 提取框架标题（信号词所在行）
        title = ""
        for p in FRAMEWORK_SIGNAL_PATTERNS:
            m = re.search(p, content)
            if m:
                # 取匹配行
                line_start = content.rfind("\n", 0, m.start()) + 1
                line_end = content.find("\n", m.end())
                if line_end == -1:
                    line_end = len(content)
                title = content[line_start:line_end].strip()[:80]
                break

        results.append({
            "type": "framework_creation",
            "summary": f"方法论/框架：{title}",
            "confidence": "medium",
            "evidence": f"{title}（含 {len(numbered_items)} 个要点）",
            "turn_index": i,
        })

        if len(results) >= 2:
            break

    return results


# ── 3. 决策原因检测 ──────────────────────────────────────

DECISION_RATIONALE_PATTERNS = [
    r"选择.{2,30}(?:而不是|不是).{2,30}(?:因为|原因是|是因为)",
    r"之所以.{2,40}是因为",
    r"(?:选|用|采用).{2,20}(?:而不|而非).{2,20}(?:原因|因为|考虑)",
]


def _detect_decision_rationale(messages: list[dict]) -> list[dict]:
    """检测选择 X 而不是 Y 因为...的决策原因"""
    results = []
    for i, msg in enumerate(messages):
        if msg["role"] != "assistant":
            continue

        content = msg.get("content", "")
        for pattern in DECISION_RATIONALE_PATTERNS:
            m = re.search(pattern, content)
            if m:
                results.append({
                    "type": "decision_rationale",
                    "summary": f"决策原因：{m.group()[:80]}",
                    "confidence": "low",
                    "evidence": m.group()[:120],
                    "turn_index": i,
                })
                break

        if len(results) >= 2:
            break

    return results


# ── 4. 重试模式检测 ──────────────────────────────────────

RETRY_PATTERNS = [
    r"重新",
    r"再来",
    r"改一下",
    r"不行",
    r"重做",
    r"换个",
    r"再试",
]


def _detect_retry_patterns(messages: list[dict]) -> list[dict]:
    """检测 user 多次要求重做（≥2 次）"""
    retry_indices = []
    for i, msg in enumerate(messages):
        if msg["role"] != "user":
            continue

        content = msg.get("content", "")
        if any(re.search(p, content) for p in RETRY_PATTERNS):
            retry_indices.append(i)

    if len(retry_indices) >= 2:
        return [{
            "type": "retry_pattern",
            "summary": f"用户要求重做 {len(retry_indices)} 次，可能存在理解偏差或方向错误",
            "confidence": "medium",
            "evidence": f"重试出现在第 {', '.join(str(i) for i in retry_indices)} 轮",
            "turn_index": retry_indices[-1],
        }]

    return []


# ── 5. 显式经验声明检测 ──────────────────────────────────

EXPLICIT_LESSON_PATTERNS = [
    r"(?:这次|这个)?(?:经验|教训)(?:是|就是)[：:]",
    r"以后(?:一定要|必须|记得|要|应该)(?:先|注意)",
    r"踩(?:了个|了一个)?坑",
    r"下次(?:要|应该|记得|注意)",
    r"(?:关键|重要)(?:的)?(?:发现|认知|理解)(?:是|就是)",
    r"(?:之前|以前)(?:一直|都)(?:没注意|不知道|忽略了)",
    r"以后(?:不要|别|不能|避免)",
]


def _detect_explicit_lessons_in_assistant(messages: list[dict]) -> list[dict]:
    """检测 assistant 中间轮次的经验声明

    on-stop 只看最后一条 assistant 消息，中间轮次的经验声明全部漏掉。
    这里检测非最后一条 assistant 消息中的经验声明。
    """
    results = []

    # 找到最后一条 assistant 消息的索引
    last_assistant_idx = -1
    for i in range(len(messages) - 1, -1, -1):
        if messages[i]["role"] == "assistant":
            last_assistant_idx = i
            break

    for i, msg in enumerate(messages):
        if msg["role"] != "assistant":
            continue
        if i == last_assistant_idx:
            continue  # 跳过最后一条（on-stop 已覆盖）

        content = msg.get("content", "")
        for pattern in EXPLICIT_LESSON_PATTERNS:
            m = re.search(pattern, content)
            if m:
                # 提取匹配句上下文
                match_pos = m.start()
                context_start = max(0, content.rfind("\n", 0, match_pos))
                context_end = content.find("\n", m.end())
                if context_end == -1:
                    context_end = min(len(content), m.end() + 100)
                context = content[context_start:context_end].strip()[:150]

                results.append({
                    "type": "explicit_lesson",
                    "summary": f"经验声明：{context}",
                    "confidence": "high",
                    "evidence": context,
                    "turn_index": i,
                })
                break  # 每条消息只匹配一次

        if len(results) >= 3:
            break

    return results


# ── 统一入口 ──────────────────────────────────────────────

def analyze_transcript_for_lessons(messages: list[dict]) -> list[dict]:
    """分析完整 transcript，返回经验信号列表

    Args:
        messages: [{"role": "user"|"assistant", "content": str, ...}]

    Returns:
        [{"type": str, "summary": str, "confidence": str, "evidence": str, "turn_index": int}]
    """
    if not messages or len(messages) < 2:
        return []

    results = []
    results.extend(_detect_correction_sequences(messages))
    results.extend(_detect_framework_creation(messages))
    results.extend(_detect_decision_rationale(messages))
    results.extend(_detect_retry_patterns(messages))
    results.extend(_detect_explicit_lessons_in_assistant(messages))

    return results
