#!/usr/bin/env python3
"""
SessionStart Hook: 三层上下文加载系统 — Layer 0 自动注入

触发时机：每次 Claude Code 会话启动
功能：
1. 读取 state.json 获取上次扫描时间
2. 扫描所有内容目录，检测新增/修改文件
3. 读取用户档案（profile.md）、写作风格摘要、经验摘要
4. 读取各领域 content-index.md 的关键要点摘要
5. 注入活跃工作续接（上次异常退出时）
6. 注入待确认经验（pending-learnings.json）
7. 组装 Layer 0 systemMessage 输出
8. 更新 state.json 扫描时间戳
"""
import sys
import os
import re
from pathlib import Path
from datetime import datetime

# 确保 hooks 目录在 sys.path 中
sys.path.insert(0, str(Path(__file__).parent))

from lib.hook_utils import (
    PROJECT_DIR, ME_DIR, SESSIONS_DIR, CURRENT_WORK_FILE, PENDING_LEARNINGS_FILE,
    INDEX_SYNC_LOG,
    read_stdin, output_result, fail_open,
    load_json, save_json, load_state, save_state, read_text,
    parse_lessons,
)


def scan_for_changes(project_dir: Path, last_scan: str) -> list[dict]:
    """扫描项目目录中新增或修改的内容文件"""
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


def load_domain_summaries(project_dir: Path) -> dict[str, str]:
    """读取各领域 content-index.md 的摘要信息"""
    summaries = {}
    index_files = {
        "PRD": project_dir / "Product" / "PRD" / "content-index.md",
        "增长": project_dir / "Growth" / "content-index.md",
    }

    for domain, index_path in index_files.items():
        if index_path.exists():
            try:
                content = read_text(index_path)
                summary = extract_index_summary(content, domain)
                summaries[domain] = summary
            except Exception:
                summaries[domain] = "索引文件读取失败"
        else:
            summaries[domain] = "尚未创建知识索引"

    return summaries


def extract_index_summary(content: str, domain: str) -> str:
    """从 content-index.md 中提取简要摘要"""
    lines = content.split("\n")
    summary_parts = []

    table_rows = 0
    in_table = False
    for line in lines:
        if "| 文件名" in line or "| --- " in line or "|---" in line:
            in_table = True
            continue
        if in_table and line.startswith("|") and "待补充" not in line and "暂无" not in line:
            table_rows += 1
        elif in_table and not line.startswith("|"):
            in_table = False

    in_summary = False
    for line in lines:
        if "## 经验库概要" in line:
            in_summary = True
            continue
        if in_summary and line.startswith("##"):
            break
        if in_summary and line.strip():
            summary_parts.append(line.strip())

    experience_summary = " ".join(summary_parts[:2]) if summary_parts else "无经验摘要"

    if table_rows > 0:
        return f"{experience_summary}；{table_rows} 篇参考资料已索引"
    else:
        return f"{experience_summary}；暂无参考资料"


def load_preferences(project_dir: Path) -> str:
    """读取用户偏好摘要"""
    pref_file = project_dir / "_me" / "preferences.md"
    content = read_text(pref_file)
    if not content:
        return "偏好文件尚未创建"

    if "待补充" in content and content.count("待补充") >= 3:
        return "偏好文件已创建但尚未填充"

    prefs = []
    for line in content.split("\n"):
        if line.startswith("- ") and "待补充" not in line:
            prefs.append(line[2:].strip())
    return "；".join(prefs[:5]) if prefs else "偏好文件已创建但尚未填充"


def load_profile(project_dir: Path) -> str:
    """读取用户档案全文（Layer 0 核心注入）"""
    profile_file = project_dir / "_me" / "profile.md"
    content = read_text(profile_file)
    if not content:
        return "用户档案尚未创建（请创建 _me/profile.md）"

    lines = content.split("\n")
    filtered = []
    for line in lines:
        if line.startswith("# ") or (line.startswith("> ") and "Layer 0" in line):
            continue
        filtered.append(line)
    result = "\n".join(filtered).strip()

    if result.count("[待填写]") >= 3:
        return "用户档案已创建但尚未填写"
    return result if result else "用户档案已创建但内容为空"


