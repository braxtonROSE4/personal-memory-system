#!/usr/bin/env python3
"""
Personal Memory System — Installation Verification Tool

Automatically runs all checks from VERIFY.md and outputs a structured verification report.

Usage:
  python3 scripts/verify-installation.py /path/to/install-dir
  python3 scripts/verify-installation.py /path/to/install-dir --fix    # fix mode
  python3 scripts/verify-installation.py /path/to/install-dir --json   # JSON output
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path


class Check:
    """Single check result"""
    def __init__(self, name: str, category: str):
        self.name = name
        self.category = category
        self.status = "pending"  # pending, passed, failed, warning, fixed
        self.details = ""
        self.fix_applied = ""

    def to_dict(self):
        d = {"name": self.name, "category": self.category, "status": self.status}
        if self.details:
            d["details"] = self.details
        if self.fix_applied:
            d["fix_applied"] = self.fix_applied
        return d


def check_file_exists(install_dir: Path, rel_path: str, optional: bool = False) -> Check:
    """Check if a file exists"""
    check = Check(f"File: {rel_path}", "File Structure")
    full = install_dir / rel_path
    if full.exists():
        check.status = "passed"
    elif optional:
        check.status = "warning"
        check.details = "Optional file does not exist"
    else:
        check.status = "failed"
        check.details = "File does not exist"
    return check


def check_dir_exists(install_dir: Path, rel_path: str) -> Check:
    """Check if a directory exists"""
    check = Check(f"Directory: {rel_path}", "File Structure")
    full = install_dir / rel_path
    if full.exists() and full.is_dir():
        check.status = "passed"
    else:
        check.status = "failed"
        check.details = "Directory does not exist"
    return check


def check_json_valid(install_dir: Path, rel_path: str) -> Check:
    """Validate JSON file format"""
    check = Check(f"JSON format: {rel_path}", "Config Validation")
    full = install_dir / rel_path
    if not full.exists():
        check.status = "failed"
        check.details = "File does not exist"
        return check

    try:
        data = json.loads(full.read_text(encoding="utf-8"))
        check.status = "passed"
        check.details = f"Valid JSON ({len(json.dumps(data))} bytes)"
    except json.JSONDecodeError as e:
        check.status = "failed"
        check.details = f"Invalid JSON: {e}"
    return check


def check_config_json(install_dir: Path) -> list:
    """Validate config.json content"""
    checks = []
    full = install_dir / "config.json"

    c = Check("config.json content", "Config Validation")
    if not full.exists():
        c.status = "failed"
        c.details = "File does not exist"
        checks.append(c)
        return checks

    try:
        data = json.loads(full.read_text(encoding="utf-8"))

        # user.name
        c1 = Check("config.json: user.name", "Config Validation")
        name = data.get("user", {}).get("name", "")
        if name and name != "{{USER_NAME}}":
            c1.status = "passed"
            c1.details = f"Value: {name}"
        else:
            c1.status = "failed"
            c1.details = f"Not filled or still placeholder: {name!r}"
        checks.append(c1)

        # domains
        c2 = Check("config.json: domains", "Config Validation")
        domains = data.get("domains", {})
        enabled = [d for d, v in domains.items() if v.get("enabled")]
        c2.status = "passed"
        c2.details = f"Enabled domains: {', '.join(enabled) or 'none'}"
        checks.append(c2)

        # system.hooks_enabled
        c3 = Check("config.json: hooks_enabled", "Config Validation")
        if data.get("system", {}).get("hooks_enabled"):
            c3.status = "passed"
        else:
            c3.status = "warning"
            c3.details = "hooks_enabled is not enabled"
        checks.append(c3)

    except json.JSONDecodeError:
        c.status = "failed"
        c.details = "JSON parse failed"
        checks.append(c)

    return checks


def check_mcp_json(install_dir: Path) -> list:
    """Validate plugin .mcp.json content"""
    checks = []
    plugin_dir = Path.home() / ".claude" / "plugins" / "cache" / "pms" / "personal-memory-system"

    if not plugin_dir.exists():
        c = Check("Plugin .mcp.json exists", "Config Validation")
        c.status = "failed"
        c.details = "Plugin directory not found"
        checks.append(c)
        return checks

    versions = list(plugin_dir.glob("*"))
    if not versions:
        c = Check("Plugin version exists", "Config Validation")
        c.status = "failed"
        c.details = "No plugin version found"
        checks.append(c)
        return checks

    full = versions[-1] / ".mcp.json"
    if not full.exists():
        c = Check("Plugin .mcp.json exists", "Config Validation")
        c.status = "failed"
        c.details = "File does not exist"
        checks.append(c)
        return checks

    try:
        data = json.loads(full.read_text(encoding="utf-8"))
        ms = data.get("personal-memory-system", {})

        c1 = Check("Plugin .mcp.json: personal-memory-system exists", "Config Validation")
        c1.status = "passed" if ms else "failed"
        checks.append(c1)

        c2 = Check("Plugin .mcp.json: command=node", "Config Validation")
        if ms.get("command") == "node":
            c2.status = "passed"
        else:
            c2.status = "failed"
            c2.details = f"command={ms.get('command')!r}"
        checks.append(c2)

        c3 = Check("Plugin .mcp.json: args contains dist/index.js", "Config Validation")
        args = ms.get("args", [])
        if args and "dist/index.js" in str(args):
            c3.status = "passed"
        else:
            c3.status = "failed"
            c3.details = f"args={args}"
        checks.append(c3)

        c4 = Check("Plugin .mcp.json: CLAUDE_PROJECT_DIR", "Config Validation")
        env_dir = ms.get("env", {}).get("CLAUDE_PROJECT_DIR", "")
        if env_dir:
            c4.status = "passed"
            c4.details = f"Value: {env_dir}"
        else:
            c4.status = "warning"
            c4.details = "Not set"
        checks.append(c4)

    except json.JSONDecodeError:
        c = Check("Plugin .mcp.json format", "Config Validation")
        c.status = "failed"
        c.details = "JSON parse failed"
        checks.append(c)

    return checks


def check_plugin_hooks(install_dir: Path) -> list:
    """Validate plugin hooks.json"""
    checks = []
    plugin_dir = Path.home() / ".claude" / "plugins" / "cache" / "pms" / "personal-memory-system"

    if not plugin_dir.exists():
        c = Check("Plugin hooks.json exists", "Hook Config")
        c.status = "failed"
        c.details = "Plugin directory not found"
        checks.append(c)
        return checks

    versions = list(plugin_dir.glob("*"))
    if not versions:
        c = Check("Plugin hooks.json exists", "Hook Config")
        c.status = "failed"
        c.details = "No plugin version found"
        checks.append(c)
        return checks

    full = versions[-1] / "hooks" / "hooks.json"
    if not full.exists():
        c = Check("Plugin hooks.json exists", "Hook Config")
        c.status = "failed"
        c.details = "File does not exist"
        checks.append(c)
        return checks

    try:
        data = json.loads(full.read_text(encoding="utf-8"))
        hooks = data.get("hooks", {})

        for hook_name in ["SessionStart", "UserPromptSubmit", "Stop", "SessionEnd"]:
            c = Check(f"Plugin hooks: {hook_name}", "Hook Config")
            if hook_name in hooks:
                c.status = "passed"
            else:
                c.status = "failed"
                c.details = f"Missing hooks.{hook_name} config"
            checks.append(c)

    except json.JSONDecodeError:
        c = Check("Plugin hooks.json format", "Hook Config")
        c.status = "failed"
        c.details = "JSON parse failed"
        checks.append(c)

    return checks


def check_hook_syntax(install_dir: Path) -> list:
    """Check Hook script syntax"""
    checks = []
    hooks_dir = install_dir / ".claude" / "hooks"

    hook_files = list(hooks_dir.glob("*.py"))
    lib_files = list((hooks_dir / "lib").glob("*.py")) if (hooks_dir / "lib").exists() else []

    for py_file in hook_files + lib_files:
        rel = py_file.relative_to(install_dir)
        c = Check(f"Syntax: {rel}", "Hook Validation")
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "py_compile", str(py_file)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if proc.returncode == 0:
                c.status = "passed"
            else:
                c.status = "failed"
                c.details = proc.stderr.strip()[:200]
        except Exception as e:
            c.status = "failed"
            c.details = str(e)
        checks.append(c)

    return checks


def check_memory_server(install_dir: Path) -> list:
    """Check Memory Server build artifacts"""
    checks = []
    server_dir = install_dir / ".claude" / "memory-server"

    # node_modules
    c1 = Check("node_modules exists", "Memory Server")
    nm = server_dir / "node_modules"
    if nm.exists():
        count = len(list(nm.iterdir()))
        c1.status = "passed"
        c1.details = f"{count} packages"
    else:
        c1.status = "failed"
        c1.details = "Dependencies not installed"
    checks.append(c1)

    # Build artifacts
    for artifact in ["dist/index.js", "dist/search.js", "dist/indexer.js", "dist/embeddings.js"]:
        c = Check(f"Build artifact: {artifact}", "Memory Server")
        if (server_dir / artifact).exists():
            c.status = "passed"
        else:
            c.status = "failed"
            c.details = "File does not exist"
        checks.append(c)

    return checks


def test_mcp_server_startup(install_dir: Path) -> Check:
    """Test whether MCP Server can start"""
    c = Check("MCP Server startup test", "Functional Tests")
    index_js = install_dir / ".claude" / "memory-server" / "dist" / "index.js"

    if not index_js.exists():
        c.status = "failed"
        c.details = "dist/index.js does not exist, skipping"
        return c

    try:
        env = os.environ.copy()
        env["CLAUDE_PROJECT_DIR"] = str(install_dir)

        proc = subprocess.Popen(
            ["node", str(index_js)],
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        try:
            _, stderr = proc.communicate(timeout=5)
            stderr_text = stderr.decode("utf-8", errors="replace")
            if "MCP" in stderr_text.upper() or "server" in stderr_text.lower():
                c.status = "passed"
                c.details = "Started successfully"
            elif proc.returncode == 0 or proc.returncode is None:
                c.status = "passed"
                c.details = "Process exited normally"
            else:
                c.status = "failed"
                c.details = f"Exit code {proc.returncode}: {stderr_text[:200]}"
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            c.status = "passed"
            c.details = "Service running normally (test process terminated)"

    except FileNotFoundError:
        c.status = "failed"
        c.details = "node command not found"
    except Exception as e:
        c.status = "failed"
        c.details = str(e)

    return c


def test_hook_execution(install_dir: Path) -> Check:
    """Test whether Hook can execute and return valid JSON"""
    c = Check("Hook execution test (session-start)", "Functional Tests")
    hook = install_dir / ".claude" / "hooks" / "session-start.py"

    if not hook.exists():
        c.status = "failed"
        c.details = "session-start.py does not exist"
        return c

    try:
        env = os.environ.copy()
        env["CLAUDE_PROJECT_DIR"] = str(install_dir)

        proc = subprocess.run(
            [sys.executable, str(hook)],
            input="{}",
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
        )

        if proc.returncode != 0:
            c.status = "failed"
            c.details = f"Exit code {proc.returncode}: {proc.stderr[:200]}"
            return c

        stdout = proc.stdout.strip()
        if not stdout:
            c.status = "failed"
            c.details = "No output"
            return c

        output = json.loads(stdout)
        if "continue" in output:
            c.status = "passed"
            has_msg = bool(output.get("systemMessage"))
            msg_len = len(output.get("systemMessage", ""))
            c.details = f"Normal response (systemMessage: {'yes' if has_msg else 'no'}, {msg_len} chars)"
        else:
            c.status = "failed"
            c.details = f"Missing 'continue' field"

    except json.JSONDecodeError:
        c.status = "failed"
        c.details = "Output is not valid JSON"
    except subprocess.TimeoutExpired:
        c.status = "failed"
        c.details = "Execution timed out"
    except Exception as e:
        c.status = "failed"
        c.details = str(e)

    return c


# ── Auto-fix ─────────────────────────────────────────────────

def try_fix(install_dir: Path, check: Check) -> bool:
    """Attempt to auto-fix a failed check"""
    if check.status != "failed":
        return False

    # Fix missing node_modules
    if "node_modules" in check.name and "not installed" in check.details.lower():
        server_dir = install_dir / ".claude" / "memory-server"
        if (server_dir / "package.json").exists():
            print(f"    🔧 Fixing: running npm install...")
            try:
                proc = subprocess.run(
                    ["npm", "install"],
                    cwd=server_dir,
                    capture_output=True,
                    text=True,
                    timeout=300,
                )
                if proc.returncode == 0:
                    check.status = "fixed"
                    check.fix_applied = "Ran npm install"
                    return True
            except Exception:
                pass

    # Fix missing build artifacts
    if "Build artifact" in check.name and "does not exist" in check.details:
        server_dir = install_dir / ".claude" / "memory-server"
        if (server_dir / "node_modules").exists():
            print(f"    🔧 Fixing: running npm run build...")
            try:
                proc = subprocess.run(
                    ["npm", "run", "build"],
                    cwd=server_dir,
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                if proc.returncode == 0:
                    check.status = "fixed"
                    check.fix_applied = "Ran npm run build"
                    return True
            except Exception:
                pass

    # Fix missing directories
    if "Directory" in check.name and "does not exist" in check.details:
        dir_path = check.name.replace("Directory: ", "")
        full_path = install_dir / dir_path
        try:
            full_path.mkdir(parents=True, exist_ok=True)
            check.status = "fixed"
            check.fix_applied = "Created directory"
            return True
        except Exception:
            pass

    return False


# ── Main ────────────────────────────────────────────────────

def verify_installation(install_dir: Path, fix_mode: bool = False) -> dict:
    """Run complete verification, return structured report"""
    all_checks = []

    # 1. Core files
    core_files = [
        "CLAUDE.md", "config.json", "current-work.json",
    ]
    for f in core_files:
        all_checks.append(check_file_exists(install_dir, f))

    # 2. _me/ files
    me_files = [
        "_me/profile.md", "_me/writing-style.md", "_me/preferences.md",
        "_me/lessons.md", "_me/workflows.md", "_me/response-format.md",
    ]
    for f in me_files:
        all_checks.append(check_file_exists(install_dir, f))

    # 3. Hook files
    hook_files = [
        ".claude/hooks/session-start.py",
        ".claude/hooks/user-prompt.py",
        ".claude/hooks/on-stop.py",
        ".claude/hooks/session-end.py",
        ".claude/hooks/lib/hook_utils.py",
    ]
    for f in hook_files:
        all_checks.append(check_file_exists(install_dir, f))

    # 4. Plugin check (replaces settings.local.json)
    # Plugin hooks are global, not per-project

    # 5. Directory structure
    dirs = [
        ".claude/memory/sessions",
        ".claude/memory/signals",
        ".claude/memory-server",
    ]
    for d in dirs:
        all_checks.append(check_dir_exists(install_dir, d))

    # 6. JSON format validation
    json_files = ["config.json"]
    for f in json_files:
        all_checks.append(check_json_valid(install_dir, f))

    # 7. Config content validation
    all_checks.extend(check_config_json(install_dir))
    all_checks.extend(check_mcp_json(install_dir))
    all_checks.extend(check_plugin_hooks(install_dir))

    # 8. Hook syntax validation
    all_checks.extend(check_hook_syntax(install_dir))

    # 9. Memory Server check
    all_checks.extend(check_memory_server(install_dir))

    # 10. Functional tests
    all_checks.append(test_mcp_server_startup(install_dir))
    all_checks.append(test_hook_execution(install_dir))

    # Domain files (optional)
    try:
        config_data = json.loads((install_dir / "config.json").read_text(encoding="utf-8"))
        if config_data.get("domains", {}).get("Product", {}).get("enabled"):
            all_checks.append(check_file_exists(install_dir, "Product/PRD/content-index.md", optional=True))
        if config_data.get("domains", {}).get("Growth", {}).get("enabled"):
            all_checks.append(check_file_exists(install_dir, "Growth/content-index.md", optional=True))
    except Exception:
        pass

    # Fix mode
    if fix_mode:
        for check in all_checks:
            if check.status == "failed":
                try_fix(install_dir, check)

    # Statistics
    passed = sum(1 for c in all_checks if c.status in ("passed", "fixed"))
    failed = sum(1 for c in all_checks if c.status == "failed")
    warnings = sum(1 for c in all_checks if c.status == "warning")
    fixed = sum(1 for c in all_checks if c.status == "fixed")

    report = {
        "timestamp": datetime.now().isoformat(),
        "install_dir": str(install_dir),
        "total_checks": len(all_checks),
        "passed": passed,
        "failed": failed,
        "warnings": warnings,
        "fixed": fixed,
        "overall_ok": failed == 0,
        "checks": [c.to_dict() for c in all_checks],
    }

    return report


def print_report(report: dict):
    """Print human-readable report"""
    print("\n" + "=" * 60)
    print("Personal Memory System — Installation Verification Report")
    print("=" * 60)
    print(f"\nInstall directory: {report['install_dir']}")
    print(f"Check time: {report['timestamp']}")
    print(f"\nSummary: {report['passed']} passed, {report['failed']} failed, "
          f"{report['warnings']} warnings, {report['fixed']} fixed")
    print(f"Total: {report['total_checks']} checks")

    # Group by category
    categories = {}
    for check in report["checks"]:
        cat = check["category"]
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(check)

    for cat, checks in categories.items():
        print(f"\n--- {cat} ---")
        for check in checks:
            status = check["status"]
            icon = {"passed": "✅", "failed": "❌", "warning": "⚠️", "fixed": "🔧"}.get(
                status, "?"
            )
            line = f"  {icon} {check['name']}"
            if check.get("details"):
                line += f" — {check['details']}"
            if check.get("fix_applied"):
                line += f" [Fixed: {check['fix_applied']}]"
            print(line)

    print("\n" + "=" * 60)
    if report["overall_ok"]:
        print("✅ All checks passed! System is properly installed.")
    else:
        print(f"❌ {report['failed']} check(s) failed. Please fix and re-verify.")
        print("  Tip: use the --fix flag to attempt automatic fixes for common issues.")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description="Personal Memory System — Installation Verification Tool")
    parser.add_argument("install_dir", help="Install directory path")
    parser.add_argument("--fix", action="store_true", help="Auto-fix mode")
    parser.add_argument("--json", action="store_true", help="Output in JSON format")
    args = parser.parse_args()

    install_dir = Path(args.install_dir).expanduser().resolve()
    if not install_dir.exists():
        print(f"Error: directory does not exist: {install_dir}")
        sys.exit(1)

    report = verify_installation(install_dir, fix_mode=args.fix)

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_report(report)

    # Save report to install directory
    report_file = install_dir / ".verify-report.json"
    report_file.write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    sys.exit(0 if report["overall_ok"] else 1)


if __name__ == "__main__":
    main()
