#!/usr/bin/env python3
"""
Phase 2: Claude -p intelligent synthesis.

Generates a prompt from evidence bundle, invokes `claude -p` (Claude Code CLI
non-interactive mode), and parses the structured output.

Fallback: If claude -p fails, use Python heuristics for basic profile.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Optional

from .evidence import EvidenceBundle


def build_system_prompt(lang: str = "en") -> str:
    """Build the system prompt for claude -p synthesis."""

    if lang == "zh":
        return """你是一个用户画像分析专家。你的任务是基于用户与 Claude Code 的对话历史证据，推断并生成用户画像。

## 输出要求

你必须输出一个 JSON 对象，包含以下 key：

1. `profile` — 用户档案（Markdown 格式），包含：
   - 姓名（从证据中获取）
   - 角色（从项目分布和话题推断）
   - 公司/产品（从项目名和对话内容推断）
   - 当前阶段（从活跃项目推断）
   - 负责板块（从项目分布推断）
   - 当前工作重心（从最近活跃项目推断）

2. `writing_style` — 写作风格分析（Markdown 格式），包含：
   - 一句话概括用户的写作风格
   - 表达偏好（从用户消息样本中提取特征）

3. `preferences` — 工作偏好（Markdown 格式），包含：
   - 工作偏好（从对话模式推断）
   - 内容偏好
   - 工具偏好

4. `lessons` — 经验教训表格行（Markdown 表格行格式），每行：
   `| G编号 | 经验内容 | bootstrap分析 | 适用场景 | 关键词1,关键词2 |`

## 关键约束

- 只基于提供的证据推断，不确定的写 "TBD"
- 用中文输出所有内容
- profile 中的 Markdown 结构必须匹配模板格式
- 不要编造不存在的信息
- 经验教训只提取有高置信度证据支持的
- 如果证据包中有"USER SELF-DESCRIPTION"部分，这是用户自己填写的信息，优先级最高。历史分析结果应该补充和验证用户自述，而不是覆盖。
- 项目名称已经过预处理，如仍看到类似文件路径（如 /Users/xxx/... 或 -Users-xxx-...）的名称，请提取有意义的项目名部分
- 输出纯 JSON，不要加 markdown 代码块标记"""

    return """You are a user profile analysis expert. Your task is to infer and generate a user profile based on evidence from the user's conversation history with Claude Code.

## Output Requirements

You must output a JSON object with these keys:

1. `profile` — User profile (Markdown format) containing:
   - Name (from evidence)
   - Role (inferred from project distribution and topics)
   - Company/Product (inferred from project names and conversation content)
   - Current Stage (inferred from active projects)
   - Areas of Responsibility (inferred from project distribution)
   - Current Work Focus (inferred from recently active projects)

2. `writing_style` — Writing style analysis (Markdown format) containing:
   - One-line style summary
   - Expression preferences (extracted from user message samples)

3. `preferences` — Work preferences (Markdown format) containing:
   - Work preferences (inferred from conversation patterns)
   - Content preferences
   - Tool preferences

4. `lessons` — Lesson table rows (Markdown table row format), each row:
   `| G{number} | Lesson content | bootstrap analysis | Applicable scenario | keyword1,keyword2 |`

## Key Constraints

- Only infer from provided evidence, use "TBD" for uncertain items
- Output in English
- Profile Markdown structure must match the template format
- Do not fabricate information that doesn't exist in the evidence
- Only extract lessons with high-confidence evidence support
- If the evidence contains a "USER SELF-DESCRIPTION" section, this is information the user filled in directly and has the highest priority. History analysis should supplement and validate the user's self-description, not override it.
- Project names have been pre-processed. If you still see file-path-like names (e.g., /Users/xxx/... or -Users-xxx-...), extract the meaningful project name part
- Output pure JSON, do not add markdown code block markers"""


def build_user_prompt(evidence: EvidenceBundle) -> str:
    """Build the user prompt containing evidence data."""
    context = evidence.to_prompt_context()

    prompt = f"""Based on the following conversation history analysis, generate the user profile.

{context}

