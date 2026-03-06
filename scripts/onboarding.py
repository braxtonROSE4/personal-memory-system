#!/usr/bin/env python3
"""
Onboarding Interview — Interactive CLI setup for Personal Memory System.

Runs 7 questions (Q0-Q6) to collect user profile information:
- Q0: Language preference
- Q1: Name (skipped if --name provided)
- Q2: Role and work context
- Q3: Daily work activities
- Q4: Collaboration style preference
- Q5: Output style preference
- Q6: Preferences and tools

Results are:
1. Written directly to _me/*.md files (immediate effect)
2. Saved as .interview-seeds.json for bootstrap to use
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

# Add parent directory for imports
SCRIPT_DIR = Path(__file__).parent
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(REPO_ROOT))

from core.bootstrap.writer import is_at_default


# ── Question definitions (bilingual) ─────────────────────────────────

QUESTIONS = {
    "q0_lang": {
        # Q0 is always in English
        "en": {
            "prompt": "What language do you prefer to work in?",
            "guide": None,
            "options": {
                "A": ("English", "en"),
                "B": ("中文", "zh"),
                "C": ("日本語", "ja"),
                "D": ("Other (type your language)", None),
            },
        },
    },
    "q1_name": {
        "en": {
            "prompt": "What's your name?",
            "guide": None,
        },
        "zh": {
            "prompt": "你叫什么名字？",
            "guide": None,
        },
    },
    "q2_role": {
        "en": {
            "prompt": "Tell me about your role and what you're working on.",
            "guide": (
                "To help Claude understand your context, try to include:\n"
                "  · Your role (e.g., PM, developer, founder, researcher)\n"
                "  · What product/company/project you're working on\n"
                "  · Your team size or if you're solo\n\n"
                '  Example: "I\'m a product manager at a startup building an AI browser\n'
                '           called ego. Small team of 5, I handle product strategy and PRD writing."'
            ),
        },
        "zh": {
            "prompt": "你的角色是什么？在做什么产品/项目？",
            "guide": (
                "试着包含以下信息，帮助 Claude 更好理解你的工作背景：\n"
                "  · 你的角色（产品经理、开发者、创始人、研究员…）\n"
                "  · 你在做什么产品/公司/项目\n"
                "  · 团队规模，或者你是独立工作\n\n"
                '  例如："产品经理，在一个 5 人创业团队做一个叫 ego 的 AI 浏览器，\n'
                '        我主要负责产品策略和 PRD 撰写。"'
            ),
        },
    },
    "q3_work": {
        "en": {
            "prompt": "What does a typical work week look like for you? (select all that apply)",
            "guide": "Enter letters separated by commas (e.g., A,C,E):",
            "options": {
                "A": ("Writing PRDs / product specs", "PRD writing, product specs"),
                "B": ("Competitive analysis / market research", "competitive analysis, market research"),
                "C": ("Growth strategy / user acquisition", "growth strategy, user acquisition"),
                "D": ("Engineering / coding", "engineering, coding"),
                "E": ("Content writing / copywriting", "content writing, copywriting"),
                "F": ("Data analysis / reporting", "data analysis, reporting"),
                "G": ("Project / team management", "project management, team management"),
            },
            "multi_select": True,
        },
        "zh": {
            "prompt": "你每周的工作内容大概是什么样的？（多选）",
            "guide": "输入字母，用逗号分隔（如 A,C,E）：",
            "options": {
                "A": ("写 PRD / 产品文档", "写 PRD、产品文档"),
                "B": ("竞品分析 / 市场调研", "竞品分析、市场调研"),
                "C": ("增长策略 / 用户获取", "增长策略、用户获取"),
                "D": ("写代码 / 技术开发", "写代码、技术开发"),
                "E": ("内容创作 / 文案", "内容创作、文案"),
                "F": ("数据分析 / 报告", "数据分析、报告"),
                "G": ("项目管理 / 团队管理", "项目管理、团队管理"),
            },
            "multi_select": True,
        },
    },
    "q4_style": {
        "en": {
            "prompt": "How do you want Claude to help you? What's your ideal collaboration style?",
            "guide": "Think about both WHAT and HOW:",
            "options": {
                "A": (
                    "Give me answers directly — I know what I want, just execute.",
                    "direct",
                ),
                "B": (
                    "Ask clarifying questions first, then give thorough answers.",
                    "thorough",
                ),
                "C": (
                    "Challenge my ideas — push back when you see issues.",
                    "challenger",
                ),
                "D": (
                    "Teach me as we go — explain your reasoning.",
                    "teacher",
                ),
            },
        },
        "zh": {
            "prompt": "你希望 Claude 怎么和你协作？",
            "guide": "想一想你理想中的 AI 助手应该是什么样的：",
            "options": {
                "A": (
                    "直接给方案，少问问题 — 我很清楚我要什么，帮我高效执行",
                    "direct",
                ),
                "B": (
                    "先理解需求再给方案 — 可以多问几个问题确保准确",
                    "thorough",
                ),
                "C": (
                    "像同事一样讨论 — 主动质疑我的想法，帮我发现盲点",
                    "challenger",
                ),
                "D": (
                    "边做边教 — 解释你的思路，帮我学到新东西",
                    "teacher",
                ),
            },
        },
    },
    "q5_output": {
        "en": {
            "prompt": "What output style do you prefer from Claude?",
            "guide": None,
            "options": {
                "A": (
                    "Direct and efficient (Recommended) — concise, tables and bullets, no fluff",
                    "default",
                ),
                "B": (
                    "Detailed and thorough — comprehensive with examples and context",
                    "detailed",
                ),
                "C": (
                    "Casual and conversational — informal, like chatting with a colleague",
                    "casual",
                ),
            },
        },
        "zh": {
            "prompt": "你希望 Claude 用什么风格输出内容？",
            "guide": None,
            "options": {
                "A": (
                    "直接高效（推荐）— 简洁，多用表格和要点，不废话",
                    "default",
                ),
                "B": (
                    "详尽完整 — 详细解释，附带示例和上下文",
                    "detailed",
                ),
                "C": (
                    "轻松随意 — 非正式，像跟同事聊天",
                    "casual",
                ),
            },
        },
    },
    "q6_prefs": {
        "en": {
            "prompt": "Any specific preferences or things you want Claude to avoid? (optional, Enter to skip)",
            "guide": (
                "This helps Claude match your personal style. For example:\n"
                "  · Language/tone: 'Don't be too formal' or 'Use technical terms freely'\n"
                "  · Format: 'I prefer bullet points over paragraphs' or 'Always use tables'\n"
                "  · Things to avoid: 'Don't use corporate jargon' or 'Skip the pleasantries'\n"
                "  · Tools you use: 'I work in Notion and Figma' or 'I use 飞书 for docs'"
            ),
        },
        "zh": {
            "prompt": "你有什么特别的偏好或禁忌？（可选，回车跳过）",
            "guide": (
                "这些信息帮 Claude 匹配你的个人风格，比如：\n"
                '  · 语言/语气："不要太正式" 或 "可以用专业术语"\n'
                '  · 格式偏好："我喜欢用表格" 或 "给我要点列表而不是长段落"\n'
                '  · 要避免的："不要用公司黑话" 或 "别用破折号连接句子"\n'
                '  · 常用工具："我用 Notion 和飞书" 或 "代码在 GitHub 上"'
            ),
        },
    },
}

# Messages in both languages
MESSAGES = {
    "en": {
        "header": (
            "━" * 45 + "\n"
            "  Personal Memory System — Setup\n"
            + "━" * 45
        ),
        "intro": (
            "  Let's set up your profile so Claude can work with you better.\n"
            "  This takes about 1-2 minutes. Press Enter to skip any question.\n"
            "  Press Ctrl+C to skip the entire setup."
        ),
        "lang_switched": "[Language set to English]",
        "custom_option": "E) Custom (type your own)",
        "done_header": "✅ Setup complete! Files written:",
        "done_profile": "   · _me/profile.md — role, product, work focus",
        "done_style": "   · _me/writing-style.md — collaboration style, expression preferences",
        "done_prefs": "   · _me/preferences.md — tools, format preferences",
        "done_bootstrap": (
            "\n   Analyzing your conversation history in the background (~1-2 min)...\n"
            "   You'll be notified when it's done next time you open Claude Code."
        ),
        "skipped": "  Setup skipped.",
        "nothing_written": "  No answers provided — files unchanged.",
    },
    "zh": {
        "header": (
            "━" * 45 + "\n"
            "  个人记忆系统 — 初始设置\n"
            + "━" * 45
        ),
        "intro": (
            "  让我们设置你的个人档案，这样 Claude 能更好地和你协作。\n"
            "  大约需要 1-2 分钟，按回车可以跳过任何问题。\n"
            "  按 Ctrl+C 跳过整个设置。"
        ),
        "lang_switched": "[语言已切换为中文]",
        "custom_option": "E) 自定义（输入你自己的描述）",
        "done_header": "✅ 配置完成！已写入：",
        "done_profile": "   · _me/profile.md — 角色、产品、工作重心",
        "done_style": "   · _me/writing-style.md — 协作风格、表达偏好",
        "done_prefs": "   · _me/preferences.md — 工具、格式偏好",
        "done_bootstrap": (
            "\n   后台正在分析你的会话历史，进一步完善画像（约 1-2 分钟）...\n"
            "   下次打开 Claude Code 时会通知你分析结果。"
        ),
        "skipped": "  设置已跳过。",
        "nothing_written": "  没有输入任何回答 — 文件未修改。",
    },
}

# ── Output style content mappings ──────────────────────────────────

OUTPUT_STYLES = {
    "default": {
        "en": {
            "summary": "Direct, concise, causality-driven. Tables and bullet points. No filler.",
            "expression_preferences": (
                "- **Tables for comparison**: Use tables when comparing options, features, or trade-offs\n"
                "- **Bullet points over paragraphs**: Structure information as lists, not prose\n"
                "- **Bold key decisions**: Highlight critical decisions and constraints in **bold**\n"
                "- **Judgment first, details after**: Lead with the conclusion, then expand\n"
                "- **Causal chains**: Show \"because X, therefore Y\" reasoning for decisions\n"
                "- **Inline annotations**: Use parentheses for disambiguation and boundary notes"
            ),
        },
        "zh": {
            "summary": "直给、务实、因果驱动，多用表格和要点列表，不废话。",
            "expression_preferences": (
                "- **表格做对比**：比较选项、功能、优劣时用表格\n"
                "- **要点列表代替段落**：用列表组织信息，不写大段文字\n"
                "- **加粗关键决策**：核心决策和约束用 **加粗** 标出\n"
                "- **判断先行**：先给结论，再展开细节\n"
                "- **因果链**：每个决策带\"因为 X，所以 Y\"推导\n"
                "- **括号内联注释**：用括号做消歧义和边界补充"
            ),
        },
    },
    "detailed": {
        "en": {
            "summary": "Thorough and explanatory. Context, examples, and step-by-step reasoning.",
            "expression_preferences": (
                "- **Context before action**: Explain why before showing how\n"
                "- **Examples for clarity**: Include concrete examples for abstract concepts\n"
                "- **Step-by-step for procedures**: Number steps explicitly\n"
                "- **Section headings**: Use clear headings to organize longer responses\n"
                "- **Trade-off analysis**: When recommending, explain what was considered and why"
            ),
        },
        "zh": {
            "summary": "详尽完整，提供上下文、示例和逐步推理。",
            "expression_preferences": (
                "- **先交代背景再行动**：先解释为什么，再说怎么做\n"
                "- **示例辅助理解**：抽象概念配具体例子\n"
                "- **步骤编号**：操作步骤明确编号\n"
                "- **章节标题**：长回复用标题分段\n"
                "- **权衡分析**：推荐方案时说明考虑了什么、为什么选这个"
            ),
        },
    },
    "casual": {
        "en": {
            "summary": "Casual and conversational. Like chatting with a smart colleague.",
            "expression_preferences": (
                "- **Informal tone**: Conversational, not academic or corporate\n"
                "- **Short sentences**: Keep it punchy and easy to scan\n"
                "- **Direct opinions**: Give your take, not just neutral analysis\n"
                "- **Minimal formatting**: Use formatting sparingly, let the text flow"
            ),
        },
        "zh": {
            "summary": "轻松随意，像跟聪明的同事聊天。",
            "expression_preferences": (
                "- **口语化**：对话感强，不学术不正式\n"
                "- **短句为主**：简洁有力，方便扫读\n"
                "- **直给观点**：给你的判断，不只是中立分析\n"
                "- **少用格式**：格式克制，让文字自然流动"
            ),
        },
    },
}


def _get_q(question_key: str, lang: str) -> dict:
    """Get question definition for a language, with English fallback."""
    q = QUESTIONS[question_key]
    return q.get(lang, q.get("en", {}))


def _ask(prompt: str, guide: Optional[str] = None) -> str:
    """Ask a question and return the user's answer. Empty string if skipped."""
    print()
    print(f"  {prompt}")
    if guide:
        print()
        for line in guide.split("\n"):
            print(f"      {line}")
    print()
    try:
        answer = input("> ").strip()
    except EOFError:
        answer = ""
    return answer


