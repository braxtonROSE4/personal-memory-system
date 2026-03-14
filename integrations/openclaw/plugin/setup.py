#!/usr/bin/env python3
"""
PMS Plugin Setup for OpenClaw

Copies plugin files to OpenClaw's plugin directory and configures
the PMS home project path.

Usage:
    python3 setup.py --pms-home /path/to/your/pms-install [--openclaw-dir /path/to/openclaw]
"""
import argparse
import json
import os
import shutil
import stat
import sys
from pathlib import Path


def find_openclaw_settings() -> Path | None:
    """Try to find OpenClaw's settings directory."""
    candidates = [
        Path.home() / ".claude" / "plugins",
        Path.home() / ".openclaw" / "plugins",
        Path.home() / ".config" / "openclaw" / "plugins",
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def make_executable(path: Path):
    """Add execute permission to a file."""
    st = os.stat(path)
    os.chmod(path, st.st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)


def setup(pms_home: str, openclaw_dir: str | None = None):
    plugin_src = Path(__file__).parent

    # Validate PMS home
    pms_path = Path(pms_home).resolve()
    if not (pms_path / "_me").exists():
        print(f"Error: {pms_path} doesn't look like a PMS installation (_me/ not found)")
        sys.exit(1)
    if not (pms_path / ".claude" / "hooks").exists():
        print(f"Error: {pms_path}/.claude/hooks/ not found. Run PMS install first.")
        sys.exit(1)

    # Determine target directory
    if openclaw_dir:
        target_base = Path(openclaw_dir)
    else:
        target_base = find_openclaw_settings()
        if not target_base:
            # Default: create in ~/.claude/plugins/
            target_base = Path.home() / ".claude" / "plugins"

    target = target_base / "personal-memory-consumption"
    target.mkdir(parents=True, exist_ok=True)

    print(f"PMS home: {pms_path}")
    print(f"Plugin target: {target}")

    # Copy hooks.json
    shutil.copy2(plugin_src / "hooks.json", target / "hooks.json")
    print("  Copied hooks.json")

    # Copy hook wrappers
    hooks_dir = target / "hooks"
    hooks_dir.mkdir(exist_ok=True)
    for sh_file in (plugin_src / "hooks").glob("*.sh"):
        dest = hooks_dir / sh_file.name
        shutil.copy2(sh_file, dest)
        make_executable(dest)
        print(f"  Copied {sh_file.name}")

    # Write config with PMS home path
    config = {"pms_home": str(pms_path)}
    with open(target / "config.json", "w") as f:
        json.dump(config, f, indent=2)
    print(f"  Wrote config.json (pms_home={pms_path})")

    print("\nDone! Plugin installed.")
    print(f"\nTo verify, check that {target / 'hooks.json'} exists")
    print("and start a new OpenClaw session — Layer 0 identity should be injected.")


def main():
    parser = argparse.ArgumentParser(description="Install PMS plugin for OpenClaw")
    parser.add_argument(
        "--pms-home",
        required=True,
        help="Path to your PMS installation directory (where _me/, .claude/hooks/ live)",
    )
    parser.add_argument(
        "--openclaw-dir",
        help="Path to OpenClaw's plugin directory (auto-detected if omitted)",
    )
    args = parser.parse_args()
    setup(args.pms_home, args.openclaw_dir)


if __name__ == "__main__":
    main()