Output a JSON object with keys: profile, writing_style, preferences, lessons.
Each value should be a string containing properly formatted Markdown content.
Output ONLY the JSON object, no other text."""

    return prompt


def invoke_claude(evidence: EvidenceBundle, lang: str = "en") -> Optional[dict]:
    """Invoke claude -p to synthesize user profile from evidence.

    Args:
        evidence: Populated EvidenceBundle
        lang: Language for output

    Returns:
        Dict with keys: profile, writing_style, preferences, lessons
        None if invocation fails
    """
    system_prompt = build_system_prompt(lang)
    user_prompt = build_user_prompt(evidence)

    # Combine prompts for claude -p (single prompt mode)
    full_prompt = f"""<system>
{system_prompt}
</system>

{user_prompt}"""

    try:
        result = subprocess.run(
            ["claude", "-p", full_prompt, "--output-format", "json"],
            capture_output=True,
            text=True,
            timeout=120,
        )

        if result.returncode != 0:
            print(f"    claude -p failed (exit {result.returncode})", file=sys.stderr)
            if result.stderr:
                print(f"    stderr: {result.stderr[:200]}", file=sys.stderr)
            return None

        output = result.stdout.strip()
        if not output:
            print("    claude -p returned empty output", file=sys.stderr)
            return None

        # Parse the JSON output
        # claude --output-format json wraps the response
        try:
            parsed = json.loads(output)
        except json.JSONDecodeError:
            # Try to extract JSON from the response
            parsed = _extract_json_from_text(output)
            if parsed is None:
                print("    Failed to parse claude -p output as JSON", file=sys.stderr)
                return None

        # The response might be wrapped in a result field
        if "result" in parsed and isinstance(parsed["result"], str):
            try:
                inner = json.loads(parsed["result"])
                if isinstance(inner, dict) and "profile" in inner:
                    return inner
            except json.JSONDecodeError:
                # result might contain the text directly
                parsed = _extract_json_from_text(parsed["result"])
                if parsed is None:
                    return None

        if isinstance(parsed, dict) and "profile" in parsed:
            return parsed

        # Try to find the profile data in nested structure
        if isinstance(parsed, dict):
            for key in ["result", "response", "output", "content"]:
                if key in parsed:
                    val = parsed[key]
                    if isinstance(val, dict) and "profile" in val:
                        return val
                    if isinstance(val, str):
                        extracted = _extract_json_from_text(val)
                        if extracted and "profile" in extracted:
                            return extracted

        print("    claude -p output does not contain expected keys", file=sys.stderr)
        return None

    except FileNotFoundError:
        print("    claude command not found", file=sys.stderr)
        return None
    except subprocess.TimeoutExpired:
        print("    claude -p timed out (120s)", file=sys.stderr)
        return None
    except Exception as e:
        print(f"    claude -p error: {e}", file=sys.stderr)
        return None


def _extract_json_from_text(text: str) -> Optional[dict]:
    """Try to extract a JSON object from text that may contain markdown or other wrapping."""
    # Try direct parse first
    try:
        result = json.loads(text)
        if isinstance(result, dict):
            return result
    except json.JSONDecodeError:
        pass

    # Try to find JSON block in markdown code fence
    import re
    json_match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', text, re.DOTALL)
    if json_match:
        try:
            result = json.loads(json_match.group(1))
            if isinstance(result, dict):
                return result
        except json.JSONDecodeError:
            pass

    # Try to find outermost { }
    brace_start = text.find('{')
    if brace_start >= 0:
        # Find matching closing brace
        depth = 0
        for i in range(brace_start, len(text)):
            if text[i] == '{':
                depth += 1
            elif text[i] == '}':
                depth -= 1
                if depth == 0:
                    try:
                        result = json.loads(text[brace_start:i+1])
                        if isinstance(result, dict):
                            return result
                    except json.JSONDecodeError:
                        pass
                    break

    return None


# ── Fallback: Python heuristic synthesis ──────────────────

def heuristic_synthesis(evidence: EvidenceBundle) -> dict:
    """Fallback when claude -p is unavailable: generate basic profile from evidence.

    When user_seeds are available, they override inferred values.

    Returns dict with keys: profile, writing_style, preferences, lessons
    """
    lang = evidence.detected_language
    seeds = evidence.user_seeds

    # Infer role from project distribution and keywords
    role = _infer_role(evidence, lang)
    focus_areas = _infer_focus_areas(evidence, lang)
    products = _infer_products(evidence)

    # Seeds override heuristic inference
    if seeds:
        if seeds.get("role_and_context"):
            # Try to extract role keyword from user's description
            role_text = seeds["role_and_context"]
            role_override = _extract_role_from_seeds(role_text, lang)
            if role_override:
                role = role_override

        if seeds.get("work_activities"):
            # Use work activities as focus areas if available
            activities = seeds["work_activities"].strip()
            if activities:
                focus_areas = [activities]

    if lang == "zh":
        profile = _build_profile_zh(evidence, role, focus_areas, products, seeds)
        style = _build_style_zh(evidence, seeds)
        prefs = _build_preferences_zh(evidence, seeds)
        lessons = _build_lessons_zh(evidence)
    else:
        profile = _build_profile_en(evidence, role, focus_areas, products, seeds)
        style = _build_style_en(evidence, seeds)
        prefs = _build_preferences_en(evidence, seeds)
        lessons = _build_lessons_en(evidence)

    return {
        "profile": profile,
        "writing_style": style,
        "preferences": prefs,
        "lessons": lessons,
    }


def _infer_role(evidence: EvidenceBundle, lang: str) -> str:
    """Infer user role from keywords and projects."""
    kw = evidence.topic_keywords

    role_signals = {
        "developer": ["code", "bug", "api", "function", "class", "test", "deploy",
                       "代码", "函数", "接口", "部署", "调试"],
        "product_manager": ["prd", "product", "feature", "user", "requirement",
                            "产品", "需求", "功能", "用户", "PRD"],
        "designer": ["design", "ui", "ux", "figma", "layout", "设计", "界面"],
        "data_analyst": ["data", "analysis", "dashboard", "metrics", "数据", "分析", "指标"],
        "founder": ["startup", "growth", "strategy", "market", "创业", "增长", "策略", "市场"],
    }

    role_scores = {}
    for role, signals in role_signals.items():
        score = sum(kw.get(s, 0) for s in signals)
        if score > 0:
            role_scores[role] = score

    if not role_scores:
        return "TBD"

    top_role = max(role_scores, key=role_scores.get)

    role_labels = {
        "developer": "Developer" if lang == "en" else "开发者",
        "product_manager": "Product Manager" if lang == "en" else "产品经理",
        "designer": "Designer" if lang == "en" else "设计师",
        "data_analyst": "Data Analyst" if lang == "en" else "数据分析师",
        "founder": "Founder / Entrepreneur" if lang == "en" else "创始人/创业者",
    }

    return role_labels.get(top_role, "TBD")


def _extract_role_from_seeds(role_text: str, lang: str) -> str:
    """Try to extract a role label from user's self-description text."""
    text_lower = role_text.lower()

    role_patterns = {
        "product_manager": ["product manager", "pm", "产品经理", "产品"],
        "developer": ["developer", "engineer", "dev", "开发", "工程师", "程序员"],
        "designer": ["designer", "设计师", "设计"],
        "data_analyst": ["data analyst", "data scientist", "数据分析", "数据"],
        "founder": ["founder", "ceo", "cto", "co-founder", "创始人", "创业"],
        "researcher": ["researcher", "research", "研究员", "研究"],
    }

    role_labels = {
        "product_manager": "Product Manager" if lang == "en" else "产品经理",
        "developer": "Developer" if lang == "en" else "开发者",
        "designer": "Designer" if lang == "en" else "设计师",
        "data_analyst": "Data Analyst" if lang == "en" else "数据分析师",
        "founder": "Founder / Entrepreneur" if lang == "en" else "创始人/创业者",
        "researcher": "Researcher" if lang == "en" else "研究员",
    }

    for role_key, patterns in role_patterns.items():
        for pattern in patterns:
            if pattern in text_lower:
                return role_labels[role_key]

    return ""