def _ask_options(prompt: str, guide: Optional[str], options: dict,
                 custom_label: str = "E) Custom") -> tuple:
    """Ask a multiple-choice question.

    Returns (option_key, option_value) where option_key is A/B/C/D/E
    and option_value is the mapped value, or custom text for E.
    """
    print()
    print(f"  {prompt}")
    if guide:
        print(f"\n      {guide}")
    print()
    for key, (label, _value) in options.items():
        print(f"      {key}) {label}")
    print(f"      {custom_label}")
    print()

    try:
        answer = input("> ").strip().upper()
    except EOFError:
        return ("", "")

    if not answer:
        return ("", "")

    if answer in options:
        return (answer, options[answer][1])

    # Treat as custom text if it's E or any non-option input
    if answer == "E":
        # Ask for custom input
        try:
            custom = input("  > ").strip()
        except EOFError:
            custom = ""
        return ("E", custom)

    # User typed something that's not A-E, treat as custom text
    return ("E", answer)


def _ask_multi_select(prompt: str, guide: Optional[str], options: dict,
                      custom_label: str = "H) Other") -> list:
    """Ask a multi-select question. User enters comma-separated letters.

    Returns list of selected value strings.
    """
    print()
    print(f"  {prompt}")
    if guide:
        print(f"\n      {guide}")
    print()
    for key, (label, _value) in options.items():
        print(f"      {key}) {label}")
    print(f"      {custom_label}")
    print()

    try:
        answer = input("> ").strip().upper()
    except EOFError:
        return []

    if not answer:
        return []

    selected = []
    parts = [p.strip() for p in answer.replace(" ", ",").split(",") if p.strip()]
    for part in parts:
        if part in options:
            selected.append(options[part][1])
        else:
            # Treat as request for custom input
            try:
                custom = input("  > ").strip()
                if custom:
                    selected.append(custom)
            except EOFError:
                pass

    return selected


