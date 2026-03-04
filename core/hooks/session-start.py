#!/usr/bin/env python3
"""
SessionStart Hook: Three-layer context loading system — Layer 0 auto-injection

Trigger: Every Claude Code session start
Functions:
1. Read state.json for last scan time
2. Scan all content directories for new/modified files
3. Load user profile, writing style summary, lesson summary
4. Load each domain's content-index.md key summaries
5. Inject active work continuation (from abnormal exit)
6. Inject pending learnings (pending-learnings.json)
7. Assemble Layer 0 systemMessage output
8. Update state.json scan timestamp
"""
import sys
import os
import re
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))

from lib.hook_utils import (
    PROJECT_DIR, ME_DIR, SESSIONS_DIR, CURRENT_WORK_FILE, PENDING_LEARNINGS_FILE,
    INDEX_SYNC_LOG,
    read_stdin, output_result, fail_open,
    load_json, save_json, load_state, save_state, read_text,
    parse_lessons, get_language, get_config_value,
)
from lib.messages import msg


def scan_for_changes(project_dir: Path, last_scan: str) -> list[dict]:
    """Scan project directory for new or modified content files."""
    try:
        last_scan_dt = datetime.fromisoformat(last_scan)
    except ValueError:
        last_scan_dt = datetime.min

    new_files = []
    content_dirs = [
        project_dir / "Product" / "PRD" / "Good_articles_products",
        project_dir / "Growth" / "Good_articles_growth",
        project_dir / "_me",
    ]

    for content_dir in content_dirs:
        if not content_dir.exists():
            continue
        for file_path in content_dir.rglob("*.md"):
            if file_path.name.lower() == "readme.md":
                continue
            try:
                mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
                if mtime > last_scan_dt:
                    rel_path = file_path.relative_to(project_dir)
                    new_files.append(
                        {
                            "path": str(rel_path),
                            "modified": mtime.isoformat(),
                            "dir": str(rel_path.parent),
                        }
                    )
            except (OSError, ValueError):
                continue

    return new_files


def load_domain_summaries(project_dir: Path, lang: str = "en") -> dict[str, str]:
    """Load content-index.md summaries for each domain."""
    summaries = {}
    index_files = {
        "PRD": project_dir / "Product" / "PRD" / "content-index.md",
        msg("domain_growth", lang): project_dir / "Growth" / "content-index.md",
    }

    for domain, index_path in index_files.items():
        if index_path.exists():
            try:
                content = read_text(index_path)
                summary = extract_index_summary(content, domain, lang)
                summaries[domain] = summary
            except Exception:
                summaries[domain] = msg("index_read_error", lang)
        else:
            summaries[domain] = msg("index_not_created", lang)

    return summaries


def extract_index_summary(content: str, domain: str, lang: str = "en") -> str:
    """Extract brief summary from content-index.md."""
    lines = content.split("\n")
    summary_parts = []

    table_rows = 0
    in_table = False
    for line in lines:
        if "| 文件名" in line or "| Filename" in line or "| --- " in line or "|---" in line:
            in_table = True
            continue
        if in_table and line.startswith("|") and "待补充" not in line and "暂无" not in line and "TBD" not in line:
            table_rows += 1
        elif in_table and not line.startswith("|"):
            in_table = False

    in_summary = False
    for line in lines:
        if "## 经验库概要" in line or "## Experience Summary" in line:
            in_summary = True
            continue
        if in_summary and line.startswith("##"):
            break
        if in_summary and line.strip():
            summary_parts.append(line.strip())

    experience_summary = " ".join(summary_parts[:2]) if summary_parts else msg("no_experience_summary", lang)

    if table_rows > 0:
        return f"{experience_summary}; " + msg("articles_indexed", lang, count=table_rows)
    else:
        return f"{experience_summary}; " + msg("no_articles", lang)


