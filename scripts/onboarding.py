#!/usr/bin/env python3
"""
Onboarding Interview — Interactive CLI setup for Personal Memory System.

Runs 11 questions (Q0-Q10) as a dynamic cascade questionnaire:
- Q0: Language (en/zh)
- Q1: Name (skipped if --name provided)
- Q2: Role (multi-select + supplement)
- Q3: Work background (free text, guide varies by role)
- Q4: Current stage (single-select + supplement, options vary by role)
- Q5: Domains (multi-select + supplement, pre-selected by role)
- Q6: Work activities (multi-select + supplement, options vary by domain)
- Q7: Tools (multi-select + supplement, options vary by role)
- Q8: Collaboration style (single-select)
- Q9: Output style (single-select)
- Q10: Preferences and taboos (optional text)

Results are:
1. Written directly to _me/*.md files (immediate effect)
2. Saved as .interview-seeds.json for bootstrap to use
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

# Add parent directory for imports
SCRIPT_DIR = Path(__file__).parent
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(REPO_ROOT))

from core.bootstrap.writer import is_at_default


# ── Role & Domain data structures ────────────────────────────────────

ROLES = {
    "product_manager":  {"en": "Product Manager",          "zh": "产品经理"},
    "engineer":         {"en": "Engineer / Developer",     "zh": "工程师/开发者"},
    "designer":         {"en": "Designer",                 "zh": "设计师"},
    "growth_marketing": {"en": "Growth / Marketing",       "zh": "增长/市场"},
    "sales_bd":         {"en": "Sales / Business Dev",     "zh": "销售/商务拓展"},
    "founder_ceo":      {"en": "Founder / CEO",            "zh": "创始人/CEO"},
    "operations":       {"en": "Operations",               "zh": "运营"},
    "ecommerce":        {"en": "E-commerce",               "zh": "电商"},
    "data_analyst":     {"en": "Data Analyst",             "zh": "数据分析师"},
    "researcher":       {"en": "Researcher",               "zh": "研究员"},
}

ALL_DOMAINS = [
    "Product", "Growth", "Competitors", "Sales", "Fundraising",
    "Hiring", "Finance", "Operations", "Customers", "Catalog", "Advertising",
]

ROLE_DOMAIN_MAP = {
    "product_manager":  ["Product", "Competitors", "Customers"],
    "engineer":         ["Product"],
    "designer":         ["Product", "Customers"],
    "growth_marketing": ["Growth", "Advertising", "Customers"],
    "sales_bd":         ["Sales", "Customers", "Competitors"],
    "founder_ceo":      ["Product", "Growth", "Fundraising", "Hiring", "Finance", "Competitors"],
    "operations":       ["Operations", "Customers"],
    "ecommerce":        ["Catalog", "Advertising", "Sales", "Customers"],
    "data_analyst":     ["Product", "Customers"],
    "researcher":       ["Product", "Competitors"],
}

ROLE_CONTEXT_GUIDE = {
    "product_manager":  {"en": "What product are you building? Team size?",
                         "zh": "你在做什么产品？团队多大？"},
    "engineer":         {"en": "What are you building? What tech stack?",
                         "zh": "你在做什么项目？用什么技术栈？"},
    "designer":         {"en": "What product/brand? What's your design focus?",
                         "zh": "什么产品/品牌？设计重点在哪？"},
    "growth_marketing": {"en": "What product/brand? Main channels?",
                         "zh": "什么产品/品牌？主要渠道是？"},
    "sales_bd":         {"en": "What market/industry? What do you sell?",
                         "zh": "什么行业/市场？卖什么产品/服务？"},
    "founder_ceo":      {"en": "Company name and stage? Team size?",
                         "zh": "公司叫什么？什么阶段？团队多大？"},
    "operations":       {"en": "What team/processes do you manage?",
                         "zh": "你管理什么团队/流程？"},
    "ecommerce":        {"en": "What products/platform? Scale?",
                         "zh": "什么品类/平台？规模多大？"},
    "data_analyst":     {"en": "What data do you work with? What tools?",
                         "zh": "你分析什么数据？用什么工具？"},
    "researcher":       {"en": "What field/topic? Research approach?",
                         "zh": "研究什么领域/课题？用什么方法？"},
    "_default":         {"en": "Briefly describe your work context.",
                         "zh": "简单描述你的工作背景。"},
}

ROLE_STAGES = {
    "product_manager": {
        "en": ["Research / Ideation", "MVP / Building", "Launched / Iterating", "Growth / Scaling", "Mature product"],
        "zh": ["调研/构思", "MVP 开发中", "已上线/迭代中", "增长/规模化", "成熟产品"],
    },
    "founder_ceo": {
        "en": ["Pre-seed / Idea", "Seed / Building team", "Series A / Growth", "Scaling", "Established"],
        "zh": ["天使/想法阶段", "种子轮/组建团队", "A 轮/快速增长", "规模化扩张", "成熟公司"],
    },
    "engineer": {
        "en": ["Prototyping", "Building v1", "Scaling / Optimization", "Maintenance", "Greenfield project"],
        "zh": ["原型开发", "构建 v1", "扩展/优化", "维护/迭代", "全新项目"],
    },
    "growth_marketing": {
        "en": ["Pre-launch / Building audience", "Early traction", "Scaling channels", "Optimizing / Mature"],
        "zh": ["预发布/建立受众", "初始增长", "渠道规模化", "优化/成熟"],
    },
    "sales_bd": {
        "en": ["Building pipeline", "First deals", "Scaling team", "Enterprise / Key accounts"],
        "zh": ["建立管道", "完成首批成交", "扩展销售团队", "大客户/企业级"],
    },
    "ecommerce": {
        "en": ["Selecting products / Sourcing", "Early sales", "Scaling operations", "Multi-channel / Mature"],
        "zh": ["选品/供应链搭建", "初始销售", "运营规模化", "多渠道/成熟"],
    },
    "_default": {
        "en": ["Early stage", "Growing", "Mature"],
        "zh": ["早期阶段", "成长阶段", "成熟阶段"],
    },
}

ROLE_TOOLS = {
    "product_manager": [
        {"en": "Figma",                      "zh": "Figma"},
        {"en": "Jira / Linear",              "zh": "Jira / Linear"},
        {"en": "Analytics (Mixpanel/Amplitude)", "zh": "数据分析 (Mixpanel/Amplitude)"},
    ],
    "engineer": [
        {"en": "GitHub / GitLab",            "zh": "GitHub / GitLab"},
        {"en": "VS Code / IDE",              "zh": "VS Code / IDE"},
        {"en": "Docker / CI-CD",             "zh": "Docker / CI-CD"},
    ],
    "designer": [
        {"en": "Figma",                      "zh": "Figma"},
        {"en": "Sketch / Adobe CC",          "zh": "Sketch / Adobe CC"},
    ],
    "growth_marketing": [
        {"en": "Google Analytics / GA4",     "zh": "Google Analytics / GA4"},
        {"en": "SEO tools (Ahrefs/SEMrush)", "zh": "SEO 工具 (Ahrefs/SEMrush)"},
        {"en": "Email (Mailchimp/etc)",      "zh": "邮件营销 (Mailchimp 等)"},
        {"en": "Social media tools",         "zh": "社交媒体工具"},
    ],
    "sales_bd": [
        {"en": "CRM (Salesforce/HubSpot)",   "zh": "CRM (Salesforce/HubSpot)"},
    ],
    "ecommerce": [
        {"en": "Shopify / Platform tools",   "zh": "Shopify / 电商平台工具"},
        {"en": "ERP / Inventory system",     "zh": "ERP / 库存系统"},
    ],
    "_general": [
        {"en": "Notion",                     "zh": "Notion"},
        {"en": "Slack / Discord",            "zh": "Slack / Discord"},
        {"en": "Google Workspace",           "zh": "Google Workspace"},
        {"en": "Microsoft 365",              "zh": "Microsoft 365"},
        # EN-only: Western market collaboration tools
        {"en": "Asana / Monday.com"},
        {"en": "Zoom / Google Meet"},
        # ZH-only: Chinese market collaboration tools
        {"zh": "飞书"},
        {"zh": "钉钉"},
    ],
}

DOMAIN_ACTIVITIES = {
    "Product": {
        "en": [
            ("Writing PRDs / product specs", "PRD writing, product specs"),
            ("User research / interviews", "user research, interviews"),
            ("Feature prioritization / roadmap", "feature prioritization, roadmap"),
            ("Product review / design review", "product review, design review"),
            ("Metrics definition / dashboards", "metrics definition, dashboards"),
        ],
        "zh": [
            ("写 PRD / 产品文档", "写 PRD、产品文档"),
            ("用户调研 / 访谈", "用户调研、访谈"),
            ("功能优先级 / 路线图", "功能优先级、路线图"),
            ("产品评审 / 设计评审", "产品评审、设计评审"),
            ("指标定义 / 数据看板", "指标定义、数据看板"),
        ],
    },
    "Growth": {
        "en": [
            ("Growth strategy / user acquisition", "growth strategy, user acquisition"),
            ("Content marketing / SEO", "content marketing, SEO"),
            ("A/B testing / conversion optimization", "A/B testing, conversion optimization"),
            ("KOL / channel partnerships", "KOL, channel partnerships"),
            ("Community operations", "community operations"),
        ],
        "zh": [
            ("增长策略 / 用户获取", "增长策略、用户获取"),
            ("内容营销 / SEO", "内容营销、SEO"),
            ("A/B 测试 / 转化优化", "A/B 测试、转化优化"),
            ("KOL / 渠道合作", "KOL、渠道合作"),
            ("社区运营", "社区运营"),
        ],
    },
    "Competitors": {
        "en": [
            ("Competitive analysis / benchmarking", "competitive analysis, benchmarking"),
            ("Market research / industry analysis", "market research, industry analysis"),
            ("Positioning strategy / differentiation", "positioning strategy, differentiation"),
        ],
        "zh": [
            ("竞品分析 / 对标研究", "竞品分析、对标研究"),
            ("市场调研 / 行业分析", "市场调研、行业分析"),
            ("定位策略 / 差异化", "定位策略、差异化"),
        ],
    },
    "Sales": {
        "en": [
            ("Sales pipeline management", "sales pipeline management"),
            ("Proposals / pitch writing", "proposals, pitch writing"),
            ("Business negotiation / closing", "business negotiation, closing"),
            ("Client visits / demos", "client visits, demos"),
            ("CRM management", "CRM management"),
        ],
        "zh": [
            ("销售管道管理", "销售管道管理"),
            ("方案 / 提案撰写", "方案、提案撰写"),
            ("商务谈判 / 成交", "商务谈判、成交"),
            ("客户拜访 / Demo", "客户拜访、Demo"),
            ("CRM 管理", "CRM 管理"),
        ],
    },
    "Fundraising": {
        "en": [
            ("Fundraising strategy / investor outreach", "fundraising strategy, investor outreach"),
            ("BP / Pitch Deck", "BP, pitch deck"),
            ("Financial modeling / valuation", "financial modeling, valuation"),
            ("Investor relations", "investor relations"),
        ],
        "zh": [
            ("融资策略 / 投资人沟通", "融资策略、投资人沟通"),
            ("BP / Pitch Deck", "BP、Pitch Deck"),
            ("财务建模 / 估值", "财务建模、估值"),
            ("投资人关系维护", "投资人关系维护"),
        ],
    },
    "Hiring": {
        "en": [
            ("Recruiting / talent acquisition", "recruiting, talent acquisition"),
            ("JD writing / interview design", "JD writing, interview design"),
            ("Team building / culture", "team building, culture"),
            ("Compensation / performance", "compensation, performance"),
        ],
        "zh": [
            ("招聘 / 人才获取", "招聘、人才获取"),
            ("JD 撰写 / 面试设计", "JD 撰写、面试设计"),
            ("团队建设 / 文化", "团队建设、文化"),
            ("薪酬 / 绩效体系", "薪酬、绩效体系"),
        ],
    },
    "Finance": {
        "en": [
            ("Financial analysis / budgeting", "financial analysis, budgeting"),
            ("Cash flow management", "cash flow management"),
            ("Unit economics modeling", "unit economics modeling"),
            ("Financial reporting", "financial reporting"),
        ],
        "zh": [
            ("财务分析 / 预算", "财务分析、预算"),
            ("现金流管理", "现金流管理"),
            ("单位经济模型", "单位经济模型"),
            ("财务报告", "财务报告"),
        ],
    },
    "Operations": {
        "en": [
            ("Process optimization / efficiency", "process optimization, efficiency"),
            ("OKR / goal management", "OKR, goal management"),
            ("Project management / coordination", "project management, coordination"),
            ("Supply chain / resource allocation", "supply chain, resource allocation"),
        ],
        "zh": [
            ("流程优化 / 效率提升", "流程优化、效率提升"),
            ("OKR / 目标管理", "OKR、目标管理"),
            ("项目管理 / 协调", "项目管理、协调"),
            ("供应链 / 资源调配", "供应链、资源调配"),
        ],
    },
    "Customers": {
        "en": [
            ("Customer success / support", "customer success, support"),
            ("User feedback / NPS", "user feedback, NPS"),
            ("Customer lifecycle management", "customer lifecycle management"),
            ("User segmentation / operations", "user segmentation, operations"),
        ],
        "zh": [
            ("客户成功 / 支持", "客户成功、支持"),
            ("用户反馈 / NPS", "用户反馈、NPS"),
            ("客户生命周期管理", "客户生命周期管理"),
            ("用户分层运营", "用户分层运营"),
        ],
    },
    "Catalog": {
        "en": [
            ("Product selection / catalog management", "product selection, catalog management"),
            ("Inventory / SKU management", "inventory, SKU management"),
            ("Supplier management / procurement", "supplier management, procurement"),
            ("Pricing strategy / promotions", "pricing strategy, promotions"),
        ],
        "zh": [
            ("选品 / 商品管理", "选品、商品管理"),
            ("库存 / SKU 管理", "库存、SKU 管理"),
            ("供应商管理 / 采购", "供应商管理、采购"),
            ("定价策略 / 促销", "定价策略、促销"),
        ],
    },
    "Advertising": {
        "en": [
            ("Ad placement / channel management", "ad placement, channel management"),
            ("Creative / copywriting", "creative, copywriting"),
            ("ROAS optimization / analytics", "ROAS optimization, analytics"),
            ("Asset management / testing", "asset management, testing"),
        ],
        "zh": [
            ("广告投放 / 渠道管理", "广告投放、渠道管理"),
            ("创意 / 文案制作", "创意、文案制作"),
            ("ROAS 优化 / 分析", "ROAS 优化、分析"),
            ("素材管理 / 测试", "素材管理、测试"),
        ],
    },
    "_general": {
        "en": [
            ("Engineering / coding", "engineering, coding"),
            ("Content creation / copywriting", "content creation, copywriting"),
            ("Data analysis / reporting", "data analysis, reporting"),
            ("Documentation / knowledge management", "documentation, knowledge management"),
        ],
        "zh": [
            ("写代码 / 技术开发", "写代码、技术开发"),
            ("内容创作 / 文案", "内容创作、文案"),
            ("数据分析 / 报告", "数据分析、报告"),
            ("文档整理 / 知识管理", "文档整理、知识管理"),
        ],
    },
}


# ── Static question definitions (Q0, Q1, Q8, Q9, Q10) ───────────────

QUESTIONS = {
    "q0_lang": {
        "en": {
            "prompt": "What language do you prefer?",
            "guide": None,
            "options": {
                "A": ("English", "en"),
                "B": ("中文", "zh"),
            },
        },
    },
    "q1_name": {
        "en": {
            "prompt": "What's your name?",
            "guide": None,
        },
        "zh": {
            "prompt": "你叫什么名字？",
            "guide": None,
        },
    },
    "q8_style": {
        "en": {
            "prompt": "How do you want Claude to help you? What's your ideal collaboration style?",
            "guide": "Think about both WHAT and HOW:",
            "options": {
                "A": (
                    "Give me answers directly — I know what I want, just execute.",
                    "direct",
                ),
                "B": (
                    "Ask clarifying questions first, then give thorough answers.",
                    "thorough",
                ),
                "C": (
                    "Challenge my ideas — push back when you see issues.",
                    "challenger",
                ),
                "D": (
                    "Teach me as we go — explain your reasoning.",
                    "teacher",
                ),
            },
        },
        "zh": {
            "prompt": "你希望 Claude 怎么和你协作？",
            "guide": "想一想你理想中的 AI 助手应该是什么样的：",
            "options": {
                "A": (
                    "直接给方案，少问问题 — 我很清楚我要什么，帮我高效执行",
                    "direct",
                ),
                "B": (
                    "先理解需求再给方案 — 可以多问几个问题确保准确",
                    "thorough",
                ),
                "C": (
                    "像同事一样讨论 — 主动质疑我的想法，帮我发现盲点",
                    "challenger",
                ),
                "D": (
                    "边做边教 — 解释你的思路，帮我学到新东西",
                    "teacher",
                ),
            },
        },
    },
    "q9_output": {
        "en": {
            "prompt": "What output style do you prefer from Claude?",
            "guide": None,
            "options": {
                "A": (
                    "Direct and efficient (Recommended) — concise, tables and bullets, no fluff",
                    "default",
                ),
                "B": (
                    "Detailed and thorough — comprehensive with examples and context",
                    "detailed",
                ),
                "C": (
                    "Casual and conversational — informal, like chatting with a colleague",
                    "casual",
                ),
            },
        },
        "zh": {
            "prompt": "你希望 Claude 用什么风格输出内容？",
            "guide": None,
            "options": {
                "A": (
                    "直接高效（推荐）— 简洁，多用表格和要点，不废话",
                    "default",
                ),
                "B": (
                    "详尽完整 — 详细解释，附带示例和上下文",
                    "detailed",
                ),
                "C": (
                    "轻松随意 — 非正式，像跟同事聊天",
                    "casual",
                ),
            },
        },
    },
    "q10_prefs": {
        "en": {
            "prompt": "Any specific preferences or things you want Claude to avoid? (optional, Enter to skip)",
            "guide": (
                "This helps Claude match your personal style. For example:\n"
                "  · Language/tone: 'Don't be too formal' or 'Use technical terms freely'\n"
                "  · Format: 'I prefer bullet points over paragraphs' or 'Always use tables'\n"
                "  · Things to avoid: 'Don't use corporate jargon' or 'Skip the pleasantries'"
            ),
        },
        "zh": {
            "prompt": "你有什么特别的偏好或禁忌？（可选，回车跳过）",
            "guide": (
                "这些信息帮 Claude 匹配你的个人风格，比如：\n"
                '  · 语言/语气："不要太正式" 或 "可以用专业术语"\n'
                '  · 格式偏好："我喜欢用表格" 或 "给我要点列表而不是长段落"\n'
                '  · 要避免的："不要用公司黑话" 或 "别用破折号连接句子"'
            ),
        },
    },
}

# Messages in both languages
MESSAGES = {
    "en": {
        "header": (
            "━" * 45 + "\n"
            "  Personal Memory System — Setup\n"
            + "━" * 45
        ),
        "intro": (
            "  Let's set up your profile so Claude can work with you better.\n"
            "  This takes about 2-3 minutes. Press Enter to skip any question.\n"
            "  Press Ctrl+C to skip the entire setup."
        ),
        "lang_switched": "[Language set to English]",
        "custom_option": "E) Custom (type your own)",
        "supplement_skip": "(Enter to skip)",
        "done_header": "✅ Setup complete! Files written:",
        "done_profile": "   · _me/profile.md — role, stage, product, work focus",
        "done_style": "   · _me/writing-style.md — collaboration style, expression preferences",
        "done_prefs": "   · _me/preferences.md — tools, format preferences",
        "done_bootstrap": (
            "\n   Analyzing your conversation history in the background (~1-2 min)...\n"
            "   You'll be notified when it's done next time you open Claude Code."
        ),
        "skipped": "  Setup skipped.",
        "nothing_written": "  No answers provided — files unchanged.",
    },
    "zh": {
        "header": (
            "━" * 45 + "\n"
            "  个人记忆系统 — 初始设置\n"
            + "━" * 45
        ),
        "intro": (
            "  让我们设置你的个人档案，这样 Claude 能更好地和你协作。\n"
            "  大约需要 2-3 分钟，按回车可以跳过任何问题。\n"
            "  按 Ctrl+C 跳过整个设置。"
        ),
        "lang_switched": "[语言已切换为中文]",
        "custom_option": "E) 自定义（输入你自己的描述）",
        "supplement_skip": "（回车跳过）",
        "done_header": "✅ 配置完成！已写入：",
        "done_profile": "   · _me/profile.md — 角色、阶段、产品、工作重心",
        "done_style": "   · _me/writing-style.md — 协作风格、表达偏好",
        "done_prefs": "   · _me/preferences.md — 工具、格式偏好",
        "done_bootstrap": (
            "\n   后台正在分析你的会话历史，进一步完善画像（约 1-2 分钟）...\n"
            "   下次打开 Claude Code 时会通知你分析结果。"
        ),
        "skipped": "  设置已跳过。",
        "nothing_written": "  没有输入任何回答 — 文件未修改。",
    },
}

# ── Output style content mappings ──────────────────────────────────

OUTPUT_STYLES = {
    "default": {
        "en": {
            "summary": "Direct, concise, causality-driven. Tables and bullet points. No filler.",
            "expression_preferences": (
                "- **Tables for comparison**: Use tables when comparing options, features, or trade-offs\n"
                "- **Bullet points over paragraphs**: Structure information as lists, not prose\n"
                "- **Bold key decisions**: Highlight critical decisions and constraints in **bold**\n"
                "- **Judgment first, details after**: Lead with the conclusion, then expand\n"
                "- **Causal chains**: Show \"because X, therefore Y\" reasoning for decisions\n"
                "- **Inline annotations**: Use parentheses for disambiguation and boundary notes"
            ),
        },
        "zh": {
            "summary": "直给、务实、因果驱动，多用表格和要点列表，不废话。",
            "expression_preferences": (
                "- **表格做对比**：比较选项、功能、优劣时用表格\n"
                "- **要点列表代替段落**：用列表组织信息，不写大段文字\n"
                "- **加粗关键决策**：核心决策和约束用 **加粗** 标出\n"
                "- **判断先行**：先给结论，再展开细节\n"
                "- **因果链**：每个决策带\"因为 X，所以 Y\"推导\n"
                "- **括号内联注释**：用括号做消歧义和边界补充"
            ),
        },
    },
    "detailed": {
        "en": {
            "summary": "Thorough and explanatory. Context, examples, and step-by-step reasoning.",
            "expression_preferences": (
                "- **Context before action**: Explain why before showing how\n"
                "- **Examples for clarity**: Include concrete examples for abstract concepts\n"
                "- **Step-by-step for procedures**: Number steps explicitly\n"
                "- **Section headings**: Use clear headings to organize longer responses\n"
                "- **Trade-off analysis**: When recommending, explain what was considered and why"
            ),
        },
        "zh": {
            "summary": "详尽完整，提供上下文、示例和逐步推理。",
            "expression_preferences": (
                "- **先交代背景再行动**：先解释为什么，再说怎么做\n"
                "- **示例辅助理解**：抽象概念配具体例子\n"
                "- **步骤编号**：操作步骤明确编号\n"
                "- **章节标题**：长回复用标题分段\n"
                "- **权衡分析**：推荐方案时说明考虑了什么、为什么选这个"
            ),
        },
    },
    "casual": {
        "en": {
            "summary": "Casual and conversational. Like chatting with a smart colleague.",
            "expression_preferences": (
                "- **Informal tone**: Conversational, not academic or corporate\n"
                "- **Short sentences**: Keep it punchy and easy to scan\n"
                "- **Direct opinions**: Give your take, not just neutral analysis\n"
                "- **Minimal formatting**: Use formatting sparingly, let the text flow"
            ),
        },
        "zh": {
            "summary": "轻松随意，像跟聪明的同事聊天。",
            "expression_preferences": (
                "- **口语化**：对话感强，不学术不正式\n"
                "- **短句为主**：简洁有力，方便扫读\n"
                "- **直给观点**：给你的判断，不只是中立分析\n"
                "- **少用格式**：格式克制，让文字自然流动"
            ),
        },
    },
}


# ── CLI helpers ────────────────────────────────────────────────────────

def _get_q(question_key: str, lang: str) -> dict:
    """Get question definition for a language, with English fallback."""
    q = QUESTIONS[question_key]
    return q.get(lang, q.get("en", {}))


def _ask(prompt: str, guide: Optional[str] = None) -> str:
    """Ask a question and return the user's answer. Empty string if skipped."""
    print()
    print(f"  {prompt}")
    if guide:
        print()
        for line in guide.split("\n"):
            print(f"      {line}")
    print()
    try:
        answer = input("> ").strip()
    except EOFError:
        answer = ""
    return answer


