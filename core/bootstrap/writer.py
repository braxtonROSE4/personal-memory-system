#!/usr/bin/env python3
"""
Phase 3: Safe writing — only overwrite files that are still at template defaults.

Core safety mechanism: is_at_default() checks whether a file still contains
template placeholder markers (TBD / 待补充), indicating the user hasn't edited it.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Optional


# Markers that indicate a file is still at template defaults
_DEFAULT_MARKERS_ZH = ["待补充", "TBD", "[待填写]", "[TBD]"]
_DEFAULT_MARKERS_EN = ["TBD", "[TBD]", "待补充", "[待填写]"]


def is_at_default(file_path: Path, threshold: int = 3) -> bool:
    """Check if a file is still at template default values.

    A file is considered "at default" if it contains >= threshold
    occurrences of TBD/待补充 markers.

    Args:
        file_path: Path to the file to check.
        threshold: Minimum number of default markers needed.

    Returns:
        True if the file is still at defaults (safe to overwrite).
    """
    if not file_path.exists():
        return False

    try:
        content = file_path.read_text(encoding="utf-8")
    except IOError:
        return False

    if not content.strip():
        return True  # Empty file counts as default

    count = 0
    for marker in _DEFAULT_MARKERS_ZH + _DEFAULT_MARKERS_EN:
        count += content.count(marker)

    return count >= threshold


def write_profile(install_dir: Path, content: str, lang: str = "en") -> dict:
    """Write profile.md if still at default.

    Returns: {"file": str, "action": "written"|"skipped"|"error", "reason": str}
    """
    file_path = install_dir / "_me" / "profile.md"
    return _safe_write(file_path, content, lang, "profile.md")


def write_style(install_dir: Path, content: str, lang: str = "en") -> dict:
    """Write writing-style.md if still at default."""
    file_path = install_dir / "_me" / "writing-style.md"
    return _safe_write_style(file_path, content, lang)


def write_preferences(install_dir: Path, content: str, lang: str = "en") -> dict:
    """Write preferences.md if still at default."""
    file_path = install_dir / "_me" / "preferences.md"
    return _safe_write(file_path, content, lang, "preferences.md")


def write_domain_lessons(
    install_dir: Path, domain: str, lessons: list[dict], lang: str = "zh"
) -> dict:
    """Append classified lessons to a domain CLAUDE.md lesson table.

    Safety rules:
    1. Target CLAUDE.md must exist
    2. Finds lesson table by searching for prefix-numbered rows or dividers
       after an "经验教训" section heading
    3. Replaces placeholder rows (_待补充_) first, then appends remaining
    4. Uses 4-column format: | 编号 | 经验 | 来源 | 影响 |
    5. Deduplicates against existing entries

    Args:
        install_dir: PMS install directory.
        domain: Domain key ("product" or "growth").
        lessons: List of lesson dicts (already classified by Phase 2).
        lang: Language (zh/en).

    Returns:
        {"file": str, "action": str, "reason": str}
    """
    from .classifier import DOMAIN_TARGETS, deduplicate_against_file

    target_info = DOMAIN_TARGETS.get(domain)
    if not target_info:
        return {
            "file": f"{domain}/CLAUDE.md",
            "action": "skipped",
            "reason": f"unknown domain: {domain}",
        }

    file_path = install_dir / target_info["path"]
    prefix = target_info["prefix"]
    display_path = target_info["path"]

    if not file_path.exists():
        return {"file": display_path, "action": "skipped", "reason": "file does not exist"}

    if not lessons:
        return {"file": display_path, "action": "skipped", "reason": "no lessons to write"}

    # Deduplicate against existing entries
    filtered, next_id = deduplicate_against_file(lessons, file_path, prefix)
    if not filtered:
        return {"file": display_path, "action": "skipped", "reason": "all lessons already exist"}

    try:
        content = file_path.read_text(encoding="utf-8")
        lines = content.split("\n")

        # Build new rows (4-column format: | 编号 | 经验 | 来源 | 影响 |)
        new_rows = []
        current_id = next_id
        for lesson in filtered:
            summary = lesson.get("summary", "").replace("|", "\\|")[:120]
            source = "bootstrap分析"
            impact = lesson.get("impact", "").replace("|", "\\|")[:80]
            new_rows.append(f"| {prefix}{current_id} | {summary} | {source} | {impact} |")
            current_id += 1

        # Find placeholder rows to replace
        placeholder_indices = []
        last_entry_idx = None
        first_divider_after_lessons = None

        in_lesson_section = False
        for i, line in enumerate(lines):
            # Detect lesson section heading
            if "经验教训" in line or "Lessons" in line:
                in_lesson_section = True

            if in_lesson_section:
                # Track table dividers
                if re.match(r'^\|\s*-+\s*\|', line) and first_divider_after_lessons is None:
                    first_divider_after_lessons = i

                # Track placeholder rows
                if re.match(rf'^\|\s*{re.escape(prefix)}\d+\s*\|', line):
                    if "_待补充_" in line or "| TBD |" in line or "| _TBD_ |" in line:
                        placeholder_indices.append(i)
                    last_entry_idx = i

        if first_divider_after_lessons is None and last_entry_idx is None:
            return {"file": display_path, "action": "skipped", "reason": "lesson table not found"}

        # Replace placeholders first, then append remaining
        rows_to_insert = list(new_rows)
        for ph_idx in placeholder_indices:
            if rows_to_insert:
                lines[ph_idx] = rows_to_insert.pop(0)

        # Append remaining rows after the last entry
        if rows_to_insert:
            if last_entry_idx is not None:
                insert_pos = last_entry_idx + 1
            elif first_divider_after_lessons is not None:
                insert_pos = first_divider_after_lessons + 1
            else:
                insert_pos = len(lines)

            lines = lines[:insert_pos] + rows_to_insert + lines[insert_pos:]

        new_content = "\n".join(lines)
        file_path.write_text(new_content, encoding="utf-8")

        row_count = len(new_rows)
        return {
            "file": display_path,
            "action": "written",
            "reason": f"added {row_count} lessons ({prefix}{next_id}-{prefix}{current_id - 1})",
        }

    except IOError as e:
        return {"file": display_path, "action": "error", "reason": str(e)}


def write_lessons(install_dir: Path, lesson_list: list[dict] | str, lang: str = "en") -> dict:
    """Append lesson rows to lessons.md if still at default.

    Args:
        lesson_list: List of lesson dicts or string (legacy format)
        lang: Language

    Unlike other files, we don't replace the entire content.
    We insert rows into the existing table structure.
    """
    file_path = install_dir / "_me" / "lessons.md"

    if not file_path.exists():
        return {"file": "lessons.md", "action": "skipped", "reason": "file does not exist"}

    # Handle both new format (list[dict]) and old format (string)
    if isinstance(lesson_list, str):
        lesson_rows = lesson_list
    elif isinstance(lesson_list, list):
        # Convert list[dict] to table rows
        source_label = "bootstrap分析" if lang == "zh" else "bootstrap analysis"
        rows = []
        for i, lesson in enumerate(lesson_list, 1):
            summary = lesson.get("summary", "").replace("|", "\\|")[:120]
            scenario = lesson.get("scenario", "通用" if lang == "zh" else "general").replace("|", "\\|")
            impact = lesson.get("impact", "").replace("|", "\\|")
            keywords = lesson.get("keywords", "").replace("|", "\\|")
            rows.append(f"| G{i} | {summary} | {source_label} | {impact} | {keywords} |")
        lesson_rows = "\n".join(rows)
    else:
        return {"file": "lessons.md", "action": "skipped", "reason": "invalid lesson format"}

    if not lesson_rows or not lesson_rows.strip():
        return {"file": "lessons.md", "action": "skipped", "reason": "no lessons to write"}

    # For lessons, check if the table already has entries (any prefix + number rows)
    content = file_path.read_text(encoding="utf-8")
    has_entries = bool(re.search(r'^\|\s*[A-Z]\d+', content, re.MULTILINE))
    if has_entries:
        return {"file": "lessons.md", "action": "skipped", "reason": "user already has lessons"}

    try:
        content = file_path.read_text(encoding="utf-8")

        # Find the table header and insert rows after it
        # Look for the divider row (|---...) and insert after it
        lines = content.split("\n")
        insert_idx = None
        for i, line in enumerate(lines):
            if re.match(r'\|\s*-+\s*\|', line):
                insert_idx = i + 1
                break

        if insert_idx is None:
            return {"file": "lessons.md", "action": "skipped", "reason": "table structure not found"}

        # Insert lesson rows
        new_lines = lines[:insert_idx] + lesson_rows.strip().split("\n") + lines[insert_idx:]
        new_content = "\n".join(new_lines)

        file_path.write_text(new_content, encoding="utf-8")

        row_count = len(lesson_rows.strip().split("\n"))
        return {"file": "lessons.md", "action": "written", "reason": f"added {row_count} lessons"}

    except IOError as e:
        return {"file": "lessons.md", "action": "error", "reason": str(e)}


def _safe_write(file_path: Path, content: str, lang: str, filename: str) -> dict:
    """Smart merge write: always update with new data, preserving user edits.

    Strategy:
    - If file is at default (TBD markers) → replace entirely
    - If user has edited → intelligent merge (keep user content, add new insights)
    """
    if not file_path.exists():
        return {"file": filename, "action": "skipped", "reason": "file does not exist"}

    if not content or not content.strip():
        return {"file": filename, "action": "skipped", "reason": "no content to write"}

    try:
        original = file_path.read_text(encoding="utf-8")

        if is_at_default(file_path):
            # File is still template → replace entirely
            new_content = _merge_content(original, content, lang, filename)
            file_path.write_text(new_content, encoding="utf-8")
            return {"file": filename, "action": "written", "reason": "replaced default template"}
        else:
            # User has edited → intelligent merge
            merged = _intelligent_merge(original, content, lang, filename)
            if merged == original:
                return {"file": filename, "action": "skipped", "reason": "no new information to add"}
            file_path.write_text(merged, encoding="utf-8")
            return {"file": filename, "action": "updated", "reason": "merged new insights with existing content"}

    except IOError as e:
        return {"file": filename, "action": "error", "reason": str(e)}


def _safe_write_style(file_path: Path, content: str, lang: str) -> dict:
    """Smart merge for writing-style.md — always update, preserving user edits."""
    filename = "writing-style.md"

    if not file_path.exists():
        return {"file": filename, "action": "skipped", "reason": "file does not exist"}

    if not content or not content.strip():
        return {"file": filename, "action": "skipped", "reason": "no content to write"}

    try:
        original = file_path.read_text(encoding="utf-8")

        if is_at_default(file_path):
            # File is still template → replace sections
            new_content = _merge_style_sections(original, content, lang)
            file_path.write_text(new_content, encoding="utf-8")
            return {"file": filename, "action": "written", "reason": "updated style sections"}
        else:
            # User has edited → keep original for now
            # TODO: Implement intelligent merge for style
            return {"file": filename, "action": "skipped", "reason": "user has customized style, keeping original"}

    except IOError as e:
        return {"file": filename, "action": "error", "reason": str(e)}


def _merge_style_sections(original: str, content: str, lang: str) -> str:
    """Merge style sections for template files."""
    # Replace the style summary
    summary_match = re.search(
        r'(\*\*(?:一句话概括|One-line summary)\*\*[：:]\s*)(.+)',
        content,
    )

    if summary_match:
        new_summary = summary_match.group(2).strip()
        # Replace in original
        original = re.sub(
            r'(\*\*(?:一句话概括|One-line summary)\*\*[：:]\s*).*',
            lambda m: m.group(1) + new_summary,
            original,
        )

    # Replace expression preferences section
    prefs_match = re.search(
        r'(### (?:表达偏好|Expression Preferences)\s*\n(?:<!--.*?-->\s*\n)?)(.*?)(?=\n###|\n---|\Z)',
        content,
        re.DOTALL,
    )
    if prefs_match:
        new_prefs = prefs_match.group(2).strip()
        original = re.sub(
            r'(### (?:表达偏好|Expression Preferences)\s*\n(?:<!--.*?-->\s*\n)?)(.*?)(?=\n###|\n---|\Z)',
            lambda m: m.group(1) + new_prefs + "\n",
            original,
            flags=re.DOTALL,
        )

    return original


def _merge_content(original: str, new_content: str, lang: str, filename: str) -> str:
    """Merge new content into original template, preserving structure.

    Strategy: Replace the body sections while keeping header comments and
    'how to update' footer sections.
    """
    if filename == "profile.md":
        return _merge_profile(original, new_content, lang)
    elif filename == "preferences.md":
        return _merge_preferences(original, new_content, lang)
    else:
        # Generic: replace everything between first ## and last ---
        return new_content


def _merge_profile(original: str, new_content: str, lang: str) -> str:
    """Merge profile content preserving the header."""
    lines = original.split("\n")

    # Find header (everything before first ## section)
    header_lines = []
    body_start = 0
    for i, line in enumerate(lines):
        if line.startswith("## ") and (
            "基本信息" in line or "Basic Information" in line
            or "产品与项目" in line or "Products" in line
        ):
            body_start = i
            break
        header_lines.append(line)

    header = "\n".join(header_lines) + "\n" if header_lines else ""
    result = header + new_content + "\n"

    # Clean residual template placeholders (e.g. {{PROJECTS}}, {{WORK_PATTERN}})
    result = re.sub(r'\{\{[A-Z_]+\}\}', '', result)

    return result


def _merge_preferences(original: str, new_content: str, lang: str) -> str:
    """Merge preferences content preserving header and footer."""
    lines = original.split("\n")

    # Find header
    header_lines = []
    body_start = 0
    for i, line in enumerate(lines):
        if line.startswith("## ") and ("工作偏好" in line or "Work Preferences" in line):
            body_start = i
            break
        header_lines.append(line)

    # Find footer ("如何更新" / "How to Update")
    footer_lines = []
    for i in range(len(lines) - 1, -1, -1):
        if "如何更新" in lines[i] or "How to Update" in lines[i]:
            footer_lines = lines[i:]
            break

    header = "\n".join(header_lines) + "\n" if header_lines else ""
    footer = "\n" + "\n".join(footer_lines) + "\n" if footer_lines else ""

    return header + new_content + footer


def _intelligent_merge(original: str, new_content: str, lang: str, filename: str) -> str:
    """Intelligently merge new bootstrap data with user-edited content.

    Uses LLM to understand both contents and merge intelligently:
    - Preserve user's manual edits
    - Add new insights discovered by bootstrap
    - Avoid duplicating information
    """
    if filename == "profile.md":
        return _merge_with_llm(original, new_content, "profile", lang)
    elif filename == "preferences.md":
        return _merge_with_llm(original, new_content, "preferences", lang)
    else:
        # For other files, keep original if user edited
        return original


def _merge_with_llm(original: str, new_content: str, content_type: str, lang: str) -> str:
    """Use LLM to merge original and new content intelligently.

    Args:
        original: User's existing content (已编辑过的)
        new_content: Bootstrap generated content (新分析的)
        content_type: "profile" or "preferences"
        lang: "zh" or "en"

    Returns:
        Merged content
    """
    import subprocess
    import os

    if lang == "zh":
        system_prompt = f"""你是一个内容合并专家。你的任务是将用户手动编辑的 {content_type}.md 和 bootstrap 新分析的内容智能合并。