# ── Core functions ─────────────────────────────────────────────────────

def run_onboarding(install_dir: Path, user_name: str = "") -> dict:
    """Run the interactive onboarding interview.

    Args:
        install_dir: PMS install directory
        user_name: Pre-provided name (from --name flag), skips Q1 if set

    Returns:
        dict with keys:
            language, name, role_and_context, work_activities,
            collaboration_style, preferences_and_tools,
            completed, skipped
    """
    seeds = {
        "language": "en",
        "name": user_name,
        "role_and_context": "",
        "work_activities": "",
        "collaboration_style": "",
        "output_style": "",
        "preferences_and_tools": "",
        "completed": False,
        "skipped": False,
    }

    # Non-TTY: skip entirely
    if not sys.stdin.isatty():
        seeds["skipped"] = True
        return seeds

    try:
        # Show header (always English)
        print()
        print(MESSAGES["en"]["header"])
        print(MESSAGES["en"]["intro"])

        # Q0: Language (always English)
        q0 = _get_q("q0_lang", "en")
        _key, lang_value = _ask_options(
            f"[0/5] {q0['prompt']}",
            q0.get("guide"),
            q0["options"],
            custom_label="E) Other (type your language)",
        )

        if lang_value is None:
            # User chose D (Other) — _ask_options would have prompted
            lang = _key  # the custom text
            if not lang:
                lang = "en"
        elif lang_value:
            lang = lang_value
        else:
            lang = "en"  # default

        seeds["language"] = lang

        # Use the selected language for messages
        msg_lang = lang if lang in MESSAGES else "en"
        print()
        print(f"  {MESSAGES[msg_lang]['lang_switched']}")

        # Total questions counter (0-indexed, Q0 was 0)
        q_num = 1
        total_qs = 6

        # Q1: Name (skip if already provided)
        if not user_name:
            q1 = _get_q("q1_name", lang)
            answer = _ask(f"[{q_num}/{total_qs}] {q1['prompt']}", q1.get("guide"))
            if answer:
                seeds["name"] = answer
            q_num += 1
        else:
            seeds["name"] = user_name
            q_num += 1

        # Q2: Role and context
        q2 = _get_q("q2_role", lang)
        answer = _ask(f"[{q_num}/{total_qs}] {q2['prompt']}", q2.get("guide"))
        if answer:
            seeds["role_and_context"] = answer
        q_num += 1

        # Q3: Work activities (multi-select)
        q3 = _get_q("q3_work", lang)
        custom_label = "H) Other" if lang != "zh" else "H) 其他（自定义）"
        selections = _ask_multi_select(
            f"[{q_num}/{total_qs}] {q3['prompt']}",
            q3.get("guide"),
            q3["options"],
            custom_label=custom_label,
        )
        if selections:
            seeds["work_activities"] = ", ".join(selections)
        q_num += 1

        # Q4: Collaboration style
        q4 = _get_q("q4_style", lang)
        custom_label = MESSAGES[msg_lang].get("custom_option", "E) Custom")
        _key, style_value = _ask_options(
            f"[{q_num}/{total_qs}] {q4['prompt']}",
            q4.get("guide"),
            q4["options"],
            custom_label=custom_label,
        )
        if style_value:
            seeds["collaboration_style"] = style_value
        q_num += 1

        # Q5: Output style
        q5 = _get_q("q5_output", lang)
        custom_label = MESSAGES[msg_lang].get("custom_option", "E) Custom")
        _key, output_value = _ask_options(
            f"[{q_num}/{total_qs}] {q5['prompt']}",
            q5.get("guide"),
            q5["options"],
            custom_label=custom_label,
        )
        if output_value:
            seeds["output_style"] = output_value
        else:
            seeds["output_style"] = "default"
        q_num += 1

        # Q6: Preferences and tools
        q6 = _get_q("q6_prefs", lang)
        answer = _ask(f"[{q_num}/{total_qs}] {q6['prompt']}", q6.get("guide"))
        if answer:
            seeds["preferences_and_tools"] = answer

        seeds["completed"] = True

    except KeyboardInterrupt:
        print("\n")
        seeds["skipped"] = True
        return seeds

    return seeds


