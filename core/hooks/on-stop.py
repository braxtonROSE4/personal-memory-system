#!/usr/bin/env python3
"""
Stop Hook: 工作状态追踪 + learning 模式检测 + 文件变更追踪

触发时机：AI 每次回复完成后
功能：
1. 更新 current-work.json：递增 message_count、记录 updated_at
2. 从 AI 回复中提取第一条用户消息作为 task_summary（仅首次）
3. 三类模式检测（纠正/洞察/错误）→ 追加到 learning_candidates
4. 追踪文件变更（mtime > session_start）→ 存入 files_changed

Fail-open：任何异常 → 静默忽略
"""
from __future__ import annotations
import sys
import re
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))

from lib.hook_utils import (
    PROJECT_DIR, CURRENT_WORK_FILE,
    read_stdin, output_result, fail_open,
    load_json, save_json,
)


# 六类独立模式，任一命中即触发
# 设计原则：宽模式、高召回。误报成本低（进 pending-learnings 等待 curation），
# 漏报成本高（经验永远丢失）。

# --- 原有 3 组（保留，拓宽） ---
CORRECTION_PATTERNS = [
    # 原有
    r"(?:你|这)(?:搞|弄|理解)错了",
    r"正确的(?:做法|方式|写法)(?:是|应该)",
    # 新增
    r"不是这样的",
    r"(?:不对|错了)[，。]",
    r"(?:你|这)(?:理解|说的|写的)(?:不对|有误|有问题)",
    r"应该是.{2,30}(?:而不是|不是)",
    r"(?:纠正|更正|修正)一下",
    r"(?:你|这)(?:漏掉|遗漏|忽略|跳过)了",
]

INSIGHT_PATTERNS = [
    # 原有
    r"(?:这次|这个)?(?:经验|教训)(?:是|就是)[:：]?",
    r"以后(?:一定要|必须|记得)(?:先|注意)",
    r"踩(?:了个|了一个)?坑",
    # 新增
    r"下次(?:要|应该|记得|注意)",
    r"(?:关键|重要)(?:的)?(?:发现|认知|理解)(?:是|就是)",
    r"(?:之前|以前)(?:一直|都)(?:没注意|不知道|忽略了)",
    r"以后(?:不要|别|不能|避免)",
    r"(?:总结|反思)(?:一下|起来)",
]

ERROR_PATTERNS = [
    # 原有
    r"(?:我|刚才)(?:搞错|弄错|写错|理解错)了",
    r"(?:我|刚才)不应该",
    # 新增
    r"我(?:之前|前面|开始)(?:的|那个)(?:方向|思路|判断)(?:错|不对|有问题)",
    r"(?:走了弯路|绕了远路)",
]

# --- 新增 3 组 ---
COGNITIVE_SHIFT_PATTERNS = [
    r"(?:之前|原来|一开始)(?:以为|觉得|认为).{5,50}(?:其实|实际上|但是|原来)",
    r"(?:理解|认知|看法)(?:更新|改变|纠正|修正)了",
    r"这(?:改变|更新|刷新)了.{2,20}(?:认知|理解|判断)",
    r"(?:根本性|本质性|核心)(?:的)?(?:理解偏差|认知错误|错误假设)",
]

METHOD_DISCOVERY_PATTERNS = [
    r"(?:正确的|更好的|有效的)(?:做法|方法|方式|流程)(?:是|应该是)",
    r"(?:这个|这种)(?:方法|方式|模式|流程)(?:很|挺|比较)(?:好用|有效|实用)",
    r"以后.{2,20}(?:先|都要|都应该)(?:这样|这么|按这个)",
    r"(?:记住|记得|注意)[：:]?.{5,50}(?:再|才能|然后)",
]

ANTI_PATTERN_PATTERNS = [
    r"(?:不要|不能|别|切忌)(?:直接|一上来就|没.{2,10}就)",
    r"(?:反模式|常见错误|典型错误)",
    r"(?:千万|一定)(?:不要|不能|别)",
]

# 所有模式分类
PATTERN_GROUPS = [
    ("correction", CORRECTION_PATTERNS),
    ("insight", INSIGHT_PATTERNS),
    ("error", ERROR_PATTERNS),
    ("cognitive_shift", COGNITIVE_SHIFT_PATTERNS),
    ("method_discovery", METHOD_DISCOVERY_PATTERNS),
    ("anti_pattern", ANTI_PATTERN_PATTERNS),
]

# Per-group 置信度映射
GROUP_CONFIDENCE = {
    "correction": "high",
    "insight": "high",
    "error": "high",
    "cognitive_shift": "medium",
    "method_discovery": "medium",
    "anti_pattern": "medium",
}


