#!/usr/bin/env python3
"""
Transcript JSONL 解析模块

解析 Claude Code 的 transcript JSONL 文件，提取对话内容。
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Optional


def parse_transcript(path: str | Path) -> list[dict]:
    """
    解析 transcript JSONL 文件，返回结构化对话列表。

    返回: [{"role": "user"|"assistant", "content": str, "timestamp": str}]
    """
    path = Path(path)
    if not path.exists():
        return []

    messages = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    msg = _extract_message(entry)
                    if msg:
                        messages.append(msg)
                except json.JSONDecodeError:
                    continue
    except IOError:
        return []

    return messages


def _extract_message(entry: dict) -> Optional[dict]:
    """从 JSONL entry 中提取消息"""
    # Claude Code transcript 格式可能有多种
    # 格式 1: {"type": "human"/"assistant", "message": {...}}
    # 格式 2: {"role": "user"/"assistant", "content": ...}
    # 格式 3: 直接 API 格式

    role = None
    content = ""
    timestamp = entry.get("timestamp", "")

    if "type" in entry:
        type_ = entry["type"]
        if type_ in ("human", "user"):
            role = "user"
        elif type_ == "assistant":
            role = "assistant"
        else:
            return None

        # 尝试提取内容
        msg = entry.get("message", entry)
        content = _extract_content(msg)

    elif "role" in entry:
        role = "user" if entry["role"] in ("human", "user") else entry["role"]
        content = _extract_content(entry)

    if not role or not content:
        return None

    return {"role": role, "content": content, "timestamp": timestamp}


def _extract_content(msg: dict) -> str:
    """从消息对象中提取文本内容"""
    # 直接字符串
    if isinstance(msg.get("content"), str):
        return msg["content"]

    # Content blocks 数组
    if isinstance(msg.get("content"), list):
        parts = []
        for block in msg["content"]:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(block.get("text", ""))
                elif block.get("type") == "tool_use":
                    parts.append(f"[调用工具: {block.get('name', '?')}]")
        return "\n".join(parts)

    # message 字段嵌套
    if isinstance(msg.get("message"), dict):
        return _extract_content(msg["message"])

    return ""


def get_recent_turns(path: str | Path, n: int = 5) -> list[dict]:
    """
    获取 transcript 中最近 n 轮对话（一轮 = user + assistant）。

    返回: 最近 n 轮的消息列表（最多 2*n 条消息）
    """
    messages = parse_transcript(path)
    if not messages:
        return []

    # 从后往前找 n 轮
    turns_found = 0
    start_idx = len(messages)

    for i in range(len(messages) - 1, -1, -1):
        if messages[i]["role"] == "user":
            turns_found += 1
            if turns_found >= n:
                start_idx = i
                break

    # 修复：当 n > 实际轮数时，start_idx 未更新，返回全部消息
    if start_idx == len(messages):
        start_idx = 0

    return messages[start_idx:]


def count_turns(path: str | Path) -> int:
    """统计对话轮数（用户消息数）"""
    messages = parse_transcript(path)
    return sum(1 for m in messages if m["role"] == "user")


def extract_user_requests(path: str | Path, max_count: int = 5) -> list[str]:
    """提取用户请求摘要（前 max_count 条用户消息，截断到 100 字）"""
    messages = parse_transcript(path)
    requests = []
    for m in messages:
        if m["role"] == "user" and m["content"].strip():
            text = m["content"].strip()
            # 截断长消息
            if len(text) > 100:
                text = text[:100] + "..."
            requests.append(text)
            if len(requests) >= max_count:
                break
    return requests


def extract_assistant_outputs(path: str | Path, last_n: int = 3) -> list[str]:
    """提取最后 n 条 assistant 输出摘要（截断到 150 字）"""
    messages = parse_transcript(path)
    assistant_msgs = [m for m in messages if m["role"] == "assistant" and m["content"].strip()]

    outputs = []
    for m in assistant_msgs[-last_n:]:
        text = m["content"].strip()
        if len(text) > 150:
            text = text[:150] + "..."
        outputs.append(text)
    return outputs