def load_style_rules(project_dir: Path) -> str:
    """从 writing-style.md + response-format.md 提取结构化风格规则

    提取 3 个维度：
    1. 核心风格（一句话概括）
    2. 语气规则（语气和态度章节的 4 条规则）
    3. 禁止的表达（避免的表达章节全量）
    4. 回复规范（response-format.md 风格要求章节）
    """
    style_file = project_dir / "_me" / "writing-style.md"
    content = read_text(style_file)
    if not content:
        return "写作风格尚未定义"

    if content.count("待补充") >= 4:
        return "写作风格文件已创建但尚未填充，请在产出内容后帮我建立"

    parts = []

    # 1. 核心风格：提取"一句话概括"
    core_style = ""
    m = re.search(r"\*\*一句话概括\*\*[：:]\s*(.+)", content)
    if m:
        core_style = m.group(1).strip()
    if core_style:
        parts.append(f"**核心风格**：{core_style}")
    parts.append("")

    # 2. 语气规则：提取"语气和态度"章节下的 `- **xxx**：` 规则
    tone_rules = _extract_bold_rules(content, "语气和态度")
    if tone_rules:
        parts.append("**语气规则**：")
        for rule in tone_rules:
            parts.append(f"- {rule}")
        parts.append("")

    # 3. 回复规范：从 response-format.md 提取"风格要求"章节
    format_file = project_dir / "_me" / "response-format.md"
    format_content = read_text(format_file)
    format_rules = _extract_section_bullets(format_content, "风格要求") if format_content else []
    if format_rules:
        parts.append("**回复规范**：")
        for rule in format_rules:
            parts.append(f"- {rule}")
        parts.append("")

    # 4. 禁止的表达：全量提取
    banned = _extract_bold_rules(content, "避免的表达")
    if banned:
        parts.append("**禁止的表达（每次回复前自查）**：")
        for rule in banned:
            parts.append(f"- {rule}")
        parts.append("")

    result = "\n".join(parts).strip()
    if not result:
        return "写作风格文件已创建但尚未填充，请在产出内容后帮我建立"
    return result


def _extract_bold_rules(content: str, section_name: str) -> list[str]:
    """从 markdown 内容中提取指定章节下的 `- **xxx**：...` 规则行"""
    lines = content.split("\n")
    in_section = False
    rules = []

    for line in lines:
        # 匹配 ###/## 标题中包含 section_name 的行
        if re.match(r"^#{2,4}\s+", line) and section_name in line:
            in_section = True
            continue
        if in_section:
            # 遇到下一个 ## 或 ### 标题则结束
            if re.match(r"^#{2,3}\s+", line) and section_name not in line:
                break
            # 提取 `- **xxx**` 开头的规则行
            if line.startswith("- **"):
                rules.append(line[2:].strip())

    return rules


def _extract_section_bullets(content: str, section_name: str) -> list[str]:
    """从 markdown 内容中提取指定章节下的所有 bullet 规则"""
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


def load_lessons_summary(project_dir: Path) -> str:
    """从 lessons.md 提取经验索引摘要（仅分类计数，不注入具体内容）

    具体经验内容由 user-prompt.py 按关键词匹配后按需注入。
    """
    entries = parse_lessons(project_dir)

    if not entries:
        lessons_file = project_dir / "_me" / "lessons.md"
        if not lessons_file.exists():
            return "经验总库尚未创建"
        return "经验总库已创建但尚无有效条目"

    # 按分类统计
    category_counts: dict[str, int] = {}
    for entry in entries:
        cat = entry.get("category", "未分类")
        category_counts[cat] = category_counts.get(cat, 0) + 1

    total = len(entries)
    cat_parts = ", ".join(f"{cat}: {n}" for cat, n in category_counts.items())
    return f"经验总库：{total} 条有效经验（{cat_parts}）。相关经验会在识别意图后按需注入。"


def load_active_work() -> str:
    """读取上次异常退出残留的工作状态"""
    data = load_json(CURRENT_WORK_FILE)
    if not data:
        return ""

    parts = ["⚡ 上次工作续接（会话异常退出）："]
    if data.get("task_summary"):
        parts.append(f"  任务：{data['task_summary']}")
    if data.get("message_count"):
        parts.append(f"  已进行 {data['message_count']} 轮对话")
    if data.get("updated_at"):
        parts.append(f"  最后活动：{data['updated_at']}")
    if data.get("learning_candidates"):
        n = len(data["learning_candidates"])
        parts.append(f"  检测到 {n} 条疑似经验，待会话结束时处理")

    return "\n".join(parts)


