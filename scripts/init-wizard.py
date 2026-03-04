#!/usr/bin/env python3
"""
Personal Memory System — 初始化向导

交互式问答收集用户信息，生成配置文件，然后调用 install.py 执行安装。

用法：
  python3 scripts/init-wizard.py
  python3 scripts/init-wizard.py --install-dir ~/Documents/my-memory
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def ask_question(question, options=None, default=None, allow_empty=False):
    """交互式问答"""
    print(f"\n{question}")
    if options:
        for i, opt in enumerate(options, 1):
            marker = " (默认)" if opt == default else ""
            print(f"  {i}. {opt}{marker}")
        print(f"  0. 自定义输入")

    while True:
        prompt = f"请选择 [{default or ''}]: " if default else "请输入: "
        answer = input(prompt).strip()

        if not answer and default:
            return default
        if not answer and allow_empty:
            return ""

        if options:
            try:
                idx = int(answer)
                if idx == 0:
                    return input("请输入自定义值: ").strip()
                if 1 <= idx <= len(options):
                    return options[idx - 1]
            except ValueError:
                if answer in options:
                    return answer

        if answer:
            return answer

        print("请输入有效的值")


def ask_multi_select(question, options):
    """多选问答"""
    print(f"\n{question}")
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    print("输入编号（多选用逗号分隔，如 1,2）：")

    while True:
        answer = input("请选择: ").strip()
        try:
            indices = [int(x.strip()) for x in answer.split(",")]
            selected = [options[i - 1] for i in indices if 1 <= i <= len(options)]
            if selected:
                return selected
        except (ValueError, IndexError):
            pass
        print("请输入有效的编号")


def run_wizard(install_dir=None):
    """运行初始化向导"""
    print("=" * 50)
    print("Personal Memory System — 初始化向导")
    print("=" * 50)
    print("\n通过几个简单的问题来配置你的个人记忆系统。\n")

    # Q1: 基本信息
    name = ask_question("你的名字是什么？")
    role = ask_question(
        "你的角色是什么？",
        options=["产品经理", "工程师", "设计师", "运营/市场"],
        allow_empty=True
    )

    # Q2: 领域选择
    domains = ask_multi_select(
        "你希望使用哪些领域工作区？",
        ["Product（产品/PRD）", "Growth（增长/运营）"]
    )

    enabled_domains = []
    if "Product（产品/PRD）" in domains:
        enabled_domains.append("Product")
    if "Growth（增长/运营）" in domains:
        enabled_domains.append("Growth")

    # Q3: 写作风格
    style = ask_question(
        "你的写作风格偏好？",
        options=["直给务实", "专业正式", "轻松口语", "技术精确", "后续自定义"],
        default="后续自定义"
    )

    style_summary = {
        "直给务实": "直给、务实、坦率、因果驱动",
        "专业正式": "严谨、专业、结构化",
        "轻松口语": "轻松、自然、对话感强",
        "技术精确": "精确、量化、逻辑严密",
        "后续自定义": "待补充"
    }.get(style, "待补充")

    # Q4: 安装路径
    if not install_dir:
        default_dir = os.path.expanduser("~/Documents/personal-memory")
        install_dir = ask_question(
            f"安装到哪个目录？",
            default=default_dir
        )

    # 确认
    print("\n" + "=" * 50)
    print("确认配置：")
    print(f"  名字: {name}")
    print(f"  角色: {role or '未指定'}")
    print(f"  领域: {', '.join(enabled_domains) or '无'}")
    print(f"  风格: {style}")
    print(f"  安装目录: {install_dir}")
    print("=" * 50)

    confirm = input("\n确认安装？(y/n): ").strip().lower()
    if confirm != "y":
        print("已取消安装")
        sys.exit(0)

    # 生成配置
    config = {
        "version": "1.0.0",
        "user": {
            "name": name,
            "role": role,
            "language": "zh"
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

    # 保存临时配置
    config_path = Path(install_dir) / ".install-config.json"
    Path(install_dir).mkdir(parents=True, exist_ok=True)
    with open(config_path, "w") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    # 调用安装脚本
    repo_root = Path(__file__).parent.parent
    install_script = repo_root / "scripts" / "install.py"

    cmd = [
        sys.executable, str(install_script),
        "--config", str(config_path),
        "--install-dir", install_dir
    ]
    subprocess.run(cmd)

    # 清理临时配置
    if config_path.exists():
        config_path.unlink()


def main():
    parser = argparse.ArgumentParser(description="Personal Memory System 初始化向导")
    parser.add_argument("--install-dir", help="安装目录")
    args = parser.parse_args()

    run_wizard(args.install_dir)


if __name__ == "__main__":
    main()