def load_preferences(project_dir: Path, lang: str = "en") -> str:
    """Load user preferences summary."""
    pref_file = project_dir / "_me" / "preferences.md"
    content = read_text(pref_file)
    if not content:
        return msg("preferences_not_created", lang)

    if "待补充" in content and content.count("待补充") >= 3:
        return msg("preferences_not_filled", lang)
    if "TBD" in content and content.count("TBD") >= 3:
        return msg("preferences_not_filled", lang)

    prefs = []
    for line in content.split("\n"):
        if line.startswith("- ") and "待补充" not in line and "TBD" not in line:
            prefs.append(line[2:].strip())

    sep = "; " if lang == "en" else "；"
    return sep.join(prefs[:5]) if prefs else msg("preferences_not_filled", lang)


def load_profile(project_dir: Path, lang: str = "en") -> str:
    """Load full user profile (Layer 0 core injection)."""
    profile_file = project_dir / "_me" / "profile.md"
    content = read_text(profile_file)
    if not content:
        return msg("profile_not_created", lang)

    lines = content.split("\n")
    filtered = []
    for line in lines:
        if line.startswith("# ") or (line.startswith("> ") and "Layer 0" in line):
            continue
        filtered.append(line)
    result = "\n".join(filtered).strip()

    if result.count("[待填写]") >= 3 or result.count("[TBD]") >= 3:
        return msg("profile_not_filled", lang)
    return result if result else msg("profile_empty", lang)


def check_profile_freshness(project_dir: Path, lang: str = "en") -> str:
    """Check if profile.md is stale (not modified for N days)."""
    stale_threshold = get_config_value("system.profile_stale_days", 14)
    profile_file = project_dir / "_me" / "profile.md"
    if not profile_file.exists():
        return ""
    try:
        mtime = datetime.fromtimestamp(profile_file.stat().st_mtime)
        days_since = (datetime.now() - mtime).days
        if days_since >= stale_threshold:
            if lang == "zh":
                return (
                    f"⚠️ 档案新鲜度：_me/profile.md 已 {days_since} 天未更新。"
                    "对话中如涉及工作重心、负责模块或产品阶段变化，请立即更新。"
                )
            else:
                return (
                    f"⚠️ Profile freshness: _me/profile.md not updated for {days_since} days. "
                    "Update it if work focus, responsibilities, or product stage changed."
                )
    except OSError:
        pass
    return ""


def check_unindexed_articles(project_dir: Path, lang: str = "en") -> str:
    """Check for Good_articles files not indexed in content-index.md."""
    domains = {
        "PRD": (
            project_dir / "Product" / "PRD" / "Good_articles_products",
            project_dir / "Product" / "PRD" / "content-index.md",
        ),
        "Growth": (
            project_dir / "Growth" / "Good_articles_growth",
            project_dir / "Growth" / "content-index.md",
        ),
    }

    unindexed = {}
    for domain, (articles_dir, index_file) in domains.items():
        if not articles_dir.exists():
            continue

        # Collect article filenames
        article_files = set()
        for f in articles_dir.rglob("*.md"):
            if f.name.lower() == "readme.md":
                continue
            article_files.add(f.name)

        if not article_files:
            continue

        # Parse content-index.md table to get indexed filenames
        indexed_files = set()
        if index_file.exists():
            for line in read_text(index_file).split("\n"):
                line = line.strip()
                if not line.startswith("|"):
                    continue
                cols = [c.strip() for c in line.split("|")]
                # cols[0] is empty (before first |), cols[1] is filename
                if len(cols) >= 3 and cols[1] and cols[1] not in ("文件名", "-----", "----"):
                    # Skip header row, separator, placeholder
                    if not cols[1].startswith("_") and not cols[1].startswith("-"):
                        indexed_files.add(cols[1])

        missing = sorted(article_files - indexed_files)
        if missing:
            unindexed[domain] = missing

    if not unindexed:
        return ""

    return _format_unindexed_message(unindexed, lang)