def _ask_options(prompt: str, guide: Optional[str], options: dict,
                 custom_label: str = "E) Custom") -> tuple:
    """Ask a multiple-choice question.

    Returns (option_key, option_value) where option_key is A/B/C/D/E
    and option_value is the mapped value, or custom text for E.
    """
    print()
    print(f"  {prompt}")
    if guide:
        print(f"\n      {guide}")
    print()
    for key, (label, _value) in options.items():
        print(f"      {key}) {label}")
    print(f"      {custom_label}")
    print()

    try:
        answer = input("> ").strip().upper()
    except EOFError:
        return ("", "")

    if not answer:
        return ("", "")

    if answer in options:
        return (answer, options[answer][1])

    # Treat as custom text if it's E or any non-option input
    if answer == "E":
        try:
            custom = input("  > ").strip()
        except EOFError:
            custom = ""
        return ("E", custom)

    return ("E", answer)


def _ask_multi_select(prompt: str, guide: Optional[str], options: dict,
                      custom_label: str = "H) Other") -> list:
    """Ask a multi-select question. User enters comma-separated letters.

    Returns list of selected value strings.
    """
    print()
    print(f"  {prompt}")
    if guide:
        print(f"\n      {guide}")
    print()
    for key, (label, _value) in options.items():
        print(f"      {key}) {label}")
    print(f"      {custom_label}")
    print()

    try:
        answer = input("> ").strip().upper()
    except EOFError:
        return []

    if not answer:
        return []

    selected = []
    parts = [p.strip() for p in answer.replace(" ", ",").split(",") if p.strip()]
    for part in parts:
        if part in options:
            selected.append(options[part][1])
        else:
            try:
                custom = input("  > ").strip()
                if custom:
                    selected.append(custom)
            except EOFError:
                pass

    return selected


