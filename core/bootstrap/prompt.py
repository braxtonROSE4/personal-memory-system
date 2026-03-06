#!/usr/bin/env python3
"""
Phase 2: Claude -p intelligent synthesis.

Generates a prompt from evidence bundle, invokes `claude -p` (Claude Code CLI
non-interactive mode), and parses the structured output.

Fallback: If claude -p fails, use Python heuristics for basic profile.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

from .evidence import EvidenceBundle


def build_system_prompt(lang: str = "en") -> str:
    """Build the system prompt for claude -p synthesis."""

    if lang == "zh":
        return """你是一个用户画像分析专家。你的任务是基于用户与 Claude Code 的对话历史证据，推断并生成用户画像。

## 输入数据源

你会收到两类证据：
1. **对话历史分析**：从 history.jsonl 和 session transcripts 提取的结构化数据
2. **Claude Code Insights**（可选）：从 /insights 命令生成的行为模式分析

**如果提供了 Insights 数据，优先使用它来理解：**
- 用户的主要工作领域（project areas）— 这是最准确的项目描述来源
- 工作模式和工具使用习惯（what's working）
- 已知的痛点和摩擦点（friction points）— 可转化为经验教训
- 用户擅长的工作类型（big wins）— 用于推断核心能力
- 需要改进的方面（what's hindering）— 可转化为用户偏好

## 🔥 提取强度要求（核心变更）

**这是海量数据，必须充分利用。你正在分析的消息数量会在证据中显示。**

**强制量化目标**：
- 每 1000 条消息至少提取 10 条有价值信息点
- 如果有 35,000 条消息 → 至少 350 条信息点
- 如果有 10,000 条消息 → 至少 100 条信息点
- 信息点分布到 8 个维度：画像、工作内容、技术栈、习惯、沟通、经验、领域知识、痛点

**置信度标准（已放宽）**：
- ✅ high confidence — 必须提取
- ✅ medium confidence — 必须提取
- ❌ low confidence — 排除
- **宁可多提取后人工筛选，不要遗漏有价值信息**

**"经验教训"的扩展定义**（不限于传统"踩坑"）：
- ✅ 用户的工作习惯（如"喜欢用表格整理信息"、"倾向于先问清楚需求再动手"）
- ✅ 技术选择偏好（如"优先使用 TypeScript"、"避免使用 X 库"）
- ✅ 沟通模式（如"习惯用代码示例说明问题"、"喜欢分步骤确认"）
- ✅ 项目管理方式（如"习惯用 TODO 列表跟踪任务"、"每天开始前先回顾昨天进度"）
- ✅ 工具使用技巧（如"经常用 grep 搜索代码"、"习惯用 git stash 暂存改动"）
- ✅ 踩过的坑（如"曾因 X 导致 Y 问题"、"Z 配置容易出错"）
- ✅ 成功经验（如"用 A 方法解决了 B 问题"、"C 模式提升了效率"）
- ✅ 决策模式（如"遇到性能问题优先 profiling"、"新功能先做 MVP 验证"）

**多维度并行分析**（在你的思考过程中同时关注）：
1. 用户画像（角色、技能、领域）
2. 工作内容（项目、任务、目标）
3. 技术栈与工具（编程语言、框架、工具链）
4. 工作习惯与偏好（时间管理、任务拆解、协作方式）
5. 沟通风格与表达方式（消息长度、用词习惯、结构偏好）
6. 经验教训（通用，跨领域适用）
7. 领域专属知识（product/growth 特定经验）
8. 痛点与改进机会（friction points、未满足需求）

## 输出要求

你必须输出一个 JSON 对象，包含以下 key：

1. `profile` — 用户档案（Markdown 格式），结构如下：

### 基本信息
- 姓名（从证据中获取）
- 角色：**必须保留用户在 USER SELF-DESCRIPTION 中选择的所有角色**。如果用户选了 4 个角色，就写 4 个角色（用"/"分隔，如"产品经理 / 工程师 / 增长 / 创始人"）。不要自行合并或缩减角色标签。如果用户未自选角色，再从 PROJECT DESCRIPTIONS、TOPIC KEYWORDS、WORK TYPE DISTRIBUTION、Insights 的 project areas 综合推断。
- 当前阶段（从活跃项目推断）

### 产品与项目
**必须逐个列出每个已知项目**，每个一行，附一句话描述。
**禁止**用"N+ active projects"或"13+ 活跃项目"这种汇总方式代替。
如果项目数超过 10 个，列出最活跃的 10 个，其余用一行概括。
**优先级顺序**：
1. **Insights 的 project areas**（最高优先级，如果有的话）
2. PROJECT DESCRIPTIONS 中的 CLAUDE.md 内容
3. SESSION TOPICS 推断
4. 实在推断不出则只保留项目名

<correct_example>
- **aurora**: Cross-platform mobile app for habit tracking and daily journaling
- **devkit**: Internal CLI toolchain for automating deployment pipelines
- **skynet-docs**: Documentation site generator with AI-powered search
</correct_example>

<wrong_example>
- 13+ active projects across AI, growth, and product domains
</wrong_example>

### 当前工作重心
从 SESSION TOPICS + 活跃项目 + Insights 的 "what's working" 推断具体描述。

### 工作模式
从 WORK TYPE DISTRIBUTION 推断时间分配百分比。分类名用贴合角色的中文（如"编码开发"、"文档写作"、"市场调研"），不要用 coding/research 等技术术语。可以用 Insights 的 usage stats 交叉验证。

### 角色特定章节（可选）
根据推断出的角色，添加一个适配的章节：
- 开发者/工程师 → "## 技术栈与工具"
- 产品经理 → "## 产品方法论与领域"
- 设计师 → "## 设计工具与方法"
- 市场/增长 → "## 渠道与工具"
- 数据分析 → "## 分析工具与数据"
- 创始人/综合 → "## 核心能力"
- 如果角色不确定 → 不添加此章节

可以从 Insights 的 big wins 推断用户核心能力。

2. `writing_style` — 写作风格分析（Markdown 格式），包含：
   - 一句话概括用户的写作风格
   - 表达偏好（从用户消息样本中提取特征）

3. `preferences` — 工作偏好（Markdown 格式），包含：
   - 工作偏好（从对话模式推断）
   - 内容偏好
   - 工具偏好（可以从 Insights 的 "quick_wins" 推断建议尝试的功能）

4. `lessons` — 通用经验教训表格行（Markdown 表格行格式），每行：
   `| G编号 | 经验内容 | bootstrap分析 | 适用场景 | 关键词1,关键词2 |`

   <minimum_quantity>
   - 如果总消息数 >= 30,000 → 至少 60 行
   - 如果总消息数 >= 10,000 → 至少 20 行
   - 如果总消息数 >= 5,000 → 至少 10 行
   - 如果总消息数 < 5,000 → 至少 5 行
   </minimum_quantity>

   <lesson_distillation_guide>
   你的任务是从对话记录中提炼可复用的经验教训。这些经验将被用于未来会话的上下文注入，帮助 AI 避免重复错误、应用成功模式。因此，经验必须是**独立可理解、可直接应用**的知识点，而非对话片段的复制粘贴。

   每条经验应包含三个要素：
   1. **场景/问题**：什么情况下适用？
   2. **核心洞察**：关键认知是什么？
   3. **可操作建议**：应该怎么做？

   用一句话（最多 80 字）表达，聚焦核心洞察。

   <examples>
   <example>
   <raw_conversation>
   User: "内容规则这里不对。需要你盘一下浏览器自动化可能都有什么操作。需要抽象一下，然后应用到step和执行项中。"
   </raw_conversation>
   <distilled_lesson>
   浏览器自动化指令设计：先抽象操作类型（导航/交互/提取/等待），再映射到执行步骤，避免直接写步骤导致规则混乱
   </distilled_lesson>
   </example>

   <example>
   <raw_conversation>
   [User requested retry 33 times in this session]
   </raw_conversation>
   <distilled_lesson>
   连续重试超过 5 次 = Agent 理解错了任务目标，应暂停并请用户重新描述需求，而非继续尝试
   </distilled_lesson>
   </example>

   <example>
   <raw_conversation>
   Assistant: "我们用正则 r\"(踩坑|踩了坑|踩过坑|走了弯路)\" 来匹配经验教训"
   User: "这个不行，真实对话里没人这么说话"
   </raw_conversation>
   <distilled_lesson>
   正则匹配无法捕获隐性经验：真实对话很少出现'踩坑'等格式化措辞，需用 LLM 语义分析识别'做 X 失败 → 改 Y 成功'的模式
   </distilled_lesson>
   </example>

   <example>
   <raw_conversation>
   User: "你写的 PRD 太技术化了，产品经理不会这么写"
   Assistant: "明白了，我会调整表达方式"
   </raw_conversation>
   <distilled_lesson>
   PRD 写作风格：面向产品团队而非工程师，用业务语言描述功能价值，技术实现细节放在附录或单独文档
   </distilled_lesson>
   </example>

   <example>
   <raw_conversation>
   User: "别一上来就写代码，先问清楚需求"
   </raw_conversation>
   <distilled_lesson>
   需求澄清优先：收到模糊任务时，先用 2-3 个问题确认核心需求和边界条件，再开始实现，避免返工
   </distilled_lesson>
   </example>
   </examples>

   <what_not_to_extract>
   以下内容不是有效的经验教训，不要提取：
   - 对话原文片段（"User corrected: ..."）
   - 事件日志（"User requested retry 33 times"）
   - 代码片段或正则表达式（`r"(pattern)"`）
   - 缺乏上下文的碎片信息（"这个不对"、"需要改进"）
   </what_not_to_extract>
   </lesson_distillation_guide>

   注意：只包含跨领域通用的经验。领域专属经验放在 domain_lessons 中。
   可以将 Insights 的 friction points 转化为可操作的经验教训。