def _format_unindexed_message(unindexed: dict, lang: str) -> str:
    """Format the unindexed articles message."""
    total = sum(len(files) for files in unindexed.values())

    if lang == "zh":
        parts = [f"⚠️ 有 {total} 个参考资料未索引到 content-index.md："]
        for domain, files in unindexed.items():
            for f in files:
                parts.append(f"  - [{domain}] {f}")
        parts.append("")
        parts.append("**请在本次会话中处理**：读取每个文件 → 生成索引条目（文件名 | 添加日期 | 核心要点 | 标签）→ 追加到对应 content-index.md 的参考资料表格中。")
        parts.append("如果用户的任务更紧急，先询问用户是否现在处理。")
    else:
        parts = [f"⚠️ {total} reference article(s) not indexed in content-index.md:"]
        for domain, files in unindexed.items():
            for f in files:
                parts.append(f"  - [{domain}] {f}")
        parts.append("")
        parts.append("**Action required**: Read each file → generate index entry (filename | date | key insights | tags) → append to the corresponding content-index.md reference table.")
        parts.append("If the user's task is more urgent, ask whether to process these now.")

    return "\n".join(parts)


def load_style_rules(project_dir: Path, lang: str = "en") -> str:
    """Extract structured style rules from writing-style.md + response-format.md."""
    style_file = project_dir / "_me" / "writing-style.md"
    content = read_text(style_file)
    if not content:
        return msg("style_not_defined", lang)

    if content.count("待补充") >= 4 or content.count("TBD") >= 4:
        return msg("style_not_filled", lang)

    parts = []

    # 1. Core style
    core_style = ""
    # Try both Chinese and English markers
    m = re.search(r"\*\*一句话概括\*\*[：:]\s*(.+)", content)
    if not m:
        m = re.search(r"\*\*(?:One[- ]line summary|Style summary)\*\*[：:]\s*(.+)", content, re.IGNORECASE)
    if m:
        core_style = m.group(1).strip()
    if core_style:
        if lang == "zh":
            parts.append(f"**核心风格**：{core_style}")
        else:
            parts.append(f"**Core style**: {core_style}")
    parts.append("")

    # 2. Tone rules
    tone_section = "语气和态度" if lang == "zh" else "Tone"
    tone_rules = _extract_bold_rules(content, tone_section)
    if not tone_rules:
        tone_rules = _extract_bold_rules(content, "语气和态度")
    if tone_rules:
        if lang == "zh":
            parts.append("**语气规则**：")
        else:
            parts.append("**Tone rules**:")
        for rule in tone_rules:
            parts.append(f"- {rule}")
        parts.append("")

    # 3. Format rules from response-format.md
    format_file = project_dir / "_me" / "response-format.md"
    format_content = read_text(format_file)
    format_section = "风格要求" if lang == "zh" else "Style"
    format_rules = _extract_section_bullets(format_content, format_section) if format_content else []
    if not format_rules and format_content:
        format_rules = _extract_section_bullets(format_content, "风格要求")
    if format_rules:
        if lang == "zh":
            parts.append("**回复规范**：")
        else:
            parts.append("**Response format**:")
        for rule in format_rules:
            parts.append(f"- {rule}")
        parts.append("")

    # 4. Banned expressions
    banned_section = "避免的表达" if lang == "zh" else "Avoid"
    banned = _extract_bold_rules(content, banned_section)
    if not banned:
        banned = _extract_bold_rules(content, "避免的表达")
    if banned:
        if lang == "zh":
            parts.append("**禁止的表达（每次回复前自查）**：")
        else:
            parts.append("**Banned expressions (self-check before each reply)**:")
        for rule in banned:
            parts.append(f"- {rule}")
        parts.append("")

    result = "\n".join(parts).strip()
    if not result:
        return msg("style_not_filled", lang)
    return result


def _extract_bold_rules(content: str, section_name: str) -> list[str]:
    """Extract `- **xxx**: ...` rules from a markdown section."""
    lines = content.split("\n")
    in_section = False
    rules = []

    for line in lines:
        if re.match(r"^#{2,4}\s+", line) and section_name in line:
            in_section = True
            continue
        if in_section:
            if re.match(r"^#{2,3}\s+", line) and section_name not in line:
                break
            if line.startswith("- **"):
                rules.append(line[2:].strip())

    return rules


