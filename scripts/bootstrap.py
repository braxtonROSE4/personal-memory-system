#!/usr/bin/env python3
"""
Bootstrap Agent — Main entry point.

Analyzes user's Claude Code conversation history to auto-populate
the personal memory system profile files (_me/).

Usage:
  python3 scripts/bootstrap.py --install-dir ~/Documents/personal-memory
  python3 scripts/bootstrap.py --install-dir ~/Documents/personal-memory --skip-claude
  python3 scripts/bootstrap.py --install-dir ~/Documents/personal-memory --dry-run
  python3 scripts/bootstrap.py --install-dir ~/Documents/personal-memory --background

Phases:
  Phase 1: Python data extraction (~30-60s, no API cost)
  Phase 2: claude -p intelligent synthesis (~60-90s, uses Claude Code CLI)
  Phase 3: Safe write to _me/ files (only overwrites template defaults)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

# Add parent directories to path for imports
SCRIPT_DIR = Path(__file__).parent
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(REPO_ROOT))

from core.bootstrap.extractor import run_extraction
from core.bootstrap.evidence import EvidenceBundle
from core.bootstrap.prompt import invoke_claude, heuristic_synthesis
from core.bootstrap.writer import (
    write_profile,
    write_style,
    write_preferences,
    write_lessons,
    write_domain_lessons,
    generate_report,
    save_report,
)


LOCK_TIMEOUT_MINUTES = 10


def acquire_lock(install_dir: Path) -> bool:
    """Acquire bootstrap lock. Returns True if lock acquired."""
    lock_file = install_dir / ".bootstrap.lock"

    if lock_file.exists():
        try:
            lock_time = datetime.fromisoformat(lock_file.read_text().strip())
            elapsed = (datetime.now() - lock_time).total_seconds()
            if elapsed < LOCK_TIMEOUT_MINUTES * 60:
                print(f"  Bootstrap already running (lock age: {elapsed:.0f}s)")
                return False
            else:
                print(f"  Stale lock found ({elapsed:.0f}s old), overriding")
        except (ValueError, IOError):
            print("  Invalid lock file, overriding")

    try:
        lock_file.write_text(datetime.now().isoformat())
        return True
    except IOError:
        return False


def release_lock(install_dir: Path):
    """Release bootstrap lock."""
    lock_file = install_dir / ".bootstrap.lock"
    try:
        lock_file.unlink(missing_ok=True)
    except IOError:
        pass


def detect_language(install_dir: Path) -> str:
    """Detect configured language from install dir config."""
    config_file = install_dir / "config.json"
    if config_file.exists():
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                config = json.load(f)
            return config.get("user", {}).get("language", "en")
        except (json.JSONDecodeError, IOError):
            pass
    return "en"


def main():
    parser = argparse.ArgumentParser(
        description="Bootstrap Agent — Analyze conversation history to build user profile"
    )
    parser.add_argument(
        "--install-dir",
        required=True,
        help="PMS install directory (required)",
    )
    parser.add_argument(
        "--claude-dir",
        default=None,
        help="Path to ~/.claude (default: ~/.claude)",
    )
    parser.add_argument(
        "--skip-claude",
        action="store_true",
        help="Skip Phase 2 (no claude -p call, use heuristics only)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only extract and print, do not write files",
    )
    parser.add_argument(
        "--max-sessions",
        type=int,
        default=None,
        help="Maximum sessions to sample (default: None = analyze all sessions)",
    )
    parser.add_argument(
        "--background",
        action="store_true",
        help="Background mode (write log to .bootstrap-log.txt)",
    )
    parser.add_argument(
        "--seeds",
        default=None,
        help="Path to .interview-seeds.json from onboarding",
    )

    args = parser.parse_args()
    install_dir = Path(args.install_dir).expanduser().resolve()
    claude_dir = Path(args.claude_dir).expanduser().resolve() if args.claude_dir else Path.home() / ".claude"

    # Background mode: redirect output to log file
    if args.background:
        log_file = install_dir / ".bootstrap-log.txt"
        try:
            log_fd = open(log_file, "w", encoding="utf-8")
            sys.stdout = log_fd
            sys.stderr = log_fd
        except IOError:
            pass  # Fall back to normal stdout

    start_time = time.time()

    print("=" * 50)
    print("Bootstrap Agent — User Profile Analysis")
    print("=" * 50)
    print(f"Install dir: {install_dir}")
    print(f"Claude dir: {claude_dir}")
    print(f"Time: {datetime.now().isoformat()}")
    print()

    # Validate install dir
    if not install_dir.exists():
        print(f"Error: Install directory does not exist: {install_dir}")
        sys.exit(1)

    me_dir = install_dir / "_me"
    if not me_dir.exists():
        print(f"Error: _me/ directory not found in {install_dir}")
        sys.exit(1)

    # Acquire lock
    if not acquire_lock(install_dir):
        print("Could not acquire lock. Another bootstrap may be running.")
        sys.exit(1)

    try:
        # ── Phase 1: Data Extraction ──────────────────────────
        print("[Phase 1] Extracting data from conversation history...")
        print(f"  Claude directory: {claude_dir}")
        print(f"  Max sessions: {args.max_sessions if args.max_sessions is not None else 'ALL (no limit)'}")
        print()

        evidence = run_extraction(
            claude_dir=claude_dir,
            install_dir=install_dir,
            max_sessions=args.max_sessions,
        )

        print()
        print(f"  Evidence bundle size: {len(evidence.to_prompt_context())} chars")
        print(f"  Total messages: {evidence.total_messages}")
        print(f"  Language: {evidence.detected_language}")
        print(f"  Projects: {len(evidence.project_distribution)}")
        print(f"  Keywords: {len(evidence.topic_keywords)}")
        print(f"  Learning candidates: {len(evidence.learning_candidates)}")
        print()

        # Load interview seeds if available
        if args.seeds:
            seeds_path = Path(args.seeds)
            if seeds_path.exists():
                try:
                    seeds = json.loads(seeds_path.read_text(encoding="utf-8"))
                    evidence.user_seeds = seeds
                    print(f"  Loaded interview seeds: {len(seeds)} fields")
                    print()
                except (json.JSONDecodeError, IOError) as e:
                    print(f"  ⚠️  Failed to load seeds: {e}")

        # Check if there's enough data to proceed
        if evidence.total_messages == 0 and evidence.sessions_total == 0:
            print("No conversation history found. Nothing to bootstrap.")
            elapsed = time.time() - start_time
            report = generate_report(
                install_dir,
                [],
                {"total_messages": 0, "sessions": 0},
                "none",
                elapsed,
            )
            save_report(install_dir, report)
            release_lock(install_dir)
            sys.exit(0)

        if args.dry_run:
            print("[DRY RUN] Evidence bundle:")
            print(evidence.to_prompt_context()[:5000])
            print("...")
            print(f"\n[DRY RUN] Would write to: {install_dir}/_me/")
            release_lock(install_dir)
            sys.exit(0)

        # ── Phase 2: Claude Synthesis ─────────────────────────
        lang = detect_language(install_dir)
        # Override with detected language if config doesn't specify
        if lang == "en" and evidence.detected_language == "zh":
            lang = "zh"

        phase2_method = "none"
        profile_data = None

        if not args.skip_claude:
            print("[Phase 2] Invoking claude -p for intelligent synthesis...")
            print(f"  Language: {lang}")
            print()

            profile_data = invoke_claude(evidence, lang=lang)

            if profile_data:
                phase2_method = "claude-p"
                print("  claude -p synthesis successful!")
                print()
            else:
                print("  claude -p failed, falling back to heuristics...")
                print()

        if profile_data is None:
            print("[Phase 2-fallback] Using Python heuristic synthesis...")
            profile_data = heuristic_synthesis(evidence)
            phase2_method = "heuristic"
            print("  Heuristic synthesis complete.")
            print()

        # ── Phase 3: Safe Writing ─────────────────────────────
        print("[Phase 3] Writing profile files...")
        print()

        write_results = []

        # Write profile
        result = write_profile(install_dir, profile_data.get("profile", ""), lang)
        write_results.append(result)
        print(f"  {result['file']}: {result['action']} ({result['reason']})")

        # Write writing style
        result = write_style(install_dir, profile_data.get("writing_style", ""), lang)
        write_results.append(result)
        print(f"  {result['file']}: {result['action']} ({result['reason']})")

        # Write preferences
        result = write_preferences(install_dir, profile_data.get("preferences", ""), lang)
        write_results.append(result)
        print(f"  {result['file']}: {result['action']} ({result['reason']})")

        # Write lessons
        result = write_lessons(install_dir, profile_data.get("lessons", ""), lang)
        write_results.append(result)
        print(f"  {result['file']}: {result['action']} ({result['reason']})")

        # Write domain lessons (product / growth)
        domain_lessons = profile_data.get("domain_lessons", {})
        for domain_key, candidates in domain_lessons.items():
            if candidates:
                result = write_domain_lessons(install_dir, domain_key, candidates, lang)
                write_results.append(result)
                print(f"  {result['file']}: {result['action']} ({result['reason']})")

        print()

        # ── Generate Report ───────────────────────────────────
        elapsed = time.time() - start_time
        evidence_summary = {
            "total_messages": evidence.total_messages,
            "sessions_sampled": evidence.sessions_sampled,
            "sessions_total": evidence.sessions_total,
            "detected_language": evidence.detected_language,
            "projects": len(evidence.project_distribution),
            "keywords": len(evidence.topic_keywords),
            "learning_candidates": len(evidence.learning_candidates),
        }

        report = generate_report(
            install_dir, write_results, evidence_summary, phase2_method, elapsed
        )
        report_path = save_report(install_dir, report)

        # Summary
        print("=" * 50)
        written = sum(1 for r in write_results if r["action"] == "written")
        skipped = sum(1 for r in write_results if r["action"] == "skipped")
        print(f"Bootstrap complete! ({elapsed:.1f}s)")
        print(f"  Files written: {written}")
        print(f"  Files skipped: {skipped}")
        print(f"  Method: {phase2_method}")
        print(f"  Report: {report_path}")
        print("=" * 50)

    except Exception as e:
        print(f"\nBootstrap error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        # Still try to write a failure report
        try:
            elapsed = time.time() - start_time
            report = {
                "timestamp": datetime.now().isoformat(),
                "install_dir": str(install_dir),
                "duration_seconds": round(elapsed, 1),
                "error": str(e),
                "files_written": 0,
            }
            report_path = install_dir / ".bootstrap-report.json"
            report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except IOError:
            pass
        sys.exit(1)

    finally:
        release_lock(install_dir)

    sys.exit(0)


if __name__ == "__main__":
    main()