def _ask_multi_with_supplement(prompt: str, guide: Optional[str], options: dict,
                               supplement_prompt: str, lang: str) -> tuple:
    """Multi-select + supplement text. Returns (selected_keys, selected_values, supplement_text).

    selected_keys: list of option keys (e.g. ["A", "C"])
    selected_values: list of mapped values
    supplement_text: additional free text from user
    """
    print()
    print(f"  {prompt}")
    if guide:
        print(f"\n      {guide}")
    print()
    for key, (label, _value) in options.items():
        print(f"      {key}) {label}")
    print()

    try:
        answer = input("> ").strip().upper()
    except EOFError:
        return ([], [], "")

    if not answer:
        return ([], [], "")

    selected_keys = []
    selected_values = []
    parts = [p.strip() for p in answer.replace(" ", ",").split(",") if p.strip()]
    for part in parts:
        if part in options:
            selected_keys.append(part)
            selected_values.append(options[part][1])

    # Supplement prompt
    supplement = ""
    if supplement_prompt:
        print()
        skip_hint = MESSAGES.get(lang, MESSAGES["en"]).get("supplement_skip", "(Enter to skip)")
        print(f"  {supplement_prompt} {skip_hint}")
        try:
            supplement = input("> ").strip()
        except EOFError:
            supplement = ""

    return (selected_keys, selected_values, supplement)