def _extract_section_bullets(content: str, section_name: str) -> list[str]:
    """Extract all bullet rules from a markdown section."""
    lines = content.split("\n")
    in_section = False
    bullets = []

    for line in lines:
        if re.match(r"^#{2,4}\s+", line) and section_name in line:
            in_section = True
            continue
        if in_section:
            if re.match(r"^#{2,3}\s+", line) and section_name not in line:
                break
            stripped = line.strip()
            if stripped.startswith("- "):
                bullets.append(stripped[2:].strip())

    return bullets


def load_lessons_summary(project_dir: Path, lang: str = "en") -> str:
    """Extract lesson index summary (counts only, not full content).

    Full lesson content is injected on-demand by user-prompt.py keyword matching.
    """
    entries = parse_lessons(project_dir)

    if not entries:
        lessons_file = project_dir / "_me" / "lessons.md"
        if not lessons_file.exists():
            return msg("lessons_not_created", lang)
        return msg("lessons_empty", lang)

    category_counts: dict[str, int] = {}
    for entry in entries:
        cat = entry.get("category", "Uncategorized" if lang == "en" else "未分类")
        category_counts[cat] = category_counts.get(cat, 0) + 1

    total = len(entries)
    cat_parts = ", ".join(f"{cat}: {n}" for cat, n in category_counts.items())
    return msg("lessons_summary", lang, total=total, categories=cat_parts)


def load_active_work(lang: str = "en") -> str:
    """Load work state from abnormal exit."""
    data = load_json(CURRENT_WORK_FILE)
    if not data:
        return ""

    parts = [msg("active_work_header", lang)]
    if data.get("task_summary"):
        parts.append(msg("active_work_task", lang, task_summary=data['task_summary']))
    if data.get("message_count"):
        parts.append(msg("active_work_rounds", lang, message_count=data['message_count']))
    if data.get("updated_at"):
        parts.append(msg("active_work_last", lang, updated_at=data['updated_at']))
    if data.get("learning_candidates"):
        n = len(data["learning_candidates"])
        parts.append(msg("active_work_candidates", lang, n=n))

    return "\n".join(parts)


def load_pending_learnings(lang: str = "en") -> str:
    """Load pending learnings for auto-processing (expire after 7 days)."""
    data = load_json(PENDING_LEARNINGS_FILE, [])
    if not data:
        return ""

    now = datetime.now()
    modified = False
    pending = []

    for item in data:
        if item.get("status") != "pending":
            continue

        extracted_at = item.get("extracted_at", "")
        if extracted_at:
            try:
                extracted_dt = datetime.fromisoformat(extracted_at)
                if (now - extracted_dt).days > 7:
                    item["status"] = "expired"
                    modified = True
                    continue
            except ValueError:
                pass

        pending.append(item)

    if modified:
        save_json(PENDING_LEARNINGS_FILE, data)

    if not pending:
        return ""

    parts = [
        msg("pending_header", lang, count=len(pending)),
        msg("pending_instruction", lang),
        "",
    ]
    for i, item in enumerate(pending, 1):
        domain = item.get("domain", msg("domain_general", lang))
        lesson = item.get("lesson", "—")
        confidence = item.get("confidence", "medium")
        source_type = item.get("source_type", "pattern_match")
        source_label = msg("source_pattern_match", lang) if source_type == "pattern_match" else msg("source_transcript", lang)
        parts.append(f"  {i}. [{domain}][{confidence}][{source_label}] {lesson}")
        evidence = item.get("evidence", "")
        if evidence:
            parts.append(msg("pending_evidence", lang, evidence=evidence[:120]))
    parts.append("")
    parts.append(msg("pending_process_title", lang))
    parts.append(msg("pending_step1", lang))
    parts.append(msg("pending_step2", lang))
    parts.append(msg("pending_step3", lang))
    parts.append(msg("pending_step4", lang))

    return "\n".join(parts)