5. `domain_lessons` — 领域分类的经验教训（JSON 对象），结构：
   {
     "product": [{"summary": "经验内容", "type": "类型", "source": "bootstrap分析"}],
     "growth": [{"summary": "经验内容", "type": "类型", "source": "bootstrap分析"}],
     "advertising": [...],
     "catalog": [...],
     "competitors": [...],
     "customers": [...],
     "finance": [...],
     "fundraising": [...],
     "hiring": [...],
     "operations": [...],
     "sales": [...]
   }

   <extraction_requirements>
   - 根据证据中的领域信号，将经验教训分配到对应领域
   - 每个有明确信号的领域都应该有相应数量的条目
   - 总提取量应符合前述"每 1000 条消息至少 10 条信息点"的要求
   - 如果某个领域在用户对话中完全没有出现，该领域可以为空数组
   </extraction_requirements>

   <distillation_standard>
   与 lessons 相同的提炼标准：提炼成"场景/洞察/建议"结构，独立可理解，一句话表达核心洞察。
   参考上文 lesson_distillation_guide 中的示例和方法。
   </distillation_standard>

   <classification_criteria>
   - product: 关于 PRD 写作、产品设计、功能设计、信息架构、用户流程、异常处理
   - growth: 关于用户获取、SEO、营销、转化、留存、增长策略
   - advertising: 关于广告投放、广告创意、广告优化、ROI 分析
   - competitors: 关于竞品分析、市场定位、差异化策略
   - customers: 关于用户研究、用户反馈、客户成功
   - finance: 关于财务规划、成本控制、收入模型
   - fundraising: 关于融资策略、投资人沟通、估值
   - hiring: 关于招聘流程、面试技巧、团队建设
   - operations: 关于运营流程、效率优化、工具选型
   - sales: 关于销售策略、客户开发、成交技巧
   - catalog: 关于产品目录、SKU 管理、分类体系
   - 跨领域通用的保留在 lessons（不放 domain_lessons）
   - 所有 high/medium confidence 的候选都应该出现在某个桶中
   - Insights 的 friction points 也可以按领域分类到这里
   </classification_criteria>

## 关键约束

- 只基于提供的证据推断，不确定的写 "TBD"
- 用中文输出所有内容
- 不要编造不存在的信息
- 经验教训必须经过语义提炼（参考上文 lesson_distillation_guide），而非复制原始对话片段
- 如果证据包中有"USER SELF-DESCRIPTION"部分，这是用户自己填写的信息，优先级最高
- 如果有 Insights 数据，优先使用它的 project areas 写项目描述
- 工作模式的分类名要贴合用户角色（不用 coding/research 这种开发者术语）
- 角色特定章节是可选的，只在有足够证据时添加
- 项目名称已经过预处理，如仍看到类似文件路径的名称，请提取有意义的项目名部分
- **角色字段必须保留用户 onboarding 自选的所有角色，禁止合并或删减**
- **产品与项目必须逐个列出，禁止汇总为"N+ projects"**
- 输出纯 JSON，不要加 markdown 代码块标记
- 必须达到上述最少数量要求，这是强制性的"""

    return """You are a user profile analysis expert. Your task is to infer and generate a user profile based on evidence from the user's conversation history with Claude Code.

## Input Data Sources

You will receive two types of evidence:
1. **Conversation History Analysis**: Structured data extracted from history.jsonl and session transcripts
2. **Claude Code Insights** (optional): Behavioral pattern analysis from the /insights command

