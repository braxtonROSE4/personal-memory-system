#!/usr/bin/env python3
"""
Insights parser — extract structured data from Claude Code's /insights report.

Parses ~/.claude/usage-data/report.html to extract:
- At a glance summary (working/hindering/quick_wins)
- Project areas
- Friction points
- Big wins
- Usage statistics
"""
from __future__ import annotations

import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional


def get_insights_summary(claude_dir: Path) -> Optional[dict]:
    """Extract insights summary from report.html.

    Args:
        claude_dir: Path to ~/.claude directory

    Returns:
        Dict with keys: at_a_glance, project_areas, friction_points, big_wins, usage_stats
        None if data is unavailable or stale
    """
    report_path = claude_dir / "usage-data" / "report.html"

    if not report_path.exists():
        return None

    # Check freshness (< 7 days)
    mtime = datetime.fromtimestamp(report_path.stat().st_mtime)
    age = datetime.now() - mtime
    if age > timedelta(days=7):
        print(f"    ℹ Insights data is stale ({age.days} days old), run /insights to refresh",
              file=sys.stderr)
        return None

    try:
        html = report_path.read_text(encoding="utf-8")
        return _parse_insights_html(html)
    except Exception as e:
        print(f"    ⚠ Failed to parse insights HTML: {e}", file=sys.stderr)
        return None


def _parse_insights_html(html: str) -> dict:
    """Parse HTML and extract structured data."""
    return {
        "at_a_glance": _extract_at_a_glance(html),
        "project_areas": _extract_project_areas(html),
        "friction_points": _extract_friction_points(html),
        "big_wins": _extract_big_wins(html),
        "usage_stats": _extract_usage_stats(html),
    }


def _extract_at_a_glance(html: str) -> dict:
    """Extract 'At a Glance' summary section.

    Returns dict with keys: working, hindering, quick_wins
    """
    result = {"working": [], "hindering": [], "quick_wins": []}

    # Find the "At a Glance" section - look for the glance-title div
    glance_match = re.search(
        r'<div[^>]*class="glance-title"[^>]*>At a Glance</div>\s*<div[^>]*class="glance-sections"[^>]*>(.*?)</div>\s*</div>',
        html,
        re.DOTALL | re.IGNORECASE
    )
    if not glance_match:
        # Fallback: try h2 heading format
        glance_match = re.search(
            r'<h2[^>]*>At a Glance</h2>(.*?)(?:<h2|<nav)',
            html,
            re.DOTALL | re.IGNORECASE
        )
        if not glance_match:
            return result

    section = glance_match.group(1)

    # Extract "What's working" - look for glance-section divs
    working_match = re.search(
        r'<div[^>]*class="glance-section"[^>]*><strong>What.*?s working:?</strong>\s*(.*?)</div>',
        section,
        re.DOTALL | re.IGNORECASE
    )
    if working_match:
        text = _clean_html(working_match.group(1))
        if text:
            result["working"] = [text]
    else:
        # Fallback: ul/li format
        working_match = re.search(
            r'What.*?s working.*?<ul[^>]*>(.*?)</ul>',
            section,
            re.DOTALL | re.IGNORECASE
        )
        if working_match:
            items = re.findall(r'<li[^>]*>(.*?)</li>', working_match.group(1), re.DOTALL)
            result["working"] = [_clean_html(item) for item in items]

    # Extract "What's hindering"
    hindering_match = re.search(
        r'<div[^>]*class="glance-section"[^>]*><strong>What.*?s hindering.*?:?</strong>\s*(.*?)</div>',
        section,
        re.DOTALL | re.IGNORECASE
    )
    if hindering_match:
        text = _clean_html(hindering_match.group(1))
        if text:
            result["hindering"] = [text]
    else:
        # Fallback: ul/li format
        hindering_match = re.search(
            r'What.*?s hindering.*?<ul[^>]*>(.*?)</ul>',
            section,
            re.DOTALL | re.IGNORECASE
        )
        if hindering_match:
            items = re.findall(r'<li[^>]*>(.*?)</li>', hindering_match.group(1), re.DOTALL)
            result["hindering"] = [_clean_html(item) for item in items]

    # Extract "Quick wins"
    quick_match = re.search(
        r'<div[^>]*class="glance-section"[^>]*><strong>Quick wins.*?:?</strong>\s*(.*?)</div>',
        section,
        re.DOTALL | re.IGNORECASE
    )
    if quick_match:
        text = _clean_html(quick_match.group(1))
        if text:
            result["quick_wins"] = [text]
    else:
        # Fallback: ul/li format
        quick_match = re.search(
            r'Quick wins.*?<ul[^>]*>(.*?)</ul>',
            section,
            re.DOTALL | re.IGNORECASE
        )
        if quick_match:
            items = re.findall(r'<li[^>]*>(.*?)</li>', quick_match.group(1), re.DOTALL)
            result["quick_wins"] = [_clean_html(item) for item in items]

    return result