def load_last_session_context(lang: str = "en") -> str:
    """Extract key decisions and TODOs from the most recent session summary."""
    if not SESSIONS_DIR.exists():
        return ""

    md_files = sorted(SESSIONS_DIR.glob("*.md"), reverse=True)
    if not md_files:
        return ""

    latest = md_files[0]
    content = read_text(latest)
    if not content:
        return ""

    decisions = _extract_section(content, "## 关键决策") or _extract_section(content, "## Key Decisions")
    next_steps = _extract_section(content, "## 下一步/待办") or _extract_section(content, "## Next Steps / TODOs")
    domain_match = re.search(r"\*\*(?:领域|Domain)\*\*:\s*(.+)", content)
    domain = domain_match.group(1).strip() if domain_match else ""

    no_decisions = not decisions or "无显著决策" in decisions or "No significant decisions" in decisions
    no_steps = not next_steps or "无明确待办" in next_steps or "No explicit TODOs" in next_steps
    if no_decisions and no_steps:
        return ""

    parts = [msg("last_session_header", lang, session_name=latest.stem)]
    if domain:
        parts.append(msg("last_session_domain", lang, domain=domain))
    if not no_decisions:
        parts.append(msg("last_session_decisions", lang, decisions=decisions))
    if not no_steps:
        parts.append(msg("last_session_next", lang, next_steps=next_steps))
    parts.append(msg("last_session_ignore", lang))

    return "\n".join(parts)


def _extract_section(content: str, header: str) -> str:
    """Extract content from a markdown ## section."""
    lines = content.split("\n")
    in_section = False
    section_lines = []

    for line in lines:
        if line.strip() == header:
            in_section = True
            continue
        if in_section:
            if line.startswith("## "):
                break
            stripped = line.strip()
            if stripped and stripped != "":
                section_lines.append(stripped)

    return " ".join(section_lines) if section_lines else ""


def check_index_sync_health(lang: str = "en") -> str:
    """Check index sync log for recent errors."""
    if not INDEX_SYNC_LOG.exists():
        return ""

    try:
        lines = INDEX_SYNC_LOG.read_text(encoding="utf-8").strip().split("\n")
        recent = lines[-5:] if len(lines) >= 5 else lines
        errors = [l for l in recent if "error" in l.lower() or "Error" in l]
        if errors:
            return (
                msg("index_sync_warning", lang) + "\n"
                + "\n".join(f"  {e}" for e in errors[-2:])
            )
    except IOError:
        pass

    return ""


def load_closing_gaps_warning(state: dict, lang: str = "en") -> str:
    """Load closing gaps from last session and inject warning."""
    gaps = state.get("last_closing_gaps")
    if not gaps:
        return ""

    parts = [msg("closing_gaps_warning", lang)]
    if isinstance(gaps, list):
        for gap in gaps:
            parts.append(f"  - {gap}")
    elif isinstance(gaps, str):
        parts.append(f"  - {gaps}")

    state.pop("last_closing_gaps", None)

    return "\n".join(parts)


