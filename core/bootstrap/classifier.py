#!/usr/bin/env python3
"""
Domain classifier for bootstrap learning candidates.

Primary: LLM-based semantic classification via `claude -p`.
Fallback: keyword matching when `claude` CLI is unavailable.

Also provides deduplication against existing lesson files.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional


# Dynamically discover domains from templates/domains directory
def _discover_domains() -> dict[str, dict]:
    """Discover available domains from templates/domains directory.

    Returns:
        Dict mapping domain name to {path, prefix}
    """
    # Find templates/domains directory
    script_dir = Path(__file__).parent
    repo_root = script_dir.parent.parent
    domains_dir = repo_root / "templates" / "domains"

    if not domains_dir.exists():
        # Fallback to hardcoded domains if templates not found
        return {
            "product": {"path": "Product/PRD/CLAUDE.md", "prefix": "L"},
            "growth": {"path": "Growth/CLAUDE.md", "prefix": "GR"},
        }

    domains = {}
    for domain_path in sorted(domains_dir.iterdir()):
        if not domain_path.is_dir() or domain_path.name.startswith('.'):
            continue

        domain_name = domain_path.name.lower()

        # Determine target path and prefix based on domain name
        if domain_name == "product":
            domains[domain_name] = {"path": "Product/PRD/CLAUDE.md", "prefix": "L"}
        elif domain_name == "growth":
            domains[domain_name] = {"path": "Growth/CLAUDE.md", "prefix": "GR"}
        else:
            # For other domains, use capitalized name
            cap_name = domain_path.name
            domains[domain_name] = {
                "path": f"{cap_name}/CLAUDE.md",
                "prefix": domain_name[:2].upper()
            }

    return domains


# Domain → target file path (relative to install_dir) + ID prefix
DOMAIN_TARGETS = _discover_domains()

# ── Keyword fallback tables (used when LLM is unavailable) ──

DOMAIN_KEYWORDS = {
    "product": [
        "PRD", "产品", "需求", "功能", "交互", "界面", "信息架构",
        "概要表", "功能总览", "边界场景", "模型故事", "product",
        "requirement", "feature", "design", "user flow", "edge case",
        "用户流程", "异常处理", "状态", "组件",
    ],
    "growth": [
        "增长", "获客", "SEO", "营销", "KOL", "转化", "留存", "漏斗",
        "CAC", "LTV", "渠道", "内容营销", "growth", "acquisition",
        "marketing", "conversion", "retention", "funnel",
    ],
    "advertising": [
        "广告", "投放", "ROI", "CPC", "CPM", "广告创意", "广告优化",
        "advertising", "ad campaign", "ad creative",
    ],
    "competitors": [
        "竞品", "竞争", "对手", "市场定位", "差异化", "competitor",
        "competitive analysis", "market positioning",
    ],
    "customers": [
        "用户研究", "用户反馈", "客户成功", "客户满意度", "NPS",
        "customer research", "user feedback", "customer success",
    ],
    "finance": [
        "财务", "成本", "收入", "利润", "预算", "ROI", "finance",
        "financial planning", "cost control", "revenue model",
    ],
    "fundraising": [
        "融资", "投资人", "估值", "pitch", "term sheet", "fundraising",
        "investor", "valuation",
    ],
    "hiring": [
        "招聘", "面试", "团队建设", "人才", "hiring", "recruitment",
        "interview", "team building",
    ],
    "operations": [
        "运营", "流程", "效率", "工具", "operations", "process",
        "efficiency", "workflow",
    ],
    "sales": [
        "销售", "客户开发", "成交", "销售策略", "sales", "customer development",
        "closing", "sales strategy",
    ],
    "catalog": [
        "目录", "SKU", "分类", "catalog", "taxonomy", "categorization",
    ],
}

STRONG_SIGNALS = {
    "product": ["PRD", "prd"],
    "growth": ["SEO", "seo", "KOL", "kol"],
}


# ── Public API ───────────────────────────────────────────


def classify_lessons_semantic(candidates: list[dict]) -> dict[str, list]:
    """Classify learning candidates using LLM semantic understanding.

    Tries `claude -p` for intelligent classification.
    Falls back to keyword matching if LLM is unavailable.

    Returns:
        {"general": [...], "product": [...], "growth": [...], ...}
        (includes all discovered domains)
    """
    if not candidates:
        result = {"general": []}
        for domain in DOMAIN_TARGETS.keys():
            result[domain] = []
        return result

    result = _classify_with_llm(candidates)
    if result is not None:
        return result

    # Fallback to keyword matching
    return classify_lessons(candidates)


def classify_lessons(candidates: list[dict]) -> dict[str, list]:
    """Classify learning candidates using keyword matching (fallback).

    Logic:
    1. Check strong signals first (single keyword enough, e.g. "PRD" → product)
    2. Count keyword hits per domain (case-insensitive), >= 2 hits → assign
    3. Otherwise → general

    Returns:
        {"general": [...], "product": [...], "growth": [...], ...}
        (includes all discovered domains)
    """
    # Initialize result with all discovered domains
    result = {"general": []}
    for domain in DOMAIN_TARGETS.keys():
        result[domain] = []

    for candidate in candidates:
        parts = [candidate.get("summary", "")]
        evidence = candidate.get("evidence", [])
        if isinstance(evidence, list):
            parts.extend(str(v) for v in evidence)
        elif isinstance(evidence, str):
            parts.append(evidence)
        text = " ".join(parts)

        # Check strong signals first (single hit is enough)
        strong_match = None
        for domain, signals in STRONG_SIGNALS.items():
            for signal in signals:
                if signal in text:
                    strong_match = domain
                    break
            if strong_match:
                break

        if strong_match:
            result[strong_match].append(candidate)
            continue

        # Standard keyword scoring (need >= 2 hits)
        scores = {}
        for domain, keywords in DOMAIN_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw.lower() in text.lower())
            if score >= 2:
                scores[domain] = score

        if scores:
            best_domain = max(scores, key=scores.get)
            result[best_domain].append(candidate)
        else:
            result["general"].append(candidate)

    return result


# ── LLM classification ───────────────────────────────────


_CLASSIFY_PROMPT = """You are a lesson distillation expert. Your job is to take raw learning signals extracted from conversation history and turn them into actionable, reusable lessons — the kind that can genuinely improve future work.