def write_seeds_to_files(install_dir: Path, seeds: dict, lang: str = "en"):
    """Write onboarding answers directly to _me/*.md files.

    Only writes to files that are still at template defaults (using is_at_default).
    Replaces TBD placeholders with user's answers while preserving markdown structure.
    """
    me_dir = install_dir / "_me"
    if not me_dir.exists():
        return

    written_files = []

    # Check which fields have content
    has_name = bool(seeds.get("name"))
    has_role = bool(seeds.get("role_and_context"))
    has_work = bool(seeds.get("work_activities"))
    has_style = bool(seeds.get("collaboration_style"))
    has_output = bool(seeds.get("output_style"))
    has_prefs = bool(seeds.get("preferences_and_tools"))

    has_anything = has_name or has_role or has_work or has_style or has_output or has_prefs

    if not has_anything:
        return written_files

    # ── profile.md ────────────────────────────────────────────────
    profile_path = me_dir / "profile.md"
    if profile_path.exists() and is_at_default(profile_path):
        try:
            content = profile_path.read_text(encoding="utf-8")
            modified = False

            if has_name:
                # Replace name placeholder
                for pattern in ["TBD", "待补充"]:
                    # Find the name line and replace first TBD
                    for marker in [f"- 姓名：{pattern}", f"- Name: {pattern}"]:
                        if marker in content:
                            content = content.replace(
                                marker,
                                marker.replace(pattern, seeds["name"]),
                                1,
                            )
                            modified = True
                            break

            if has_role:
                role_text = seeds["role_and_context"]
                # Try to extract role for the role field
                role_label = _extract_simple_role(role_text, lang)
                if role_label:
                    for marker in ["- 角色：TBD", "- Role: TBD",
                                   "- 角色：待补充", "- Role: 待补充",
                                   "- 角色：\n", "- Role: \n",
                                   "- 角色：", "- Role: "]:
                        if marker in content:
                            # Handle markers that end with newline vs end of field
                            if marker.endswith("\n"):
                                replacement = marker.rstrip("\n").rsplit("：", 1)[0] + "：" + role_label + "\n" \
                                    if "：" in marker else marker.rstrip("\n").rsplit(": ", 1)[0] + ": " + role_label + "\n"
                            else:
                                sep = "：" if "：" in marker else ": "
                                replacement = marker.split(sep)[0] + sep + role_label
                            content = content.replace(marker, replacement, 1)
                            modified = True
                            break

            if has_work:
                # Replace work focus TBD
                for marker in ["- TBD", "- 待补充"]:
                    # Find work focus section and replace
                    for section_header in ["## 当前工作重心", "## Current Work Focus"]:
                        if section_header in content:
                            idx = content.index(section_header)
                            rest = content[idx:]
                            if marker in rest:
                                # Replace first TBD after the header
                                parts = rest.split(marker, 1)
                                if len(parts) == 2:
                                    content = (
                                        content[:idx]
                                        + parts[0]
                                        + "- " + seeds["work_activities"]
                                        + parts[1]
                                    )
                                    modified = True
                                    break

            if modified:
                profile_path.write_text(content, encoding="utf-8")
                written_files.append("profile.md")
        except IOError:
            pass

    # ── writing-style.md ──────────────────────────────────────────
    style_path = me_dir / "writing-style.md"
    if style_path.exists() and is_at_default(style_path):
        try:
            content = style_path.read_text(encoding="utf-8")
            modified = False

            # Determine one-line summary: output_style takes priority, collaboration_style as fallback
            summary_text = ""
            if has_output:
                output_key = seeds["output_style"]
                style_data = OUTPUT_STYLES.get(output_key, {}).get(lang, OUTPUT_STYLES.get(output_key, {}).get("en", {}))
                if style_data:
                    summary_text = style_data.get("summary", "")
            if not summary_text and has_style:
                style = seeds["collaboration_style"]
                style_map_zh = {
                    "direct": "直接高效，减少确认，直奔结果",
                    "thorough": "先理解再产出，注重准确性",
                    "challenger": "对等讨论，主动质疑，帮助发现盲点",
                    "teacher": "边做边学，解释思路和推理过程",
                }
                style_map_en = {
                    "direct": "Direct and efficient, skip confirmations, get to results",
                    "thorough": "Understand first, then deliver, prioritize accuracy",
                    "challenger": "Discuss as equals, proactively challenge ideas, find blind spots",
                    "teacher": "Learn together, explain reasoning and thought process",
                }
                style_map = style_map_zh if lang == "zh" else style_map_en
                summary_text = style_map.get(style, style)

            if summary_text:
                for marker in ["TBD", "待补充"]:
                    for prefix in ["**一句话概括**：", "**One-line summary**: ",
                                   "**一句话概括**:", "**One-line summary**:"]:
                        target = prefix + marker
                        if target in content:
                            content = content.replace(target, prefix + summary_text, 1)
                            modified = True
                            break

            # Expression preferences: output_style provides structured content,
            # user's free-text prefs are appended
            import re
            expr_prefs_parts = []
            if has_output:
                output_key = seeds["output_style"]
                style_data = OUTPUT_STYLES.get(output_key, {}).get(lang, OUTPUT_STYLES.get(output_key, {}).get("en", {}))
                if style_data and style_data.get("expression_preferences"):
                    expr_prefs_parts.append(style_data["expression_preferences"])
            if has_prefs:
                expr_prefs_parts.append(seeds["preferences_and_tools"])

            if expr_prefs_parts:
                prefs_text = "\n".join(expr_prefs_parts)
                for section_name in ["### 表达偏好", "### Expression Preferences"]:
                    if section_name in content:
                        pattern = re.escape(section_name) + r'\n\n.*?(?=\n###|\n---|\Z)'
                        match = re.search(pattern, content, re.DOTALL)
                        if match:
                            old_section = match.group()
                            new_section = f"{section_name}\n\n{prefs_text}"
                            content = content.replace(old_section, new_section, 1)
                            modified = True
                            break

            if modified:
                style_path.write_text(content, encoding="utf-8")
                written_files.append("writing-style.md")
        except IOError:
            pass

    # ── preferences.md ────────────────────────────────────────────
    prefs_path = me_dir / "preferences.md"
    if prefs_path.exists() and is_at_default(prefs_path):
        try:
            content = prefs_path.read_text(encoding="utf-8")
            modified = False

            if has_prefs:
                prefs_text = seeds["preferences_and_tools"]
                # Replace TBD in tool preferences section
                for section_header in ["## 工具偏好", "## Tool Preferences"]:
                    if section_header in content:
                        import re
                        pattern = re.escape(section_header) + r'\n\n- (?:TBD|待补充)'
                        match = re.search(pattern, content)
                        if match:
                            content = content.replace(
                                match.group(),
                                f"{section_header}\n\n- {prefs_text}",
                                1,
                            )
                            modified = True
                            break

            if has_work:
                work_text = seeds["work_activities"]
                # Replace TBD in work preferences
                for section_header in ["## 工作偏好", "## Work Preferences"]:
                    if section_header in content:
                        import re
                        pattern = re.escape(section_header) + r'\n\n- (?:TBD|待补充)'
                        match = re.search(pattern, content)
                        if match:
                            content = content.replace(
                                match.group(),
                                f"{section_header}\n\n- {work_text}",
                                1,
                            )
                            modified = True
                            break

            if modified:
                prefs_path.write_text(content, encoding="utf-8")
                written_files.append("preferences.md")
        except IOError:
            pass

    return written_files


