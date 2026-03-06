#!/usr/bin/env python3
"""
Personal Memory System — Fully Automated Install Script

Extends install.py with:
- Automatic npm install + npm run build
- Build artifact verification
- Post-install testing
- Installation report generation

Usage:
  python3 scripts/auto-install.py --name "YourName" --install-dir "/path/to/dir"
  python3 scripts/auto-install.py --config config.json
  python3 scripts/auto-install.py --name "YourName"  # uses default install directory
"""

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


DEFAULT_INSTALL_DIR = "~/Documents/personal-memory"
PMS_MARKER_FILES = {"config.json", "CLAUDE.md"}
PMS_MARKER_DIRS = {"_me", ".claude"}


def get_repo_root():
    """Get repository root directory"""
    return Path(__file__).parent.parent


# ── Phase 1: Environment Check ────────────────────────────────────────

def check_prerequisites() -> dict:
    """Phase 1: Environment check, returns check results"""
    result = {
        "python": {"ok": False, "version": ""},
        "node": {"ok": False, "version": ""},
        "npm": {"ok": False, "version": ""},
        "claude": {"ok": False, "version": ""},
        "claude_path": {"ok": False, "path": ""},
        "issues": [],
    }

    # Python
    result["python"]["version"] = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if sys.version_info >= (3, 8):
        result["python"]["ok"] = True
    else:
        result["issues"].append(f"Requires Python 3.8+, current version: {result['python']['version']}")

    # Node.js
    try:
        node_out = subprocess.run(
            ["node", "--version"], capture_output=True, text=True, timeout=10
        )
        if node_out.returncode == 0:
            version = node_out.stdout.strip()
            result["node"]["version"] = version
            major = int(version.lstrip("v").split(".")[0])
            if major >= 18:
                result["node"]["ok"] = True
            else:
                result["issues"].append(f"Requires Node.js 18+, current version: {version}")
        else:
            result["issues"].append("Node.js command execution failed")
    except FileNotFoundError:
        result["issues"].append("node command not found, please install Node.js 18+")
    except Exception as e:
        result["issues"].append(f"Node.js detection error: {e}")

    # npm
    try:
        npm_out = subprocess.run(
            ["npm", "--version"], capture_output=True, text=True, timeout=10
        )
        if npm_out.returncode == 0:
            result["npm"]["version"] = npm_out.stdout.strip()
            result["npm"]["ok"] = True
        else:
            result["issues"].append("npm command execution failed")
    except FileNotFoundError:
        result["issues"].append("npm command not found")
    except Exception as e:
        result["issues"].append(f"npm detection error: {e}")

    # Claude Code CLI
    try:
        claude_out = subprocess.run(
            ["claude", "--version"], capture_output=True, text=True, timeout=10
        )
        if claude_out.returncode == 0:
            result["claude"]["version"] = claude_out.stdout.strip()
            result["claude"]["ok"] = True
        else:
            result["issues"].append("Claude Code CLI command execution failed")
    except FileNotFoundError:
        result["issues"].append("Claude Code CLI not found, please install: https://docs.anthropic.com/claude-code")
    except Exception:
        result["issues"].append("Claude Code CLI detection error")

    # ~/.claude/
    claude_path = Path.home() / ".claude"
    result["claude_path"]["path"] = str(claude_path)
    if claude_path.exists():
        result["claude_path"]["ok"] = True
    else:
        result["issues"].append("~/.claude/ directory not found, please verify Claude Code is properly installed")

    return result


def print_env_check(env: dict):
    """Print environment check results"""
    print("\n[Phase 1] Environment check...")

    checks = [
        ("Python", env["python"]["ok"], env["python"]["version"]),
        ("Node.js", env["node"]["ok"], env["node"]["version"]),
        ("npm", env["npm"]["ok"], env["npm"]["version"]),
        ("Claude Code CLI", env["claude"]["ok"], env["claude"]["version"]),
        ("~/.claude/ directory", env["claude_path"]["ok"], env["claude_path"]["path"]),
    ]

    for name, ok, detail in checks:
        icon = "✅" if ok else "❌"
        print(f"  {icon} {name} {detail}")

    if env["issues"]:
        print(f"\n  Found {len(env['issues'])} issue(s):")
        for issue in env["issues"]:
            print(f"    ⚠️  {issue}")
        return False
    return True


# ── Phase 2: Configuration ────────────────────────────────────────