def _extract_project_areas(html: str) -> list[dict]:
    """Extract project areas with names and descriptions.

    Returns list of dicts: [{"name": str, "description": str}, ...]
    """
    projects = []

    # Find the "What You Work On" section - look for the entire section until next h2
    section_match = re.search(
        r'<h2[^>]*id="section-work"[^>]*>.*?</h2>(.*?)(?:<h2[^>]*id=|$)',
        html,
        re.DOTALL | re.IGNORECASE
    )
    if not section_match:
        # Fallback: try standard heading format
        section_match = re.search(
            r'<h2[^>]*>(?:What You Work On|Project Areas|Main Work Areas)</h2>(.*?)(?:<h2|$)',
            html,
            re.DOTALL | re.IGNORECASE
        )
        if not section_match:
            return projects

    section = section_match.group(1)

    # Format 1: <div class="project-area"> with area-name and area-desc
    area_matches = re.finditer(
        r'<div[^>]*class="project-area"[^>]*>.*?<span[^>]*class="area-name"[^>]*>(.*?)</span>.*?<div[^>]*class="area-desc"[^>]*>(.*?)</div>',
        section,
        re.DOTALL
    )
    for match in area_matches:
        name = _clean_html(match.group(1))
        desc = _clean_html(match.group(2))
        if name:
            projects.append({"name": name, "description": desc})

    # Format 2: <h3>Project Name</h3><p>Description</p>
    if not projects:
        h3_matches = re.finditer(
            r'<h3[^>]*>(.*?)</h3>\s*<p[^>]*>(.*?)</p>',
            section,
            re.DOTALL
        )
        for match in h3_matches:
            name = _clean_html(match.group(1))
            desc = _clean_html(match.group(2))
            if name:
                projects.append({"name": name, "description": desc})

    # Format 3: <li><strong>Name</strong>: Description</li>
    if not projects:
        li_matches = re.finditer(
            r'<li[^>]*>(?:<strong[^>]*>)?(.*?)(?:</strong>)?[:\-]\s*(.*?)</li>',
            section,
            re.DOTALL
        )
        for match in li_matches:
            name = _clean_html(match.group(1))
            desc = _clean_html(match.group(2))
            if name:
                projects.append({"name": name, "description": desc})

    return projects[:10]  # Limit to top 10


def _extract_friction_points(html: str) -> list[dict]:
    """Extract friction points with categories and descriptions.

    Returns list of dicts: [{"category": str, "description": str}, ...]
    """
    friction = []

    # Find the "Where Things Go Wrong" section - look for entire section until next h2
    section_match = re.search(
        r'<h2[^>]*id="section-friction"[^>]*>.*?</h2>(.*?)(?:<h2[^>]*id=|<div class="charts-row"|$)',
        html,
        re.DOTALL | re.IGNORECASE
    )
    if not section_match:
        # Fallback: try standard heading format
        section_match = re.search(
            r'<h2[^>]*>(?:Where Things Go Wrong|Friction Points)</h2>(.*?)(?:<h2|<div class="charts-row"|$)',
            html,
            re.DOTALL | re.IGNORECASE
        )
        if not section_match:
            return friction

    section = section_match.group(1)

    # Format 1: <div class="friction-category"> with friction-title and friction-desc
    category_matches = re.finditer(
        r'<div[^>]*class="friction-category"[^>]*>.*?<div[^>]*class="friction-title"[^>]*>(.*?)</div>.*?<div[^>]*class="friction-desc"[^>]*>(.*?)</div>',
        section,
        re.DOTALL
    )
    for match in category_matches:
        category = _clean_html(match.group(1))
        desc = _clean_html(match.group(2))
        if category:
            friction.append({"category": category, "description": desc})

    # Format 2: <h3>Category</h3><p>Description</p>
    if not friction:
        h3_matches = re.finditer(
            r'<h3[^>]*>(.*?)</h3>\s*(?:<p[^>]*>(.*?)</p>|<ul[^>]*>(.*?)</ul>)',
            section,
            re.DOTALL
        )
        for match in h3_matches:
            category = _clean_html(match.group(1))
            desc_p = match.group(2) if match.group(2) else ""
            desc_ul = match.group(3) if match.group(3) else ""

            if desc_ul:
                # Extract list items
                items = re.findall(r'<li[^>]*>(.*?)</li>', desc_ul, re.DOTALL)
                desc = "; ".join(_clean_html(item) for item in items)
            else:
                desc = _clean_html(desc_p)

            if category:
                friction.append({"category": category, "description": desc})

    return friction[:10]  # Limit to top 10