def save_seeds_file(install_dir: Path, seeds: dict):
    """Save seeds as .interview-seeds.json for bootstrap to consume."""
    seeds_path = install_dir / ".interview-seeds.json"
    try:
        seeds_path.write_text(
            json.dumps(seeds, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except IOError as e:
        print(f"  Warning: could not save seeds file: {e}")


def _extract_simple_role(text: str, lang: str) -> str:
    """Extract a role label from user's free-text description."""
    text_lower = text.lower()

    role_patterns = {
        "product_manager": ["product manager", "pm", "产品经理", "产品"],
        "developer": ["developer", "engineer", "dev", "开发", "工程师", "程序员"],
        "designer": ["designer", "设计师", "设计"],
        "data_analyst": ["data analyst", "data scientist", "数据分析", "数据"],
        "founder": ["founder", "ceo", "cto", "co-founder", "创始人", "创业"],
        "researcher": ["researcher", "research", "研究员", "研究"],
    }

    role_labels = {
        "product_manager": "产品经理" if lang == "zh" else "Product Manager",
        "developer": "开发者" if lang == "zh" else "Developer",
        "designer": "设计师" if lang == "zh" else "Designer",
        "data_analyst": "数据分析师" if lang == "zh" else "Data Analyst",
        "founder": "创始人/创业者" if lang == "zh" else "Founder / Entrepreneur",
        "researcher": "研究员" if lang == "zh" else "Researcher",
    }

    for role_key, patterns in role_patterns.items():
        for pattern in patterns:
            if pattern in text_lower:
                return role_labels[role_key]

    return ""


def print_results(seeds: dict, lang: str = "en"):
    """Print the completion summary."""
    msg_lang = lang if lang in MESSAGES else "en"
    msgs = MESSAGES[msg_lang]

    has_anything = any(
        seeds.get(k)
        for k in ("name", "role_and_context", "work_activities",
                   "collaboration_style", "output_style", "preferences_and_tools")
    )

    if seeds.get("skipped"):
        print(msgs["skipped"])
        return

    if not has_anything:
        print(msgs["nothing_written"])
        return

    print()
    print(msgs["done_header"])
    if seeds.get("name") or seeds.get("role_and_context") or seeds.get("work_activities"):
        print(msgs["done_profile"])
    if seeds.get("collaboration_style") or seeds.get("output_style") or seeds.get("preferences_and_tools"):
        print(msgs["done_style"])
    if seeds.get("preferences_and_tools") or seeds.get("work_activities"):
        print(msgs["done_prefs"])
    print(msgs["done_bootstrap"])