def check_bootstrap_complete(project_dir: Path, lang: str = "en") -> str:
    """Check if bootstrap agent has completed and format notification.

    Reads .bootstrap-complete signal file and .bootstrap-report.json,
    formats a user notification, then deletes the signal file (one-time).
    """
    signal_file = project_dir / ".bootstrap-complete"
    if not signal_file.exists():
        return ""

    report_file = project_dir / ".bootstrap-report.json"
    report = {}
    if report_file.exists():
        report = load_json(report_file)

    # Delete signal file (one-time notification)
    try:
        signal_file.unlink()
    except IOError:
        pass

    # Format notification
    files_written = report.get("files_written", 0)
    if files_written == 0:
        # Nothing was written (no history or all files already edited)
        evidence = report.get("evidence_summary", {})
        total_msgs = evidence.get("total_messages", 0)
        if total_msgs == 0:
            if lang == "zh":
                return "== Bootstrap 完成 ==\n未找到会话历史数据，无法自动生成用户画像。请手动编辑 _me/ 下的档案文件。\n"
            return "== Bootstrap Complete ==\nNo conversation history found. Please manually edit the profile files under _me/.\n"
        else:
            if lang == "zh":
                return "== Bootstrap 完成 ==\n分析了你的会话历史，但所有档案文件已被编辑过，未覆盖任何文件。\n"
            return "== Bootstrap Complete ==\nAnalyzed your conversation history, but all profile files have been edited. No files were overwritten.\n"

    # Build detailed notification
    parts = []
    if lang == "zh":
        parts.append("== Bootstrap 完成 ==")
        parts.append("基于你的会话历史分析，以下档案已自动预填：")
    else:
        parts.append("== Bootstrap Complete ==")
        parts.append("Based on your conversation history analysis, the following profiles have been auto-populated:")

    file_results = report.get("files", [])
    for fr in file_results:
        if fr.get("action") == "written":
            parts.append(f"  - _me/{fr['file']}：{fr['reason']}")

    evidence = report.get("evidence_summary", {})
    method = report.get("phase2_method", "unknown")

    if lang == "zh":
        parts.append(f"\n分析基础：{evidence.get('total_messages', '?')} 条消息，{evidence.get('sessions_sampled', '?')} 个会话")
        parts.append(f"合成方式：{'Claude 智能分析' if method == 'claude-p' else 'Python 启发式推断'}")
        parts.append("\n请检查这些文件，修正不准确的地方。")
    else:
        parts.append(f"\nAnalysis basis: {evidence.get('total_messages', '?')} messages, {evidence.get('sessions_sampled', '?')} sessions")
        parts.append(f"Synthesis method: {'Claude intelligent analysis' if method == 'claude-p' else 'Python heuristic inference'}")
        parts.append("\nPlease review these files and correct any inaccuracies.")

    return "\n".join(parts) + "\n"


def format_system_message(
    profile: str,
    style_rules: str,
    lessons: str,
    preferences: str,
    domain_summaries: dict,
    new_files: list,
    active_work: str = "",
    pending_learnings: str = "",
    last_session: str = "",
    index_sync_warning: str = "",
    closing_gaps_warning: str = "",
    profile_freshness: str = "",
    unindexed_articles: str = "",
    lang: str = "en",
) -> str:
    """Assemble Layer 0 systemMessage."""
    parts = [msg("layer0_marker", lang), ""]

    # Pending learnings (top priority)
    if pending_learnings:
        parts.append(msg("section_pending", lang))
        parts.append(pending_learnings)
        parts.append("")

    # User profile
    parts.append(msg("section_profile", lang))
    parts.append(profile)
    if profile_freshness:
        parts.append(profile_freshness)
    parts.append("")

    # Style rules
    parts.append(msg("section_style", lang))
    parts.append(style_rules)
    parts.append("")

    # General lessons
    parts.append(msg("section_lessons", lang))
    parts.append(lessons)
    parts.append("")

    # User preferences
    parts.append(msg("section_preferences", lang))
    parts.append(preferences)
    parts.append("")

    # Domain summaries
    parts.append(msg("section_domains", lang))
    sep = "：" if lang == "zh" else ": "
    for domain, summary in domain_summaries.items():
        parts.append(f"  - {domain}{sep}{summary}")
    parts.append("")

    # Active work continuation
    if active_work:
        parts.append(msg("section_active_work", lang))
        parts.append(active_work)
        parts.append("")

    # Last session context
    if last_session:
        parts.append(msg("section_last_session", lang))
        parts.append(last_session)
        parts.append("")

    # New content notification
    parts.append(msg("section_new_content", lang))
    if new_files:
        parts.append(msg("new_content_header", lang, count=len(new_files)))
        for f in new_files[:10]:
            parts.append(f"  - {f['path']}")
        if len(new_files) > 10:
            parts.append(msg("new_content_more", lang, count=len(new_files) - 10))
        parts.append("")
        parts.append(msg("new_content_suggestion", lang))
    else:
        parts.append(msg("no_new_content", lang))
    parts.append("")

    # Unindexed articles warning
    if unindexed_articles:
        parts.append(unindexed_articles)
        parts.append("")

    # System warnings
    warnings = [w for w in [index_sync_warning, closing_gaps_warning] if w]
    if warnings:
        parts.append(msg("section_warnings", lang))
        for w in warnings:
            parts.append(w)
        parts.append("")

    # Mandatory search rules (search-first strategy)
    if get_config_value("system.mandatory_search_enabled", True):
        parts.append(msg("section_search_rules", lang))
        parts.append(msg("search_rule_instruction", lang))
        parts.append(msg("search_rule_topics", lang))
        parts.append(msg("search_rule_method", lang))
        parts.append(msg("search_rule_exempt", lang))
        parts.append("")

    # Layer hint
    parts.append(msg("layer0_hint", lang))

    return "\n".join(parts)