def _update_config_language(install_path: Path, lang: str):
    """Update the language setting in config.json."""
    config_file = install_path / "config.json"
    if config_file.exists():
        try:
            config = json.loads(config_file.read_text(encoding="utf-8"))
            if "user" not in config:
                config["user"] = {}
            config["user"]["language"] = lang
            config_file.write_text(
                json.dumps(config, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except (json.JSONDecodeError, IOError):
            pass


def load_config(config_path: str) -> dict:
    """Load from config file"""
    with open(config_path) as f:
        return json.load(f)


def build_config(args) -> tuple:
    """Build config from command line arguments, returns (config, user_name, user_role, install_path)"""
    if args.config:
        config = load_config(args.config)
        user_name = config["user"]["name"]
        user_role = config["user"].get("role", "")
        raw = args.install_dir or DEFAULT_INSTALL_DIR
        install_path = Path(raw).expanduser().resolve()
    else:
        user_name = args.name
        user_role = args.role or ""
        raw = args.install_dir or DEFAULT_INSTALL_DIR
        install_path = Path(raw).expanduser().resolve()

        if not user_name:
            print("Error: must provide --name or --config")
            sys.exit(1)

        enabled_domains = [d.strip() for d in args.domains.split(",")]
        config = {
            "version": "1.0.0",
            "user": {
                "name": user_name,
                "role": user_role,
                "language": "en",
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
                "embedding_model": "text-embedding-3-small",
            },
        }
        all_domains = [
            "Product", "Growth", "Fundraising", "Hiring", "Finance",
            "Competitors", "Operations", "Customers", "Sales",
            "Catalog", "Advertising",
        ]
        for domain in all_domains:
            config["domains"][domain] = {
                "enabled": domain in enabled_domains,
                "active_project": None,
            }

    # If seeds file provided, extract domains and roles to enrich config
    if args.seeds:
        try:
            with open(args.seeds, "r", encoding="utf-8") as f:
                seeds_data = json.load(f)
            # v2: merge seeds domains into config
            if seeds_data.get("version", 1) >= 2:
                for domain in seeds_data.get("domains", []):
                    if domain not in config["domains"]:
                        config["domains"][domain] = {"enabled": True, "active_project": None}
                    else:
                        config["domains"][domain]["enabled"] = True
                # Extract role labels for config.user.role
                from onboarding import ROLES
                role_labels = []
                for role_key in seeds_data.get("roles", []):
                    role_data = ROLES.get(role_key, {})
                    seed_lang = seeds_data.get("language", "en")
                    label = role_data.get(seed_lang, role_data.get("en", role_key))
                    role_labels.append(label)
                if role_labels:
                    config["user"]["role"] = " / ".join(role_labels)
                if seeds_data.get("language"):
                    config["user"]["language"] = seeds_data["language"]
        except (json.JSONDecodeError, IOError, ImportError):
            pass  # Seeds will be processed later in Phase 8.5

    return config, user_name, user_role, install_path


# ── Phase 3 & 4: Templates + Hook Installation (reuses install.py logic) ──────

def replace_placeholders(content, replacements):
    """Replace placeholders in templates (consistent with install.py)"""
    for key, value in replacements.items():
        if isinstance(value, bool):
            start_tag = "{{#" + key + "}}"
            end_tag = "{{/" + key + "}}"
            if value:
                content = content.replace(start_tag, "")
                content = content.replace(end_tag, "")
            else:
                while start_tag in content:
                    start_idx = content.find(start_tag)
                    end_idx = content.find(end_tag)
                    if start_idx >= 0 and end_idx >= 0:
                        end_idx += len(end_tag)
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


def install_templates(install_path: Path, config: dict, replacements: dict):
    """Phase 3: Install template files"""
    repo_root = get_repo_root()

    # Create directory structure
    (install_path / "_me").mkdir(parents=True, exist_ok=True)
    (install_path / ".claude" / "hooks" / "lib").mkdir(parents=True, exist_ok=True)
    (install_path / ".claude" / "memory" / "sessions").mkdir(parents=True, exist_ok=True)
    (install_path / ".claude" / "memory" / "signals").mkdir(parents=True, exist_ok=True)
    (install_path / ".claude" / "memory" / "work").mkdir(parents=True, exist_ok=True)

    created = []

    # Install _me/ templates
    me_templates = repo_root / "templates" / "_me"
    for template_file in me_templates.glob("*.template"):
        target_name = template_file.stem
        content = template_file.read_text(encoding="utf-8")
        content = replace_placeholders(content, replacements)
        target = install_path / "_me" / target_name
        if not target.exists():
            target.write_text(content, encoding="utf-8")
            created.append(f"_me/{target_name}")
            print(f"  Created: _me/{target_name}")
        else:
            print(f"  Skipped (exists): _me/{target_name}")

    # Install CLAUDE.md
    claude_template = repo_root / "core" / "CLAUDE.md.template"
    content = claude_template.read_text(encoding="utf-8")
    content = replace_placeholders(content, replacements)
    target = install_path / "CLAUDE.md"
    if not target.exists():
        target.write_text(content, encoding="utf-8")
        created.append("CLAUDE.md")
        print(f"  Created: CLAUDE.md")
    else:
        print(f"  Skipped (exists): CLAUDE.md")

    # Install domain templates
    domains = config.get("domains", {})
    for domain_name, domain_config in domains.items():
        if domain_config.get("enabled", False):
            _install_domain(install_path, repo_root, domain_name, replacements, created)

    # Install Hook scripts
    _install_hooks(install_path, repo_root, created)

    # Create current-work.json
    work_file = install_path / "current-work.json"
    if not work_file.exists():
        work_data = {
            "active_project": None,
            "current_domain": None,
            "last_review_round": 0,
            "session_round": 0,
            "pending_updates": [],
        }
        work_file.write_text(
            json.dumps(work_data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        created.append("current-work.json")
        print(f"  Created: current-work.json")

    # Create config.json
    config_file = install_path / "config.json"
    config_file.write_text(
        json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    created.append("config.json")
    print(f"  Created: config.json")

    return created


def _install_domain(install_path, repo_root, domain_name, replacements, created):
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

        if not target.exists():
            target.write_text(content, encoding="utf-8")
            created.append(f"{domain_name}/{target_name}")
            print(f"  Created: {domain_name}/{target_name}")
        else:
            print(f"  Skipped (exists): {domain_name}/{target_name}")

    # Create subdirectories for domain
    subdirs_map = {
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
    for subdir in subdirs_map.get(domain_name, ["projects"]):
        (domain_dest / subdir).mkdir(parents=True, exist_ok=True)


def _install_hooks(install_path, repo_root, created):
    """Install Hook scripts"""
    hooks_src = repo_root / "core" / "hooks"
    hooks_dest = install_path / ".claude" / "hooks"

    for py_file in hooks_src.glob("*.py"):
        target = hooks_dest / py_file.name
        shutil.copy2(py_file, target)
        created.append(f".claude/hooks/{py_file.name}")
        print(f"  Installed Hook: .claude/hooks/{py_file.name}")

    lib_src = hooks_src / "lib"
    lib_dest = hooks_dest / "lib"
    if lib_src.exists():
        for py_file in lib_src.glob("*.py"):
            target = lib_dest / py_file.name
            shutil.copy2(py_file, target)
            created.append(f".claude/hooks/lib/{py_file.name}")
            print(f"  Installed Hook lib: .claude/hooks/lib/{py_file.name}")

        # Install patterns subdirectory
        patterns_src = lib_src / "patterns"
        patterns_dest = lib_dest / "patterns"
        if patterns_src.exists():
            patterns_dest.mkdir(parents=True, exist_ok=True)
            for py_file in patterns_src.glob("*.py"):
                target = patterns_dest / py_file.name
                shutil.copy2(py_file, target)
                created.append(f".claude/hooks/lib/patterns/{py_file.name}")
                print(f"  Installed Hook lib: .claude/hooks/lib/patterns/{py_file.name}")



# ── Phase 5: Memory Server Automated Build ────────────────────────

def install_memory_server_source(install_path: Path, repo_root: Path):
    """Copy memory-server source code"""
    server_src = repo_root / "core" / "memory-server"
    server_dest = install_path / ".claude" / "memory-server"
    server_dest.mkdir(parents=True, exist_ok=True)

    for item in ["src", "package.json", "tsconfig.json", "vitest.config.ts"]:
        src = server_src / item
        dest = server_dest / item
        if src.is_dir():
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(src, dest)
        elif src.is_file():
            shutil.copy2(src, dest)

    print(f"  ✅ Source code copied")


def build_memory_server(install_path: Path) -> dict:
    """Automated build of Memory Server"""
    server_dest = install_path / ".claude" / "memory-server"
    result = {"npm_install": False, "npm_build": False, "artifacts": False, "errors": []}

    # 5.1 npm install
    print("\n  [5.1] Installing dependencies...")
    start = time.time()
    try:
        proc = subprocess.run(
            ["npm", "install"],
            cwd=server_dest,
            capture_output=True,
            text=True,
            timeout=300,
        )
        elapsed = time.time() - start
        if proc.returncode != 0:
            result["errors"].append(f"npm install failed (exit {proc.returncode}): {proc.stderr[:500]}")
            print(f"  ❌ npm install failed ({elapsed:.0f}s)")

            # Auto-fix attempt: clean node_modules and retry
            print("  🔄 Cleaning node_modules and retrying...")
            nm = server_dest / "node_modules"
            if nm.exists():
                shutil.rmtree(nm)
            lock = server_dest / "package-lock.json"
            if lock.exists():
                lock.unlink()

            proc2 = subprocess.run(
                ["npm", "install"],
                cwd=server_dest,
                capture_output=True,
                text=True,
                timeout=300,
            )
            if proc2.returncode != 0:
                result["errors"].append(f"npm install retry still failed: {proc2.stderr[:500]}")
                print(f"  ❌ Retry still failed")
                return result
            else:
                print(f"  ✅ Retry succeeded")
                result["npm_install"] = True
        else:
            result["npm_install"] = True
            print(f"  ✅ Dependencies installed ({elapsed:.0f}s)")
    except subprocess.TimeoutExpired:
        result["errors"].append("npm install timed out (300s)")
        print(f"  ❌ npm install timed out")
        return result
    except FileNotFoundError:
        result["errors"].append("npm command not found")
        print(f"  ❌ npm command not found")
        return result

    # 5.2 npm run build
    print("\n  [5.2] Building TypeScript...")
    start = time.time()
    try:
        proc = subprocess.run(
            ["npm", "run", "build"],
            cwd=server_dest,
            capture_output=True,
            text=True,
            timeout=120,
        )
        elapsed = time.time() - start
        if proc.returncode != 0:
            result["errors"].append(f"npm run build failed: {proc.stderr[:500]}")
            print(f"  ❌ Build failed ({elapsed:.0f}s)")
            if proc.stderr:
                # Print first 10 error lines for diagnosis
                err_lines = proc.stderr.strip().split("\n")[:10]
                for line in err_lines:
                    print(f"    {line}")
            return result
        result["npm_build"] = True
        print(f"  ✅ Build completed ({elapsed:.0f}s)")
    except subprocess.TimeoutExpired:
        result["errors"].append("npm run build timed out (120s)")
        print(f"  ❌ Build timed out")
        return result

    # 5.3 Verify build artifacts
    print("\n  [5.3] Verifying build artifacts...")
    required_files = ["dist/index.js", "dist/search.js", "dist/indexer.js", "dist/embeddings.js"]
    missing = []
    for f in required_files:
        if not (server_dest / f).exists():
            missing.append(f)

    if missing:
        result["errors"].append(f"Missing build artifacts: {', '.join(missing)}")
        print(f"  ❌ Missing files: {', '.join(missing)}")
    else:
        result["artifacts"] = True
        print(f"  ✅ All build artifacts verified ({len(required_files)} files)")

    return result


# ── Phase 6: Plugin Installation ──────────────────────────────────────

def install_plugin(install_path: Path, repo_root: Path, version: str = "1.0.0"):
    """Install global plugin to ~/.claude/plugins/cache/pms/personal-memory-system/{version}/"""
    plugin_path = Path.home() / ".claude" / "plugins" / "cache" / "pms" / "personal-memory-system" / version
    plugin_src = repo_root / "plugin"

    print(f"\n  [6.1] Creating plugin directory: {plugin_path}")
    if plugin_path.exists():
        shutil.rmtree(plugin_path)
    plugin_path.mkdir(parents=True, exist_ok=True)

    # Copy .claude-plugin/
    shutil.copytree(plugin_src / ".claude-plugin", plugin_path / ".claude-plugin")
    print(f"  Copied: .claude-plugin/")

    # Copy hooks/
    shutil.copytree(plugin_src / "hooks", plugin_path / "hooks")
    print(f"  Copied: hooks/")

    # Copy scripts/
    shutil.copytree(plugin_src / "scripts", plugin_path / "scripts")
    # Ensure scripts are executable
    for sh_file in (plugin_path / "scripts").glob("*.sh"):
        sh_file.chmod(sh_file.stat().st_mode | 0o755)
    print(f"  Copied: scripts/")

    # Copy core/hooks/ → src/ (all *.py + lib/ including patterns/)
    print(f"\n  [6.2] Copying hook source code to plugin src/...")
    hooks_src = repo_root / "core" / "hooks"
    src_dest = plugin_path / "src"
    src_dest.mkdir(parents=True, exist_ok=True)

    for py_file in hooks_src.glob("*.py"):
        shutil.copy2(py_file, src_dest / py_file.name)
        print(f"  Copied: src/{py_file.name}")

    # Copy lib/ (including patterns/)
    lib_src = hooks_src / "lib"
    lib_dest = src_dest / "lib"
    if lib_src.exists():
        shutil.copytree(lib_src, lib_dest)
        print(f"  Copied: src/lib/ (with patterns/)")

    # Process templates → concrete files
    print(f"\n  [6.3] Processing plugin templates...")
    mcp_server_path = str(install_path / ".claude" / "memory-server" / "dist" / "index.js")

    # config.json
    config_template = (plugin_src / "config.json.template").read_text(encoding="utf-8")
    config_content = config_template.replace("{{HOME_PROJECT}}", str(install_path))
    (plugin_path / "config.json").write_text(config_content, encoding="utf-8")
    print(f"  Created: config.json (home_project={install_path})")

    # .mcp.json
    mcp_template = (plugin_src / ".mcp.json.template").read_text(encoding="utf-8")
    mcp_content = mcp_template.replace("{{HOME_PROJECT}}", str(install_path))
    mcp_content = mcp_content.replace("{{MCP_SERVER_PATH}}", mcp_server_path)
    (plugin_path / ".mcp.json").write_text(mcp_content, encoding="utf-8")
    print(f"  Created: .mcp.json")

    print(f"  ✅ Plugin installed to {plugin_path}")
    return plugin_path


def register_plugin(plugin_path: Path, version: str = "1.0.0"):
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
    print(f"  ✅ Plugin registered: {plugin_key}")


# ── Phase 7: Post-install Tests ──────────────────────────────────────

def run_post_install_tests(install_path: Path) -> dict:
    """Phase 7: Automated post-install testing"""
    results = {
        "hook_syntax": {"ok": False, "details": ""},
        "mcp_server_start": {"ok": False, "details": ""},
        "config_validation": {"ok": False, "details": ""},
        "file_structure": {"ok": False, "details": ""},
    }

    # 7.1 Hook script syntax check
    print("\n  [7.1] Hook script syntax check...")
    hooks_path = install_path / ".claude" / "hooks"
    hook_errors = []
    hook_files = list(hooks_path.glob("*.py"))

    for hook_file in hook_files:
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "py_compile", str(hook_file)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if proc.returncode != 0:
                hook_errors.append(f"{hook_file.name}: {proc.stderr.strip()}")
        except Exception as e:
            hook_errors.append(f"{hook_file.name}: {e}")

    # Also check files under lib/
    lib_path = hooks_path / "lib"
    if lib_path.exists():
        for py_file in lib_path.glob("*.py"):
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "py_compile", str(py_file)],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if proc.returncode != 0:
                    hook_errors.append(f"lib/{py_file.name}: {proc.stderr.strip()}")
            except Exception as e:
                hook_errors.append(f"lib/{py_file.name}: {e}")

    if hook_errors:
        results["hook_syntax"]["details"] = "; ".join(hook_errors)
        print(f"  ❌ {len(hook_errors)} syntax error(s)")
    else:
        results["hook_syntax"]["ok"] = True
        print(f"  ✅ {len(hook_files)} Hook script(s) passed syntax check")

    # 7.2 MCP Server startup test
    print("\n  [7.2] MCP Server startup test...")
    index_js = install_path / ".claude" / "memory-server" / "dist" / "index.js"
    if index_js.exists():
        try:
            env = os.environ.copy()
            env["CLAUDE_PROJECT_DIR"] = str(install_path)
            proc = subprocess.Popen(
                ["node", str(index_js)],
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            # Wait up to 5 seconds to check startup
            try:
                _, stderr = proc.communicate(timeout=5)
                stderr_text = stderr.decode("utf-8", errors="replace")
                if "MCP Server started" in stderr_text or "MCP server started" in stderr_text:
                    results["mcp_server_start"]["ok"] = True
                    results["mcp_server_start"]["details"] = "Started successfully"
                    print(f"  ✅ MCP Server started successfully")
                elif proc.returncode is not None and proc.returncode != 0:
                    results["mcp_server_start"]["details"] = f"Startup failed (exit {proc.returncode}): {stderr_text[:200]}"
                    print(f"  ❌ MCP Server startup failed")
                else:
                    # Process exited without clear signal
                    results["mcp_server_start"]["ok"] = True
                    results["mcp_server_start"]["details"] = f"Process exited normally: {stderr_text[:200]}"
                    print(f"  ✅ MCP Server started without errors")
            except subprocess.TimeoutExpired:
                # Timeout means service is still running (waiting for stdio input), which is normal
                proc.kill()
                proc.wait()
                results["mcp_server_start"]["ok"] = True
                results["mcp_server_start"]["details"] = "Service started normally (did not exit within 5s, test process terminated)"
                print(f"  ✅ MCP Server started normally (test process terminated)")
        except FileNotFoundError:
            results["mcp_server_start"]["details"] = "node command not found"
            print(f"  ❌ node command not found")
        except Exception as e:
            results["mcp_server_start"]["details"] = str(e)
            print(f"  ❌ Startup error: {e}")
    else:
        results["mcp_server_start"]["details"] = "dist/index.js does not exist"
        print(f"  ⚠️  Skipped (dist/index.js does not exist)")

    # 7.3 Config file validation
    print("\n  [7.3] Config file validation...")
    config_errors = []

    # config.json (home project)
    config_file = install_path / "config.json"
    if config_file.exists():
        try:
            data = json.loads(config_file.read_text())
            if not data.get("user", {}).get("name"):
                config_errors.append("config.json: user.name is empty")
        except json.JSONDecodeError as e:
            config_errors.append(f"config.json: invalid JSON - {e}")
    else:
        config_errors.append("config.json does not exist")

    # Plugin config.json
    plugin_path = Path.home() / ".claude" / "plugins" / "cache" / "pms" / "personal-memory-system"
    plugin_versions = list(plugin_path.glob("*")) if plugin_path.exists() else []
    if plugin_versions:
        latest_plugin = plugin_versions[-1]
        plugin_config = latest_plugin / "config.json"
        if plugin_config.exists():
            try:
                data = json.loads(plugin_config.read_text())
                if not data.get("home_project"):
                    config_errors.append("plugin config.json: home_project is empty")
                elif data["home_project"] != str(install_path):
                    config_errors.append(f"plugin config.json: home_project mismatch (expected {install_path})")
            except json.JSONDecodeError as e:
                config_errors.append(f"plugin config.json: invalid JSON - {e}")
        else:
            config_errors.append("plugin config.json does not exist")

        # Plugin .mcp.json
        plugin_mcp = latest_plugin / ".mcp.json"
        if plugin_mcp.exists():
            try:
                data = json.loads(plugin_mcp.read_text())
                ms = data.get("personal-memory-system", {})
                if ms.get("command") != "node":
                    config_errors.append("plugin .mcp.json: command is not node")
                if not ms.get("args"):
                    config_errors.append("plugin .mcp.json: args is empty")
            except json.JSONDecodeError as e:
                config_errors.append(f"plugin .mcp.json: invalid JSON - {e}")
        else:
            config_errors.append("plugin .mcp.json does not exist")
    else:
        config_errors.append("Plugin directory not found")

    if config_errors:
        results["config_validation"]["details"] = "; ".join(config_errors)
        print(f"  ❌ {len(config_errors)} config issue(s)")
    else:
        results["config_validation"]["ok"] = True
        print(f"  ✅ All config files validated")

    # 7.4 File structure integrity check
    print("\n  [7.4] File structure integrity check...")
    required_files = [
        "CLAUDE.md",
        "config.json",
        "current-work.json",
        "_me/profile.md",
        "_me/writing-style.md",
        "_me/preferences.md",
        "_me/lessons.md",
        "_me/workflows.md",
        "_me/response-format.md",
        ".claude/hooks/session-start.py",
        ".claude/hooks/user-prompt.py",
        ".claude/hooks/on-stop.py",
        ".claude/hooks/session-end.py",
        ".claude/hooks/lib/hook_utils.py",
    ]
    missing_files = []
    for f in required_files:
        if not (install_path / f).exists():
            missing_files.append(f)

    if missing_files:
        results["file_structure"]["details"] = f"Missing: {', '.join(missing_files)}"
        print(f"  ❌ Missing {len(missing_files)} required file(s)")
        for f in missing_files:
            print(f"    - {f}")
    else:
        results["file_structure"]["ok"] = True
        print(f"  ✅ All {len(required_files)} required files present")

    return results


# ── Phase 7.5: Clean Up Test Files ───────────────────────────────────

def cleanup_test_files(install_path: Path) -> list:
    """Clean up test files not needed at runtime after tests pass"""
    server_path = install_path / ".claude" / "memory-server"
    cleaned = []

    # Clean up src/*.test.ts
    for f in glob.glob(str(server_path / "src" / "*.test.ts")):
        os.remove(f)
        cleaned.append(os.path.relpath(f, install_path))

    # Clean up dist/*.test.js and dist/*.test.d.ts
    for pattern in ["*.test.js", "*.test.d.ts"]:
        for f in glob.glob(str(server_path / "dist" / pattern)):
            os.remove(f)
            cleaned.append(os.path.relpath(f, install_path))

    # Clean up vitest.config.ts
    vitest_config = server_path / "vitest.config.ts"
    if vitest_config.exists():
        vitest_config.unlink()
        cleaned.append(os.path.relpath(str(vitest_config), install_path))

    if cleaned:
        print(f"\n  [7.5] Cleaning up test files...")
        for f in cleaned:
            print(f"    Deleted: {f}")
        print(f"  ✅ Cleaned up {len(cleaned)} test file(s)")

    return cleaned


# ── Phase 8: Generate Install Report ────────────────────────────────────

def generate_report(
    install_path: Path,
    env_check: dict,
    build_result: dict,
    test_results: dict,
    created_files: list,
    start_time: float,
) -> dict:
    """Generate structured installation report"""
    elapsed = time.time() - start_time

    report = {
        "timestamp": datetime.now().isoformat(),
        "install_path": str(install_path),
        "duration_seconds": round(elapsed, 1),
        "environment": {
            "python": env_check["python"]["version"],
            "node": env_check["node"]["version"],
            "npm": env_check["npm"]["version"],
            "claude_code": env_check["claude"]["version"],
        },
        "files_created": len(created_files),
        "build": build_result,
        "tests": test_results,
        "overall_success": True,
    }

    # Determine overall success
    if build_result.get("errors"):
        report["overall_success"] = False
    for test_name, test_result in test_results.items():
        if not test_result.get("ok"):
            report["overall_success"] = False
            break

    return report


def save_report(install_path: Path, report: dict):
    """Save installation report"""
    report_file = install_path / ".install-report.json"
    report_file.write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return report_file


# ── Hook Execution Test ────────────────────────────────────────────

def test_hook_execution(install_path: Path) -> dict:
    """Test whether session-start Hook can execute and return valid JSON"""
    result = {"ok": False, "details": ""}
    hook = install_path / ".claude" / "hooks" / "session-start.py"

    if not hook.exists():
        result["details"] = "session-start.py does not exist"
        return result

    try:
        env = os.environ.copy()
        env["CLAUDE_PROJECT_DIR"] = str(install_path)

        proc = subprocess.run(
            [sys.executable, str(hook)],
            input="{}",
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
        )

        if proc.returncode != 0:
            result["details"] = f"Exit code {proc.returncode}: {proc.stderr[:200]}"
            return result

        stdout = proc.stdout.strip()
        if not stdout:
            result["details"] = "No output"
            return result

        output = json.loads(stdout)
        if "continue" in output:
            result["ok"] = True
            has_msg = bool(output.get("systemMessage"))
            result["details"] = f"Normal response (systemMessage: {'yes' if has_msg else 'no'})"
        else:
            result["details"] = f"Output missing 'continue' field: {stdout[:100]}"

    except json.JSONDecodeError:
        result["details"] = f"Output is not valid JSON: {proc.stdout[:100]}"
    except subprocess.TimeoutExpired:
        result["details"] = "Execution timed out (15s)"
    except Exception as e:
        result["details"] = str(e)

    return result


def load_seeds_from_file(path: str) -> dict:
    """Load onboarding seeds from a JSON file (for non-interactive / AI agent mode).

    Supports both v1 (flat) and v2 (structured) formats.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, IOError) as e:
        print(f"ERROR: Could not read seeds file '{path}': {e}")
        sys.exit(1)

    version = data.get("version", 1)

    if version >= 2:
        # v2: validate roles (non-empty array) and domains (non-empty array)
        if not data.get("roles") or not isinstance(data["roles"], list):
            print("ERROR: Seeds v2 file missing required field: roles (non-empty array)")
            sys.exit(1)
        if not data.get("domains") or not isinstance(data["domains"], list):
            print("ERROR: Seeds v2 file missing required field: domains (non-empty array)")
            sys.exit(1)
        # Ensure name and language exist
        if not data.get("name"):
            print("ERROR: Seeds file missing required field: name")
            sys.exit(1)
        if not data.get("language"):
            data["language"] = "en"
        # Auto-generate role_and_context if missing
        if not data.get("role_and_context"):
            try:
                from onboarding import _build_role_and_context
                data["role_and_context"] = _build_role_and_context(data, data["language"])
            except ImportError:
                pass
    else:
        # v1: original validation
        required = ["name", "language"]
        for key in required:
            if not data.get(key):
                print(f"ERROR: Seeds file missing required field: {key}")
                sys.exit(1)

    return data


# ── Path Safety Validation ─────────────────────────────────


def _is_existing_pms_dir(path: Path) -> bool:
    """Check if directory is an existing PMS installation (config.json has PMS schema)."""
    config_file = path / "config.json"
    if not config_file.exists():
        return False
    try:
        data = json.loads(config_file.read_text(encoding="utf-8"))
        return "version" in data and "user" in data
    except (json.JSONDecodeError, IOError):
        return False


def _is_repo_dir(path: Path) -> bool:
    """Check if target path is inside the source code repository."""
    repo_root = get_repo_root().resolve()
    try:
        path.resolve().relative_to(repo_root)
        return True
    except ValueError:
        return False


def validate_install_target(install_path: Path, force: bool = False):
    """Validate install target directory is safe to write to.

    Exits with clear error message if the target is unsafe.
    Designed for both human and AI Agent callers (no interactive prompts).
    """
    if not install_path.exists():
        return  # New directory, safe

    if not install_path.is_dir():
        print(f"ERROR: Target path exists but is not a directory.", file=sys.stderr)
        print(f"  Path: {install_path}", file=sys.stderr)
        sys.exit(1)

    if _is_existing_pms_dir(install_path):
        print(f"  Detected existing PMS installation, upgrading: {install_path}")
        return

    if _is_repo_dir(install_path):
        print(f"ERROR: Target directory is inside the PMS source code repository.", file=sys.stderr)
        print(f"  Directory: {install_path}", file=sys.stderr)
        print(f"  Repo root: {get_repo_root().resolve()}", file=sys.stderr)
        print(f"", file=sys.stderr)
        print(f"  Suggested fix:", file=sys.stderr)
        print(f'    --install-dir "{DEFAULT_INSTALL_DIR}"', file=sys.stderr)
        sys.exit(1)

    # Check if directory has non-PMS content
    entries = list(install_path.iterdir())
    non_pms = [
        e.name for e in entries
        if e.name not in PMS_MARKER_FILES and e.name not in PMS_MARKER_DIRS
        and not e.name.startswith(".")
    ]

    if non_pms:
        if force:
            print(f"  WARNING: Installing into non-empty directory (--force): {install_path}")
            return

        examples = ", ".join(sorted(non_pms)[:5])
        print(f"ERROR: Target directory is not empty and is not a PMS installation.", file=sys.stderr)
        print(f"  Directory: {install_path}", file=sys.stderr)
        print(f"  Found {len(non_pms)} existing entries (e.g.: {examples})", file=sys.stderr)
        print(f"", file=sys.stderr)
        print(f"  This would scatter PMS files (CLAUDE.md, _me/, config.json) among your existing files.", file=sys.stderr)
        print(f"", file=sys.stderr)
        print(f"  Suggested fix:", file=sys.stderr)
        print(f'    --install-dir "{install_path / "personal-memory"}"', file=sys.stderr)
        print(f"", file=sys.stderr)
        print(f"  Or force install here:", file=sys.stderr)
        print(f"    --force", file=sys.stderr)
        sys.exit(1)


# ── Main ────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Personal Memory System — Fully Automated Installer"
    )
    parser.add_argument("--name", help="User name")
    parser.add_argument("--role", default="", help="User role")
    parser.add_argument(
        "--install-dir",
        help=f"Target directory where all PMS files will be created. "
             f"Defaults to {DEFAULT_INSTALL_DIR}",
    )
    parser.add_argument("--config", help="Config file path")
    parser.add_argument(
        "--domains", default="Product,Growth", help="Enabled domains (comma-separated)"
    )
    parser.add_argument("--skip-checks", action="store_true", help="Skip environment checks")
    parser.add_argument("--skip-build", action="store_true", help="Skip npm build")
    parser.add_argument("--skip-tests", action="store_true", help="Skip post-install tests")
    parser.add_argument("--skip-bootstrap", action="store_true", help="Skip bootstrap profile analysis")
    parser.add_argument("--seeds", help="Path to onboarding seeds JSON file (for non-interactive mode)")
    parser.add_argument(
        "--force", action="store_true",
        help="Force install into non-empty directory that is not an existing PMS installation",
    )
    args = parser.parse_args()

    start_time = time.time()

    print("=" * 50)
    print("Personal Memory System — Automated Installer")
    print("=" * 50)

    # Phase 1: Environment check
    env_check = check_prerequisites()
    if not args.skip_checks:
        if not print_env_check(env_check):
            print("\nPlease resolve the above issues and try again. Use --skip-checks to skip.")
            sys.exit(1)
    else:
        print("\n[Phase 1] Environment check... (skipped)")

    # Phase 2: Configuration
    print("\n[Phase 2] Collecting configuration...")
    config, user_name, user_role, install_path = build_config(args)
    print(f"  User: {user_name}")
    print(f"  Install directory: {install_path}")
    domains_str = ", ".join(
        d for d, c in config["domains"].items() if c.get("enabled")
    )
    print(f"  Domains: {domains_str or 'none'}")

    # Build replacement mapping
    language = config.get("user", {}).get("language", "en")
    replacements = {
        "USER_NAME": user_name,
        "USER_ROLE": user_role,
        "COMPANY_PRODUCT": "",
        "CURRENT_STAGE": user_role or "TBD",
        "RESPONSIBILITIES": "- TBD",
        "WORK_FOCUS": "- TBD",
        "PROJECTS": "- TBD",
        "WORK_PATTERN": "- TBD",
        "STYLE_SUMMARY": "TBD",
        "INSTALL_DATE": datetime.now().strftime("%Y-%m-%d"),
        "PRODUCT_ENABLED": config["domains"].get("Product", {}).get("enabled", False),
        "GROWTH_ENABLED": config["domains"].get("Growth", {}).get("enabled", False),
        "LANGUAGE_EN": language == "en",
        "LANGUAGE_ZH": language == "zh",
    }

    # Phase 3 & 4: Install templates + Hooks
    print(f"\n[Phase 3-4] Installing templates and Hooks...")
    validate_install_target(install_path, force=args.force)
    install_path.mkdir(parents=True, exist_ok=True)
    created_files = install_templates(install_path, config, replacements)

    # Phase 5: Memory Server automated build
    print(f"\n[Phase 5] Memory Server automated build...")
    repo_root = get_repo_root()

    print("  Copying source code...")
    install_memory_server_source(install_path, repo_root)

    build_result = {"npm_install": False, "npm_build": False, "artifacts": False, "errors": []}
    if not args.skip_build:
        build_result = build_memory_server(install_path)
    else:
        print("  (build skipped)")
        build_result["errors"].append("Build skipped (--skip-build)")

    # Phase 6: Install global plugin
    print(f"\n[Phase 6] Installing global plugin...")
    plugin_path = install_plugin(install_path, repo_root)
    register_plugin(plugin_path)

    # Phase 7: Post-install tests
    test_results = {}
    if not args.skip_tests:
        print(f"\n[Phase 7] Post-install tests...")
        test_results = run_post_install_tests(install_path)

        # Additional test: Hook execution test
        print("\n  [7.6] Hook execution test...")
        hook_exec = test_hook_execution(install_path)
        test_results["hook_execution"] = hook_exec
        if hook_exec["ok"]:
            print(f"  ✅ session-start Hook executed successfully: {hook_exec['details']}")
        else:
            print(f"  ❌ session-start Hook execution failed: {hook_exec['details']}")
    else:
        print(f"\n[Phase 7] Post-install tests... (skipped)")

    # Phase 7.5: Clean up test files (only when all tests pass and build completed)
    cleaned_files = []
    if not args.skip_tests and not args.skip_build:
        all_passed = all(v.get("ok") for v in test_results.values())
        if all_passed:
            cleaned_files = cleanup_test_files(install_path)

    # Phase 8: Generate install report
    print(f"\n[Phase 8] Generating install report...")
    report = generate_report(
        install_path, env_check, build_result, test_results, created_files, start_time
    )
    if cleaned_files:
        report["cleaned_files"] = cleaned_files
    report_file = save_report(install_path, report)

    # Phase 8.5: Onboarding (always runs — seeds must be collected)
    seeds = None
    try:
        from onboarding import run_onboarding, write_seeds_to_files, save_seeds_file, print_results
    except ImportError:
        # Try with script directory in path
        sys.path.insert(0, str(repo_root / "scripts"))
        from onboarding import run_onboarding, write_seeds_to_files, save_seeds_file, print_results

    if args.seeds:
        # Path A: Seeds JSON provided (AI agent mode)
        print(f"\n[Phase 8.5] Onboarding from seeds file: {args.seeds}")
        seeds = load_seeds_from_file(args.seeds)
        seeds["completed"] = True
        chosen_lang = seeds.get("language", "en")
        written = write_seeds_to_files(install_path, seeds, chosen_lang)
        save_seeds_file(install_path, seeds)
        if chosen_lang != "en":
            _update_config_language(install_path, chosen_lang)
        print(f"  ✅ Onboarding seeds applied")
        if written:
            print(f"  Written: {', '.join(written)}")
    elif sys.stdin.isatty():
        # Path B: Interactive TTY (manual user mode)
        print(f"\n[Phase 8.5] Interactive onboarding...")
        seeds = run_onboarding(install_path, user_name=user_name)
        if seeds and seeds.get("completed"):
            chosen_lang = seeds.get("language", "en")
            written = write_seeds_to_files(install_path, seeds, chosen_lang)
            save_seeds_file(install_path, seeds)
            if chosen_lang != "en":
                _update_config_language(install_path, chosen_lang)
            print_results(seeds, chosen_lang)
        elif seeds and seeds.get("skipped"):
            print("  Onboarding skipped by user")
    else:
        # Path C: Non-TTY without seeds → error
        print(f"\n[Phase 8.5] Onboarding...")
        print("ERROR: Non-interactive mode requires --seeds <path-to-json>")
        print("Create a JSON file with keys: language, name, role_and_context,")
        print("work_activities, collaboration_style, output_style, preferences_and_tools")
        sys.exit(1)

    # Phase 9: Bootstrap agent (background)
    bootstrap_launched = False
    if not args.skip_bootstrap and report["overall_success"]:
        print(f"\n[Phase 9] Launching bootstrap agent...")
        print(f"  Analyzing conversation history to build your profile...")
        print(f"  Using Claude AI for intelligent extraction...")
        print(f"  This runs in the background (2-5 minutes depending on data size).")

        bootstrap_script = repo_root / "scripts" / "bootstrap.py"
        if bootstrap_script.exists():
            try:
                log_file = open(install_path / ".bootstrap-log.txt", "w")
                bootstrap_args = [
                    sys.executable, str(bootstrap_script),
                    "--install-dir", str(install_path),
                    "--background",
                ]
                # Pass seeds file to bootstrap if available
                seeds_file = install_path / ".interview-seeds.json"
                if seeds_file.exists():
                    bootstrap_args.extend(["--seeds", str(seeds_file)])
                subprocess.Popen(
                    bootstrap_args,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                )
                bootstrap_launched = True
                print(f"  ✅ Bootstrap launched in background")
                print(f"  Log: {install_path / '.bootstrap-log.txt'}")
                print(f"\n  💡 To check bootstrap progress:")
                print(f"     tail -f {install_path / '.bootstrap-log.txt'}")
            except Exception as e:
                print(f"  ⚠️  Bootstrap launch failed: {e}")
        else:
            print(f"  ⚠️  bootstrap.py not found at {bootstrap_script}")
    elif args.skip_bootstrap:
        print(f"\n[Phase 9] Bootstrap agent... (skipped)")

    # Final output
    elapsed = time.time() - start_time
    print("\n" + "=" * 50)
    if report["overall_success"]:
        print("✅ Installation successful!")
    else:
        print("⚠️  Installation completed (some checks failed)")
    print("=" * 50)

    print(f"\nInstall directory: {install_path}")
    print(f"Verification report: {report_file}")
    print(f"Total time: {elapsed:.1f}s")

    # Statistics
    passed = sum(1 for v in test_results.values() if v.get("ok"))
    failed = sum(1 for v in test_results.values() if not v.get("ok"))
    if test_results:
        print(f"Test results: {passed} passed, {failed} failed")

    print("\nNext steps:")
    if bootstrap_launched:
        print(f"  1. Wait for bootstrap to finish (~1-2 min), then review {install_path}/_me/profile.md")
    else:
        print(f"  1. Edit {install_path}/_me/profile.md to complete your profile")
    print(f"  2. Edit {install_path}/_me/writing-style.md to configure writing style")
    print(f"  3. Restart Claude Code to activate the plugin")
    print(f"  4. Run 'claude chat' in any project to test the global memory system")

    if not report["overall_success"]:
        print(f"\nRun the verification tool to troubleshoot:")
        print(f"  python3 scripts/verify-installation.py {install_path}")

    sys.exit(0 if report["overall_success"] else 1)


if __name__ == "__main__":
    main()
