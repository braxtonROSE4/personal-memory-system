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
        print("[Phase 1] 正在提取会话数据...")
        print(f"  Claude 目录: {claude_dir}")
        print(f"  模式: 全量分析（不限制会话数量）")
        print()

        evidence = run_extraction(
            claude_dir=claude_dir,
            install_dir=install_dir,
        )

        print()
        print(f"  ✅ 证据包大小: {len(evidence.to_prompt_context())} 字符")
        print(f"  总消息数: {evidence.total_messages}")
        print(f"  已分析会话: {evidence.sessions_sampled}")
        print(f"  语言: {evidence.detected_language}")
        print(f"  项目数: {len(evidence.project_distribution)}")
        print(f"  关键词数: {len(evidence.topic_keywords)}")
        print(f"  学习候选: {len(evidence.learning_candidates)} 条")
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
            print("没有找到对话历史。无需 bootstrap。")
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
            print("[Phase 2] 正在调用 LLM 智能合成...")
            print(f"  语言: {lang}")
            print(f"  目标提取量: {evidence.total_messages // 1000 * 30} 条信息点")
            print()

            profile_data = invoke_claude(evidence, lang=lang)

            if profile_data:
                phase2_method = "claude-p"
                print("  ✅ LLM 合成成功！")

                # 显示提取统计
                lessons = profile_data.get("lessons", {})
                if isinstance(lessons, dict):
                    total_lessons = sum(len(v) for v in lessons.values() if isinstance(v, list))
                    general_count = len(lessons.get("general", []))
                    domain_count = total_lessons - general_count
                    print(f"  生成经验: {general_count} 条通用 + {domain_count} 条领域")
                print()
            else:
                print("  ⚠️  LLM 调用失败，回退到启发式方法...")
                print()

        if profile_data is None:
            print("[Phase 2-fallback] 使用 Python 启发式合成...")
            profile_data = heuristic_synthesis(evidence)
            phase2_method = "heuristic"
            print("  ✅ 启发式合成完成。")
            print()

        # ── Phase 3: Safe Writing ─────────────────────────────
        print("[Phase 3] 正在写入文件...")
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

        # Write lessons - now expects dict format
        lessons_data = profile_data.get("lessons", {})
        if isinstance(lessons_data, dict):
            # New format: {"general": [...], "product": [...], ...}
            general_lessons = lessons_data.get("general", [])
            result = write_lessons(install_dir, general_lessons, lang)
            write_results.append(result)
            print(f"  {result['file']}: {result['action']} ({result['reason']})")

            # Write domain lessons directly from lessons dict
            for domain_key, lesson_list in lessons_data.items():
                if domain_key != "general" and lesson_list:
                    result = write_domain_lessons(install_dir, domain_key, lesson_list, lang)
                    write_results.append(result)
                    print(f"  {result['file']}: {result['action']} ({result['reason']})")
        else:
            # Old format fallback: string (table rows)
            result = write_lessons(install_dir, lessons_data, lang)
            write_results.append(result)
            print(f"  {result['file']}: {result['action']} ({result['reason']})")

            # Old format: domain_lessons separate field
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
        print(f"✅ Bootstrap 完成！({elapsed:.1f}s)")
        print(f"  已写入文件: {written}")
        print(f"  已跳过文件: {skipped}")
        print(f"  分析方法: {phase2_method}")
        print(f"  报告: {report_path}")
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