def load_pending_learnings() -> str:
    """读取待自动处理的经验（超过 7 天自动标记为 expired 并跳过）

    改造：从"等用户确认"改为"Agent 主动执行 + 用户有否决权"。
    增强：显示 source_type / evidence，处理指令更明确。
    """
    data = load_json(PENDING_LEARNINGS_FILE, [])
    if not data:
        return ""

    now = datetime.now()
    modified = False
    pending = []

    for item in data:
        if item.get("status") != "pending":
            continue

        # 过期检查：超过 7 天 → 标记 expired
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

    # 如有过期标记更新，回写文件
    if modified:
        save_json(PENDING_LEARNINGS_FILE, data)

    if not pending:
        return ""

    parts = [
        f"⚡ [自动经验处理 — 最优先] 有 {len(pending)} 条待处理经验。",
        "你必须在回复用户第一条消息前，先完成以下动作（直接做，不要询问用户是否确认）：",
        "",
    ]
    for i, item in enumerate(pending, 1):
        domain = item.get("domain", "通用")
        lesson = item.get("lesson", "（无描述）")
        confidence = item.get("confidence", "medium")
        source_type = item.get("source_type", "pattern_match")
        source_label = "模式匹配" if source_type == "pattern_match" else "会话分析"
        parts.append(f"  {i}. [{domain}][{confidence}][{source_label}] {lesson}")
        # 如有证据，附加摘要
        evidence = item.get("evidence", "")
        if evidence:
            parts.append(f"     证据：{evidence[:120]}")
    parts.append("")
    parts.append("处理流程：")
    parts.append("1. 逐条审阅 → 有价值的写入对应文件（通用→_me/lessons.md，领域→对应 CLAUDE.md）")
    parts.append("2. 无价值的跳过")
    parts.append("3. 更新 .claude/memory/pending-learnings.json 每条的 status 为 confirmed/rejected")
    parts.append("4. 简要告知用户处理结果（一句话）")

    return "\n".join(parts)

def load_last_session_context() -> str:
    """从最近的 session summary 中提取关键决策和待办，注入到新会话

    依赖升级 4 产出的增强版摘要格式（含"关键决策"和"下一步/待办"板块）。
    """
    if not SESSIONS_DIR.exists():
        return ""

    # 找到最新的 session summary 文件
    md_files = sorted(SESSIONS_DIR.glob("*.md"), reverse=True)
    if not md_files:
        return ""

    latest = md_files[0]
    content = read_text(latest)
    if not content:
        return ""

    # 提取关键决策板块
    decisions = _extract_section(content, "## 关键决策")
    # 提取下一步/待办板块
    next_steps = _extract_section(content, "## 下一步/待办")
    # 提取领域
    domain_match = re.search(r"\*\*领域\*\*:\s*(.+)", content)
    domain = domain_match.group(1).strip() if domain_match else ""

    # 如果两个板块都是空/无内容，则不注入
    no_decisions = not decisions or "无显著决策" in decisions
    no_steps = not next_steps or "无明确待办" in next_steps
    if no_decisions and no_steps:
        return ""

    parts = [f"📌 上次会话上下文（{latest.stem}）："]
    if domain:
        parts.append(f"  领域：{domain}")
    if not no_decisions:
        parts.append(f"  决策：{decisions}")
    if not no_steps:
        parts.append(f"  待办：{next_steps}")
    parts.append("  （如果本次是全新任务，可忽略以上上下文）")

    return "\n".join(parts)


def _extract_section(content: str, header: str) -> str:
    """从 markdown 内容中提取某个 ## 板块的内容（到下一个 ## 或文末）"""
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


def check_index_sync_health() -> str:
    """检查索引同步日志最后 5 行是否有 error，有则返回警告"""
    if not INDEX_SYNC_LOG.exists():
        return ""

    try:
        lines = INDEX_SYNC_LOG.read_text(encoding="utf-8").strip().split("\n")
        recent = lines[-5:] if len(lines) >= 5 else lines
        errors = [l for l in recent if "error" in l.lower() or "Error" in l]
        if errors:
            return (
                "⚠️ 索引同步有错误（详见 .claude/memory/index-sync.log）：\n"
                + "\n".join(f"  {e}" for e in errors[-2:])
            )
    except IOError:
        pass

    return ""


