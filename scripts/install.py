#!/usr/bin/env python3
"""
Personal Memory System — Main Install Script

Usage:
  python3 scripts/install.py --name "YourName" --install-dir "/path/to/dir"
  python3 scripts/install.py --config config.json  # install from config file

This script is called by the AI Agent (Claude Code) during installation.
"""

import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path


def get_repo_root():
    """Get repository root directory"""
    return Path(__file__).parent.parent


def check_prerequisites():
    """Phase 1: Environment check"""
    issues = []

    # Check Python version
    if sys.version_info < (3, 8):
        issues.append(f"Requires Python 3.8+, current version: {sys.version}")

    # Check Node.js (required by memory-server)
    node_check = os.popen("node --version 2>/dev/null").read().strip()
    if not node_check:
        issues.append("Requires Node.js 18+, node command not found")
    else:
        major = int(node_check.lstrip("v").split(".")[0])
        if major < 18:
            issues.append(f"Requires Node.js 18+, current version: {node_check}")

    # Check Claude Code
    claude_check = os.popen("claude --version 2>/dev/null").read().strip()
    if not claude_check:
        issues.append("Claude Code CLI not found, please install: https://docs.anthropic.com/claude-code")

    # Check ~/.claude/ directory
    claude_dir = Path.home() / ".claude"
    if not claude_dir.exists():
        issues.append(f"~/.claude/ directory not found, please verify Claude Code is properly installed")

    return issues


def load_config(config_path):
    """Load from config file"""
    with open(config_path) as f:
        return json.load(f)


def replace_placeholders(content, replacements):
    """Replace placeholders in templates

    Supports two types of placeholders:
    - {{KEY}}: simple replacement
    - {{#KEY}}...{{/KEY}}: boolean conditional block (true keeps content, false removes entire block)
    """
    for key, value in replacements.items():
        # Handle boolean conditional blocks
        if isinstance(value, bool):
            start_tag = "{{#" + key + "}}"
            end_tag = "{{/" + key + "}}"
            if value:
                # Keep content, remove tags
                content = content.replace(start_tag, "")
                content = content.replace(end_tag, "")
            else:
                # Remove entire conditional block (including tags and content)
                while start_tag in content:
                    start_idx = content.find(start_tag)
                    end_idx = content.find(end_tag)
                    if start_idx >= 0 and end_idx >= 0:
                        end_idx += len(end_tag)
                        # Remove blank line after block
                        if end_idx < len(content) and content[end_idx] == "\n":
                            end_idx += 1
                        content = content[:start_idx] + content[end_idx:]
                    else:
                        break
        else:
            placeholder = "{{" + key + "}}"
            content = content.replace(placeholder, str(value))

    # Scan for unreplaced placeholders → remove residuals + warn
    import re
    remaining = re.findall(r'\{\{[A-Z_]+\}\}', content)
    if remaining:
        print(f"  ⚠️ Unreplaced placeholders: {set(remaining)}", file=sys.stderr)
        for ph in set(remaining):
            content = content.replace(ph, "")
    return content