## What makes a GOOD lesson

A good lesson is:
- **Actionable**: Tells you WHAT to do differently, not just that something happened
- **Distilled**: Captures the insight, not the raw conversation
- **Reusable**: Applicable beyond the specific context it came from
- **Concise**: One clear statement, not a transcript excerpt

Examples of GOOD lessons:
- "PRD 写不顺时，问题通常不在'写'而在上游的'想'。解法：先跑预思考再动笔"
- "框架型产品的核心设计决策是选对分类维度，用'换维度后信息是否重组'来测试"
- "做竞品分析前必须先调研竞品的实际集成能力，不能凭直觉假设竞品做不到"
- "在规划阶段过早打断会导致工作未完成，应该让 Agent 完成规划或明确要求立即实施"
- "网络配置问题会反复阻碍 git 操作，应在操作前检查代理设置和 HTTP 版本兼容性"

## What to KEEP vs DISCARD

**KEEP and distill:**
- Correction sequences that reveal a pattern (e.g., "模块划分要做顶层抽象")
- Framework creation signals (design principles, rules, patterns)
- Friction points from insights (workflow blockers, pain points) → convert to lessons about what to avoid/improve
- Big wins from insights (successful patterns, strengths) → convert to lessons about what to maintain/replicate
- Explicit lessons stated by the user
- Retry patterns IF they reveal a systemic issue (e.g., "多次重试因初始指令不够具体")