<merge_rules>
1. **保留用户的所有手动编辑**：用户写的内容优先级最高，不能删除或修改
2. **补充新发现的信息**：bootstrap 分析出的新项目、新关键词、新习惯等，如果用户文件中没有，就添加进去
3. **避免重复**：如果信息已经在用户文件中，不要重复添加
4. **保持结构一致**：使用用户文件的格式和结构
</merge_rules>

<output_format>
直接输出合并后的完整 markdown 内容，不要加任何解释或代码块标记。
</output_format>"""
    else:
        system_prompt = f"""You are a content merging expert. Your task is to intelligently merge the user's manually edited {content_type}.md with newly analyzed bootstrap content.

<merge_rules>
1. **Preserve all user edits**: User's content has highest priority, never delete or modify
2. **Add new discoveries**: New projects, keywords, habits discovered by bootstrap - add them if not already present
3. **Avoid duplication**: If information already exists in user's file, don't add it again
4. **Maintain structure**: Use the format and structure from user's file
</merge_rules>

<output_format>
Output the complete merged markdown content directly, without any explanation or code block markers.
</output_format>"""

    user_prompt = f"""<existing_content>
{original}
</existing_content>

<new_bootstrap_content>
{new_content}
</new_bootstrap_content>

请合并这两份内容。"""

    full_prompt = f"""<system>
{system_prompt}
</system>