def _ask_single_with_supplement(prompt: str, guide: Optional[str], options: dict,
                                supplement_prompt: str, lang: str) -> tuple:
    """Single-select + supplement text. Returns (selected_key, selected_value, supplement_text)."""
    print()
    print(f"  {prompt}")
    if guide:
        print(f"\n      {guide}")
    print()
    for key, (label, _value) in options.items():
        print(f"      {key}) {label}")
    print()

    try:
        answer = input("> ").strip().upper()
    except EOFError:
        return ("", "", "")

    if not answer:
        return ("", "", "")

    selected_key = ""
    selected_value = ""
    if answer in options:
        selected_key = answer
        selected_value = options[answer][1]

    # Supplement prompt
    supplement = ""
    if supplement_prompt:
        print()
        skip_hint = MESSAGES.get(lang, MESSAGES["en"]).get("supplement_skip", "(Enter to skip)")
        print(f"  {supplement_prompt} {skip_hint}")
        try:
            supplement = input("> ").strip()
        except EOFError:
            supplement = ""

    return (selected_key, selected_value, supplement)


# ── Dynamic option builders ────────────────────────────────────────────

def _build_context_guide(roles: list, lang: str) -> str:
    """Build combined Q3 guide from selected roles."""
    guides = []
    for role in roles:
        guide_data = ROLE_CONTEXT_GUIDE.get(role, ROLE_CONTEXT_GUIDE["_default"])
        text = guide_data.get(lang, guide_data.get("en", ""))
        if text and text not in guides:
            guides.append(text)
    if not guides:
        fallback = ROLE_CONTEXT_GUIDE["_default"]
        guides.append(fallback.get(lang, fallback.get("en", "")))
    return "\n  ".join(guides)