**DISCARD:**
- Pure system noise: "This session is being continued from a previous conversation"
- Vague complaints without context: "这块不对" (no explanation of what's wrong)
- Headings without content: "Framework: **创建规则：**" (just a title)
- Single retry without pattern: "User requested retry 2 times" (unless part of a larger pattern)

## Your task

For each raw candidate below, decide:
1. **DISCARD** if it has no actionable value (pure noise, vague complaints, headings without content)
2. **DISTILL** if there's a real insight — rewrite it as a concise, actionable lesson
3. **CLASSIFY** into product / growth / general

Domains:
- **product**: PRD writing methodology, product design, feature design, information architecture, interaction design, module structure, error handling design
- **growth**: User acquisition, SEO, marketing, conversion, retention, growth strategy, KOL, content marketing
- **general**: Cross-domain practices — writing methodology, tool usage, collaboration, thinking frameworks, workflow optimization

## Raw candidates

{candidates_text}

## Output

Output a JSON array of distilled lessons. Only include candidates worth keeping.
Each item: {{"index": 0, "domain": "product", "summary": "Distilled lesson text", "impact": "Why this matters"}}

- "summary" must be a DISTILLED, ACTIONABLE lesson (NOT the raw text)
- "impact" is a brief note on why this lesson matters
- Skip worthless candidates entirely (do not include them)
- Be generous with friction_point type candidates - they come from behavioral analysis and are usually valuable

Output ONLY the JSON array, nothing else."""


def _classify_with_llm(candidates: list[dict]) -> Optional[dict[str, list]]:
    """Try to distill, filter, and classify candidates using claude -p.

    The LLM does three things:
    1. Filters out low-value signals (retries, vague complaints, noise)
    2. Distills raw signals into actionable lessons
    3. Classifies into product/growth/general

    Returns classified dict or None if LLM is unavailable.
    """
    # Build candidate descriptions for the prompt
    lines = []
    for i, c in enumerate(candidates):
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
    prompt = _CLASSIFY_PROMPT.format(candidates_text=candidates_text)

    try:
        # Unset CLAUDECODE to allow nested invocation
        env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
        proc = subprocess.run(
            ["claude", "-p", prompt, "--output-format", "json"],
            capture_output=True,
            text=True,
            timeout=90,
            env=env,
            stdin=subprocess.DEVNULL,
        )

        if proc.returncode != 0:
            print("    classifier: claude -p failed, using keyword fallback", file=sys.stderr)
            return None

        output = proc.stdout.strip()
        if not output:
            return None

        # Parse response — may be wrapped in {"result": "..."} by claude CLI
        parsed = _parse_llm_response(output)
        if parsed is None:
            print("    classifier: failed to parse LLM response, using keyword fallback", file=sys.stderr)
            print(f"    classifier: output preview: {output[:200]}", file=sys.stderr)
            return None

        # Convert distilled lessons array to domain→candidates lists
        result = {"general": [], "product": [], "growth": []}
        valid_domains = {"general", "product", "growth"}

        # parsed should be a list of {"index": N, "domain": "...", "summary": "...", "impact": "..."}
        if not isinstance(parsed, list):
            print("    classifier: unexpected response format, using keyword fallback", file=sys.stderr)
            print(f"    classifier: parsed type: {type(parsed)}, content: {str(parsed)[:200]}", file=sys.stderr)
            return None

        for item in parsed:
            if not isinstance(item, dict):
                continue
            domain = item.get("domain", "general")
            if domain not in valid_domains:
                domain = "general"

            # Build a distilled candidate with the LLM's improved summary
            distilled = {
                "summary": item.get("summary", ""),
                "type": item.get("impact", "bootstrap analysis"),
                "confidence": "high",
                "source": "bootstrap分析",
            }
            if distilled["summary"]:
                result[domain].append(distilled)

        total = sum(len(v) for v in result.values())
        print(f"    classifier: LLM distilled {total} lessons from {len(candidates)} candidates "
              f"(product={len(result['product'])}, growth={len(result['growth'])}, "
              f"general={len(result['general'])})", file=sys.stderr)

        return result

    except FileNotFoundError:
        return None
    except subprocess.TimeoutExpired:
        print("    classifier: claude -p timed out (90s), using keyword fallback", file=sys.stderr)
        return None
    except Exception as e:
        print(f"    classifier: error: {e}, using keyword fallback", file=sys.stderr)
        return None


def _parse_llm_response(output: str) -> Optional[list | dict]:
    """Parse LLM response, handling various wrapping formats.

    Returns a list (distilled lessons) or dict (legacy index→domain mapping).
    """
    # Direct parse
    try:
        parsed = json.loads(output)
        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict):
            # May be wrapped in {"result": "..."} by claude --output-format json
            if "result" in parsed and isinstance(parsed["result"], str):
                try:
                    inner = json.loads(parsed["result"])
                    if isinstance(inner, (list, dict)):
                        return inner
                except json.JSONDecodeError:
                    return _extract_json(parsed["result"])
            if all(isinstance(v, str) for v in parsed.values()):
                return parsed
    except json.JSONDecodeError:
        pass

    # Try to extract from text
    return _extract_json(output)


def _extract_json(text: str) -> Optional[list | dict]:
    """Extract a JSON object or array from text that may have extra content."""
    # Try markdown code fence
    fence_match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', text, re.DOTALL)
    if fence_match:
        try:
            result = json.loads(fence_match.group(1))
            if isinstance(result, (list, dict)):
                return result
        except json.JSONDecodeError:
            pass

    # Try outermost [ ] (array) or { } (object)
    for open_ch, close_ch in [('[', ']'), ('{', '}')]:
        start = text.find(open_ch)
        if start >= 0:
            depth = 0
            for i in range(start, len(text)):
                if text[i] == open_ch:
                    depth += 1
                elif text[i] == close_ch:
                    depth -= 1
                    if depth == 0:
                        try:
                            result = json.loads(text[start:i+1])
                            if isinstance(result, (list, dict)):
                                return result
                        except json.JSONDecodeError:
                            pass
                        break

    return None


# ── Deduplication ────────────────────────────────────────


def deduplicate_against_file(
    lessons: list[dict], file_path: str | Path, prefix: str
) -> tuple[list[dict], int]:
    """Deduplicate lessons against existing entries in a target file.

    Reads the target file, extracts existing lesson text for rows matching
    the given prefix pattern, and filters out candidates whose summary
    has > 60% overlap with any existing lesson.

    Also determines the next available ID number.

    Args:
        lessons: List of candidate lesson dicts.
        file_path: Path to the target file (e.g., CLAUDE.md or lessons.md).
        prefix: ID prefix to look for (e.g., "L", "GR", "G").

    Returns:
        (filtered_lessons, next_id) where next_id is max_existing + 1.
    """
    path = Path(file_path)
    if not path.exists():
        return lessons, 1

    try:
        content = path.read_text(encoding="utf-8")
    except IOError:
        return lessons, 1

    # Extract existing lesson texts and IDs
    existing_texts: list[str] = []
    max_id = 0
    pattern = re.compile(
        rf'^\|\s*{re.escape(prefix)}(\d+)\s*\|([^|]+)', re.MULTILINE
    )
    for m in pattern.finditer(content):
        num = int(m.group(1))
        text = m.group(2).strip()
        # Skip placeholder rows — don't count them for max_id either
        if "_待补充_" in text or text in ("—", "TBD", "_TBD_"):
            continue
        max_id = max(max_id, num)
        existing_texts.append(text)

    next_id = max_id + 1 if max_id > 0 else 1

    if not existing_texts:
        return lessons, next_id

    # Filter by overlap (word-level for Latin text, char-level for CJK)
    filtered = []
    for lesson in lessons:
        summary = lesson.get("summary", "")
        if not summary:
            continue

        is_dup = False
        for existing_text in existing_texts:
            if _text_overlap(summary, existing_text) > 0.6:
                is_dup = True
                break

        if not is_dup:
            filtered.append(lesson)

    return filtered, next_id


def _has_cjk(text: str) -> bool:
    """Check if text contains CJK characters."""
    for ch in text:
        if '\u4e00' <= ch <= '\u9fff':
            return True
    return False


def _text_overlap(text_a: str, text_b: str) -> float:
    """Calculate overlap ratio between two texts.

    Uses character bigrams for CJK text, word tokens for Latin text.
    """
    if _has_cjk(text_a) or _has_cjk(text_b):
        tokens_a = set(_bigrams(text_a))
        tokens_b = set(_bigrams(text_b))
    else:
        tokens_a = set(text_a.lower().split())
        tokens_b = set(text_b.lower().split())

    if not tokens_a:
        return 0.0

    intersection = tokens_a & tokens_b
    return len(intersection) / max(len(tokens_a), 1)


def _bigrams(text: str) -> list[str]:
    """Generate character bigrams from text, ignoring whitespace and punctuation."""
    cleaned = re.sub(r'[\s\|\\/_\-—，。、；：！？]', '', text)
    return [cleaned[i:i+2] for i in range(len(cleaned) - 1)]