{user_prompt}"""

    try:
        # Unset CLAUDECODE to allow invocation from within a Claude Code session
        env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
        result = subprocess.run(
            ["claude", "-p", full_prompt],
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
            stdin=subprocess.DEVNULL,
        )

        if result.returncode != 0:
            print(f"    ⚠️  LLM merge failed, keeping original content")
            return original

        merged = result.stdout.strip()
        if not merged:
            print(f"    ⚠️  LLM returned empty, keeping original content")
            return original

        return merged

    except Exception as e:
        print(f"    ⚠️  LLM merge error: {e}, keeping original content")
        return original


# ── Bootstrap report ──────────────────────────────────────

def generate_report(
    install_dir: Path,
    write_results: list[dict],
    evidence_summary: dict,
    phase2_method: str,
    duration: float,
) -> dict:
    """Generate .bootstrap-report.json"""
    report = {
        "timestamp": datetime.now().isoformat(),
        "install_dir": str(install_dir),
        "duration_seconds": round(duration, 1),
        "phase2_method": phase2_method,  # "claude-p" or "heuristic"
        "evidence_summary": evidence_summary,
        "files": write_results,
        "files_written": sum(1 for r in write_results if r["action"] == "written"),
        "files_skipped": sum(1 for r in write_results if r["action"] == "skipped"),
    }
    return report


def save_report(install_dir: Path, report: dict):
    """Save bootstrap report and signal file."""
    report_path = install_dir / ".bootstrap-report.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Signal file for session-start.py to detect
    signal_path = install_dir / ".bootstrap-complete"
    signal_path.write_text(
        datetime.now().isoformat(),
        encoding="utf-8",
    )

    return report_path