MAX_SYSTEM_MESSAGE_CHARS = 15000


def truncate_system_message(message: str, lang: str = "en") -> str:
    """Bootstrap truncation: limit systemMessage to 15,000 characters."""
    marker = msg("truncation_marker", lang)

    if len(message) <= MAX_SYSTEM_MESSAGE_CHARS:
        return message

    available = MAX_SYSTEM_MESSAGE_CHARS - len(marker)
    head_size = int(available * 0.7)
    tail_size = int(available * 0.2)

    head = message[:head_size]
    tail = message[-tail_size:]

    return head + marker + tail


def main():
    try:
        hook_input = read_stdin()
        project_dir = PROJECT_DIR
        lang = get_language()

        # 1. Read last scan state
        state = load_state()
        last_scan = state.get("last_scan", "1970-01-01T00:00:00")

        # 2. Scan for new/modified files
        new_files = scan_for_changes(project_dir, last_scan)

        # 3. Layer 0 core identity loading
        profile = load_profile(project_dir, lang)
        style_rules = load_style_rules(project_dir, lang)
        lessons = load_lessons_summary(project_dir, lang)
        preferences = load_preferences(project_dir, lang)

        # 4. Domain content-index summaries
        domain_summaries = load_domain_summaries(project_dir, lang)

        # 5. Active work continuation
        active_work = load_active_work(lang)

        # 6. Pending learnings
        pending_learnings = load_pending_learnings(lang)

        # 7. Last session context
        last_session = load_last_session_context(lang)

        # 8. System health check
        index_sync_warning = check_index_sync_health(lang)
        closing_gaps_warning = load_closing_gaps_warning(state, lang)

        # 8.5. Bootstrap completion check
        bootstrap_notification = check_bootstrap_complete(project_dir, lang)

        # 8.6. Profile freshness check
        profile_freshness = check_profile_freshness(project_dir, lang)

        # 8.7. Unindexed articles check
        unindexed_articles = check_unindexed_articles(project_dir, lang)

        # 9. Assemble + truncate
        message = format_system_message(
            profile, style_rules, lessons, preferences,
            domain_summaries, new_files, active_work, pending_learnings,
            last_session, index_sync_warning, closing_gaps_warning,
            profile_freshness=profile_freshness,
            unindexed_articles=unindexed_articles,
            lang=lang,
        )

        # Prepend bootstrap notification if present
        if bootstrap_notification:
            message = bootstrap_notification + "\n" + message
        message = truncate_system_message(message, lang)

        # 10. Update state
        state["last_scan"] = datetime.now().isoformat()
        state["session_count"] = state.get("session_count", 0) + 1
        save_state(state)

        # 11. Output JSON
        output_result(continue_=True, system_message=message)

    except Exception:
        fail_open()


if __name__ == "__main__":
    main()