def _infer_focus_areas(evidence: EvidenceBundle, lang: str) -> list[str]:
    """Infer areas of focus from active projects."""
    if not evidence.active_projects:
        return ["TBD"]
    # Deduplicate and filter placeholder-like names
    seen = set()
    result = []
    for p in evidence.active_projects[:5]:
        normalized = p.strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
    return result if result else ["TBD"]


def _infer_products(evidence: EvidenceBundle) -> list[str]:
    """Infer product names from project distribution."""
    products = []
    seen = set()
    for project in list(evidence.project_distribution.keys())[:5]:
        # project is already humanized at this point (no longer a path)
        name = project.split("/")[-1] if "/" in project else project
        name = name.strip()
        if name and len(name) > 1 and name not in (".claude", "tmp", "temp") and name not in seen:
            seen.add(name)
            products.append(name)
    return products[:3] if products else ["TBD"]


def _build_profile_zh(evidence: EvidenceBundle, role: str, focus: list, products: list, seeds: dict = None) -> str:
    seeds = seeds or {}
    name = evidence.user_name or seeds.get("name", "") or "TBD"
    product_str = ", ".join(products) if products[0] != "TBD" else "TBD"
    focus_str = "\n".join(f"- {f}" for f in focus)

    # Seeds can provide richer context
    context_line = ""
    if seeds.get("role_and_context"):
        context_line = f"\n<!-- 用户自述：{seeds['role_and_context']} -->"

    work_focus = focus_str
    if seeds.get("work_activities"):
        work_focus = seeds["work_activities"]

    return f"""## 基本信息

- 姓名：{name}
- 角色：{role}
- 公司/产品：{product_str}
- 当前阶段：TBD{context_line}

## 负责板块

{focus_str}

## 当前工作重心
<!-- bootstrap 自动生成，请检查并修正 -->
{work_focus}"""