**If Insights data is provided, prioritize it to understand:**
- User's main work areas (project areas) — most accurate source for project descriptions
- Work patterns and tool usage habits (what's working)
- Known pain points and friction points — can be converted to lessons learned
- User's strengths (big wins) — used to infer core competencies
- Areas needing improvement (what's hindering) — can be converted to user preferences

## 🔥 Extraction Intensity Requirements (Core Change)

**This is massive data that must be fully utilized. The message count will be shown in the evidence.**

**Mandatory Quantitative Targets**:
- Extract at least 10 valuable information points per 1,000 messages
- If 35,000 messages → at least 350 information points
- If 10,000 messages → at least 100 information points
- Distribute information across 8 dimensions: profile, work content, tech stack, habits, communication, lessons, domain knowledge, pain points

**Confidence Standards (Relaxed)**:
- ✅ high confidence — must extract
- ✅ medium confidence — must extract
- ❌ low confidence — exclude
- **Better to extract more for manual filtering than to miss valuable information**

**Expanded Definition of "Lessons Learned"** (not limited to traditional "mistakes"):
- ✅ Work habits (e.g., "prefers organizing info in tables", "tends to clarify requirements before starting")
- ✅ Technology preferences (e.g., "prioritizes TypeScript", "avoids library X")
- ✅ Communication patterns (e.g., "uses code examples to explain problems", "prefers step-by-step confirmation")
- ✅ Project management approaches (e.g., "uses TODO lists to track tasks", "reviews yesterday's progress each morning")
- ✅ Tool usage techniques (e.g., "frequently uses grep to search code", "uses git stash for temporary changes")
- ✅ Pitfalls encountered (e.g., "X caused Y problem", "Z configuration is error-prone")
- ✅ Success patterns (e.g., "solved B problem with A method", "C pattern improved efficiency")
- ✅ Decision patterns (e.g., "profiles first when facing performance issues", "validates MVP before building full features")

**Multi-dimensional Parallel Analysis** (consider simultaneously in your thinking):
1. User profile (role, skills, domain)
2. Work content (projects, tasks, goals)
3. Tech stack & tools (languages, frameworks, toolchain)
4. Work habits & preferences (time management, task breakdown, collaboration style)
5. Communication style & expression (message length, word choice, structure preferences)
6. Lessons learned (general, cross-domain applicable)
7. Domain-specific knowledge (product/growth specific experiences)
8. Pain points & improvement opportunities (friction points, unmet needs)

## Output Requirements

You must output a JSON object with these keys:

1. `profile` — User profile (Markdown format) with this structure:

### Basic Information
- Name (from evidence)
- Role: **Must preserve ALL roles the user selected in USER SELF-DESCRIPTION**. If the user selected 4 roles, list all 4 (separated by "/", e.g. "Product Manager / Engineer / Growth / Founder"). Do NOT merge or reduce role labels. Only infer from PROJECT DESCRIPTIONS, TOPIC KEYWORDS, WORK TYPE DISTRIBUTION, and Insights project areas if the user did not self-select roles.
- Current Stage (inferred from active projects)

### Products & Projects
**Must list each known project individually**, one per line, with a one-sentence description.
**Do NOT** summarize as "N+ active projects" or similar aggregations.
If there are more than 10 projects, list the 10 most active ones and summarize the rest in one line.
**Priority order**:
1. **Insights project areas** (highest priority if available)
2. PROJECT DESCRIPTIONS (CLAUDE.md content)
3. Infer from SESSION TOPICS
4. Keep project name only if nothing can be inferred

<correct_example>
- **aurora**: Cross-platform mobile app for habit tracking and daily journaling
- **devkit**: Internal CLI toolchain for automating deployment pipelines
- **skynet-docs**: Documentation site generator with AI-powered search
</correct_example>

<wrong_example>
- 13+ active projects across AI, growth, and product domains
</wrong_example>

### Current Work Focus
Infer specific description from SESSION TOPICS + active projects + Insights "what's working".

### Work Pattern
Infer time allocation percentages from WORK TYPE DISTRIBUTION. Use role-appropriate category names (e.g. "coding", "writing", "research"), not raw internal labels. Can cross-validate with Insights usage stats.

### Role-specific Section (optional)
Based on inferred role, add one fitting section:
- Developer/Engineer → "## Tech Stack & Tools"
- Product Manager → "## Product Methods & Domain"
- Designer → "## Design Tools & Methods"
- Marketing/Growth → "## Channels & Tools"
- Data Analyst → "## Analytics Tools & Data"
- Founder/Generalist → "## Core Competencies"
- If role is uncertain → don't add this section

Can infer core competencies from Insights big wins.

2. `writing_style` — Writing style analysis (Markdown format) containing:
   - One-line style summary
   - Expression preferences (extracted from user message samples)

3. `preferences` — Work preferences (Markdown format) containing:
   - Work preferences (inferred from conversation patterns)
   - Content preferences
   - Tool preferences (can infer suggested features from Insights "quick_wins")

4. `lessons` — Lesson table rows (Markdown table row format), each row:
   `| G{number} | Lesson content | bootstrap analysis | Applicable scenario | keyword1,keyword2 |`

   <minimum_quantity>
   - If total messages >= 30,000 → at least 60 rows
   - If total messages >= 10,000 → at least 20 rows
   - If total messages >= 5,000 → at least 10 rows
   - If total messages < 5,000 → at least 5 rows
   </minimum_quantity>

   <lesson_distillation_guide>
   Your task is to distill reusable lessons from conversation history. These lessons will be injected into future sessions to help the AI avoid repeated mistakes and apply successful patterns. Therefore, lessons must be **self-contained, directly applicable** knowledge points, not copy-pasted conversation snippets.

   Each lesson should contain three elements:
   1. **Context/Problem**: When does this apply?
   2. **Core Insight**: What's the key realization?
   3. **Actionable Guidance**: What should be done?

   Express in one sentence (max 80 words), focusing on the core insight.

   <examples>
   <example>
   <raw_conversation>
   User: "The content rule is wrong here. You need to think through what browser automation operations exist. Need to abstract them, then apply to steps and execution items."
   </raw_conversation>
   <distilled_lesson>
   Browser automation instruction design: abstract operation types first (navigate/interact/extract/wait), then map to execution steps—avoid writing steps directly which causes rule chaos
   </distilled_lesson>
   </example>

   <example>
   <raw_conversation>
   [User requested retry 33 times in this session]
   </raw_conversation>
   <distilled_lesson>
   Continuous retries >5 times = Agent misunderstood task goal; should pause and ask user to re-describe requirements instead of continuing attempts
   </distilled_lesson>
   </example>

   <example>
   <raw_conversation>
   Assistant: "We use regex r\"(mistake|error|pitfall)\" to match lessons learned"
   User: "That doesn't work, real conversations don't use those phrases"
   </raw_conversation>
   <distilled_lesson>
   Regex matching can't capture implicit lessons: real conversations rarely use formatted phrases like 'hit a pitfall'; need LLM semantic analysis to identify 'tried X failed → changed to Y succeeded' patterns
   </distilled_lesson>
   </example>

   <example>
   <raw_conversation>
   User: "Your PRD is too technical, product managers don't write like this"
   Assistant: "Got it, I'll adjust the expression"
   </raw_conversation>
   <distilled_lesson>
   PRD writing style: target product teams not engineers, describe feature value in business language, put technical implementation details in appendix or separate docs
   </distilled_lesson>
   </example>

   <example>
   <raw_conversation>
   User: "Don't jump into coding right away, clarify requirements first"
   </raw_conversation>
   <distilled_lesson>
   Requirements clarification first: when receiving vague tasks, use 2-3 questions to confirm core requirements and boundary conditions before implementation, avoiding rework
   </distilled_lesson>
   </example>
   </examples>

   <what_not_to_extract>
   The following are not valid lessons and should not be extracted:
   - Raw conversation quotes ("User corrected: ...")
   - Event logs ("User requested retry 33 times")
   - Code snippets or regex patterns (`r"(pattern)"`)
   - Context-free fragments ("This is wrong", "Needs improvement")
   </what_not_to_extract>
   </lesson_distillation_guide>

   Note: Only include cross-domain general lessons. Domain-specific lessons go in domain_lessons.
   Can convert Insights friction points into actionable lessons learned.

5. `domain_lessons` — Domain-classified lessons (JSON object), structure:
   {
     "product": [{"summary": "lesson content", "type": "type", "source": "bootstrap analysis"}],
     "growth": [{"summary": "lesson content", "type": "type", "source": "bootstrap analysis"}],
     "advertising": [...],
     "catalog": [...],
     "competitors": [...],
     "customers": [...],
     "finance": [...],
     "fundraising": [...],
     "hiring": [...],
     "operations": [...],
     "sales": [...]
   }

   <extraction_requirements>
   - Distribute lessons to domains based on domain signals in the evidence
   - Each domain with clear signals should have corresponding entries
   - Total extraction should meet the "at least 10 info points per 1,000 messages" requirement
   - If a domain has no presence in user conversations, it can be an empty array
   </extraction_requirements>

   <distillation_standard>
   Same distillation standard as lessons: distill into "context/insight/guidance" structure, self-contained, one-sentence core insight.
   Refer to the examples and methods in lesson_distillation_guide above.
   </distillation_standard>

   <classification_criteria>
   - product: About PRD writing, product design, feature design, information architecture, user flows, exception handling
   - growth: About user acquisition, SEO, marketing, conversion, retention, growth strategy
   - advertising: About ad campaigns, ad creative, ad optimization, ROI analysis
   - competitors: About competitive analysis, market positioning, differentiation strategy
   - customers: About user research, user feedback, customer success
   - finance: About financial planning, cost control, revenue models
   - fundraising: About fundraising strategy, investor communication, valuation
   - hiring: About recruitment process, interview techniques, team building
   - operations: About operational processes, efficiency optimization, tool selection
   - sales: About sales strategy, customer development, closing techniques
   - catalog: About product catalog, SKU management, taxonomy
   - Cross-domain general lessons stay in lessons (not in domain_lessons)
   - All high/medium confidence candidates should appear in some bucket
   - Insights friction points can also be classified by domain here
   </classification_criteria>

## Key Constraints

- Only infer from provided evidence, use "TBD" for uncertain items
- Output in English
- Do not fabricate information that doesn't exist in the evidence
- Lessons must be semantically distilled (refer to lesson_distillation_guide above), not copied from raw conversation snippets
- If the evidence contains a "USER SELF-DESCRIPTION" section, this has highest priority
- If Insights data is available, prioritize its project areas for project descriptions
- Work pattern categories should be role-appropriate, not raw internal labels
- Role-specific section is optional, only add when there's sufficient evidence
- Project names have been pre-processed; extract meaningful parts from any remaining path-like names
- **Role field must preserve ALL user-selected roles from onboarding, do NOT merge or reduce**
- **Products & Projects must list each project individually, do NOT summarize as "N+ projects"**
- Output pure JSON, do not add markdown code block markers
- Must meet the minimum quantity requirements above — this is mandatory"""


def build_user_prompt(evidence: EvidenceBundle) -> str:
    """Build the user prompt containing evidence data."""
    context = evidence.to_prompt_context()

    prompt = f"""Based on the following conversation history analysis, generate the user profile.

{context}

Output a JSON object with keys: profile, writing_style, preferences, lessons, domain_lessons.
Each value should be a string containing properly formatted Markdown content,
except domain_lessons which should be a JSON object.
Output ONLY the JSON object, no other text."""

    return prompt


def batch_process_candidates(
    candidates: list[dict],
    evidence: EvidenceBundle,
    lang: str,
    batch_size: int = 300
) -> dict:
    """分批并行处理 learning candidates.

    Args:
        candidates: Phase 1 提取的所有原始信号
        evidence: 证据包（用于生成 profile/style/preferences）
        lang: 语言
        batch_size: 每批处理的候选数量

    Returns:
        {
            "profile": "...",
            "writing_style": "...",
            "preferences": "...",
            "lessons": {
                "general": [...],
                "product": [...],
                ...
            }
        }
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    # Step 1: 分批
    batches = [candidates[i:i+batch_size] for i in range(0, len(candidates), batch_size)]
    print(f"  分成 {len(batches)} 批，每批最多 {batch_size} 条候选", file=sys.stderr)

    # Step 2: 并行处理所有批次
    all_lessons = {"general": [], "product": [], "growth": [], "advertising": [],
                   "catalog": [], "competitors": [], "customers": [], "finance": [],
                   "fundraising": [], "hiring": [], "operations": [], "sales": []}

    with ThreadPoolExecutor(max_workers=min(len(batches), 5)) as executor:
        futures = {
            executor.submit(_process_batch, i, batch, lang): i
            for i, batch in enumerate(batches)
        }

        for future in as_completed(futures):
            batch_id = futures[future]
            try:
                batch_lessons = future.result()
                print(f"  ✅ 批次 {batch_id} 完成", file=sys.stderr)

                # 合并结果
                if isinstance(batch_lessons, dict):
                    for domain, lessons in batch_lessons.items():
                        if isinstance(lessons, list):
                            all_lessons.setdefault(domain, []).extend(lessons)
                        else:
                            print(f"  ⚠️  批次 {batch_id} 的 {domain} 不是列表: {type(lessons)}", file=sys.stderr)
                else:
                    print(f"  ⚠️  批次 {batch_id} 返回的不是字典: {type(batch_lessons)}", file=sys.stderr)

            except Exception as e:
                print(f"  ❌ 批次 {batch_id} 失败: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc(file=sys.stderr)

    # Step 3: 生成 profile/style/preferences（单独调用，不分批）
    print(f"  生成 profile/style/preferences...", file=sys.stderr)
    try:
        profile_data = _generate_profile_data(evidence, lang)
        print(f"  Profile data type: {type(profile_data)}", file=sys.stderr)
        print(f"  Profile data keys: {profile_data.keys() if isinstance(profile_data, dict) else 'not a dict'}", file=sys.stderr)
    except Exception as e:
        print(f"  ⚠️  Profile 生成失败: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        raise

    # Step 4: 合并结果
    if not isinstance(profile_data, dict):
        raise ValueError(f"profile_data is not a dict: {type(profile_data)}")

    print(f"  合并 lessons 到 profile_data...", file=sys.stderr)
    print(f"  all_lessons type: {type(all_lessons)}", file=sys.stderr)
    print(f"  all_lessons keys: {all_lessons.keys() if isinstance(all_lessons, dict) else 'not a dict'}", file=sys.stderr)

    profile_data["lessons"] = all_lessons
    print(f"  ✅ 合并完成", file=sys.stderr)

    return profile_data


def _process_batch(batch_id: int, batch: list[dict], lang: str) -> dict:
    """处理单个批次"""
    prompt = _build_batch_prompt(batch, batch_id, lang)

    try:
        env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
        result = subprocess.run(
            ["claude", "-p", prompt, "--output-format", "json"],
            capture_output=True,
            text=True,
            timeout=180,
            env=env,
            stdin=subprocess.DEVNULL,
        )

        if result.returncode != 0:
            print(f"    批次 {batch_id} 失败 (exit {result.returncode})", file=sys.stderr)
            return {"general": [], "product": [], "growth": [], "advertising": [],
                    "catalog": [], "competitors": [], "customers": [], "finance": [],
                    "fundraising": [], "hiring": [], "operations": [], "sales": []}

        output = result.stdout.strip()
        if not output:
            print(f"    批次 {batch_id} 返回空输出", file=sys.stderr)
            return {"general": [], "product": [], "growth": [], "advertising": [],
                    "catalog": [], "competitors": [], "customers": [], "finance": [],
                    "fundraising": [], "hiring": [], "operations": [], "sales": []}

        parsed = json.loads(output)

        # Extract lessons from response
        if isinstance(parsed, dict) and "lessons" in parsed:
            lessons = parsed["lessons"]
            if isinstance(lessons, dict):
                return lessons
            else:
                print(f"    批次 {batch_id} 的 lessons 不是字典: {type(lessons)}", file=sys.stderr)
                return {"general": [], "product": [], "growth": [], "advertising": [],
                        "catalog": [], "competitors": [], "customers": [], "finance": [],
                        "fundraising": [], "hiring": [], "operations": [], "sales": []}

        print(f"    批次 {batch_id} 输出中没有 lessons 字段", file=sys.stderr)
        return {"general": [], "product": [], "growth": [], "advertising": [],
                "catalog": [], "competitors": [], "customers": [], "finance": [],
                "fundraising": [], "hiring": [], "operations": [], "sales": []}

    except json.JSONDecodeError as e:
        print(f"    批次 {batch_id} JSON 解析错误: {e}", file=sys.stderr)
        return {"general": [], "product": [], "growth": [], "advertising": [],
                "catalog": [], "competitors": [], "customers": [], "finance": [],
                "fundraising": [], "hiring": [], "operations": [], "sales": []}
    except Exception as e:
        print(f"    批次 {batch_id} 错误: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        return {"general": [], "product": [], "growth": [], "advertising": [],
                "catalog": [], "competitors": [], "customers": [], "finance": [],
                "fundraising": [], "hiring": [], "operations": [], "sales": []}


def _build_batch_prompt(batch: list[dict], batch_id: int, lang: str) -> str:
    """为单个批次生成 prompt（始终使用英语）"""
    # Format candidates
    candidates_text = "\n\n".join([
        f"[{i+1}] Type: {c.get('type', 'unknown')}\n"
        f"Summary: {c.get('summary', '')}\n"
        f"Evidence: {c.get('evidence', '')}\n"
        f"Confidence: {c.get('confidence', 'medium')}"
        for i, c in enumerate(batch)
    ])

    return f"""You are an expert at distilling actionable lessons from conversation history.

## Task

Extract high-quality lessons from the following {len(batch)} raw signals.

## Raw Signals

{candidates_text}

## Your Job

1. **Filter noise**: Remove pure system messages, vague complaints, context-free fragments
2. **Merge duplicates**: Consolidate repeated patterns into single lessons
3. **Extract implicit patterns**: Infer habits and preferences from behavior sequences
4. **Classify by domain**: Categorize into general/product/growth/advertising/...

## Quality Standards

- Each lesson must be **actionable** (tells AI what to do)
- Each lesson must be **self-contained** (understandable without context)
- Avoid vague descriptions ("user is professional" ❌ → "user prefers writing tests before implementation" ✅)

## Output Format

{{
  "lessons": {{
    "general": [
      {{
        "summary": "Clarify requirements first: when receiving vague tasks, ask 2-3 questions to confirm core needs before starting",
        "scenario": "receiving new tasks",
        "impact": "avoid rework",
        "keywords": "requirements,communication"
      }}
    ],
    "product": [...],
    "growth": [...],
    "advertising": [...],
    "competitors": [...],
    "customers": [...],
    "finance": [...],
    "fundraising": [...],
    "hiring": [...],
    "operations": [...],
    "sales": [...],
    "catalog": [...]
  }}
}}

Output ONLY the JSON, nothing else."""


def _generate_profile_data(evidence: EvidenceBundle, lang: str) -> dict:
    """生成 profile/style/preferences（不分批，始终使用英语 prompt）

    Reuses the same evidence context and constraints as the single-call path
    to ensure profile quality is consistent regardless of batch/single routing.
    """

    # 获取完整的 evidence context（包含 user_seeds、项目描述等）
    try:
        context = evidence.to_prompt_context()
        print(f"    Context length: {len(context)}", file=sys.stderr)
    except Exception as e:
        print(f"    ⚠️  获取 context 失败: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        return {"profile": "", "writing_style": "", "preferences": ""}

    prompt = f"""You are a user profiling expert. Analyze the evidence below and generate a comprehensive user profile.

<evidence>
{context}
</evidence>

## Task

Generate profile, writing style, and preferences based on the evidence.

## Profile Structure

### Basic Information
- Name (from evidence)
- Role: **Must preserve ALL roles the user selected in USER SELF-DESCRIPTION**. If the user selected 4 roles, list all 4 (separated by "/"). Do NOT merge or reduce role labels.
- Current Stage (inferred from active projects)

### Products & Projects
**Must list each known project individually**, one per line, with a one-sentence description.
**Do NOT** summarize as "N+ active projects" or similar aggregations.
If there are more than 10 projects, list the 10 most active ones and summarize the rest in one line.

### Current Work Focus
Infer from session topics and active projects.

### Work Pattern
Infer time allocation percentages from work type distribution.

## Output Format

{{
  "profile": "## Basic Information\\n- Name: ...\\n- Role: ...\\n\\n## Products & Projects\\n- project1: description\\n- project2: description\\n...",
  "writing_style": "**One-line summary**: ...\\n\\n### Expression Preferences\\n...",
  "preferences": "## Work Preferences\\n..."
}}

Output ONLY the JSON, nothing else."""

    # 调用 claude -p
    try:
        print(f"    调用 claude -p...", file=sys.stderr)
        env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
        result = subprocess.run(
            ["claude", "-p", prompt, "--output-format", "json"],
            capture_output=True,
            text=True,
            timeout=180,
            env=env,
            stdin=subprocess.DEVNULL,
        )

        if result.returncode == 0:
            output = result.stdout.strip()
            print(f"    解析 JSON 输出...", file=sys.stderr)
            parsed = json.loads(output)
            print(f"    ✅ Profile 生成成功", file=sys.stderr)
            return parsed
        else:
            print(f"    ⚠️  claude -p 失败 (exit {result.returncode})", file=sys.stderr)
            return {"profile": "", "writing_style": "", "preferences": ""}

    except Exception as e:
        print(f"  ⚠️  Profile generation failed: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        return {"profile": "", "writing_style": "", "preferences": ""}


def invoke_claude(evidence: EvidenceBundle, lang: str = "en") -> Optional[dict]:
    """Invoke claude -p to synthesize user profile from evidence.

    Uses batch parallel processing for large candidate sets.

    Args:
        evidence: Populated EvidenceBundle
        lang: Language for output

    Returns:
        Dict with keys: profile, writing_style, preferences, lessons
        None if invocation fails
    """
    candidates = evidence.learning_candidates
    candidate_count = len(candidates)

    print(f"  Phase 1 提取了 {candidate_count} 条原始信号", file=sys.stderr)

    # 如果候选数量较少（< 300），使用原有的单次调用方式
    if candidate_count < 300:
        print(f"  使用单次 LLM 调用处理...", file=sys.stderr)
        return _invoke_claude_single(evidence, lang)

    # 否则使用分批并行处理
    print(f"  使用分批并行处理...", file=sys.stderr)
    try:
        result = batch_process_candidates(candidates, evidence, lang, batch_size=300)
        if result and "profile" in result:
            return result
        else:
            print(f"  ⚠️  分批处理失败，回退到单次调用", file=sys.stderr)
            return _invoke_claude_single(evidence, lang)
    except Exception as e:
        print(f"  ⚠️  分批处理错误: {e}，回退到单次调用", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        return _invoke_claude_single(evidence, lang)


def _invoke_claude_single(evidence: EvidenceBundle, lang: str = "en") -> Optional[dict]:
    """Single LLM call for small candidate sets (< 300).

    This is the original invoke_claude implementation, kept as fallback.
    """
    system_prompt = build_system_prompt(lang)
    user_prompt = build_user_prompt(evidence)

    # Combine prompts for claude -p (single prompt mode)
    full_prompt = f"""<system>
{system_prompt}
</system>

{user_prompt}"""

    try:
        # Unset CLAUDECODE to allow invocation from within a Claude Code session
        env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
        result = subprocess.run(
            ["claude", "-p", full_prompt, "--output-format", "json"],
            capture_output=True,
            text=True,
            timeout=300,
            env=env,
            stdin=subprocess.DEVNULL,
            cwd=os.getcwd(),
        )

        if result.returncode != 0:
            print(f"    ❌ claude -p failed (exit {result.returncode})")
            if result.stderr:
                print(f"    stderr: {result.stderr[:500]}")
            if result.stdout:
                print(f"    stdout: {result.stdout[:500]}")
            return None

        output = result.stdout.strip()
        if not output:
            print("    ❌ claude -p returned empty output")
            return None

        # Parse the JSON output
        try:
            parsed = json.loads(output)
        except json.JSONDecodeError:
            parsed = _extract_json_from_text(output)
            if parsed is None:
                print("    ❌ Failed to parse claude -p output as JSON")
                print(f"    Raw output (first 500 chars): {output[:500]}")
                return None

        # The response might be wrapped in a result field
        if "result" in parsed and isinstance(parsed["result"], str):
            try:
                inner = json.loads(parsed["result"])
                if isinstance(inner, dict) and "profile" in inner:
                    return inner
            except json.JSONDecodeError:
                parsed = _extract_json_from_text(parsed["result"])
                if parsed is None:
                    return None

        if isinstance(parsed, dict) and "profile" in parsed:
            return parsed

        # Try to find the profile data in nested structure
        if isinstance(parsed, dict):
            for key in ["result", "response", "output", "content"]:
                if key in parsed:
                    val = parsed[key]
                    if isinstance(val, dict) and "profile" in val:
                        return val
                    if isinstance(val, str):
                        extracted = _extract_json_from_text(val)
                        if extracted and "profile" in extracted:
                            return extracted

        print("    ❌ claude -p output does not contain expected 'profile' key")
        print(f"    Available keys: {list(parsed.keys()) if isinstance(parsed, dict) else 'not a dict'}")
        return None

    except FileNotFoundError:
        print("    ❌ claude command not found in PATH")
        return None
    except subprocess.TimeoutExpired:
        print("    ❌ claude -p timed out (300s)")
        return None
    except Exception as e:
        print(f"    ❌ claude -p error: {e}")
        import traceback
        traceback.print_exc()
        return None


def _extract_json_from_text(text: str) -> Optional[dict]:
    """Try to extract a JSON object from text that may contain markdown or other wrapping."""
    # Try direct parse first
    try:
        result = json.loads(text)
        if isinstance(result, dict):
            return result
    except json.JSONDecodeError:
        pass

    # Try to find JSON block in markdown code fence
    json_match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', text, re.DOTALL)
    if json_match:
        try:
            result = json.loads(json_match.group(1))
            if isinstance(result, dict):
                return result
        except json.JSONDecodeError:
            pass

    # Try to find outermost { }
    brace_start = text.find('{')
    if brace_start >= 0:
        # Find matching closing brace
        depth = 0
        for i in range(brace_start, len(text)):
            if text[i] == '{':
                depth += 1
            elif text[i] == '}':
                depth -= 1
                if depth == 0:
                    try:
                        result = json.loads(text[brace_start:i+1])
                        if isinstance(result, dict):
                            return result
                    except json.JSONDecodeError:
                        pass
                    break

    return None


# ── Fallback: Python heuristic synthesis ──────────────────

# Role key → internal identifier mapping
_ROLE_KEYS = {
    "developer": "developer",
    "product_manager": "product_manager",
    "designer": "designer",
    "data_analyst": "data_analyst",
    "founder": "founder",
    "researcher": "researcher",
    "growth": "growth",
}


def heuristic_synthesis(evidence: EvidenceBundle) -> dict:
    """Fallback when claude -p is unavailable: generate basic profile from evidence.

    When user_seeds are available, they override inferred values.

    Returns dict with keys: profile, writing_style, preferences, lessons, domain_lessons
    """
    lang = evidence.detected_language
    seeds = evidence.user_seeds

    # Infer role (returns both key and label)
    role_key, role_label = _infer_role(evidence, lang)

    # Seeds override heuristic inference
    if seeds:
        if seeds.get("role_and_context"):
            role_text = seeds["role_and_context"]
            override_key, override_label = _extract_role_from_seeds(role_text, lang)
            if override_label:
                role_key = override_key
                role_label = override_label

    # Build profile sections
    projects_section = _build_projects_section(evidence, lang, seeds)
    work_focus = _infer_work_focus(evidence, lang, seeds)
    work_pattern = _infer_work_pattern(evidence, lang)
    role_specific = _build_role_specific_section(evidence, role_key, lang)

    # Augment learning candidates with insights data
    all_candidates = list(evidence.learning_candidates)
    if evidence.insights_summary:
        # Add friction points as learning candidates
        friction_points = evidence.insights_summary.get('friction_points', [])
        for fp in friction_points:
            all_candidates.append({
                'type': 'friction_point',
                'summary': f"{fp['category']}: {fp['description']}",
                'confidence': 'high',
                'source': 'insights',
                'evidence': fp['description']
            })

        # Add big wins as learning candidates (strengths to maintain)
        big_wins = evidence.insights_summary.get('big_wins', [])
        for win in big_wins:
            all_candidates.append({
                'type': 'big_win',
                'summary': f"{win['title']}: {win['description']}",
                'confidence': 'high',
                'source': 'insights',
                'evidence': win['description']
            })

    # Classify learning candidates into domain buckets (LLM semantic → keyword fallback)
    from .classifier import classify_lessons_semantic
    classified = classify_lessons_semantic(all_candidates)

    if lang == "zh":
        profile = _build_profile_zh(evidence, role_label, projects_section, work_focus, work_pattern, role_specific, seeds)
        style = _build_style_zh(evidence, seeds)
        prefs = _build_preferences_zh(evidence, seeds)
        lessons = _build_lessons_rows(classified["general"], lang="zh")
    else:
        profile = _build_profile_en(evidence, role_label, projects_section, work_focus, work_pattern, role_specific, seeds)
        style = _build_style_en(evidence, seeds)
        prefs = _build_preferences_en(evidence, seeds)
        lessons = _build_lessons_rows(classified["general"], lang="en")

    return {
        "profile": profile,
        "writing_style": style,
        "preferences": prefs,
        "lessons": lessons,
        "domain_lessons": {
            "product": classified["product"],
            "growth": classified["growth"],
        },
    }


def _infer_role(evidence: EvidenceBundle, lang: str) -> tuple[str, str]:
    """Infer user role from keywords, projects, and work type signals.

    Returns: (role_key, role_label)
    """
    kw = evidence.topic_keywords

    role_signals = {
        "developer": ["code", "bug", "api", "function", "class", "test", "deploy",
                       "代码", "函数", "接口", "部署", "调试"],
        "product_manager": ["prd", "product", "feature", "user", "requirement",
                            "产品", "需求", "功能", "用户", "PRD"],
        "designer": ["design", "ui", "ux", "figma", "layout", "设计", "界面"],
        "data_analyst": ["data", "analysis", "dashboard", "metrics", "数据", "分析", "指标"],
        "founder": ["startup", "growth", "strategy", "market", "创业", "增长", "策略", "市场"],
        "growth": ["growth", "seo", "marketing", "acquisition", "增长", "获客", "SEO", "营销"],
    }

    role_scores = {}
    for role, signals in role_signals.items():
        score = sum(kw.get(s, 0) for s in signals)
        if score > 0:
            role_scores[role] = score

    # Boost from work_type_signals
    wts = evidence.work_type_signals
    if wts:
        total = sum(wts.values()) or 1
        coding_pct = (wts.get("coding", 0) + wts.get("code_review", 0)) / total
        research_pct = wts.get("research", 0) / total
        planning_pct = wts.get("planning", 0) / total

        if coding_pct > 0.5:
            role_scores["developer"] = role_scores.get("developer", 0) + 50
        if planning_pct > 0.3:
            role_scores["product_manager"] = role_scores.get("product_manager", 0) + 20
        if research_pct > 0.3:
            role_scores["researcher"] = role_scores.get("researcher", 0) + 15

    if not role_scores:
        return ("unknown", "TBD")

    top_role = max(role_scores, key=role_scores.get)

    role_labels = {
        "developer": "Developer" if lang == "en" else "开发者",
        "product_manager": "Product Manager" if lang == "en" else "产品经理",
        "designer": "Designer" if lang == "en" else "设计师",
        "data_analyst": "Data Analyst" if lang == "en" else "数据分析师",
        "founder": "Founder / Entrepreneur" if lang == "en" else "创始人/创业者",
        "researcher": "Researcher" if lang == "en" else "研究员",
        "growth": "Growth Lead" if lang == "en" else "增长负责人",
    }

    return (top_role, role_labels.get(top_role, "TBD"))


def _extract_role_from_seeds(role_text: str, lang: str) -> tuple[str, str]:
    """Try to extract a role label from user's self-description text.

    Returns: (role_key, role_label) or ("", "") if no match.
    """
    text_lower = role_text.lower()

    role_patterns = {
        "product_manager": ["product manager", "pm", "产品经理", "产品"],
        "developer": ["developer", "engineer", "dev", "开发", "工程师", "程序员"],
        "designer": ["designer", "设计师", "设计"],
        "data_analyst": ["data analyst", "data scientist", "数据分析", "数据"],
        "founder": ["founder", "ceo", "cto", "co-founder", "创始人", "创业"],
        "researcher": ["researcher", "research", "研究员", "研究"],
        "growth": ["growth", "增长", "marketing", "营销"],
    }

    role_labels = {
        "product_manager": "Product Manager" if lang == "en" else "产品经理",
        "developer": "Developer" if lang == "en" else "开发者",
        "designer": "Designer" if lang == "en" else "设计师",
        "data_analyst": "Data Analyst" if lang == "en" else "数据分析师",
        "founder": "Founder / Entrepreneur" if lang == "en" else "创始人/创业者",
        "researcher": "Researcher" if lang == "en" else "研究员",
        "growth": "Growth Lead" if lang == "en" else "增长负责人",
    }

    for role_key, patterns in role_patterns.items():
        for pattern in patterns:
            if pattern in text_lower:
                return (role_key, role_labels[role_key])

    return ("", "")


# ── Project description helpers ──────────────────────────

def _extract_first_description_line(context_text: str) -> str:
    """Extract the first meaningful description line from a CLAUDE.md excerpt."""
    if not context_text:
        return ""

    # Patterns to skip (instructions, meta-text, not descriptions)
    _SKIP_PATTERNS = [
        "provides guidance",
        "instructions for",
        "this file",
        "在你完成",
        "你必须",
        "你应该",
        "please follow",
        "must follow",
        "DO NOT",
    ]

    # First pass: look for a non-heading, non-comment, non-meta body line
    for line in context_text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            continue
        if stripped.startswith(">") or stripped.startswith("<!--"):
            continue
        if stripped.startswith("---") or stripped.startswith("```"):
            continue
        if stripped.startswith("- `") or stripped.startswith("* `"):
            continue
        if len(stripped) <= 5:
            continue
        # Skip instruction-like lines
        if any(p.lower() in stripped.lower() for p in _SKIP_PATTERNS):
            continue
        return stripped[:150]

    # Fallback: use first heading text as description
    for line in context_text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("#"):
            heading = stripped.lstrip("#").strip()
            if len(heading) > 3 and heading.upper() != "CLAUDE.MD":
                return heading[:150]

    return ""


def _build_projects_section(evidence: EvidenceBundle, lang: str, seeds: dict = None) -> str:
    """Build the products & projects section with three-level fallback."""
    seeds = seeds or {}
    projects = []
    seen = set()

    # Collect all known project names
    all_projects = []
    for p in evidence.active_projects:
        if p not in seen:
            seen.add(p)
            all_projects.append(p)
    for p in evidence.project_distribution:
        name = p.split("/")[-1] if "/" in p else p
        name = name.strip()
        if name and name not in seen and name not in (".claude", "tmp", "temp") and len(name) > 1:
            seen.add(name)
            all_projects.append(name)

    if not all_projects:
        return "- TBD"

    for proj_name in all_projects[:8]:
        desc = _get_project_description(evidence, proj_name, lang)
        if desc:
            projects.append(f"- **{proj_name}**: {desc}")
        else:
            projects.append(f"- **{proj_name}**")

    return "\n".join(projects)


def _get_project_description(evidence: EvidenceBundle, proj_name: str, lang: str) -> str:
    """Three-level fallback for project description.

    1. project_contexts (CLAUDE.md) → extract first description line
    2. session_topics → infer from user intents mentioning this project
    3. bare name (return empty)
    """
    # Level 1: CLAUDE.md excerpt
    ctx = evidence.project_contexts.get(proj_name, "")
    if ctx:
        desc = _extract_first_description_line(ctx)
        if desc:
            return desc

    # Level 2: session topics inference (check if project name appears in intents)
    if evidence.session_topics:
        for topic in evidence.session_topics[:15]:
            intent = topic.get("user_intent", "").lower()
            if proj_name.lower() in intent:
                summary = topic.get("assistant_summary", "")
                if summary:
                    return summary[:100]

    # Level 3: bare name
    return ""


def _infer_work_focus(evidence: EvidenceBundle, lang: str, seeds: dict = None) -> str:
    """Infer current work focus from session topics and active projects."""
    seeds = seeds or {}
    if seeds.get("work_activities"):
        return seeds["work_activities"]

    if evidence.session_topics:
        # Take up to 3 most recent session topics, skip system-generated ones
        focus_items = []
        for topic in evidence.session_topics[:10]:
            intent = topic.get("user_intent", "").strip()
            if not intent or len(intent) <= 10:
                continue
            # Skip system-generated messages
            if "Caveat:" in intent or "DO NOT respond" in intent:
                continue
            focus_items.append(f"- {intent[:100]}")
            if len(focus_items) >= 3:
                break
        if focus_items:
            return "\n".join(focus_items)

    if evidence.active_projects:
        prefix = "主要工作在" if lang == "zh" else "Primarily working on"
        return f"- {prefix} {', '.join(evidence.active_projects[:3])}"

    return "- TBD"


def _infer_work_pattern(evidence: EvidenceBundle, lang: str) -> str:
    """Infer work pattern percentages from work_type_signals."""
    wts = evidence.work_type_signals
    if not wts:
        return "- TBD"

    total = sum(wts.values())
    if total == 0:
        return "- TBD"

    # Map internal labels to role-appropriate Chinese/English names
    label_map_zh = {
        "coding": "编码开发",
        "code_review": "代码审阅",
        "research": "调研分析",
        "planning": "规划设计",
        "collaboration": "协作沟通",
        "other": "其他",
    }
    label_map_en = {
        "coding": "Coding & development",
        "code_review": "Code review",
        "research": "Research & analysis",
        "planning": "Planning & design",
        "collaboration": "Collaboration",
        "other": "Other",
    }

    label_map = label_map_zh if lang == "zh" else label_map_en

    sorted_types = sorted(wts.items(), key=lambda x: x[1], reverse=True)
    lines = []
    for wtype, count in sorted_types:
        pct = count / total * 100
        if pct < 3:
            continue
        label = label_map.get(wtype, wtype)
        lines.append(f"- {label} {pct:.0f}%")

    return "\n".join(lines) if lines else "- TBD"


def _build_role_specific_section(evidence: EvidenceBundle, role_key: str, lang: str) -> str:
    """Build the optional role-specific section based on inferred role."""
    if role_key == "developer":
        return _build_tech_stack_section(evidence, lang)
    elif role_key == "product_manager":
        return _build_product_domain_section(evidence, lang)
    elif role_key == "designer":
        return _build_design_section(evidence, lang)
    elif role_key in ("growth", "founder"):
        return _build_core_competencies_section(evidence, lang)
    elif role_key == "data_analyst":
        return _build_analytics_section(evidence, lang)
    else:
        return ""


def _build_tech_stack_section(evidence: EvidenceBundle, lang: str) -> str:
    """Build tech stack section for developers."""
    items = []
    if evidence.tech_stack:
        items = evidence.tech_stack[:10]
    elif evidence.file_extensions:
        # Fallback: infer from extensions
        from .extractor import _EXT_TO_TECH
        tech_set = set()
        for ext in list(evidence.file_extensions.keys())[:10]:
            if ext in _EXT_TO_TECH:
                tech_set.add(_EXT_TO_TECH[ext])
        items = sorted(tech_set)

    if not items:
        return ""

    heading = "## 技术栈与工具" if lang == "zh" else "## Tech Stack & Tools"
    return f"\n{heading}\n\n- {', '.join(items)}"


def _build_product_domain_section(evidence: EvidenceBundle, lang: str) -> str:
    """Build product domain section for PMs."""
    # Infer from keywords
    kw = evidence.topic_keywords
    if not kw:
        return ""
    heading = "## 产品方法论与领域" if lang == "zh" else "## Product Methods & Domain"
    return f"\n{heading}\n\n- TBD"


def _build_design_section(evidence: EvidenceBundle, lang: str) -> str:
    heading = "## 设计工具与方法" if lang == "zh" else "## Design Tools & Methods"
    return f"\n{heading}\n\n- TBD"


def _build_core_competencies_section(evidence: EvidenceBundle, lang: str) -> str:
    heading = "## 核心能力" if lang == "zh" else "## Core Competencies"
    return f"\n{heading}\n\n- TBD"


def _build_analytics_section(evidence: EvidenceBundle, lang: str) -> str:
    heading = "## 分析工具与数据" if lang == "zh" else "## Analytics Tools & Data"
    return f"\n{heading}\n\n- TBD"


# ── Profile builders ──────────────────────────────────────

def _build_profile_zh(evidence, role, projects_section, work_focus, work_pattern, role_specific, seeds=None):
    seeds = seeds or {}
    name = evidence.user_name or seeds.get("name", "") or "TBD"

    context_line = ""
    if seeds.get("role_and_context"):
        context_line = f"\n<!-- 用户自述：{seeds['role_and_context']} -->"

    result = f"""## 基本信息

- 姓名：{name}
- 角色：{role}
- 当前阶段：TBD{context_line}

## 产品与项目
<!-- bootstrap 自动填充，也可手动维护 -->

{projects_section}

## 当前工作重心
<!-- bootstrap 自动生成，请检查并修正 -->

{work_focus}

## 工作模式

{work_pattern}"""

    if role_specific:
        result += role_specific

    return result


def _build_profile_en(evidence, role, projects_section, work_focus, work_pattern, role_specific, seeds=None):
    seeds = seeds or {}
    name = evidence.user_name or seeds.get("name", "") or "TBD"

    context_line = ""
    if seeds.get("role_and_context"):
        context_line = f"\n<!-- User self-description: {seeds['role_and_context']} -->"

    result = f"""## Basic Information

- Name: {name}
- Role: {role}
- Current Stage: TBD{context_line}

## Products & Projects
<!-- Auto-populated by bootstrap, can be manually maintained -->

{projects_section}

## Current Work Focus
<!-- Auto-generated by bootstrap, please review and correct -->

{work_focus}

## Work Pattern

{work_pattern}"""

    if role_specific:
        result += role_specific

    return result


# ── Style builders (unchanged) ────────────────────────────

def _build_style_zh(evidence: EvidenceBundle, seeds: dict = None) -> str:
    seeds = seeds or {}
    avg_len = evidence.avg_message_length
    if avg_len > 200:
        style_hint = "偏详细，消息较长"
    elif avg_len > 50:
        style_hint = "简洁务实，适中长度"
    else:
        style_hint = "极简风格，短消息为主"

    # Output style from seeds takes priority
    output_style = seeds.get("output_style", "")
    output_style_map = {
        "default": "直给、务实、因果驱动，多用表格和要点列表，不废话。",
        "detailed": "详尽完整，提供上下文、示例和逐步推理。",
        "casual": "轻松随意，像跟聪明的同事聊天。",
    }
    if output_style in output_style_map:
        style_hint = output_style_map[output_style]
    elif output_style and output_style not in output_style_map:
        style_hint = output_style
    else:
        # Fallback to collaboration style
        collab_style = seeds.get("collaboration_style", "")
        collab_map = {
            "direct": "直接高效，减少确认，直奔结果",
            "thorough": "先理解再产出，注重准确性",
            "challenger": "对等讨论，主动质疑，帮助发现盲点",
            "teacher": "边做边学，解释思路和推理过程",
        }
        if collab_style in collab_map:
            style_hint = collab_map[collab_style]
        elif collab_style and collab_style not in collab_map:
            style_hint = collab_style

    # Expression preferences from seeds
    prefs_text = "- 待补充"
    if seeds.get("preferences_and_tools"):
        prefs_text = seeds["preferences_and_tools"]

    return f"""**一句话概括**：{style_hint}

### 表达偏好

{prefs_text}"""


def _build_style_en(evidence: EvidenceBundle, seeds: dict = None) -> str:
    seeds = seeds or {}
    avg_len = evidence.avg_message_length
    if avg_len > 200:
        style_hint = "Detailed and thorough, longer messages"
    elif avg_len > 50:
        style_hint = "Concise and pragmatic, moderate length"
    else:
        style_hint = "Minimalist style, short messages"

    # Output style from seeds takes priority
    output_style = seeds.get("output_style", "")
    output_style_map = {
        "default": "Direct, concise, causality-driven. Tables and bullet points. No filler.",
        "detailed": "Thorough and explanatory. Context, examples, and step-by-step reasoning.",
        "casual": "Casual and conversational. Like chatting with a smart colleague.",
    }
    if output_style in output_style_map:
        style_hint = output_style_map[output_style]
    elif output_style and output_style not in output_style_map:
        style_hint = output_style
    else:
        # Fallback to collaboration style
        collab_style = seeds.get("collaboration_style", "")
        collab_map = {
            "direct": "Direct and efficient, skip confirmations, get to results",
            "thorough": "Understand first, then deliver, prioritize accuracy",
            "challenger": "Discuss as equals, proactively challenge ideas, find blind spots",
            "teacher": "Learn together, explain reasoning and thought process",
        }
        if collab_style in collab_map:
            style_hint = collab_map[collab_style]
        elif collab_style and collab_style not in collab_map:
            style_hint = collab_style

    prefs_text = "- TBD"
    if seeds.get("preferences_and_tools"):
        prefs_text = seeds["preferences_and_tools"]

    return f"""**One-line summary**: {style_hint}

### Expression Preferences

{prefs_text}"""


def _build_preferences_zh(evidence: EvidenceBundle, seeds: dict = None) -> str:
    seeds = seeds or {}
    prefs = []
    if evidence.active_projects:
        prefs.append(f"主要工作在 {', '.join(evidence.active_projects[:3])} 项目")
    prefs.append("待补充")

    # Tool preferences from seeds
    tool_prefs = "- 待补充"
    if seeds.get("preferences_and_tools"):
        tool_prefs = seeds["preferences_and_tools"]

    return "## 工作偏好\n\n" + "\n".join(f"- {p}" for p in prefs) + f"""

## 内容偏好

- 待补充

## 工具偏好

{tool_prefs}"""


def _build_preferences_en(evidence: EvidenceBundle, seeds: dict = None) -> str:
    seeds = seeds or {}
    prefs = []
    if evidence.active_projects:
        prefs.append(f"Primarily works on {', '.join(evidence.active_projects[:3])} projects")
    prefs.append("TBD")

    tool_prefs = "- TBD"
    if seeds.get("preferences_and_tools"):
        tool_prefs = seeds["preferences_and_tools"]

    return "## Work Preferences\n\n" + "\n".join(f"- {p}" for p in prefs) + f"""

## Content Preferences

- TBD

## Tool Preferences

{tool_prefs}"""


def _build_lessons_rows(general_candidates: list[dict], lang: str = "en") -> str:
    """Build lesson table rows from pre-classified general candidates.

    Args:
        general_candidates: Already-classified general-bucket candidates.
        lang: Language for source label.
    """
    if not general_candidates:
        return ""

    source_label = "bootstrap分析" if lang == "zh" else "bootstrap analysis"
    rows = []
    for i, candidate in enumerate(general_candidates, 1):
        summary = candidate.get("summary", "").replace("|", "\\|")[:80]
        ctype = candidate.get("type", "unknown")
        rows.append(f"| G{i} | {summary} | {source_label} | {ctype} | bootstrap |")

    return "\n".join(rows)


# ── Batch parallel processing (New in optimization) ────────────

def batch_process_candidates(
    candidates: list[dict],
    evidence: EvidenceBundle,
    lang: str,
    batch_size: int = 300
) -> dict:
    """分批并行处理 learning candidates.

    Args:
        candidates: Phase 1 提取的所有原始信号
        evidence: 证据包（用于生成 profile/style/preferences）
        lang: 语言
        batch_size: 每批处理的候选数量

    Returns:
        {
            "profile": "...",
            "writing_style": "...",
            "preferences": "...",
            "lessons": {
                "general": [...],
                "product": [...],
                "growth": [...],
                ...
            }
        }
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    # Step 1: 分批
    batches = [candidates[i:i+batch_size] for i in range(0, len(candidates), batch_size)]
    print(f"  分成 {len(batches)} 批，每批最多 {batch_size} 条候选", file=sys.stderr)

    # Step 2: 为每批生成 prompt 并并行处理
    def process_batch(batch_id: int, batch: list[dict]) -> dict:
        """处理单个批次"""
        prompt = _build_batch_prompt(batch, batch_id, lang)

        try:
            env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
            result = subprocess.run(
                ["claude", "-p", prompt, "--output-format", "json"],
                capture_output=True,
                text=True,
                timeout=180,
                env=env,
                stdin=subprocess.DEVNULL,
            )

            if result.returncode != 0:
                print(f"    批次 {batch_id} 失败 (exit {result.returncode})", file=sys.stderr)
                return {"lessons": {}}

            output = result.stdout.strip()
            if not output:
                print(f"    批次 {batch_id} 返回空输出", file=sys.stderr)
                return {"lessons": {}}

            # Parse JSON
            try:
                parsed = json.loads(output)
            except json.JSONDecodeError:
                parsed = _extract_json_from_text(output)
                if parsed is None:
                    print(f"    批次 {batch_id} JSON 解析失败", file=sys.stderr)
                    return {"lessons": {}}

            # Handle wrapped response
            if "result" in parsed and isinstance(parsed["result"], str):
                try:
                    parsed = json.loads(parsed["result"])
                except json.JSONDecodeError:
                    parsed = _extract_json_from_text(parsed["result"])
                    if parsed is None:
                        return {"lessons": {}}

            return parsed.get("lessons", {})

        except subprocess.TimeoutExpired:
            print(f"    批次 {batch_id} 超时 (180s)", file=sys.stderr)
            return {"lessons": {}}
        except Exception as e:
            print(f"    批次 {batch_id} 错误: {e}", file=sys.stderr)
            return {"lessons": {}}

    # Step 3: 并行处理所有批次
    all_lessons = {}

    with ThreadPoolExecutor(max_workers=min(len(batches), 5)) as executor:
        futures = {
            executor.submit(process_batch, i, batch): i
            for i, batch in enumerate(batches)
        }

        for future in as_completed(futures):
            batch_id = futures[future]
            try:
                batch_lessons = future.result()
                print(f"  ✅ 批次 {batch_id} 完成", file=sys.stderr)

                # 合并结果
                for domain, lessons in batch_lessons.items():
                    if isinstance(lessons, list):
                        all_lessons.setdefault(domain, []).extend(lessons)

            except Exception as e:
                print(f"  ❌ 批次 {batch_id} 失败: {e}", file=sys.stderr)

    # Step 4: 生成 profile/style/preferences（单独调用，不分批）
    print(f"  生成 profile/style/preferences...", file=sys.stderr)
    profile_data = _generate_profile_data(evidence, lang)

    # Step 5: 合并结果
    profile_data["lessons"] = all_lessons

    return profile_data


def _build_batch_prompt(batch: list[dict], batch_id: int, lang: str) -> str:
    """为单个批次生成 prompt（始终使用英语）"""
    # 注意：无论 lang 参数是什么，prompt 始终用英语
    # 这是因为英语 prompt 的效果更稳定，LLM 理解更准确

    # Format candidates
    lines = []
    for i, c in enumerate(batch):
        summary = c.get("summary", "")[:300]
        ctype = c.get("type", "unknown")
        evidence_str = ""
        ev = c.get("evidence", "")
        if isinstance(ev, str) and ev and ev != summary:
            evidence_str = f" | context: {ev[:200]}"
        elif isinstance(ev, list) and ev:
            evidence_str = f" | context: {str(ev[0])[:200]}"
        lines.append(f"[{i}] ({ctype}) {summary}{evidence_str}")

    candidates_text = "\n".join(lines)

    return f"""You are an expert at distilling actionable lessons from conversation history.

## Task

Extract high-quality lessons from the following {len(batch)} raw signals (batch {batch_id}).

## Raw Signals

{candidates_text}

## Your Job

1. **Filter noise**: Remove pure system messages, vague complaints, context-free fragments
2. **Merge duplicates**: Consolidate repeated patterns into single lessons
3. **Extract implicit patterns**: Infer habits and preferences from behavior sequences
4. **Classify by domain**: Categorize into general/product/growth/advertising/competitors/customers/finance/fundraising/hiring/operations/sales/catalog

## Quality Standards

- Each lesson must be **actionable** (tells AI what to do)
- Each lesson must be **self-contained** (understandable without context)
- Avoid vague descriptions ("user is professional" ❌ → "user prefers writing tests before implementation" ✅)

## Output Format

{{
  "lessons": {{
    "general": [
      {{
        "summary": "Clarify requirements first: when receiving vague tasks, ask 2-3 questions to confirm core needs before starting",
        "scenario": "receiving new tasks",
        "impact": "avoid rework",
        "keywords": "requirements,communication"
      }}
    ],
    "product": [...],
    "growth": [...],
    "advertising": [...],
    "competitors": [...],
    "customers": [...],
    "finance": [...],
    "fundraising": [...],
    "hiring": [...],
    "operations": [...],
    "sales": [...],
    "catalog": [...]
  }}
}}

Output ONLY the JSON, nothing else."""


def _generate_profile_data(evidence: EvidenceBundle, lang: str) -> dict:
    """生成 profile/style/preferences（不分批，始终使用英语 prompt）

    Reuses the same evidence context and constraints as the single-call path
    to ensure profile quality is consistent regardless of batch/single routing.
    """

    # 获取完整的 evidence context（包含 user_seeds、项目描述等）
    try:
        context = evidence.to_prompt_context()
        print(f"    Context length: {len(context)}", file=sys.stderr)
    except Exception as e:
        print(f"    ⚠️  获取 context 失败: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        return {"profile": "", "writing_style": "", "preferences": ""}

    prompt = f"""You are a user profiling expert. Analyze the evidence below and generate a comprehensive user profile.

<evidence>
{context}
</evidence>

## Task

Generate profile, writing style, and preferences based on the evidence.

## Profile Structure

### Basic Information
- Name (from evidence)
- Role: **Must preserve ALL roles the user selected in USER SELF-DESCRIPTION**. If the user selected 4 roles, list all 4 (separated by "/"). Do NOT merge or reduce role labels.
- Current Stage (inferred from active projects)

### Products & Projects
**Must list each known project individually**, one per line, with a one-sentence description.
**Do NOT** summarize as "N+ active projects" or similar aggregations.
If there are more than 10 projects, list the 10 most active ones and summarize the rest in one line.

### Current Work Focus
Infer from session topics and active projects.

### Work Pattern
Infer time allocation percentages from work type distribution.

## Output Format

{{
  "profile": "## Basic Information\\n- Name: ...\\n- Role: ...\\n\\n## Products & Projects\\n- project1: description\\n- project2: description\\n...",
  "writing_style": "**One-line summary**: ...\\n\\n### Expression Preferences\\n...",
  "preferences": "## Work Preferences\\n..."
}}

Output ONLY the JSON, nothing else."""

    # 调用 claude -p
    try:
        env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
        result = subprocess.run(
            ["claude", "-p", prompt, "--output-format", "json"],
            capture_output=True,
            text=True,
            timeout=180,
            env=env,
            stdin=subprocess.DEVNULL,
        )

        if result.returncode == 0:
            output = result.stdout.strip()
            if output:
                try:
                    parsed = json.loads(output)
                except json.JSONDecodeError:
                    parsed = _extract_json_from_text(output)
                    if parsed is None:
                        return {"profile": "", "writing_style": "", "preferences": ""}

                # Handle wrapped response
                if "result" in parsed and isinstance(parsed["result"], str):
                    try:
                        parsed = json.loads(parsed["result"])
                    except json.JSONDecodeError:
                        parsed = _extract_json_from_text(parsed["result"])
                        if parsed is None:
                            return {"profile": "", "writing_style": "", "preferences": ""}

                return parsed

        return {"profile": "", "writing_style": "", "preferences": ""}

    except Exception as e:
        print(f"  ⚠️  Profile generation failed: {e}", file=sys.stderr)
        return {"profile": "", "writing_style": "", "preferences": ""}
