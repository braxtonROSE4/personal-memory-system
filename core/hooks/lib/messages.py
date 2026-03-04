#!/usr/bin/env python3
"""
Bilingual system message strings for hooks.

All user-facing strings that appear in hook systemMessages are centralized here.
Each key maps to both "en" and "zh" translations.

Usage:
    from lib.messages import msg
    msg("layer0_marker", lang="en")  # "[Knowledge System Loaded — Layer 0 Core Identity]"
    msg("heartbeat_title", lang="zh", round=7)  # "[心跳经验回顾 — 第 7 轮]"
"""

MESSAGES = {
    # ── Layer 0 markers ──────────────────────────────────
    "en": {
        "layer0_marker": "[Knowledge System Loaded — Layer 0 Core Identity]",
        "layer0_hint": "[Hint: Layer 0 auto-injected above. Identify the domain from the user's first message, then execute Layer 1 loading.]",

        # Section headers
        "section_pending": "== Pending Learnings (Top Priority — Auto-execute) ==",
        "section_profile": "== User Profile ==",
        "section_style": "== Response Style Rules (Must follow in every reply) ==",
        "section_lessons": "== General Lessons ==",
        "section_preferences": "== User Preferences ==",
        "section_domains": "== Domain Knowledge Summary ==",
        "section_active_work": "== Work Continuation ==",
        "section_last_session": "== Last Session ==",
        "section_new_content": "== New Content ==",
        "section_warnings": "== System Warnings ==",

        # Profile placeholders
        "profile_not_created": "User profile not created yet (please create _me/profile.md)",
        "profile_not_filled": "User profile created but not filled in yet",
        "profile_empty": "User profile created but empty",

        # Style placeholders
        "style_not_defined": "Writing style not defined yet",
        "style_not_filled": "Writing style file created but not filled in. Please help establish it after producing content",

        # Lessons placeholders
        "lessons_not_created": "Lesson library not created yet",
        "lessons_empty": "Lesson library created but no valid entries",
        "lessons_summary": "Lesson library: {total} valid lessons ({categories}). Must search via memory_search before citing. Do not quote from memory.",

        # Preferences placeholders
        "preferences_not_created": "Preferences file not created yet",
        "preferences_not_filled": "Preferences file created but not filled in yet",

        # Domain index
        "index_read_error": "Index file read error",
        "index_not_created": "Knowledge index not created yet",
        "articles_indexed": "{count} reference articles indexed",
        "no_articles": "No reference articles yet",
        "no_experience_summary": "No experience summary",

        # Active work
        "active_work_header": "⚡ Work continuation from last session (abnormal exit):",
        "active_work_task": "  Task: {task_summary}",
        "active_work_rounds": "  Completed {message_count} rounds of conversation",
        "active_work_last": "  Last activity: {updated_at}",
        "active_work_candidates": "  Detected {n} suspected learnings, pending processing at session end",

        # Pending learnings
        "pending_header": "⚡ [Auto-process Learnings — Top Priority] {count} pending learnings found.",
        "pending_instruction": "You must complete the following actions before replying to the user's first message (execute directly, do not ask for confirmation):",
        "pending_evidence": "     Evidence: {evidence}",
        "pending_process_title": "Processing steps:",
        "pending_step1": "1. Review each item → write valuable ones to the corresponding file (general → _me/lessons.md, domain → corresponding CLAUDE.md)",
        "pending_step2": "2. Skip items without value",
        "pending_step3": "3. Update each item's status to confirmed/rejected in .claude/memory/pending-learnings.json",
        "pending_step4": "4. Briefly inform the user of results (one sentence)",
        "source_pattern_match": "pattern match",
        "source_transcript": "transcript analysis",

        # New content
        "new_content_header": "New/modified content (since last session, {count} files):",
        "new_content_more": "  - ...and {count} more files",
        "new_content_suggestion": "Suggestion: New reference materials need their domain's content-index.md updated",
        "no_new_content": "No new content since last session.",

        # Last session
        "last_session_header": "📌 Last session context ({session_name}):",
        "last_session_domain": "  Domain: {domain}",
        "last_session_decisions": "  Decisions: {decisions}",
        "last_session_next": "  Next steps: {next_steps}",
        "last_session_ignore": "  (If this is an entirely new task, you can ignore the above context)",

        # Warnings
        "index_sync_warning": "⚠️ Index sync errors (see .claude/memory/index-sync.log):",
        "closing_gaps_warning": "⚠️ Last session's closing was incomplete:",

        # Truncation
        "truncation_marker": "\n\n[... Content truncated. Use memory_search for details. ...]\n\n",

        # ── Heartbeat review (on-stop) ───────────────────
        "heartbeat_title": "[Heartbeat Review — Round {round}]",
        "heartbeat_escalated_title": "[Heartbeat Review — Round {round} ⚠️ Escalated]",
        "heartbeat_escalated_body": (
            "Multiple review cycles missed. **Before replying to the user, you must execute the following review**:\n\n"
        ),
        "heartbeat_standard_body": (
            "Before replying to the user, take 30 seconds to review the conversation so far. Check for these 4 signals:\n\n"
        ),
        "heartbeat_items": (
            "1. **Cognitive updates**: Any discoveries that changed your previous understanding?\n"
            "2. **Correction log**: Did you correct your direction, understanding, or approach? Why was it wrong?\n"
            "3. **Method crystallization**: Any reusable methods, frameworks, or processes formed?\n"
            "4. **Pitfall guide**: Any mistakes, wrong turns, or errors? What was the root cause?\n"
            "5. **Profile freshness**: Did the conversation reveal changes in work focus, new responsibilities, or product stage transitions?\n"
        ),
        "heartbeat_execution": (
            "\n**Execution requirements**:\n"
            "- If items 1-4 apply → immediately write to the corresponding file (general → _me/lessons.md, domain → corresponding CLAUDE.md)\n"
            "- If item 5 applies → update _me/profile.md corresponding section + <!-- last_updated --> date\n"
            '- After writing, use Edit tool to update `"last_review_round"` in current-work.json to the current round\n'
            '- At the end of your reply, inform the user in one sentence: "Also captured a lesson: xxx"\n'
            "- If none apply → only update `\"last_review_round\"` in current-work.json, no need to inform user"
        ),

        # Protocol 3 / completion
        "protocol3_warning": "[Closing Warning] Session has reached {threshold} rounds. Please execute closing protocol (lessons/materials/index/style/preferences check) at an appropriate time.",
        "completion_signal": "[Task Complete] Please execute closing check (Protocol 3).",
        "completion_review": (
            "\n\nAlso execute a full lesson review:\n"
            "1. **Cognitive updates**: Any discoveries that changed your previous understanding?\n"
            "2. **Correction log**: Did you correct your direction, understanding, or approach? Why was it wrong?\n"
            "3. **Method crystallization**: Any reusable methods, frameworks, or processes formed?\n"
            "4. **Pitfall guide**: Any mistakes, wrong turns, or errors? What was the root cause?\n"
            "5. **Profile freshness**: Did the conversation reveal changes in work focus, new responsibilities, or product stage transitions?\n"
            "→ If lessons found → write to file and update current-work.json last_review_round\n"
            "→ If profile changes detected → update _me/profile.md corresponding section"
        ),

        # ── Session end ──────────────────────────────────
        "summary_title": "# Session Summary — {datetime}",
        "summary_date": "- **Date**: {date}",
        "summary_turns": "- **Message rounds**: {turns}",
        "summary_reason": "- **End reason**: {reason}",
        "summary_domain": "- **Domain**: {domain}",
        "summary_user_requests": "## User Requests",
        "summary_decisions": "## Key Decisions",
        "summary_no_decisions": "- (No significant decisions)",
        "summary_outputs": "## Key Outputs",
        "summary_no_outputs": "- (No extractable output summary)",
        "summary_files": "## Modified Files",
        "summary_no_files": "- (No file changes recorded)",
        "summary_next_steps": "## Next Steps / TODOs",
        "summary_no_next": "- (No explicit TODOs)",
        "summary_learnings": "## Suspected Learnings",
        "summary_pattern_match": "### Pattern Match",
        "summary_no_patterns": "- No pattern match signals this session",
        "summary_transcript": "### Transcript Structure Analysis",
        "summary_no_transcript": "- No significant transcript structure signals this session",
        "summary_checklist": "## Closing Checklist",
        "summary_check_lessons": "- {icon} Learning capture ({count} signals)",
        "summary_check_files": "- {icon} File change records",
        "summary_check_closing": "- ⚪ Closing protocol execution",
        "closing_no_lessons": "No lesson crystallization actions detected",
        "closing_no_summary": "No closing summary detected",
        "learning_source": "Auto-extracted from session {date}",

        # Domain detection
        "domain_general": "General",
        "domain_prd": "Product/PRD",
        "domain_growth": "Growth",
        "domain_content": "Content",

        # ── User prompt (format drift) ───────────────────
        "format_reminder_prefix": "[Format Reminder] ",
        "style_reminder_prefix": "[Style Reminder] Avoid: ",
        "style_reminder_suffix": ". Be direct, cause-driven, judgment-first.",
        "relevant_lessons_header": "[Relevant Lessons]",
        "rating_warning": "[Notice] User just gave {score} points ({raw_match}). Please reflect on the issues with your last reply and improve output quality.",
        "frustration_warning": '[Notice] User expressed dissatisfaction ("{raw_match}"). Please reflect on your last reply, ensure you understand the user\'s real needs before responding.',

        # ── Mandatory search rules (session-start) ─────
        "section_search_rules": "== Mandatory Rule: Search Lesson Library Before Answering ==",
        "search_rule_instruction": (
            "When answering any substantive question involving the topics below, "
            "you **must** first use memory_search to search for relevant lessons. "
            "Answering without searching = unqualified."
        ),
        "search_rule_topics": (
            "Trigger topics (search if even tangentially related):\n"
            "- Product design, PRD, feature planning, information architecture\n"
            "- Growth strategy, acquisition, SEO, KOL\n"
            "- Competitive analysis, market research, product positioning\n"
            "- Agent design, AI products, Skill systems\n"
            "- Writing methods, document structure\n"
            "- Any scenario requiring decisions, proposals, or recommendations"
        ),
        "search_rule_method": (
            "Search method: Extract 2-4 word core topic keywords from the user's question, "
            "call memory_search. If results are poor, try synonyms and search again."
        ),
        "search_rule_exempt": (
            "Exempt (no search needed): Pure code execution, file operations, git operations, "
            "simple confirmations (yes/no)."
        ),

        # ── Session summary template (on-stop) ─────────
        "session_summary_template": (
            "\n\n---session-summary---\n"
            "Domain: \n"
            "Task: \n"
            "Decisions: \n"
            "TODOs: \n"
            "---end-summary---"
        ),
        "summary_degraded_title": "# Session Summary (Degraded) — {datetime}",

        # Transcript analysis summaries
        "correction_summary": "User correction: {content}",
        "framework_summary": "Methodology/framework: {title}",
        "framework_evidence": "{title} (containing {count} points)",
        "decision_summary": "Decision rationale: {content}",
        "retry_summary": "User requested redo {count} times, possible misunderstanding or wrong direction",
        "retry_evidence": "Retries occurred at turns {turns}",
        "lesson_summary": "Lesson statement: {content}",
    },

    "zh": {
        "layer0_marker": "[知识系统已加载 — Layer 0 核心身份]",
        "layer0_hint": "[提示：以上为 Layer 0 自动注入。请根据用户第一条消息判断领域，执行 Layer 1 加载。]",

        # Section headers
        "section_pending": "== 待处理经验（最优先 — 自动执行）==",
        "section_profile": "== 用户档案 ==",
        "section_style": "== 回复风格规范（每次回复必须遵守）==",
        "section_lessons": "== 通用经验 ==",
        "section_preferences": "== 用户偏好 ==",
        "section_domains": "== 领域知识概要 ==",
        "section_active_work": "== 工作续接 ==",
        "section_last_session": "== 上次会话 ==",
        "section_new_content": "== 新增内容 ==",
        "section_warnings": "== 系统警告 ==",

        # Profile placeholders
        "profile_not_created": "用户档案尚未创建（请创建 _me/profile.md）",
        "profile_not_filled": "用户档案已创建但尚未填写",
        "profile_empty": "用户档案已创建但内容为空",

        # Style placeholders
        "style_not_defined": "写作风格尚未定义",
        "style_not_filled": "写作风格文件已创建但尚未填充，请在产出内容后帮我建立",

        # Lessons placeholders
        "lessons_not_created": "经验总库尚未创建",
        "lessons_empty": "经验总库已创建但尚无有效条目",
        "lessons_summary": "经验总库：{total} 条有效经验（{categories}）。必须通过 memory_search 搜索后使用，不得凭记忆引用。",

        # Preferences placeholders
        "preferences_not_created": "偏好文件尚未创建",
        "preferences_not_filled": "偏好文件已创建但尚未填充",

        # Domain index
        "index_read_error": "索引文件读取失败",
        "index_not_created": "尚未创建知识索引",
        "articles_indexed": "{count} 篇参考资料已索引",
        "no_articles": "暂无参考资料",
        "no_experience_summary": "无经验摘要",

        # Active work
        "active_work_header": "⚡ 上次工作续接（会话异常退出）：",
        "active_work_task": "  任务：{task_summary}",
        "active_work_rounds": "  已进行 {message_count} 轮对话",
        "active_work_last": "  最后活动：{updated_at}",
        "active_work_candidates": "  检测到 {n} 条疑似经验，待会话结束时处理",

        # Pending learnings
        "pending_header": "⚡ [自动经验处理 — 最优先] 有 {count} 条待处理经验。",
        "pending_instruction": "你必须在回复用户第一条消息前，先完成以下动作（直接做，不要询问用户是否确认）：",
        "pending_evidence": "     证据：{evidence}",
        "pending_process_title": "处理流程：",
        "pending_step1": "1. 逐条审阅 → 有价值的写入对应文件（通用→_me/lessons.md，领域→对应 CLAUDE.md）",
        "pending_step2": "2. 无价值的跳过",
        "pending_step3": "3. 更新 .claude/memory/pending-learnings.json 每条的 status 为 confirmed/rejected",
        "pending_step4": "4. 简要告知用户处理结果（一句话）",
        "source_pattern_match": "模式匹配",
        "source_transcript": "会话分析",

        # New content
        "new_content_header": "新增/修改内容（上次会话后，共 {count} 个文件）：",
        "new_content_more": "  - ...还有 {count} 个文件",
        "new_content_suggestion": "建议：新增参考资料需要更新对应领域的 content-index.md",
        "no_new_content": "上次会话后无新增内容。",

        # Last session
        "last_session_header": "📌 上次会话上下文（{session_name}）：",
        "last_session_domain": "  领域：{domain}",
        "last_session_decisions": "  决策：{decisions}",
        "last_session_next": "  待办：{next_steps}",
        "last_session_ignore": "  （如果本次是全新任务，可忽略以上上下文）",

        # Warnings
        "index_sync_warning": "⚠️ 索引同步有错误（详见 .claude/memory/index-sync.log）：",
        "closing_gaps_warning": "⚠️ 上次会话收尾不完整：",

        # Truncation
        "truncation_marker": "\n\n[... 内容已截断。使用 memory_search 搜索详细内容。 ...]\n\n",

        # ── Heartbeat review (on-stop) ───────────────────
        "heartbeat_title": "[心跳经验回顾 — 第 {round} 轮]",
        "heartbeat_escalated_title": "[心跳经验回顾 — 第 {round} 轮 ⚠️ 升级提醒]",
        "heartbeat_escalated_body": "已连续多个周期未执行经验回顾。**在回复用户之前，必须先执行以下回顾**：\n\n",
        "heartbeat_standard_body": "在回复用户之前，先用 30 秒回顾本次对话至今的内容，检查以下 4 类信号：\n\n",
        "heartbeat_items": (
            "1. **认知更新**：有没有改变了之前认知/理解的发现？\n"
            "2. **纠正记录**：有没有纠正过方向、理解、方案？为什么错了？\n"
            "3. **方法沉淀**：有没有形成可复用的方法、框架、流程？\n"
            "4. **避坑指南**：有没有踩坑、走弯路、犯错？根因是什么？\n"
            "5. **档案新鲜度**：对话中有没有出现工作重心变化、新负责模块、产品阶段切换？\n"
        ),
        "heartbeat_execution": (
            "\n**执行要求**：\n"
            "- 如有第 1-4 项 → 立即写入对应文件（通用→_me/lessons.md，领域→对应 CLAUDE.md）\n"
            "- 如有第 5 项 → 立即更新 _me/profile.md 对应章节 + <!-- last_updated --> 日期\n"
            "- 写入后用 Edit 工具更新 current-work.json 中 `\"last_review_round\"` 为当前轮次\n"
            '- 在回复末尾用一句话告知用户："顺便沉淀了一条经验：xxx" 或 "档案已更新：xxx"\n'
            "- 如无 → 仅更新 current-work.json 中 `\"last_review_round\"`，无需告知用户"
        ),

        # Protocol 3 / completion
        "protocol3_warning": "[收尾预警] 会话已进行 {threshold} 轮。请在合适时机执行收尾（经验/资料/索引/风格/偏好检查）。",
        "completion_signal": "[任务完成] 请执行收尾检查（协议 3）。",
        "completion_review": (
            "\n\n同时执行一次完整经验回顾：\n"
            "1. **认知更新**：有没有改变了之前认知/理解的发现？\n"
            "2. **纠正记录**：有没有纠正过方向、理解、方案？为什么错了？\n"
            "3. **方法沉淀**：有没有形成可复用的方法、框架、流程？\n"
            "4. **避坑指南**：有没有踩坑、走弯路、犯错？根因是什么？\n"
            "5. **档案新鲜度**：对话中有没有出现工作重心变化、新负责模块、产品阶段切换？\n"
            "→ 如有经验 → 写入文件并更新 current-work.json 的 last_review_round\n"
            "→ 如有档案变化 → 更新 _me/profile.md 对应章节"
        ),

        # ── Session end ──────────────────────────────────
        "summary_title": "# 会话摘要 — {datetime}",
        "summary_date": "- **日期**: {date}",
        "summary_turns": "- **消息轮数**: {turns}",
        "summary_reason": "- **结束原因**: {reason}",
        "summary_domain": "- **领域**: {domain}",
        "summary_user_requests": "## 用户需求",
        "summary_decisions": "## 关键决策",
        "summary_no_decisions": "- （无显著决策）",
        "summary_outputs": "## 关键产出",
        "summary_no_outputs": "- （无可提取的产出摘要）",
        "summary_files": "## 修改文件",
        "summary_no_files": "- （无文件变更记录）",
        "summary_next_steps": "## 下一步/待办",
        "summary_no_next": "- （无明确待办）",
        "summary_learnings": "## 疑似经验",
        "summary_pattern_match": "### 模式匹配",
        "summary_no_patterns": "- 本次无模式匹配信号",
        "summary_transcript": "### 会话结构分析",
        "summary_no_transcript": "- 本次无显著会话结构信号",
        "summary_checklist": "## 收尾检查清单",
        "summary_check_lessons": "- {icon} 经验捕获（{count} 条信号）",
        "summary_check_files": "- {icon} 文件变更记录",
        "summary_check_closing": "- ⚪ 收尾协议执行",
        "closing_no_lessons": "未检测到经验沉淀动作",
        "closing_no_summary": "未检测到收尾总结",
        "learning_source": "会话自动提取 {date}",

        # Domain detection
        "domain_general": "通用",
        "domain_prd": "产品/PRD",
        "domain_growth": "增长",
        "domain_content": "内容",

        # ── User prompt (format drift) ───────────────────
        "format_reminder_prefix": "[格式提醒] ",
        "style_reminder_prefix": "[风格提醒] 禁止：",
        "style_reminder_suffix": "。直给、因果驱动、判断先行。",
        "relevant_lessons_header": "[相关经验提醒]",
        "rating_warning": "[注意] 用户刚才给了 {score} 分（{raw_match}），请反思上一次回复的问题，调整后续输出质量。",
        "frustration_warning": "[注意] 用户表达了不满（\"{raw_match}\"），请反思上一次回复的问题，确保理解用户真正的需求后再回复。",

        # ── Mandatory search rules (session-start) ─────
        "section_search_rules": "== 强制规则：回答前搜索经验库 ==",
        "search_rule_instruction": (
            "在回答任何涉及以下主题的实质性问题时，你**必须**先用 memory_search 搜索相关经验。"
            "不搜索就回答 = 不合格。"
        ),
        "search_rule_topics": (
            "触发主题（只要沾边就搜）：\n"
            "- 产品设计、PRD、功能规划、信息架构\n"
            "- 增长策略、获客、SEO、KOL\n"
            "- 竞品分析、市场调研、产品定位\n"
            "- Agent 设计、AI 产品、Skill 体系\n"
            "- 写作方法、文档结构\n"
            "- 任何需要做决策、出方案、给建议的场景"
        ),
        "search_rule_method": (
            "搜索方法：从用户问题中提取 2-4 字核心主题词，调用 memory_search。"
            "结果不理想则换同义词再搜一次。"
        ),
        "search_rule_exempt": (
            "豁免（不需要搜索）：纯代码执行、文件操作、git 操作、简单确认（是/否）。"
        ),

        # ── Session summary template (on-stop) ─────────
        "session_summary_template": (
            "\n\n---session-summary---\n"
            "Domain: \n"
            "Task: \n"
            "Decisions: \n"
            "TODOs: \n"
            "---end-summary---"
        ),
        "summary_degraded_title": "# 会话摘要（降级）— {datetime}",

        # Transcript analysis summaries
        "correction_summary": "用户纠正：{content}",
        "framework_summary": "方法论/框架：{title}",
        "framework_evidence": "{title}（含 {count} 个要点）",
        "decision_summary": "决策原因：{content}",
        "retry_summary": "用户要求重做 {count} 次，可能存在理解偏差或方向错误",
        "retry_evidence": "重试出现在第 {turns} 轮",
        "lesson_summary": "经验声明：{content}",
    },
}


def msg(key: str, lang: str = "en", **kwargs) -> str:
    """Get a localized message string.

    Args:
        key: Message key (e.g., "layer0_marker", "heartbeat_title")
        lang: Language code ("en" or "zh"). Defaults to "en".
        **kwargs: Format arguments for the message template.

    Returns:
        Formatted message string. Falls back to English if key not found in target language.
    """
    lang_dict = MESSAGES.get(lang, MESSAGES["en"])
    template = lang_dict.get(key)
    if template is None:
        # Fallback to English
        template = MESSAGES["en"].get(key, f"[missing: {key}]")
    if kwargs:
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError):
            return template
    return template
