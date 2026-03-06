#!/usr/bin/env python3
"""
Evidence bundle schema — structured data from Phase 1 extraction.

Serializes to ~30KB text for claude -p input.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Optional


# Human-readable labels for onboarding role keys
_ROLE_LABELS = {
    "product_manager": "Product Manager / 产品经理",
    "engineer": "Engineer / Developer / 工程师",
    "designer": "Designer / 设计师",
    "growth_marketing": "Growth / Marketing / 增长市场",
    "sales_bd": "Sales / Business Dev / 销售商务",
    "founder_ceo": "Founder / CEO / 创始人",
    "ecommerce": "E-commerce / 电商",
    "operations": "Operations / 运营",
    "data_analyst": "Data Analyst / 数据分析",
    "researcher": "Researcher / 研究员",
}


@dataclass
class EvidenceBundle:
    """Structured evidence extracted from conversation history."""

    # Identity
    user_name: str = ""
    detected_language: str = "en"  # "zh" | "en"

    # Role signals
    project_distribution: dict = field(default_factory=dict)  # {project: count}
    topic_keywords: dict = field(default_factory=dict)  # {keyword: frequency}

    # Writing style signals
    user_message_samples: list = field(default_factory=list)  # 20-30 representative messages
    avg_message_length: float = 0.0
    language_mix: dict = field(default_factory=dict)  # {"zh": 0.8, "en": 0.2}

    # Learning candidates
    learning_candidates: list = field(default_factory=list)  # transcript_analysis output

    # Project context & tool signals
    project_contexts: dict = field(default_factory=dict)    # {project_name: CLAUDE.md excerpt}
    tool_usage: dict = field(default_factory=dict)           # {tool_name: count}
    file_extensions: dict = field(default_factory=dict)      # {ext: count}
    tech_stack: list = field(default_factory=list)            # ["TypeScript", "Python", ...]
    work_type_signals: dict = field(default_factory=dict)    # {"coding": 60, "research": 15}
    session_topics: list = field(default_factory=list)        # [{user_intent, assistant_summary}]

    # Usage patterns
    usage_stats: dict = field(default_factory=dict)
    active_projects: list = field(default_factory=list)  # recently active projects
    plan_summaries: list = field(default_factory=list)  # plan file titles

    # Temporal patterns
    total_messages: int = 0
    date_range: dict = field(default_factory=dict)  # {"earliest": ..., "latest": ...}
    temporal_patterns: dict = field(default_factory=dict)  # active hours, frequency

    # Sampled sessions metadata
    sessions_sampled: int = 0
    sessions_total: int = 0

    # User self-description (from onboarding interview)
    user_seeds: dict = field(default_factory=dict)

    # Insights data (from /insights command analysis)
    insights_summary: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return asdict(self)

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    def to_prompt_context(self) -> str:
        """Serialize to ~30KB structured text for claude -p input.

        Organized by signal type for easy LLM consumption.
        """
        sections = []

        # 0. User self-description (highest priority)
        if self.user_seeds:
            sections.append("=" * 60)
            sections.append("USER SELF-DESCRIPTION (from onboarding interview)")
            sections.append("=" * 60)
            sections.append("⚠️ THIS HAS THE HIGHEST PRIORITY — the user described themselves directly.")
            sections.append("Use this as ground truth. History analysis should supplement, not contradict.")
            sections.append("")
            for key, value in self.user_seeds.items():
                if not value or key in ("completed", "skipped", "version"):
                    continue
                if key == "roles" and isinstance(value, list):
                    labels = [_ROLE_LABELS.get(r, r) for r in value]
                    sections.append(f"  roles: {', '.join(labels)}")
                    sections.append(
                        f"  ⚠️ User selected ALL {len(value)} roles above. "
                        f"Do NOT merge or reduce them in the profile."
                    )
                else:
                    sections.append(f"  {key}: {value}")
            sections.append("")

        # 1. Overview
        sections.append("=" * 60)
        sections.append("USER CONVERSATION HISTORY ANALYSIS")
        sections.append("=" * 60)
        sections.append("")
        if self.user_name:
            sections.append(f"User name: {self.user_name}")
        sections.append(f"Detected primary language: {self.detected_language}")
        sections.append(f"Total messages analyzed: {self.total_messages}")
        sections.append(f"Sessions sampled: {self.sessions_sampled} / {self.sessions_total}")
        if self.date_range:
            sections.append(f"Date range: {self.date_range.get('earliest', '?')} to {self.date_range.get('latest', '?')}")
        sections.append("")

        # 2. Project descriptions (highest signal for project understanding)
        if self.project_contexts:
            sections.append("-" * 40)
            sections.append("PROJECT DESCRIPTIONS (from CLAUDE.md — HIGHEST signal source)")
            sections.append("⚠️ Use these descriptions as primary source for understanding each project.")
            sections.append("-" * 40)
            for proj_name, excerpt in self.project_contexts.items():
                truncated = excerpt[:500] if len(excerpt) > 500 else excerpt
                sections.append(f"  [{proj_name}]:")
                for line in truncated.split("\n"):
                    sections.append(f"    {line}")
                sections.append("")

        # 3. Technology & tools
        if self.tech_stack or self.file_extensions:
            sections.append("-" * 40)
            sections.append("TECHNOLOGY & TOOLS (use as evidence for role inference)")
            sections.append("-" * 40)
            if self.tech_stack:
                sections.append(f"  Tech stack: {', '.join(self.tech_stack)}")
            if self.file_extensions:
                sorted_ext = sorted(
                    self.file_extensions.items(),
                    key=lambda x: x[1],
                    reverse=True,
                )
                top_ext = [f".{ext}({cnt})" for ext, cnt in sorted_ext[:10]]
                sections.append(f"  File extensions (top 10): {', '.join(top_ext)}")
            sections.append("")

        # 4. Work type distribution
        if self.work_type_signals:
            sections.append("-" * 40)
            sections.append("WORK TYPE DISTRIBUTION")
            sections.append("-" * 40)
            total = sum(self.work_type_signals.values()) or 1
            sorted_types = sorted(
                self.work_type_signals.items(),
                key=lambda x: x[1],
                reverse=True,
            )
            for wtype, count in sorted_types:
                pct = count / total * 100
                sections.append(f"  {wtype}: {count} ({pct:.0f}%)")
            sections.append("")

        # 5. Session topics
        if self.session_topics:
            sections.append("-" * 40)
            sections.append("SESSION TOPICS (user intent + assistant summary per session)")
            sections.append("-" * 40)
            for i, topic in enumerate(self.session_topics[:15], 1):
                intent = topic.get("user_intent", "")
                summary = topic.get("assistant_summary", "")
                sections.append(f"  [{i}] Intent: {intent}")
                if summary:
                    sections.append(f"      Summary: {summary}")
                sections.append("")

        # 6. Project distribution (role signals)
        sections.append("-" * 40)
        sections.append("PROJECT DISTRIBUTION (what the user works on)")
        sections.append("Note: Project names have been normalized to human-readable form.")
        sections.append("-" * 40)
        if self.project_distribution:
            sorted_projects = sorted(
                self.project_distribution.items(),
                key=lambda x: x[1],
                reverse=True,
            )
            for project, count in sorted_projects[:20]:
                sections.append(f"  {project}: {count} messages")
        else:
            sections.append("  No project data available")
        sections.append("")

        # 3. Active projects (recent)
        if self.active_projects:
            sections.append("Recently active projects (last 2 weeks):")
            for p in self.active_projects[:10]:
                sections.append(f"  - {p}")
            sections.append("")

        # 4. Topic keywords
        sections.append("-" * 40)
        sections.append("TOPIC KEYWORDS (high frequency)")
        sections.append("-" * 40)
        if self.topic_keywords:
            sorted_kw = sorted(
                self.topic_keywords.items(),
                key=lambda x: x[1],
                reverse=True,
            )
            for kw, freq in sorted_kw[:50]:
                sections.append(f"  {kw}: {freq}")
        else:
            sections.append("  No keyword data available")
        sections.append("")

        # 5. Language mix
        sections.append("-" * 40)
        sections.append("LANGUAGE ANALYSIS")
        sections.append("-" * 40)
        if self.language_mix:
            for lang, ratio in self.language_mix.items():
                sections.append(f"  {lang}: {ratio:.1%}")
        sections.append(f"Average message length: {self.avg_message_length:.0f} chars")
        sections.append("")

        # 6. Writing samples
        sections.append("-" * 40)
        sections.append("USER MESSAGE SAMPLES (representative)")
        sections.append("-" * 40)
        for i, sample in enumerate(self.user_message_samples[:20], 1):
            # Truncate very long samples
            if len(sample) > 300:
                sample = sample[:300] + "..."
            sections.append(f"  [{i}] {sample}")
            sections.append("")

        # 7. Plan summaries
        if self.plan_summaries:
            sections.append("-" * 40)
            sections.append("PLAN FILE TITLES (work themes)")
            sections.append("-" * 40)
            for title in self.plan_summaries[:20]:
                sections.append(f"  - {title}")
            sections.append("")

        # 8. Learning candidates
        if self.learning_candidates:
            sections.append("-" * 40)
            sections.append("LEARNING SIGNAL CANDIDATES")
            sections.append("-" * 40)
            for i, candidate in enumerate(self.learning_candidates[:20], 1):
                ctype = candidate.get("type", "unknown")
                summary = candidate.get("summary", "")
                confidence = candidate.get("confidence", "")
                evidence = candidate.get("evidence", "")
                sections.append(f"  [{i}] type={ctype}, confidence={confidence}")
                sections.append(f"      summary: {summary}")
                if evidence:
                    sections.append(f"      evidence: {evidence[:200]}")
                sections.append("")

        # 9. Usage stats
        if self.usage_stats:
            sections.append("-" * 40)
            sections.append("USAGE STATISTICS")
            sections.append("-" * 40)
            for key, value in self.usage_stats.items():
                sections.append(f"  {key}: {value}")
            sections.append("")

        # 10. Temporal patterns
        if self.temporal_patterns:
            sections.append("-" * 40)
            sections.append("TEMPORAL PATTERNS")
            sections.append("-" * 40)
            for key, value in self.temporal_patterns.items():
                sections.append(f"  {key}: {value}")
            sections.append("")

        # 11. Claude Code Insights (behavioral patterns)
        if self.insights_summary:
            sections.append("=" * 60)
            sections.append("CLAUDE CODE INSIGHTS (behavioral patterns)")
            sections.append("=" * 60)
            sections.append("⚠️ This data comes from Claude Code's /insights analysis.")
            sections.append("Use it to understand user's work patterns and pain points.")
            sections.append("")

            # At a glance
            at_glance = self.insights_summary.get("at_a_glance", {})
            if at_glance:
                sections.append("At a Glance:")
                if at_glance.get("working"):
                    sections.append("  What's working:")
                    for item in at_glance["working"][:5]:
                        sections.append(f"    - {item[:150]}")
                if at_glance.get("hindering"):
                    sections.append("  What's hindering:")
                    for item in at_glance["hindering"][:5]:
                        sections.append(f"    - {item[:150]}")
                if at_glance.get("quick_wins"):
                    sections.append("  Quick wins:")
                    for item in at_glance["quick_wins"][:5]:
                        sections.append(f"    - {item[:150]}")
                sections.append("")

            # Project areas
            project_areas = self.insights_summary.get("project_areas", [])
            if project_areas:
                sections.append("Project Areas (from insights):")
                for proj in project_areas[:5]:
                    name = proj.get("name", "")
                    desc = proj.get("description", "")
                    if desc:
                        sections.append(f"  - {name}: {desc[:200]}")
                    else:
                        sections.append(f"  - {name}")
                sections.append("")

            # Friction points
            friction = self.insights_summary.get("friction_points", [])
            if friction:
                sections.append("Friction Points:")
                for fp in friction[:3]:
                    cat = fp.get("category", "")
                    desc = fp.get("description", "")
                    sections.append(f"  [{cat}] {desc[:200]}")
                sections.append("")

            # Big wins
            wins = self.insights_summary.get("big_wins", [])
            if wins:
                sections.append("Big Wins:")
                for win in wins[:3]:
                    title = win.get("title", "")
                    desc = win.get("description", "")
                    if desc:
                        sections.append(f"  - {title}: {desc[:150]}")
                    else:
                        sections.append(f"  - {title}")
                sections.append("")

            # Usage stats
            stats = self.insights_summary.get("usage_stats", {})
            if stats:
                sections.append("Usage Statistics:")
                for key, value in list(stats.items())[:5]:
                    sections.append(f"  {key}: {value}")
                sections.append("")

        result = "\n".join(sections)

        # Safety check: keep under 40KB
        if len(result) > 40000:
            result = result[:39000] + "\n\n[... truncated to fit size limit ...]"

        return result

    @classmethod
    def from_dict(cls, data: dict) -> EvidenceBundle:
        """Create from dictionary."""
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)

    @classmethod
    def from_json(cls, json_str: str) -> EvidenceBundle:
        """Create from JSON string."""
        return cls.from_dict(json.loads(json_str))
