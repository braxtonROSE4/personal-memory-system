#!/usr/bin/env python3
"""
Evidence bundle schema — structured data from Phase 1 extraction.

Serializes to ~30KB text for claude -p input.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Optional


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
                if value and key not in ("completed", "skipped"):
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

        # 2. Project distribution (role signals)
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
        for i, sample in enumerate(self.user_message_samples[:30], 1):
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