def _build_stage_options(roles: list, lang: str) -> dict:
    """Build stage options from the highest-priority role.

    Priority: founder_ceo > product_manager > others (first match).
    """
    priority_order = ["founder_ceo", "product_manager", "engineer",
                      "growth_marketing", "sales_bd", "ecommerce"]
    chosen_role = None
    for pri_role in priority_order:
        if pri_role in roles:
            chosen_role = pri_role
            break
    if not chosen_role:
        chosen_role = roles[0] if roles else None

    stage_data = ROLE_STAGES.get(chosen_role, ROLE_STAGES["_default"])
    stages = stage_data.get(lang, stage_data.get("en", []))

    options = {}
    for i, stage in enumerate(stages):
        key = chr(ord("A") + i)
        options[key] = (stage, stage)
    return options


def _build_suggested_domains(roles: list) -> list:
    """Build union of suggested domains for the selected roles."""
    suggested = []
    for role in roles:
        for domain in ROLE_DOMAIN_MAP.get(role, []):
            if domain not in suggested:
                suggested.append(domain)
    return suggested


def _build_domain_options(suggested: list, lang: str) -> dict:
    """Build domain options with suggested ones marked."""
    domain_labels = {
        "Product":      {"en": "Product",      "zh": "产品"},
        "Growth":       {"en": "Growth",        "zh": "增长"},
        "Competitors":  {"en": "Competitors",   "zh": "竞品"},
        "Sales":        {"en": "Sales",         "zh": "销售"},
        "Fundraising":  {"en": "Fundraising",   "zh": "融资"},
        "Hiring":       {"en": "Hiring",        "zh": "招聘"},
        "Finance":      {"en": "Finance",       "zh": "财务"},
        "Operations":   {"en": "Operations",    "zh": "运营"},
        "Customers":    {"en": "Customers",     "zh": "客户"},
        "Catalog":      {"en": "Catalog",       "zh": "商品"},
        "Advertising":  {"en": "Advertising",   "zh": "广告"},
    }
    options = {}
    for i, domain in enumerate(ALL_DOMAINS):
        key = chr(ord("A") + i)
        label_data = domain_labels.get(domain, {"en": domain, "zh": domain})
        label = label_data.get(lang, domain)
        if domain in suggested:
            star = " ★" if lang == "en" else " ★"
            label = f"{label}{star}"
        options[key] = (label, domain)
    return options


def _build_activities_for_domains(domains: list, lang: str) -> dict:
    """Build activity options from selected domains + _general, deduped."""
    seen_values = set()
    options = {}
    idx = 0

    for domain in domains:
        activities = DOMAIN_ACTIVITIES.get(domain, {}).get(lang, [])
        for label, value in activities:
            if value not in seen_values:
                seen_values.add(value)
                key = chr(ord("A") + idx)
                options[key] = (label, value)
                idx += 1
                if idx >= 20:  # max letters
                    break
        if idx >= 20:
            break

    # Add _general activities
    general = DOMAIN_ACTIVITIES.get("_general", {}).get(lang, [])
    for label, value in general:
        if value not in seen_values and idx < 20:
            seen_values.add(value)
            key = chr(ord("A") + idx)
            options[key] = (label, value)
            idx += 1

    return options


def _build_tools_for_roles(roles: list, lang: str) -> dict:
    """Build tool options from selected roles + _general, deduped.

    Tools without a key for the current lang are skipped (language-specific tools).
    """
    seen_labels = set()
    options = {}
    idx = 0

    # Role-specific tools first
    for role in roles:
        tools = ROLE_TOOLS.get(role, [])
        for tool in tools:
            if lang not in tool:
                continue
            label = tool[lang]
            if label not in seen_labels and idx < 20:
                seen_labels.add(label)
                key = chr(ord("A") + idx)
                options[key] = (label, label)
                idx += 1

    # General tools
    for tool in ROLE_TOOLS.get("_general", []):
        if lang not in tool:
            continue
        label = tool[lang]
        if label not in seen_labels and idx < 20:
            seen_labels.add(label)
            key = chr(ord("A") + idx)
            options[key] = (label, label)
            idx += 1

    return options


# ── Core functions ─────────────────────────────────────────────────────