def _build_profile_en(evidence: EvidenceBundle, role: str, focus: list, products: list, seeds: dict = None) -> str:
    seeds = seeds or {}
    name = evidence.user_name or seeds.get("name", "") or "TBD"
    product_str = ", ".join(products) if products[0] != "TBD" else "TBD"
    focus_str = "\n".join(f"- {f}" for f in focus)

    context_line = ""
    if seeds.get("role_and_context"):
        context_line = f"\n<!-- User self-description: {seeds['role_and_context']} -->"

    work_focus = focus_str
    if seeds.get("work_activities"):
        work_focus = seeds["work_activities"]

    return f"""## Basic Information

- Name: {name}
- Role: {role}
- Company/Product: {product_str}
- Current Stage: TBD{context_line}

## Areas of Responsibility

{focus_str}

## Current Work Focus
<!-- Auto-generated by bootstrap, please review and correct -->
{work_focus}"""


def _build_style_zh(evidence: EvidenceBundle, seeds: dict = None) -> str:
    seeds = seeds or {}
    avg_len = evidence.avg_message_length
    if avg_len > 200:
        style_hint = "偏详细，消息较长"
    elif avg_len > 50:
        style_hint = "简洁务实，适中长度"
    else:
        style_hint = "极简风格，短消息为主"

    # Output style from seeds takes priority
    output_style = seeds.get("output_style", "")
    output_style_map = {
        "default": "直给、务实、因果驱动，多用表格和要点列表，不废话。",
        "detailed": "详尽完整，提供上下文、示例和逐步推理。",
        "casual": "轻松随意，像跟聪明的同事聊天。",
    }
    if output_style in output_style_map:
        style_hint = output_style_map[output_style]
    elif output_style and output_style not in output_style_map:
        style_hint = output_style
    else:
        # Fallback to collaboration style
        collab_style = seeds.get("collaboration_style", "")
        collab_map = {
            "direct": "直接高效，减少确认，直奔结果",
            "thorough": "先理解再产出，注重准确性",
            "challenger": "对等讨论，主动质疑，帮助发现盲点",
            "teacher": "边做边学，解释思路和推理过程",
        }
        if collab_style in collab_map:
            style_hint = collab_map[collab_style]
        elif collab_style and collab_style not in collab_map:
            style_hint = collab_style

    # Expression preferences from seeds
    prefs_text = "- 待补充"
    if seeds.get("preferences_and_tools"):
        prefs_text = seeds["preferences_and_tools"]

    return f"""**一句话概括**：{style_hint}

### 表达偏好

{prefs_text}"""