def detect_learning_signals(text: str) -> list[dict]:
    """检测文本中的 learning 信号（六类模式匹配）

    返回: [{"type": str, "match": str, "confidence": str}]
    """
    if not text:
        return []

    results = []
    for signal_type, patterns in PATTERN_GROUPS:
        for pattern in patterns:
            m = re.search(pattern, text)
            if m:
                results.append({
                    "type": signal_type,
                    "match": m.group(),
                    "confidence": GROUP_CONFIDENCE.get(signal_type, "medium"),
                })
                break  # 每类只需命中一个

    return results


def extract_context_sentences(text: str, match_str: str, window: int = 1) -> str:
    """提取匹配句 + 前后各 window 句作为上下文"""
    sentences = re.split(r'[。！？\n]', text)
    sentences = [s.strip() for s in sentences if s.strip()]

    for i, sent in enumerate(sentences):
        if match_str in sent:
            start = max(0, i - window)
            end = min(len(sentences), i + window + 1)
            return " | ".join(sentences[start:end])[:300]

    return match_str[:200]


def track_file_changes(work: dict):
    """追踪 session 期间修改过的文件（mtime > session_start）"""
    session_start = work.get("created_at", "")
    if not session_start:
        return

    try:
        start_dt = datetime.fromisoformat(session_start)
    except ValueError:
        return

    changed = []
    scan_dirs = [
        PROJECT_DIR / "_me",
        PROJECT_DIR / "Product",
        PROJECT_DIR / "Growth",
    ]

    for scan_dir in scan_dirs:
        if not scan_dir.exists():
            continue
        for file_path in scan_dir.rglob("*"):
            if file_path.is_dir() or file_path.name.startswith("."):
                continue
            try:
                mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
                if mtime > start_dt:
                    rel = str(file_path.relative_to(PROJECT_DIR))
                    changed.append(rel)
            except (OSError, ValueError):
                continue

    if changed:
        work["files_changed"] = list(set(changed))[:20]  # 最多记录 20 个