def run_onboarding(install_dir: Path, user_name: str = "") -> dict:
    """Run the interactive onboarding interview (Q0-Q10 dynamic cascade).

    Args:
        install_dir: PMS install directory
        user_name: Pre-provided name (from --name flag), skips Q1 if set

    Returns:
        dict (v2 seeds) with keys:
            version, language, name, roles, roles_supplement, role_context,
            stage, stage_supplement, domains, work_activities, tools,
            tools_supplement, collaboration_style, output_style,
            preferences_and_tools, role_and_context, completed, skipped
    """
    seeds = {
        "version": 2,
        "language": "en",
        "name": user_name,
        "roles": [],
        "roles_supplement": "",
        "role_context": "",
        "stage": "",
        "stage_supplement": "",
        "domains": [],
        "work_activities": "",
        "tools": [],
        "tools_supplement": "",
        "collaboration_style": "",
        "output_style": "",
        "preferences_and_tools": "",
        "role_and_context": "",
        "completed": False,
        "skipped": False,
    }

    # Non-TTY: skip entirely
    if not sys.stdin.isatty():
        seeds["skipped"] = True
        return seeds

    total_qs = 10

    try:
        # Show header (always English)
        print()
        print(MESSAGES["en"]["header"])
        print(MESSAGES["en"]["intro"])

        # ── Q0: Language (always English) ─────────────────────────
        q0 = _get_q("q0_lang", "en")
        _key, lang_value = _ask_options(
            f"[0/{total_qs}] {q0['prompt']}",
            q0.get("guide"),
            q0["options"],
            custom_label="",  # no custom option
        )
        lang = lang_value if lang_value else "en"
        seeds["language"] = lang

        msg_lang = lang if lang in MESSAGES else "en"
        print()
        print(f"  {MESSAGES[msg_lang]['lang_switched']}")

        q_num = 1

        # ── Q1: Name ─────────────────────────────────────────────
        if not user_name:
            q1 = _get_q("q1_name", lang)
            answer = _ask(f"[{q_num}/{total_qs}] {q1['prompt']}", q1.get("guide"))
            if answer:
                seeds["name"] = answer
        else:
            seeds["name"] = user_name
        q_num += 1

        # ── Q2: Role (multi-select + supplement) ─────────────────
        role_options = {}
        for i, (role_key, role_data) in enumerate(ROLES.items()):
            letter = chr(ord("A") + i)
            label = role_data.get(lang, role_data.get("en", role_key))
            role_options[letter] = (label, role_key)

        role_prompt = {
            "en": "What's your role? (multi-select, e.g. A,F)",
            "zh": "你的角色是什么？（多选，如 A,F）",
        }
        role_supplement_prompt = {
            "en": "If the above isn't quite right, describe your actual role:",
            "zh": "如果以上不完全准确，描述你的实际角色：",
        }
        guide = {
            "en": "Enter letters separated by commas:",
            "zh": "输入字母，用逗号分隔：",
        }

        _keys, role_values, role_supplement = _ask_multi_with_supplement(
            f"[{q_num}/{total_qs}] {role_prompt.get(lang, role_prompt['en'])}",
            guide.get(lang, guide["en"]),
            role_options,
            role_supplement_prompt.get(lang, role_supplement_prompt["en"]),
            lang,
        )
        seeds["roles"] = role_values
        seeds["roles_supplement"] = role_supplement
        q_num += 1

        # ── Q3: Work background (free text, role-driven guide) ───
        context_guide = _build_context_guide(role_values, lang)
        context_prompt = {
            "en": "Tell me about your work context.",
            "zh": "简单描述你的工作背景。",
        }
        answer = _ask(
            f"[{q_num}/{total_qs}] {context_prompt.get(lang, context_prompt['en'])}",
            context_guide,
        )
        if answer:
            seeds["role_context"] = answer
        q_num += 1

        # ── Q4: Current stage (single-select + supplement) ───────
        stage_options = _build_stage_options(role_values, lang)
        stage_prompt = {
            "en": "What stage are you at?",
            "zh": "你目前处于什么阶段？",
        }
        stage_supplement_prompt = {
            "en": "Anything to add about your current status?",
            "zh": "补充当前状态：",
        }
        _key, stage_value, stage_supplement = _ask_single_with_supplement(
            f"[{q_num}/{total_qs}] {stage_prompt.get(lang, stage_prompt['en'])}",
            None,
            stage_options,
            stage_supplement_prompt.get(lang, stage_supplement_prompt["en"]),
            lang,
        )
        if stage_value:
            seeds["stage"] = stage_value
        seeds["stage_supplement"] = stage_supplement
        q_num += 1

        # ── Q5: Domains (multi-select + supplement) ──────────────
        suggested = _build_suggested_domains(role_values)
        domain_options = _build_domain_options(suggested, lang)
        domain_prompt = {
            "en": "Which work areas do you need? (★ = recommended for your role)",
            "zh": "你的工作涉及哪些领域？（★ = 根据角色推荐）",
        }
        domain_guide = {
            "en": "Enter letters separated by commas (e.g. A,C,E):",
            "zh": "输入字母，用逗号分隔（如 A,C,E）：",
        }
        domain_supplement_prompt = {
            "en": "Any other areas?",
            "zh": "还有什么领域？",
        }
        _keys, domain_values, domain_supplement = _ask_multi_with_supplement(
            f"[{q_num}/{total_qs}] {domain_prompt.get(lang, domain_prompt['en'])}",
            domain_guide.get(lang, domain_guide["en"]),
            domain_options,
            domain_supplement_prompt.get(lang, domain_supplement_prompt["en"]),
            lang,
        )
        if domain_values:
            seeds["domains"] = domain_values
        elif suggested:
            # Default to suggested if user skipped
            seeds["domains"] = suggested
        q_num += 1

        # ── Q6: Work activities (multi-select + supplement) ──────
        chosen_domains = seeds["domains"] if seeds["domains"] else suggested
        activity_options = _build_activities_for_domains(chosen_domains, lang)
        activity_prompt = {
            "en": "What do you do in a typical week? (multi-select)",
            "zh": "你每周的工作内容？（多选）",
        }
        activity_guide = {
            "en": "Enter letters separated by commas:",
            "zh": "输入字母，用逗号分隔：",
        }
        activity_supplement_prompt = {
            "en": "Anything else you do regularly?",
            "zh": "还有什么常做的事？",
        }
        _keys, activity_values, activity_supplement = _ask_multi_with_supplement(
            f"[{q_num}/{total_qs}] {activity_prompt.get(lang, activity_prompt['en'])}",
            activity_guide.get(lang, activity_guide["en"]),
            activity_options,
            activity_supplement_prompt.get(lang, activity_supplement_prompt["en"]),
            lang,
        )
        # Combine selected + supplement
        all_activities = list(activity_values)
        if activity_supplement:
            all_activities.append(activity_supplement)
        seeds["work_activities"] = ", ".join(all_activities)
        q_num += 1

        # ── Q7: Tools (multi-select + supplement) ────────────────
        tool_options = _build_tools_for_roles(role_values, lang)
        tool_prompt = {
            "en": "What tools do you use? (multi-select)",
            "zh": "你常用什么工具？（多选）",
        }
        tool_guide = {
            "en": "Enter letters separated by commas:",
            "zh": "输入字母，用逗号分隔：",
        }
        tool_supplement_prompt = {
            "en": "Any other tools?",
            "zh": "还用什么工具？",
        }
        _keys, tool_values, tool_supplement = _ask_multi_with_supplement(
            f"[{q_num}/{total_qs}] {tool_prompt.get(lang, tool_prompt['en'])}",
            tool_guide.get(lang, tool_guide["en"]),
            tool_options,
            tool_supplement_prompt.get(lang, tool_supplement_prompt["en"]),
            lang,
        )
        seeds["tools"] = list(tool_values)
        seeds["tools_supplement"] = tool_supplement
        q_num += 1

        # ── Q8: Collaboration style ─────────────────────────────
        q8 = _get_q("q8_style", lang)
        custom_label = MESSAGES[msg_lang].get("custom_option", "E) Custom")
        _key, style_value = _ask_options(
            f"[{q_num}/{total_qs}] {q8['prompt']}",
            q8.get("guide"),
            q8["options"],
            custom_label=custom_label,
        )
        if style_value:
            seeds["collaboration_style"] = style_value
        q_num += 1

        # ── Q9: Output style ────────────────────────────────────
        q9 = _get_q("q9_output", lang)
        custom_label = MESSAGES[msg_lang].get("custom_option", "E) Custom")
        _key, output_value = _ask_options(
            f"[{q_num}/{total_qs}] {q9['prompt']}",
            q9.get("guide"),
            q9["options"],
            custom_label=custom_label,
        )
        if output_value:
            seeds["output_style"] = output_value
        else:
            seeds["output_style"] = "default"
        q_num += 1

        # ── Q10: Preferences and taboos ──────────────────────────
        q10 = _get_q("q10_prefs", lang)
        answer = _ask(f"[{q_num}/{total_qs}] {q10['prompt']}", q10.get("guide"))
        if answer:
            seeds["preferences_and_tools"] = answer

        # ── Auto-generate role_and_context (compat field) ────────
        seeds["role_and_context"] = _build_role_and_context(seeds, lang)

        seeds["completed"] = True

    except KeyboardInterrupt:
        print("\n")
        seeds["skipped"] = True
        return seeds

    return seeds