def _build_style_en(evidence: EvidenceBundle, seeds: dict = None) -> str:
    seeds = seeds or {}
    avg_len = evidence.avg_message_length
    if avg_len > 200:
        style_hint = "Detailed and thorough, longer messages"
    elif avg_len > 50:
        style_hint = "Concise and pragmatic, moderate length"
    else:
        style_hint = "Minimalist style, short messages"

    # Output style from seeds takes priority
    output_style = seeds.get("output_style", "")
    output_style_map = {
        "default": "Direct, concise, causality-driven. Tables and bullet points. No filler.",
        "detailed": "Thorough and explanatory. Context, examples, and step-by-step reasoning.",
        "casual": "Casual and conversational. Like chatting with a smart colleague.",
    }
    if output_style in output_style_map:
        style_hint = output_style_map[output_style]
    elif output_style and output_style not in output_style_map:
        style_hint = output_style
    else:
        # Fallback to collaboration style
        collab_style = seeds.get("collaboration_style", "")
        collab_map = {
            "direct": "Direct and efficient, skip confirmations, get to results",
            "thorough": "Understand first, then deliver, prioritize accuracy",
            "challenger": "Discuss as equals, proactively challenge ideas, find blind spots",
            "teacher": "Learn together, explain reasoning and thought process",
        }
        if collab_style in collab_map:
            style_hint = collab_map[collab_style]
        elif collab_style and collab_style not in collab_map:
            style_hint = collab_style

    prefs_text = "- TBD"
    if seeds.get("preferences_and_tools"):
        prefs_text = seeds["preferences_and_tools"]

    return f"""**One-line summary**: {style_hint}

### Expression Preferences

{prefs_text}"""


def _build_preferences_zh(evidence: EvidenceBundle, seeds: dict = None) -> str:
    seeds = seeds or {}
    prefs = []
    if evidence.active_projects:
        prefs.append(f"主要工作在 {', '.join(evidence.active_projects[:3])} 项目")
    prefs.append("待补充")

    # Tool preferences from seeds
    tool_prefs = "- 待补充"
    if seeds.get("preferences_and_tools"):
        tool_prefs = seeds["preferences_and_tools"]

    return "## 工作偏好\n\n" + "\n".join(f"- {p}" for p in prefs) + f"""

## 内容偏好

- 待补充

## 工具偏好

{tool_prefs}"""


def _build_preferences_en(evidence: EvidenceBundle, seeds: dict = None) -> str:
    seeds = seeds or {}
    prefs = []
    if evidence.active_projects:
        prefs.append(f"Primarily works on {', '.join(evidence.active_projects[:3])} projects")
    prefs.append("TBD")

    tool_prefs = "- TBD"
    if seeds.get("preferences_and_tools"):
        tool_prefs = seeds["preferences_and_tools"]

    return "## Work Preferences\n\n" + "\n".join(f"- {p}" for p in prefs) + f"""

## Content Preferences

- TBD

## Tool Preferences

{tool_prefs}"""


def _build_lessons_zh(evidence: EvidenceBundle) -> str:
    """Build lesson table rows from learning candidates."""
    if not evidence.learning_candidates:
        return ""

    rows = []
    for i, candidate in enumerate(evidence.learning_candidates[:10], 1):
        summary = candidate.get("summary", "").replace("|", "\\|")[:80]
        ctype = candidate.get("type", "unknown")
        rows.append(f"| G{i} | {summary} | bootstrap分析 | {ctype} | bootstrap |")

    return "\n".join(rows)


def _build_lessons_en(evidence: EvidenceBundle) -> str:
    """Build lesson table rows from learning candidates."""
    if not evidence.learning_candidates:
        return ""

    rows = []
    for i, candidate in enumerate(evidence.learning_candidates[:10], 1):
        summary = candidate.get("summary", "").replace("|", "\\|")[:80]
        ctype = candidate.get("type", "unknown")
        rows.append(f"| G{i} | {summary} | bootstrap analysis | {ctype} | bootstrap |")

    return "\n".join(rows)