def load_closing_gaps_warning(state: dict) -> str:
    """读取上次会话收尾缺失信息，注入警告后清除标记"""
    gaps = state.get("last_closing_gaps")
    if not gaps:
        return ""

    parts = ["⚠️ 上次会话收尾不完整："]
    if isinstance(gaps, list):
        for gap in gaps:
            parts.append(f"  - {gap}")
    elif isinstance(gaps, str):
        parts.append(f"  - {gaps}")

    # 清除标记（避免重复提醒）—— 由 caller 负责 save_state
    state.pop("last_closing_gaps", None)

    return "\n".join(parts)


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
) -> str:
    """组装 Layer 0 systemMessage"""
    parts = ["[知识系统已加载 — Layer 0 核心身份]", ""]

    # 待处理经验（最优先事项，紧跟 Layer 0 标记之后）
    if pending_learnings:
        parts.append("== 待处理经验（最优先 — 自动执行）==")
        parts.append(pending_learnings)
        parts.append("")

    # 用户档案
    parts.append("== 用户档案 ==")
    parts.append(profile)
    parts.append("")

    # 协作风格
    parts.append("== 回复风格规范（每次回复必须遵守）==")
    parts.append(style_rules)
    parts.append("")

    # 通用经验
    parts.append("== 通用经验 ==")
    parts.append(lessons)
    parts.append("")

    # 用户偏好
    parts.append("== 用户偏好 ==")
    parts.append(preferences)
    parts.append("")

    # 领域知识概要
    parts.append("== 领域知识概要 ==")
    for domain, summary in domain_summaries.items():
        parts.append(f"  - {domain}：{summary}")
    parts.append("")

    # 活跃工作续接（如果有）
    if active_work:
        parts.append("== 工作续接 ==")
        parts.append(active_work)
        parts.append("")

    # 上次会话上下文（如果有）
    if last_session:
        parts.append("== 上次会话 ==")
        parts.append(last_session)
        parts.append("")

    # 新增内容提醒
    parts.append("== 新增内容 ==")
    if new_files:
        parts.append(f"新增/修改内容（上次会话后，共 {len(new_files)} 个文件）：")
        for f in new_files[:10]:
            parts.append(f"  - {f['path']}")
        if len(new_files) > 10:
            parts.append(f"  - ...还有 {len(new_files) - 10} 个文件")
        parts.append("")
        parts.append("建议：新增参考资料需要更新对应领域的 content-index.md")
    else:
        parts.append("上次会话后无新增内容。")
    parts.append("")

    # 系统警告（如果有）
    warnings = [w for w in [index_sync_warning, closing_gaps_warning] if w]
    if warnings:
        parts.append("== 系统警告 ==")
        for w in warnings:
            parts.append(w)
        parts.append("")

    # Layer 提示
    parts.append("[提示：以上为 Layer 0 自动注入。请根据用户第一条消息判断领域，执行 Layer 1 加载。]")

    return "\n".join(parts)


MAX_SYSTEM_MESSAGE_CHARS = 15000
TRUNCATION_MARKER = "\n\n[... 内容已截断。使用 memory_search 搜索详细内容。 ...]\n\n"


def truncate_system_message(message: str) -> str:
    """Bootstrap 截断：限制 systemMessage ≤ 15,000 字符"""
    if len(message) <= MAX_SYSTEM_MESSAGE_CHARS:
        return message

    # 保留头部 70% + 尾部 20%，中间插入截断标记
    available = MAX_SYSTEM_MESSAGE_CHARS - len(TRUNCATION_MARKER)
    head_size = int(available * 0.7)
    tail_size = int(available * 0.2)

    head = message[:head_size]
    tail = message[-tail_size:]

    return head + TRUNCATION_MARKER + tail


def main():
    try:
        hook_input = read_stdin()
        project_dir = PROJECT_DIR

        # 1. 读取上次扫描状态
        state = load_state()
        last_scan = state.get("last_scan", "1970-01-01T00:00:00")

        # 2. 扫描新增/修改文件
        new_files = scan_for_changes(project_dir, last_scan)

        # 3. Layer 0 核心身份加载
        profile = load_profile(project_dir)
        style_rules = load_style_rules(project_dir)
        lessons = load_lessons_summary(project_dir)
        preferences = load_preferences(project_dir)

        # 4. 读取各领域 content-index.md 摘要
        domain_summaries = load_domain_summaries(project_dir)

        # 5. 加载活跃工作（上次异常退出残留）
        active_work = load_active_work()

        # 6. 加载待处理经验（自动执行）
        pending_learnings = load_pending_learnings()

        # 7. 加载上次会话上下文
        last_session = load_last_session_context()

        # 8. 系统健康检查
        index_sync_warning = check_index_sync_health()
        closing_gaps_warning = load_closing_gaps_warning(state)

        # 9. 组装输出 + Bootstrap 截断
        message = format_system_message(
            profile, style_rules, lessons, preferences,
            domain_summaries, new_files, active_work, pending_learnings,
            last_session, index_sync_warning, closing_gaps_warning,
        )
        message = truncate_system_message(message)

        # 10. 更新状态
        state["last_scan"] = datetime.now().isoformat()
        state["session_count"] = state.get("session_count", 0) + 1
        save_state(state)

        # 11. 输出 JSON
        output_result(continue_=True, system_message=message)

    except Exception:
        fail_open()


if __name__ == "__main__":
    main()