def _build_role_and_context(seeds: dict, lang: str) -> str:
    """Auto-generate the legacy role_and_context field from v2 seeds."""
    parts = []
    sep = "，" if lang == "zh" else ", "

    # Role labels
    role_labels = []
    for role_key in seeds.get("roles", []):
        role_data = ROLES.get(role_key, {})
        label = role_data.get(lang, role_data.get("en", role_key))
        role_labels.append(label)

    if role_labels:
        parts.append(" / ".join(role_labels))

    supplement = seeds.get("roles_supplement", "")
    if supplement:
        parts.append(f"（{supplement}）" if lang == "zh" else f"({supplement})")

    context = seeds.get("role_context", "")
    if context:
        parts.append(context)

    return sep.join(parts) if parts else ""


# ── File writers ───────────────────────────────────────────────────────

def write_seeds_to_files(install_dir: Path, seeds: dict, lang: str = "en"):
    """Write onboarding answers directly to _me/*.md files.

    Supports both v1 (flat) and v2 (structured) seeds formats.
    Only writes to files that are still at template defaults (using is_at_default).
    """
    me_dir = install_dir / "_me"
    if not me_dir.exists():
        return []

    written_files = []
    is_v2 = seeds.get("version", 1) >= 2

    # Check which fields have content
    has_name = bool(seeds.get("name"))
    has_role = bool(seeds.get("role_and_context"))
    has_roles = bool(seeds.get("roles"))
    has_stage = bool(seeds.get("stage"))
    has_context = bool(seeds.get("role_context"))
    has_work = bool(seeds.get("work_activities"))
    has_style = bool(seeds.get("collaboration_style"))
    has_output = bool(seeds.get("output_style"))
    has_prefs = bool(seeds.get("preferences_and_tools"))
    has_tools = bool(seeds.get("tools"))
    has_domains = bool(seeds.get("domains"))

    has_anything = (has_name or has_role or has_roles or has_work
                    or has_style or has_output or has_prefs or has_tools)

    if not has_anything:
        return written_files

    # ── profile.md ────────────────────────────────────────────────
    profile_path = me_dir / "profile.md"
    if profile_path.exists() and is_at_default(profile_path):
        try:
            content = profile_path.read_text(encoding="utf-8")
            modified = False

            # Name
            if has_name:
                for pattern in ["TBD", "待补充"]:
                    for marker in [f"- 姓名：{pattern}", f"- Name: {pattern}"]:
                        if marker in content:
                            content = content.replace(
                                marker,
                                marker.replace(pattern, seeds["name"]),
                                1,
                            )
                            modified = True
                            break

            # Role — v2 uses structured roles, v1 uses text extraction
            if is_v2 and has_roles:
                role_labels = []
                for role_key in seeds["roles"]:
                    role_data = ROLES.get(role_key, {})
                    label = role_data.get(lang, role_data.get("en", role_key))
                    role_labels.append(label)
                role_label = " / ".join(role_labels)
                supplement = seeds.get("roles_supplement", "")
                if supplement:
                    role_label += f"（{supplement}）" if lang == "zh" else f" ({supplement})"
            elif has_role:
                role_label = _extract_simple_role(seeds["role_and_context"], lang)
            else:
                role_label = ""

            if role_label:
                for marker in ["- 角色：TBD", "- Role: TBD",
                               "- 角色：待补充", "- Role: 待补充",
                               "- 角色：\n", "- Role: \n",
                               "- 角色：", "- Role: "]:
                    if marker in content:
                        if marker.endswith("\n"):
                            if "：" in marker:
                                replacement = marker.rstrip("\n").rsplit("：", 1)[0] + "：" + role_label + "\n"
                            else:
                                replacement = marker.rstrip("\n").rsplit(": ", 1)[0] + ": " + role_label + "\n"
                        else:
                            sep = "：" if "：" in marker else ": "
                            replacement = marker.split(sep)[0] + sep + role_label
                        content = content.replace(marker, replacement, 1)
                        modified = True
                        break

            # Stage — v2 only
            if is_v2 and has_stage:
                stage_text = seeds["stage"]
                supplement = seeds.get("stage_supplement", "")
                if supplement:
                    stage_text += f"（{supplement}）" if lang == "zh" else f" ({supplement})"
                for marker in ["- 当前阶段：\n", "- Current Stage: \n",
                               "- 当前阶段：", "- Current Stage: "]:
                    if marker in content:
                        if marker.endswith("\n"):
                            if "：" in marker:
                                replacement = marker.rstrip("\n").rsplit("：", 1)[0] + "：" + stage_text + "\n"
                            else:
                                replacement = marker.rstrip("\n").rsplit(": ", 1)[0] + ": " + stage_text + "\n"
                        else:
                            sep = "：" if "：" in marker else ": "
                            replacement = marker.split(sep)[0] + sep + stage_text
                        content = content.replace(marker, replacement, 1)
                        modified = True
                        break

            # Projects — v2 uses role_context
            project_text = ""
            if is_v2 and has_context:
                project_text = seeds["role_context"]
            elif has_role:
                project_text = seeds["role_and_context"]

            if project_text:
                for section_header in ["## 产品与项目", "## Products & Projects"]:
                    if section_header in content:
                        idx = content.index(section_header)
                        # Find the placeholder area after the comment
                        rest = content[idx:]
                        # Look for empty placeholder after the section
                        import re
                        pattern = re.escape(section_header) + r'\n<!-- .*? -->\n\n'
                        match = re.search(pattern, rest)
                        if match:
                            old = match.group()
                            new = old + f"- {project_text}\n"
                            content = content[:idx] + rest.replace(old, new, 1)
                            modified = True
                            break

            # Work focus
            if has_work:
                for marker in ["- TBD", "- 待补充"]:
                    for section_header in ["## 当前工作重心", "## Current Work Focus"]:
                        if section_header in content:
                            idx = content.index(section_header)
                            rest = content[idx:]
                            if marker in rest:
                                parts = rest.split(marker, 1)
                                if len(parts) == 2:
                                    content = (
                                        content[:idx]
                                        + parts[0]
                                        + "- " + seeds["work_activities"]
                                        + parts[1]
                                    )
                                    modified = True
                                    break

            if modified:
                profile_path.write_text(content, encoding="utf-8")
                written_files.append("profile.md")
        except IOError:
            pass

    # ── writing-style.md ──────────────────────────────────────────
    style_path = me_dir / "writing-style.md"
    if style_path.exists() and is_at_default(style_path):
        try:
            content = style_path.read_text(encoding="utf-8")
            modified = False

            # Determine one-line summary
            summary_text = ""
            if has_output:
                output_key = seeds["output_style"]
                style_data = OUTPUT_STYLES.get(output_key, {}).get(lang, OUTPUT_STYLES.get(output_key, {}).get("en", {}))
                if style_data:
                    summary_text = style_data.get("summary", "")
            if not summary_text and has_style:
                style = seeds["collaboration_style"]
                style_map_zh = {
                    "direct": "直接高效，减少确认，直奔结果",
                    "thorough": "先理解再产出，注重准确性",
                    "challenger": "对等讨论，主动质疑，帮助发现盲点",
                    "teacher": "边做边学，解释思路和推理过程",
                }
                style_map_en = {
                    "direct": "Direct and efficient, skip confirmations, get to results",
                    "thorough": "Understand first, then deliver, prioritize accuracy",
                    "challenger": "Discuss as equals, proactively challenge ideas, find blind spots",
                    "teacher": "Learn together, explain reasoning and thought process",
                }
                style_map = style_map_zh if lang == "zh" else style_map_en
                summary_text = style_map.get(style, style)

            if summary_text:
                for marker in ["TBD", "待补充"]:
                    for prefix in ["**一句话概括**：", "**One-line summary**: ",
                                   "**一句话概括**:", "**One-line summary**:"]:
                        target = prefix + marker
                        if target in content:
                            content = content.replace(target, prefix + summary_text, 1)
                            modified = True
                            break

            # Expression preferences
            import re
            expr_prefs_parts = []
            if has_output:
                output_key = seeds["output_style"]
                style_data = OUTPUT_STYLES.get(output_key, {}).get(lang, OUTPUT_STYLES.get(output_key, {}).get("en", {}))
                if style_data and style_data.get("expression_preferences"):
                    expr_prefs_parts.append(style_data["expression_preferences"])
            if has_prefs:
                expr_prefs_parts.append(seeds["preferences_and_tools"])

            if expr_prefs_parts:
                prefs_text = "\n".join(expr_prefs_parts)
                for section_name in ["### 表达偏好", "### Expression Preferences"]:
                    if section_name in content:
                        pattern = re.escape(section_name) + r'\n\n.*?(?=\n###|\n---|\Z)'
                        match = re.search(pattern, content, re.DOTALL)
                        if match:
                            old_section = match.group()
                            new_section = f"{section_name}\n\n{prefs_text}"
                            content = content.replace(old_section, new_section, 1)
                            modified = True
                            break

            if modified:
                style_path.write_text(content, encoding="utf-8")
                written_files.append("writing-style.md")
        except IOError:
            pass

    # ── preferences.md ────────────────────────────────────────────
    prefs_path = me_dir / "preferences.md"
    if prefs_path.exists() and is_at_default(prefs_path):
        try:
            content = prefs_path.read_text(encoding="utf-8")
            modified = False

            # Tool preferences — v2 uses structured tools array
            import re
            tools_text = ""
            if is_v2 and has_tools:
                tool_list = list(seeds["tools"])
                supplement = seeds.get("tools_supplement", "")
                if supplement:
                    tool_list.append(supplement)
                tools_text = ", ".join(tool_list)
            elif has_prefs:
                tools_text = seeds["preferences_and_tools"]

            if tools_text:
                for section_header in ["## 工具偏好", "## Tool Preferences"]:
                    if section_header in content:
                        pattern = re.escape(section_header) + r'\n\n- (?:TBD|待补充)'
                        match = re.search(pattern, content)
                        if match:
                            content = content.replace(
                                match.group(),
                                f"{section_header}\n\n- {tools_text}",
                                1,
                            )
                            modified = True
                            break

            # Work preferences
            if has_work:
                work_text = seeds["work_activities"]
                for section_header in ["## 工作偏好", "## Work Preferences"]:
                    if section_header in content:
                        pattern = re.escape(section_header) + r'\n\n- (?:TBD|待补充)'
                        match = re.search(pattern, content)
                        if match:
                            content = content.replace(
                                match.group(),
                                f"{section_header}\n\n- {work_text}",
                                1,
                            )
                            modified = True
                            break

            if modified:
                prefs_path.write_text(content, encoding="utf-8")
                written_files.append("preferences.md")
        except IOError:
            pass

    return written_files