def install_templates(install_dir, config, replacements, force=False):
    """Phase 3: Install template files"""
    repo_root = get_repo_root()
    install_path = Path(install_dir)

    # Create directory structure
    (install_path / "_me").mkdir(parents=True, exist_ok=True)
    (install_path / ".claude" / "hooks" / "lib").mkdir(parents=True, exist_ok=True)
    (install_path / ".claude" / "memory" / "sessions").mkdir(parents=True, exist_ok=True)
    (install_path / ".claude" / "memory" / "signals").mkdir(parents=True, exist_ok=True)
    (install_path / ".claude" / "memory" / "work").mkdir(parents=True, exist_ok=True)

    # Install _me/ templates
    me_templates = repo_root / "templates" / "_me"
    for template_file in me_templates.glob("*.template"):
        target_name = template_file.stem  # remove .template suffix
        content = template_file.read_text(encoding="utf-8")
        content = replace_placeholders(content, replacements)
        target = install_path / "_me" / target_name
        if force or not target.exists():
            target.write_text(content, encoding="utf-8")
            print(f"  Created: _me/{target_name}")
        else:
            print(f"  Skipped (exists): _me/{target_name}")

    # Install CLAUDE.md
    claude_template = repo_root / "core" / "CLAUDE.md.template"
    content = claude_template.read_text(encoding="utf-8")
    content = replace_placeholders(content, replacements)
    target = install_path / "CLAUDE.md"
    if force or not target.exists():
        target.write_text(content, encoding="utf-8")
        print(f"  Created: CLAUDE.md")
    else:
        print(f"  Skipped (exists): CLAUDE.md")

    # Install domain templates
    domains = config.get("domains", {})
    for domain_name, domain_config in domains.items():
        if domain_config.get("enabled", False):
            install_domain(install_path, repo_root, domain_name, replacements, force=force)

    # Install Hook scripts
    install_hooks(install_path, repo_root)

    # Install memory-server
    install_memory_server(install_path, repo_root)

    # Create current-work.json
    work_file = install_path / "current-work.json"
    if not work_file.exists():
        work_data = {
            "active_project": None,
            "current_domain": None,
            "last_review_round": 0,
            "session_round": 0,
            "pending_updates": []
        }
        work_file.write_text(json.dumps(work_data, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  Created: current-work.json")

    # Create config.json
    config_file = install_path / "config.json"
    config_file.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  Created: config.json")


def install_domain(install_path, repo_root, domain_name, replacements, force=False):
    """Install a single domain template"""
    domain_src = repo_root / "templates" / "domains" / domain_name
    if not domain_src.exists():
        print(f"  Warning: domain template not found: {domain_name}")
        return

    domain_dest = install_path / domain_name
    domain_dest.mkdir(parents=True, exist_ok=True)

    for template_file in domain_src.rglob("*.template"):
        rel_path = template_file.relative_to(domain_src)
        target_name = str(rel_path).replace(".template", "")
        target = domain_dest / target_name

        target.parent.mkdir(parents=True, exist_ok=True)

        content = template_file.read_text(encoding="utf-8")
        content = replace_placeholders(content, replacements)

        if force or not target.exists():
            target.write_text(content, encoding="utf-8")
            print(f"  Created: {domain_name}/{target_name}")
        else:
            print(f"  Skipped (exists): {domain_name}/{target_name}")

    # Create necessary subdirectories
    good_articles_map = {
        "Product": ["PRD/Good_articles_products", "projects"],
        "Growth": ["Good_articles_growth", "projects"],
        "Fundraising": ["Good_articles_fundraising", "projects"],
        "Hiring": ["Good_articles_hiring", "projects"],
        "Finance": ["Good_articles_finance", "projects"],
        "Competitors": ["Good_articles_competitors", "projects"],
        "Operations": ["Good_articles_operations", "projects"],
        "Customers": ["Good_articles_customers", "projects"],
        "Sales": ["Good_articles_sales", "projects"],
        "Catalog": ["Good_articles_catalog", "projects"],
        "Advertising": ["Good_articles_advertising", "projects"],
    }
    for subdir in good_articles_map.get(domain_name, []):
        (domain_dest / subdir).mkdir(parents=True, exist_ok=True)


def install_hooks(install_path, repo_root):
    """Install Hook scripts"""
    hooks_src = repo_root / "core" / "hooks"
    hooks_dest = install_path / ".claude" / "hooks"

    for py_file in hooks_src.glob("*.py"):
        target = hooks_dest / py_file.name
        shutil.copy2(py_file, target)
        print(f"  Installed Hook: .claude/hooks/{py_file.name}")

    # Copy lib directory
    lib_src = hooks_src / "lib"
    lib_dest = hooks_dest / "lib"
    if lib_src.exists():
        for py_file in lib_src.glob("*.py"):
            target = lib_dest / py_file.name
            shutil.copy2(py_file, target)
            print(f"  Installed Hook lib: .claude/hooks/lib/{py_file.name}")

        # Install patterns subdirectory
        patterns_src = lib_src / "patterns"
        patterns_dest = lib_dest / "patterns"
        if patterns_src.exists():
            patterns_dest.mkdir(parents=True, exist_ok=True)
            for py_file in patterns_src.glob("*.py"):
                target = patterns_dest / py_file.name
                shutil.copy2(py_file, target)
                print(f"  Installed Hook lib: .claude/hooks/lib/patterns/{py_file.name}")


def install_memory_server(install_path, repo_root):
    """Install memory-server"""
    server_src = repo_root / "core" / "memory-server"
    server_dest = install_path / ".claude" / "memory-server"
    server_dest.mkdir(parents=True, exist_ok=True)

    # Copy source and config
    for item in ["src", "package.json", "tsconfig.json", "vitest.config.ts"]:
        src = server_src / item
        dest = server_dest / item
        if src.is_dir():
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(src, dest)
        elif src.is_file():
            shutil.copy2(src, dest)

    print(f"  Installed: .claude/memory-server/")
    print(f"  Note: you need to manually run 'cd .claude/memory-server && npm install && npm run build'")



def install_plugin(install_path, repo_root, version="1.0.0"):
    """Install global plugin to ~/.claude/plugins/cache/pms/personal-memory-system/{version}/"""
    plugin_dir = Path.home() / ".claude" / "plugins" / "cache" / "pms" / "personal-memory-system" / version
    plugin_src = repo_root / "plugin"

    if plugin_dir.exists():
        shutil.rmtree(plugin_dir)
    plugin_dir.mkdir(parents=True, exist_ok=True)

    # Copy .claude-plugin/, hooks/, scripts/
    shutil.copytree(plugin_src / ".claude-plugin", plugin_dir / ".claude-plugin")
    shutil.copytree(plugin_src / "hooks", plugin_dir / "hooks")
    shutil.copytree(plugin_src / "scripts", plugin_dir / "scripts")
    for sh_file in (plugin_dir / "scripts").glob("*.sh"):
        sh_file.chmod(sh_file.stat().st_mode | 0o755)

    # Copy core/hooks/ → src/
    hooks_src = repo_root / "core" / "hooks"
    src_dest = plugin_dir / "src"
    src_dest.mkdir(parents=True, exist_ok=True)
    for py_file in hooks_src.glob("*.py"):
        shutil.copy2(py_file, src_dest / py_file.name)
    lib_src = hooks_src / "lib"
    if lib_src.exists():
        shutil.copytree(lib_src, src_dest / "lib")

    # Process templates
    mcp_server_path = str(install_path / ".claude" / "memory-server" / "dist" / "index.js")

    config_template = (plugin_src / "config.json.template").read_text(encoding="utf-8")
    config_content = config_template.replace("{{HOME_PROJECT}}", str(install_path))
    (plugin_dir / "config.json").write_text(config_content, encoding="utf-8")

    mcp_template = (plugin_src / ".mcp.json.template").read_text(encoding="utf-8")
    mcp_content = mcp_template.replace("{{HOME_PROJECT}}", str(install_path))
    mcp_content = mcp_content.replace("{{MCP_SERVER_PATH}}", mcp_server_path)
    (plugin_dir / ".mcp.json").write_text(mcp_content, encoding="utf-8")

    print(f"  Installed plugin to: {plugin_dir}")
    return plugin_dir


def register_plugin(plugin_path, version="1.0.0"):
    """Register plugin in ~/.claude/plugins/installed_plugins.json"""
    plugins_file = Path.home() / ".claude" / "plugins" / "installed_plugins.json"

    if plugins_file.exists():
        data = json.loads(plugins_file.read_text(encoding="utf-8"))
    else:
        plugins_file.parent.mkdir(parents=True, exist_ok=True)
        data = {"version": 2, "plugins": {}}

    plugin_key = "personal-memory-system@pms"
    now = datetime.now().isoformat() + "Z"
    data["plugins"][plugin_key] = [
        {
            "scope": "user",
            "installPath": str(plugin_path),
            "version": version,
            "installedAt": now,
            "lastUpdated": now,
        }
    ]

    plugins_file.write_text(json.dumps(data, indent=4, ensure_ascii=False), encoding="utf-8")
    print(f"  Registered plugin: {plugin_key}")


def main():
    parser = argparse.ArgumentParser(description="Personal Memory System — Install Script")
    parser.add_argument("--name", help="User name")
    parser.add_argument("--role", default="", help="User role")
    parser.add_argument("--install-dir", help="Install directory")
    parser.add_argument("--config", help="Config file path")
    parser.add_argument("--domains", default="Product,Growth", help="Enabled domains (comma-separated)")
    parser.add_argument("--skip-checks", action="store_true", help="Skip environment checks")
    parser.add_argument("--force", action="store_true", help="Force overwrite all files (including user content)")
    args = parser.parse_args()

    print("=" * 50)
    print("Personal Memory System — Installer")
    print("=" * 50)

    # Phase 1: Environment check
    if not args.skip_checks:
        print("\n[Phase 1] Environment check...")
        issues = check_prerequisites()
        if issues:
            print("Found the following issues:")
            for issue in issues:
                print(f"  ❌ {issue}")
            print("\nPlease resolve the above issues and try again. Use --skip-checks to skip.")
            sys.exit(1)
        print("  ✅ Environment check passed")

    # Load config
    if args.config:
        config = load_config(args.config)
        user_name = config["user"]["name"]
        user_role = config["user"].get("role", "")
        install_dir = str(Path(args.install_dir or str(get_repo_root())).expanduser().resolve())
    else:
        user_name = args.name
        user_role = args.role
        install_dir = str(Path(args.install_dir or str(get_repo_root())).expanduser().resolve())

        if not user_name:
            print("Error: must provide --name or --config")
            sys.exit(1)

        # Build config
        enabled_domains = [d.strip() for d in args.domains.split(",")]
        config = {
            "version": "1.0.0",
            "user": {
                "name": user_name,
                "role": user_role,
                "language": "en"
            },
            "domains": {},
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
        for domain in ["Product", "Growth", "Fundraising", "Hiring", "Finance",
                       "Competitors", "Operations", "Customers", "Sales",
                       "Catalog", "Advertising"]:
            config["domains"][domain] = {
                "enabled": domain in enabled_domains,
                "active_project": None
            }

    # Build replacement mapping
    replacements = {
        "USER_NAME": user_name,
        "USER_ROLE": user_role,
        "AGENT_NAME": config.get("user", {}).get("agent_name", "Assistant"),
        "AGENT_VIBE": config.get("user", {}).get("agent_vibe", "Sharp and direct. Bottom line first, no filler. Will push back when something's off."),
        "COMPANY_PRODUCT": "",
        "CURRENT_STAGE": "",
        "RESPONSIBILITIES": "- TBD",
        "WORK_FOCUS": "- TBD",
        "STYLE_SUMMARY": "TBD",
        "INSTALL_DATE": datetime.now().strftime("%Y-%m-%d"),
        "PRODUCT_ENABLED": config["domains"].get("Product", {}).get("enabled", False),
        "GROWTH_ENABLED": config["domains"].get("Growth", {}).get("enabled", False),
        "LANGUAGE_EN": config.get("user", {}).get("language", "en") == "en",
        "LANGUAGE_ZH": config.get("user", {}).get("language", "en") == "zh",
    }

    # Phase 3: Install
    print(f"\n[Phase 3] Installing to: {install_dir}")
    Path(install_dir).mkdir(parents=True, exist_ok=True)
    install_templates(install_dir, config, replacements, force=args.force)

    # Install global plugin
    repo_root = get_repo_root()
    plugin_path = install_plugin(Path(install_dir), repo_root)
    register_plugin(plugin_path)

    # Phase 5: Complete
    print("\n" + "=" * 50)
    print("✅ Installation complete!")
    print("=" * 50)
    print(f"\nInstall directory: {install_dir}")
    print("\nNext steps:")
    print(f"  1. cd {install_dir}/.claude/memory-server && npm install && npm run build")
    print(f"  2. Restart Claude Code to activate the plugin")
    print(f"  3. Bootstrap will run automatically to analyze your conversation history")
    print()

    # Phase 6: Auto-run bootstrap
    print("\n" + "=" * 60)
    print("🔍 Bootstrap 分析 — 让 AI 了解你")
    print("=" * 60)
    print()
    print("正在分析你的 Claude Code 历史会话，提取：")
    print("  • 你的项目和工作内容")
    print("  • 你的工作习惯和偏好")
    print("  • 你踩过的坑和学到的经验")
    print("  • 你的技术栈和工具选择")
    print()
    print("这个过程会分析你本地所有的会话记录。")
    print("预计需要 5-15 分钟，取决于你的历史会话数量。")
    print()
    print("你可以随时按 Ctrl+C 中断，稍后手动运行：")
    print(f"  cd {install_dir} && python3 -m scripts.bootstrap")
    print()
    print("-" * 60)
    print()

    try:
        import subprocess
        bootstrap_script = repo_root / "scripts" / "bootstrap.py"

        # 前台运行，实时显示输出
        result = subprocess.run(
            [sys.executable, str(bootstrap_script), "--install-dir", str(install_dir)],
            cwd=str(repo_root),
        )

        if result.returncode == 0:
            print()
            print("=" * 60)
            print("✅ Bootstrap 完成！")
            print("=" * 60)
            print()
            print("AI 现在已经了解你了。下次启动 Claude Code 时，")
            print("它会自动加载你的个人档案、工作习惯和经验教训。")
            print()
        else:
            print()
            print(f"⚠️  Bootstrap 未完成（退出码 {result.returncode}）")
            print(f"你可以稍后手动运行：cd {install_dir} && python3 -m scripts.bootstrap")
            print()

    except KeyboardInterrupt:
        print()
        print()
        print("⚠️  Bootstrap 已中断")
        print(f"你可以稍后手动运行：cd {install_dir} && python3 -m scripts.bootstrap")
        print()
    except Exception as e:
        print()
        print(f"⚠️  Bootstrap 失败: {e}")
        print(f"你可以手动运行：cd {install_dir} && python3 -m scripts.bootstrap")
        print()


if __name__ == "__main__":
    main()
