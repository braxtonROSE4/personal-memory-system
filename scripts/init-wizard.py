#!/usr/bin/env python3
"""
Personal Memory System — Initialization Wizard

Interactive Q&A to collect user information, generate config, then call install.py to install.

Usage:
  python3 scripts/init-wizard.py
  python3 scripts/init-wizard.py --install-dir ~/Documents/my-memory
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


# ── Bilingual string tables ──────────────────────────────────────────

STRINGS = {
    "en": {
        "wizard_title": "Personal Memory System — Initialization Wizard",
        "intro": "Answer a few simple questions to configure your personal memory system.\n",
        "ask_name": "What is your name?",
        "ask_agent_name": (
            "What would you like to name your assistant?\n"
            "  This is how it will identify itself (e.g. Aria, Nova, Alex, or anything you like).\n"
            "  Enter a name"
        ),
        "ask_role": "What is your role?",
        "role_options": ["Product Manager", "Engineer", "Designer", "Operations/Marketing"],
        "ask_domains": "Which domain workspaces would you like to use?",
        "domain_options": ["Product (PRD & Design)", "Growth (Marketing & Ops)"],
        "domain_keys": {
            "Product (PRD & Design)": "Product",
            "Growth (Marketing & Ops)": "Growth",
        },
        "ask_style": "What is your writing style preference?",
        "style_options": ["Direct & pragmatic", "Professional & formal", "Casual & conversational", "Technical & precise", "Customize later"],
        "style_default": "Customize later",
        "style_summaries": {
            "Direct & pragmatic": "Direct, pragmatic, candid, cause-and-effect driven",
            "Professional & formal": "Rigorous, professional, structured",
            "Casual & conversational": "Relaxed, natural, conversational",
            "Technical & precise": "Precise, quantitative, logically rigorous",
            "Customize later": "TBD",
        },
        "ask_agent_vibe": "How should your assistant communicate with you?",
        "agent_vibe_options": [
            "Sharp & direct — Bottom line first, no filler. Will push back when something's off.",
            "Thorough & structured — Lays out the full picture. Clear headers, nothing left implied.",
            "Warm & conversational — Smart friend energy. Casual but substantive.",
            "Analytical & precise — Shows reasoning, explicit about uncertainty, quantifies where possible.",
            "Collaborative — Thinks alongside you, raises questions, enjoys the back-and-forth.",
        ],
        "agent_vibe_default": "Sharp & direct — Bottom line first, no filler. Will push back when something's off.",
        "agent_vibe_summaries": {
            "Sharp & direct — Bottom line first, no filler. Will push back when something's off.":
                "Sharp and direct. Bottom line first, no filler. Will push back when something's off.",
            "Thorough & structured — Lays out the full picture. Clear headers, nothing left implied.":
                "Thorough and structured. Lays out the full picture, clear headers, nothing left implied.",
            "Warm & conversational — Smart friend energy. Casual but substantive.":
                "Warm and conversational. Smart friend energy — casual but substantive.",
            "Analytical & precise — Shows reasoning, explicit about uncertainty, quantifies where possible.":
                "Analytical and precise. Shows reasoning, explicit about uncertainty, quantifies where possible.",
            "Collaborative — Thinks alongside you, raises questions, enjoys the back-and-forth.":
                "Collaborative. Thinks alongside you, raises questions, enjoys the back-and-forth.",
        },
        "confirm_agent_vibe": "  Assistant vibe: {}",
        "ask_install_dir": "Where should it be installed?",
        "confirm_title": "Confirm configuration:",
        "confirm_name": "  Name: {}",
        "confirm_agent_name": "  Assistant name: {}",
        "confirm_role": "  Role: {}",
        "confirm_role_none": "not specified",
        "confirm_domains": "  Domains: {}",
        "confirm_domains_none": "none",
        "confirm_style": "  Style: {}",
        "confirm_install_dir": "  Install directory: {}",
        "confirm_prompt": "Confirm installation? (y/n): ",
        "cancelled": "Installation cancelled",
        "select_prompt": "Select [{}]: ",
        "enter_prompt": "Enter: ",
        "custom_input": "Enter custom value: ",
        "custom_option": "Custom input",
        "default_marker": " (default)",
        "multi_hint": "Enter numbers (comma-separated for multiple, e.g. 1,2):",
        "multi_prompt": "Select: ",
        "invalid_input": "Please enter a valid value",
        "invalid_number": "Please enter valid number(s)",
    },
    "zh": {
        "wizard_title": "Personal Memory System — 初始化向导",
        "intro": "通过几个简单的问题来配置你的个人记忆系统。\n",
        "ask_name": "你的名字是什么？",
        "ask_agent_name": (
            "你想给你的助手起什么名字？\n"
            "  助手会用这个名字来称呼自己（比如小忆、阿理、Nova，随便你）。\n"
            "  输入一个名字"
        ),
        "ask_role": "你的角色是什么？",
        "role_options": ["产品经理", "工程师", "设计师", "运营/市场"],
        "ask_domains": "你希望使用哪些领域工作区？",
        "domain_options": ["Product（产品/PRD）", "Growth（增长/运营）"],
        "domain_keys": {
            "Product（产品/PRD）": "Product",
            "Growth（增长/运营）": "Growth",
        },
        "ask_style": "你的写作风格偏好？",
        "style_options": ["直给务实", "专业正式", "轻松口语", "技术精确", "后续自定义"],
        "style_default": "后续自定义",
        "style_summaries": {
            "直给务实": "直给、务实、坦率、因果驱动",
            "专业正式": "严谨、专业、结构化",
            "轻松口语": "轻松、自然、对话感强",
            "技术精确": "精确、量化、逻辑严密",
            "后续自定义": "待补充",
        },
        "ask_agent_vibe": "你希望助手用什么方式跟你沟通？",
        "agent_vibe_options": [
            "直给犀利 — 结论先行，没废话，不认同时会直接说",
            "严谨周全 — 把全局讲清楚，有结构，不留模糊地带",
            "温暖对话 — 像聪明朋友一样聊，随意但有料",
            "精确分析 — 展示推理过程，对不确定性诚实，尽量量化",
            "协作探索 — 一起想一起发散，享受来回讨论的过程",
        ],
        "agent_vibe_default": "直给犀利 — 结论先行，没废话，不认同时会直接说",
        "agent_vibe_summaries": {
            "直给犀利 — 结论先行，没废话，不认同时会直接说":
                "直给犀利。结论先行，没有废话，不认同时会直接说出来。",
            "严谨周全 — 把全局讲清楚，有结构，不留模糊地带":
                "严谨周全。把全局讲清楚，结构清晰，不留模糊地带。",
            "温暖对话 — 像聪明朋友一样聊，随意但有料":
                "温暖对话。像聪明朋友一样聊天，随意但不散漫。",
            "精确分析 — 展示推理过程，对不确定性诚实，尽量量化":
                "精确分析。展示推理过程，对不确定性诚实，尽量量化。",
            "协作探索 — 一起想一起发散，享受来回讨论的过程":
                "协作探索。一起想、一起发散，享受来回讨论的过程。",
        },
        "confirm_agent_vibe": "  助手风格: {}",
        "ask_install_dir": "安装到哪个目录？",
        "confirm_title": "确认配置：",
        "confirm_name": "  名字: {}",
        "confirm_agent_name": "  助手名字: {}",
        "confirm_role": "  角色: {}",
        "confirm_role_none": "未指定",
        "confirm_domains": "  领域: {}",
        "confirm_domains_none": "无",
        "confirm_style": "  风格: {}",
        "confirm_install_dir": "  安装目录: {}",
        "confirm_prompt": "确认安装？(y/n): ",
        "cancelled": "已取消安装",
        "select_prompt": "请选择 [{}]: ",
        "enter_prompt": "请输入: ",
        "custom_input": "请输入自定义值: ",
        "custom_option": "自定义输入",
        "default_marker": " (默认)",
        "multi_hint": "输入编号（多选用逗号分隔，如 1,2）：",
        "multi_prompt": "请选择: ",
        "invalid_input": "请输入有效的值",
        "invalid_number": "请输入有效的编号",
    },
}


def get_strings(lang: str) -> dict:
    """Get string table for the specified language"""
    return STRINGS.get(lang, STRINGS["en"])


def ask_language() -> str:
    """Ask user for preferred language — always shown in both languages"""
    print("\nWhat language do you primarily use with Claude?")
    print("  1. English (default)")
    print("  2. 中文 (Chinese)")

    while True:
        answer = input("Select [1]: ").strip()
        if not answer or answer == "1":
            return "en"
        if answer == "2":
            return "zh"
        print("Please enter 1 or 2")


def ask_question(question, s, options=None, default=None, allow_empty=False):
    """Interactive Q&A"""
    print(f"\n{question}")
    if options:
        for i, opt in enumerate(options, 1):
            marker = s["default_marker"] if opt == default else ""
            print(f"  {i}. {opt}{marker}")
        print(f"  0. {s['custom_option']}")

    while True:
        prompt = s["select_prompt"].format(default or "") if default else s["enter_prompt"]
        answer = input(prompt).strip()

        if not answer and default:
            return default
        if not answer and allow_empty:
            return ""

        if options:
            try:
                idx = int(answer)
                if idx == 0:
                    return input(s["custom_input"]).strip()
                if 1 <= idx <= len(options):
                    return options[idx - 1]
            except ValueError:
                if answer in options:
                    return answer

        if answer:
            return answer

        print(s["invalid_input"])


def ask_multi_select(question, options, s):
    """Multi-select Q&A"""
    print(f"\n{question}")
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    print(s["multi_hint"])

    while True:
        answer = input(s["multi_prompt"]).strip()
        try:
            indices = [int(x.strip()) for x in answer.split(",")]
            selected = [options[i - 1] for i in indices if 1 <= i <= len(options)]
            if selected:
                return selected
        except (ValueError, IndexError):
            pass
        print(s["invalid_number"])


def run_wizard(install_dir=None):
    """Run the initialization wizard"""
    print("=" * 50)
    print("Personal Memory System — Initialization Wizard")
    print("=" * 50)

    # Q0: Language selection (always bilingual)
    lang = ask_language()
    s = get_strings(lang)

    print(f"\n{s['intro']}")

    # Q1: Basic info
    name = ask_question(s["ask_name"], s)
    agent_name = ask_question(s["ask_agent_name"], s)
    role = ask_question(
        s["ask_role"],
        s,
        options=s["role_options"],
        allow_empty=True
    )

    # Q2: Domain selection
    domains = ask_multi_select(
        s["ask_domains"],
        s["domain_options"],
        s
    )

    domain_keys = s["domain_keys"]
    enabled_domains = []
    for d in domains:
        if d in domain_keys:
            enabled_domains.append(domain_keys[d])

    # Q3: Writing style
    style = ask_question(
        s["ask_style"],
        s,
        options=s["style_options"],
        default=s["style_default"]
    )
    style_summary = s["style_summaries"].get(style, "TBD")

    # Q4: Agent communication vibe
    agent_vibe_choice = ask_question(
        s["ask_agent_vibe"],
        s,
        options=s["agent_vibe_options"],
        default=s["agent_vibe_default"]
    )
    agent_vibe = s["agent_vibe_summaries"].get(agent_vibe_choice, agent_vibe_choice)

    # Q5: Install path
    if not install_dir:
        default_dir = os.path.expanduser("~/Documents/personal-memory")
        install_dir = ask_question(
            s["ask_install_dir"],
            s,
            default=default_dir
        )

    # Confirm
    print("\n" + "=" * 50)
    print(s["confirm_title"])
    print(s["confirm_name"].format(name))
    print(s["confirm_agent_name"].format(agent_name))
    print(s["confirm_agent_vibe"].format(agent_vibe_choice.split(" — ")[0]))
    print(s["confirm_role"].format(role or s["confirm_role_none"]))
    print(s["confirm_domains"].format(", ".join(enabled_domains) or s["confirm_domains_none"]))
    print(s["confirm_style"].format(style))
    print(s["confirm_install_dir"].format(install_dir))
    print("=" * 50)

    confirm = input(f"\n{s['confirm_prompt']}").strip().lower()
    if confirm != "y":
        print(s["cancelled"])
        sys.exit(0)

    # Generate config
    config = {
        "version": "1.0.0",
        "user": {
            "name": name,
            "agent_name": agent_name,
            "agent_vibe": agent_vibe,
            "role": role,
            "language": lang
        },
        "domains": {
            "Product": {"enabled": "Product" in enabled_domains, "active_project": None},
            "Growth": {"enabled": "Growth" in enabled_domains}
        },
        "system": {
            "hooks_enabled": True,
            "mcp_enabled": True,
            "memory_dir": ".claude/memory",
            "hooks_dir": ".claude/hooks",
            "me_dir": "_me",
            "system_prompt_max_chars": 15000,
            "heartbeat_interval": 7,
            "closing_warning_round": 12,
            "embedding_model": "text-embedding-3-small"
        }
    }

    # Save temporary config
    config_path = Path(install_dir) / ".install-config.json"
    Path(install_dir).mkdir(parents=True, exist_ok=True)
    with open(config_path, "w") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    # Call install script
    repo_root = Path(__file__).parent.parent
    install_script = repo_root / "scripts" / "install.py"

    cmd = [
        sys.executable, str(install_script),
        "--config", str(config_path),
        "--install-dir", install_dir
    ]
    subprocess.run(cmd)

    # Clean up temporary config
    if config_path.exists():
        config_path.unlink()


def main():
    parser = argparse.ArgumentParser(description="Personal Memory System — Initialization Wizard")
    parser.add_argument("--install-dir", help="Install directory")
    args = parser.parse_args()

    run_wizard(args.install_dir)


if __name__ == "__main__":
    main()