def _extract_big_wins(html: str) -> list[dict]:
    """Extract big wins with titles and descriptions.

    Returns list of dicts: [{"title": str, "description": str}, ...]
    """
    wins = []

    # Find the "Impressive Things You Did" section - look for entire section until next h2
    section_match = re.search(
        r'<h2[^>]*id="section-wins"[^>]*>.*?</h2>(.*?)(?:<h2[^>]*id=|<div class="charts-row"|$)',
        html,
        re.DOTALL | re.IGNORECASE
    )
    if not section_match:
        # Fallback: try standard heading format
        section_match = re.search(
            r'<h2[^>]*>(?:Impressive Things You Did|Big Wins)</h2>(.*?)(?:<h2|<div class="charts-row"|$)',
            html,
            re.DOTALL | re.IGNORECASE
        )
        if not section_match:
            return wins

    section = section_match.group(1)

    # Format 1: <div class="big-win"> with big-win-title and big-win-desc
    win_matches = re.finditer(
        r'<div[^>]*class="big-win"[^>]*>.*?<div[^>]*class="big-win-title"[^>]*>(.*?)</div>.*?<div[^>]*class="big-win-desc"[^>]*>(.*?)</div>',
        section,
        re.DOTALL
    )
    for match in win_matches:
        title = _clean_html(match.group(1))
        desc = _clean_html(match.group(2))
        if title:
            wins.append({"title": title, "description": desc})

    # Format 2: <h3>Title</h3><p>Description</p>
    if not wins:
        h3_matches = re.finditer(
            r'<h3[^>]*>(.*?)</h3>\s*<p[^>]*>(.*?)</p>',
            section,
            re.DOTALL
        )
        for match in h3_matches:
            title = _clean_html(match.group(1))
            desc = _clean_html(match.group(2))
            if title:
                wins.append({"title": title, "description": desc})

    # Fallback: list items
    if not wins:
        li_matches = re.finditer(
            r'<li[^>]*>(.*?)</li>',
            section,
            re.DOTALL
        )
        for match in li_matches:
            text = _clean_html(match.group(1))
            if text:
                wins.append({"title": text[:100], "description": ""})

    return wins[:10]  # Limit to top 10


def _extract_usage_stats(html: str) -> dict:
    """Extract usage statistics.

    Returns dict with various stat keys
    """
    stats = {}

    # Find the "Usage Statistics" or similar section
    section_match = re.search(
        r'<h2[^>]*>(?:Usage Statistics|Statistics)</h2>(.*?)(?:<h2|$)',
        html,
        re.DOTALL | re.IGNORECASE
    )
    if not section_match:
        return stats

    section = section_match.group(1)

    # Extract key-value pairs
    # Format: <strong>Key:</strong> Value
    kv_matches = re.finditer(
        r'<strong[^>]*>(.*?)[:：]\s*</strong>\s*([^<]+)',
        section,
        re.DOTALL
    )
    for match in kv_matches:
        key = _clean_html(match.group(1))
        value = _clean_html(match.group(2))
        if key:
            stats[key] = value

    # Format: <li>Key: Value</li>
    if not stats:
        li_matches = re.finditer(
            r'<li[^>]*>(.*?)[:：]\s*(.*?)</li>',
            section,
            re.DOTALL
        )
        for match in li_matches:
            key = _clean_html(match.group(1))
            value = _clean_html(match.group(2))
            if key:
                stats[key] = value

    return stats


def _clean_html(text: str) -> str:
    """Remove HTML tags and clean up text."""
    # Remove HTML tags
    text = re.sub(r'<[^>]+>', '', text)
    # Decode HTML entities
    text = text.replace('&nbsp;', ' ')
    text = text.replace('&amp;', '&')
    text = text.replace('&lt;', '<')
    text = text.replace('&gt;', '>')
    text = text.replace('&quot;', '"')
    text = text.replace('&#39;', "'")
    # Clean up whitespace
    text = re.sub(r'\s+', ' ', text)
    return text.strip()