def main():
    try:
        hook_input = read_stdin()

        # 读取 stop_hook_active 标记（assistant 回复内容）
        # hook stdin 包含 {"stop_reason": "...", "message": "..."}
        assistant_message = hook_input.get("message", "")
        transcript_path = hook_input.get("transcript_path", "")

        # 加载或创建 current-work.json
        work = load_json(CURRENT_WORK_FILE, {
            "message_count": 0,
            "created_at": datetime.now().isoformat(),
            "learning_candidates": [],
            "last_review_round": 0,
            "review_findings_count": 0,
        })

        # 递增 message_count
        work["message_count"] = work.get("message_count", 0) + 1
        work["updated_at"] = datetime.now().isoformat()

        # 首次设置 task_summary（从 transcript 的第一条用户消息提取）
        if not work.get("task_summary") and transcript_path:
            try:
                from lib.transcript import extract_user_requests
                requests = extract_user_requests(transcript_path, max_count=1)
                if requests:
                    work["task_summary"] = requests[0]
            except Exception:
                pass

        # 检测 learning 模式（双源：assistant + user，附带 confidence）
        candidates_to_add = []

        # 1. Assistant 消息中的信号（使用 signal 自带 confidence）
        if assistant_message:
            signals = detect_learning_signals(assistant_message)
            for signal in signals:
                context = extract_context_sentences(
                    assistant_message, signal["match"]
                )
                candidates_to_add.append({
                    "type": signal["type"],
                    "match": signal["match"],
                    "text": context,
                    "source": "assistant",
                    "confidence": signal.get("confidence", "medium"),
                    "detected_at": datetime.now().isoformat(),
                })

        # 2. 用户消息中的纠正信号（high 置信度）
        if transcript_path:
            try:
                from lib.transcript import get_recent_turns
                recent = get_recent_turns(transcript_path, n=1)
                user_msgs = [m for m in recent if m["role"] == "user"]
                if user_msgs:
                    user_signals = detect_learning_signals(user_msgs[-1]["content"])
                    for signal in user_signals:
                        context = extract_context_sentences(
                            user_msgs[-1]["content"], signal["match"]
                        )
                        candidates_to_add.append({
                            "type": signal["type"],
                            "match": signal["match"],
                            "text": context,
                            "source": "user",
                            "confidence": "high",
                            "detected_at": datetime.now().isoformat(),
                        })
            except Exception:
                pass

        if candidates_to_add:
            work.setdefault("learning_candidates", []).extend(candidates_to_add)

        # 追踪文件变更
        track_file_changes(work)

        save_json(CURRENT_WORK_FILE, work)

        # 阶段性协议提醒 + 心跳回顾 + 完成信号检测
        msg_count = work.get("message_count", 0)
        last_review = work.get("last_review_round", 0)
        reminders = []

        REVIEW_INTERVAL = 7
        PROTOCOL3_THRESHOLD = 12

        # 心跳经验回顾：替代原协议 2
        # 触发条件：msg_count >= 4 且到达 REVIEW_INTERVAL 检查点
        # 升级机制：连续 2 个周期未执行 → 更强语气
        heartbeat_triggered = False
        if msg_count >= 4 and msg_count % REVIEW_INTERVAL == 0:
            missed_rounds = msg_count - last_review
            if missed_rounds >= 2 * REVIEW_INTERVAL:
                # 升级：连续 2 个周期未执行回顾
                reminders.append(
                    f"[心跳经验回顾 — 第 {msg_count} 轮 ⚠️ 升级提醒]\n\n"
                    "已连续多个周期未执行经验回顾。**在回复用户之前，必须先执行以下回顾**：\n\n"
                    "1. **认知更新**：有没有改变了之前认知/理解的发现？\n"
                    "2. **纠正记录**：有没有纠正过方向、理解、方案？为什么错了？\n"
                    "3. **方法沉淀**：有没有形成可复用的方法、框架、流程？\n"
                    "4. **避坑指南**：有没有踩坑、走弯路、犯错？根因是什么？\n\n"
                    "**执行要求**：\n"
                    "- 如有任何一项 → 立即写入对应文件（通用→_me/lessons.md，领域→对应 CLAUDE.md）\n"
                    "- 写入后用 Edit 工具更新 current-work.json 中 `\"last_review_round\"` 为当前轮次\n"
                    '- 在回复末尾用一句话告知用户："顺便沉淀了一条经验：xxx"\n'
                    "- 如无 → 仅更新 current-work.json 中 `\"last_review_round\"`，无需告知用户"
                )
            else:
                reminders.append(
                    f"[心跳经验回顾 — 第 {msg_count} 轮]\n\n"
                    "在回复用户之前，先用 30 秒回顾本次对话至今的内容，检查以下 4 类信号：\n\n"
                    "1. **认知更新**：有没有改变了之前认知/理解的发现？\n"
                    "2. **纠正记录**：有没有纠正过方向、理解、方案？为什么错了？\n"
                    "3. **方法沉淀**：有没有形成可复用的方法、框架、流程？\n"
                    "4. **避坑指南**：有没有踩坑、走弯路、犯错？根因是什么？\n\n"
                    "**执行要求**：\n"
                    "- 如有任何一项 → 立即写入对应文件（通用→_me/lessons.md，领域→对应 CLAUDE.md）\n"
                    "- 写入后用 Edit 工具更新 current-work.json 中 `\"last_review_round\"` 为当前轮次\n"
                    '- 在回复末尾用一句话告知用户："顺便沉淀了一条经验：xxx"\n'
                    "- 如无 → 仅更新 current-work.json 中 `\"last_review_round\"`，无需告知用户"
                )
            heartbeat_triggered = True

        # 协议 3：第 12 轮
        if msg_count == PROTOCOL3_THRESHOLD:
            reminders.append(
                f"[收尾预警] 会话已进行 {PROTOCOL3_THRESHOLD} 轮。"
                "请在合适时机执行收尾（经验/资料/索引/风格/偏好检查）。"
            )

        # 任务完成信号：msg_count >= 4 且检测到完成信号
        # 同时触发心跳回顾兜底（即使之前的心跳被跳过）
        COMPLETION_SIGNALS = [
            r"(?:以上就是|就这些|完成了|做完了|搞定了)",
            r"(?:还需要|还有什么|其他问题)(?:吗|么)",
            r"如果没有其他",
            r"告一段落",
            r"到这里",
        ]
        if msg_count >= 4 and assistant_message:
            for pattern in COMPLETION_SIGNALS:
                if re.search(pattern, assistant_message):
                    completion_reminder = "[任务完成] 请执行收尾检查（协议 3）。"
                    if not heartbeat_triggered:
                        completion_reminder += (
                            "\n\n同时执行一次完整经验回顾：\n"
                            "1. **认知更新**：有没有改变了之前认知/理解的发现？\n"
                            "2. **纠正记录**：有没有纠正过方向、理解、方案？为什么错了？\n"
                            "3. **方法沉淀**：有没有形成可复用的方法、框架、流程？\n"
                            "4. **避坑指南**：有没有踩坑、走弯路、犯错？根因是什么？\n"
                            "→ 如有经验 → 写入文件并更新 current-work.json 的 last_review_round"
                        )
                    reminders.append(completion_reminder)
                    break

        system_message = "\n".join(reminders) if reminders else ""
        output_result(continue_=True, system_message=system_message)

    except Exception:
        fail_open()


if __name__ == "__main__":
    main()