def save_seeds_file(install_dir: Path, seeds: dict):
    """Save seeds as .interview-seeds.json for bootstrap to consume."""
    seeds_path = install_dir / ".interview-seeds.json"
    try:
        seeds_path.write_text(
            json.dumps(seeds, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except IOError as e:
        print(f"  Warning: could not save seeds file: {e}")


def _extract_simple_role(text: str, lang: str) -> str:
    """Extract a role label from user's free-text description (v1 fallback)."""
    text_lower = text.lower()

    role_patterns = {
        "product_manager": ["product manager", "pm", "产品经理", "产品"],
        "developer": ["developer", "engineer", "dev", "开发", "工程师", "程序员"],
        "designer": ["designer", "设计师", "设计"],
        "data_analyst": ["data analyst", "data scientist", "数据分析", "数据"],
        "founder": ["founder", "ceo", "cto", "co-founder", "创始人", "创业"],
        "researcher": ["researcher", "research", "研究员", "研究"],
        "sales": ["sales", "bd", "business development", "销售", "商务"],
        "marketing": ["marketing", "growth", "市场", "增长", "运营"],
        "operations": ["operations", "ops", "运营管理"],
        "ecommerce": ["ecommerce", "e-commerce", "电商", "店铺"],
    }

    role_labels = {
        "product_manager": "产品经理" if lang == "zh" else "Product Manager",
        "developer": "开发者" if lang == "zh" else "Developer",
        "designer": "设计师" if lang == "zh" else "Designer",
        "data_analyst": "数据分析师" if lang == "zh" else "Data Analyst",
        "founder": "创始人/创业者" if lang == "zh" else "Founder / Entrepreneur",
        "researcher": "研究员" if lang == "zh" else "Researcher",
        "sales": "销售/商务" if lang == "zh" else "Sales / Business Dev",
        "marketing": "增长/市场" if lang == "zh" else "Growth / Marketing",
        "operations": "运营" if lang == "zh" else "Operations",
        "ecommerce": "电商" if lang == "zh" else "E-commerce",
    }

    for role_key, patterns in role_patterns.items():
        for pattern in patterns:
            if pattern in text_lower:
                return role_labels[role_key]

    return ""


def print_results(seeds: dict, lang: str = "en"):
    """Print the completion summary."""
    msg_lang = lang if lang in MESSAGES else "en"
    msgs = MESSAGES[msg_lang]

    check_keys = ("name", "role_and_context", "roles", "work_activities",
                  "collaboration_style", "output_style", "preferences_and_tools",
                  "tools", "domains")
    has_anything = any(seeds.get(k) for k in check_keys)

    if seeds.get("skipped"):
        print(msgs["skipped"])
        return

    if not has_anything:
        print(msgs["nothing_written"])
        return

    print()
    print(msgs["done_header"])
    if seeds.get("name") or seeds.get("roles") or seeds.get("role_and_context") or seeds.get("work_activities"):
        print(msgs["done_profile"])
    if seeds.get("collaboration_style") or seeds.get("output_style") or seeds.get("preferences_and_tools"):
        print(msgs["done_style"])
    if seeds.get("tools") or seeds.get("preferences_and_tools") or seeds.get("work_activities"):
        print(msgs["done_prefs"])
    print(msgs["done_bootstrap"])
