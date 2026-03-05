#!/usr/bin/env python3
"""
Phase 1: Data extraction from ~/.claude conversation history.

Extractors:
- HistoryExtractor: Scan history.jsonl for project distribution, keywords, language
- TranscriptSampler: Sample session JSONL files for deep analysis
- LearningExtractor: Extract learning signals from sampled sessions
- PlanExtractor: Extract work themes from plan files
- StatsExtractor: Parse stats-cache.json for usage patterns
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

# Add hooks lib to path for reuse
_REPO_ROOT = Path(__file__).parent.parent.parent
_HOOKS_LIB = _REPO_ROOT / "core" / "hooks"
if str(_HOOKS_LIB) not in sys.path:
    sys.path.insert(0, str(_HOOKS_LIB))

from .evidence import EvidenceBundle


# ── CJK detection ──────────────────────────────────────────

def _is_cjk(char: str) -> bool:
    """Check if a character is CJK."""
    cp = ord(char)
    return (
        (0x4E00 <= cp <= 0x9FFF)       # CJK Unified Ideographs
        or (0x3400 <= cp <= 0x4DBF)    # CJK Extension A
        or (0xF900 <= cp <= 0xFAFF)    # CJK Compatibility
        or (0x3000 <= cp <= 0x303F)    # CJK Symbols
        or (0xFF00 <= cp <= 0xFFEF)    # Fullwidth Forms
    )


def _detect_language(text: str) -> tuple[str, dict]:
    """Detect primary language and return language mix ratios.

    Returns: (primary_lang, {"zh": ratio, "en": ratio})
    """
    if not text:
        return "en", {"zh": 0.0, "en": 1.0}

    total = 0
    cjk_count = 0
    ascii_alpha = 0

    for ch in text:
        if ch.isspace() or ch in '.,;:!?()[]{}"\'-/\\|@#$%^&*+=~`<>':
            continue
        total += 1
        if _is_cjk(ch):
            cjk_count += 1
        elif ch.isascii() and ch.isalpha():
            ascii_alpha += 1

    if total == 0:
        return "en", {"zh": 0.0, "en": 1.0}

    zh_ratio = cjk_count / total
    en_ratio = ascii_alpha / total

    primary = "zh" if zh_ratio > 0.3 else "en"
    return primary, {"zh": round(zh_ratio, 3), "en": round(en_ratio, 3)}


# ── Keyword extraction ──────────────────────────────────────

# Common stop words to filter out
_EN_STOP = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "can", "shall", "to", "of", "in", "for",
    "on", "with", "at", "by", "from", "as", "into", "through", "during",
    "before", "after", "above", "below", "and", "but", "or", "nor", "not",
    "so", "yet", "both", "either", "neither", "each", "every", "all",
    "any", "few", "more", "most", "other", "some", "such", "no", "only",
    "own", "same", "than", "too", "very", "just", "because", "if", "when",
    "then", "that", "this", "these", "those", "it", "its", "i", "me", "my",
    "we", "our", "you", "your", "he", "him", "his", "she", "her", "they",
    "them", "their", "what", "which", "who", "whom", "how", "where", "why",
    "about", "up", "out", "over", "also", "like", "need", "get", "use",
    "make", "know", "think", "want", "see", "look", "find", "give", "tell",
    "try", "let", "put", "take", "come", "go", "work", "call", "keep",
    "here", "there", "now", "new", "one", "two", "well", "way", "even",
    "back", "still", "much", "many", "right", "while", "file", "code",
    "please", "help", "thanks", "thank", "yes", "no", "ok", "okay",
}

_ZH_STOP = {
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "人",
    "都", "一", "一个", "上", "也", "很", "到", "说", "要", "去",
    "你", "会", "着", "没有", "看", "好", "自己", "这", "他", "她",
    "吗", "吧", "呢", "啊", "哦", "嗯", "那", "但", "还", "把",
    "被", "跟", "从", "对", "让", "又", "用", "可以", "能", "给",
    "做", "下", "以", "里", "去", "过", "么", "什么", "怎么",
    "这个", "那个", "一下", "然后", "比较", "现在", "已经",
}


def _extract_keywords_en(text: str, max_keywords: int = 100) -> dict:
    """Extract English keywords with frequency."""
    words = re.findall(r'[a-zA-Z][a-zA-Z0-9_-]{2,}', text.lower())
    counter = Counter(w for w in words if w not in _EN_STOP and len(w) > 2)
    return dict(counter.most_common(max_keywords))


def _extract_keywords_zh(text: str, max_keywords: int = 100) -> dict:
    """Extract Chinese keywords (2-4 char phrases) with frequency."""
    # Simple n-gram extraction for Chinese (no external dependencies)
    keywords = Counter()

    # Extract 2-4 character CJK sequences
    cjk_chunks = re.findall(r'[\u4e00-\u9fff]{2,6}', text)
    for chunk in cjk_chunks:
        # Generate 2-4 char n-grams
        for n in [2, 3, 4]:
            for i in range(len(chunk) - n + 1):
                gram = chunk[i:i+n]
                if gram not in _ZH_STOP:
                    keywords[gram] += 1

    return dict(keywords.most_common(max_keywords))


# ── HistoryExtractor ──────────────────────────────────────

class HistoryExtractor:
    """Scan history.jsonl for project distribution, keywords, and language."""

    def __init__(self, claude_dir: Path):
        self.claude_dir = claude_dir
        self.history_file = claude_dir / "history.jsonl"

    def extract(self) -> dict:
        """Stream-parse history.jsonl and extract signals.

        Returns dict with:
            project_distribution, topic_keywords, language_stats,
            temporal_patterns, total_messages, date_range
        """
        result = {
            "project_distribution": Counter(),
            "total_messages": 0,
            "all_user_text": [],
            "timestamps": [],
        }

        if not self.history_file.exists():
            return self._finalize(result)

        try:
            with open(self.history_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = json.loads(line)
                        self._process_entry(entry, result)
                    except json.JSONDecodeError:
                        continue
        except IOError:
            pass

        return self._finalize(result)

    def _process_entry(self, entry: dict, result: dict):
        """Process a single history.jsonl entry."""
        result["total_messages"] += 1

        # Extract project path
        project = entry.get("project", entry.get("cwd", ""))
        if project:
            project_key = humanize_project_name(project)
            result["project_distribution"][project_key] += 1

        # Extract user text for keyword analysis (sample every 3rd for perf)
        if result["total_messages"] % 3 == 0:
            text = ""
            # Real Claude Code history.jsonl uses "display" field
            if isinstance(entry.get("display"), str):
                text = entry["display"]
            elif isinstance(entry.get("message"), str):
                text = entry["message"]
            elif isinstance(entry.get("message"), dict):
                # Nested format: {"message": {"content": "..."}}
                msg = entry["message"]
                if isinstance(msg.get("content"), str):
                    text = msg["content"]
                elif isinstance(msg.get("content"), list):
                    text = " ".join(
                        b.get("text", "") if isinstance(b, dict) else str(b)
                        for b in msg["content"]
                    )
            elif isinstance(entry.get("content"), str):
                text = entry["content"]
            elif isinstance(entry.get("query"), str):
                text = entry["query"]

            if text and len(text) > 5:
                result["all_user_text"].append(text[:500])

        # Extract timestamps (can be ISO string or Unix ms integer)
        ts = entry.get("timestamp", entry.get("created_at", ""))
        if ts:
            if isinstance(ts, (int, float)):
                # Unix milliseconds → ISO string
                try:
                    dt = datetime.fromtimestamp(ts / 1000 if ts > 1e12 else ts)
                    result["timestamps"].append(dt.isoformat())
                except (ValueError, OSError):
                    pass
            elif isinstance(ts, str) and ts:
                result["timestamps"].append(ts)

    def _finalize(self, result: dict) -> dict:
        """Compute derived statistics."""
        all_text = " ".join(result["all_user_text"])

        # Language detection
        primary_lang, language_mix = _detect_language(all_text)

        # Keyword extraction
        if primary_lang == "zh":
            topic_keywords = _extract_keywords_zh(all_text)
        else:
            topic_keywords = _extract_keywords_en(all_text)

        # Date range
        date_range = {}
        if result["timestamps"]:
            sorted_ts = sorted(result["timestamps"])
            date_range = {
                "earliest": str(sorted_ts[0])[:19],
                "latest": str(sorted_ts[-1])[:19],
            }

        # Temporal patterns
        temporal = {}
        if result["timestamps"]:
            hours = Counter()
            for ts in result["timestamps"]:
                try:
                    ts_str = str(ts)
                    dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                    hours[dt.hour] += 1
                except (ValueError, AttributeError, TypeError):
                    continue
            if hours:
                peak_hour = hours.most_common(1)[0][0]
                temporal["peak_hour"] = peak_hour
                temporal["hour_distribution"] = dict(hours.most_common(6))

        return {
            "project_distribution": dict(result["project_distribution"].most_common(30)),
            "topic_keywords": topic_keywords,
            "detected_language": primary_lang,
            "language_mix": language_mix,
            "total_messages": result["total_messages"],
            "date_range": date_range,
            "temporal_patterns": temporal,
        }


# ── TranscriptSampler ──────────────────────────────────────

class TranscriptSampler:
    """Sample session JSONL files for deep analysis."""

    def __init__(self, claude_dir: Path):
        """Initialize TranscriptSampler.

        Analyzes all sessions without timeout limit. Users accept 5+ minute wait time.

        Args:
            claude_dir: Path to ~/.claude
        """
        self.claude_dir = claude_dir
        self.projects_dir = claude_dir / "projects"

    def sample(self) -> dict:
        """Sample session transcripts and extract representative messages.

        Analyzes all sessions without timeout limit.

        Returns dict with:
            user_message_samples, avg_message_length,
            sessions_sampled, sessions_total, sampled_messages
        """

        if not self.projects_dir.exists():
            return {
                "user_message_samples": [],
                "avg_message_length": 0.0,
                "sessions_sampled": 0,
                "sessions_total": 0,
                "sampled_messages": [],
            }

        # Find all JSONL session files
        all_sessions = []
        for jsonl_file in self.projects_dir.rglob("*.jsonl"):
            try:
                size = jsonl_file.stat().st_size
                if size < 200:  # Skip tiny files
                    continue
                all_sessions.append((jsonl_file, size))
            except OSError:
                continue

        sessions_total = len(all_sessions)

        # Select sessions to process - analyze all sessions
        all_sessions.sort(key=lambda x: x[1], reverse=True)
        selected = [path for path, size in all_sessions]
        print(f"    Processing ALL {len(selected)} sessions (no timeout)...", file=sys.stderr)

        # Parse selected sessions in parallel using threads (faster for I/O-bound tasks)
        from concurrent.futures import ThreadPoolExecutor, as_completed
        import multiprocessing

        max_workers = min(multiprocessing.cpu_count() * 2, len(selected))  # 2x CPU for I/O-bound
        print(f"    Using {max_workers} parallel workers...", file=sys.stderr)

        all_user_messages = []
        all_messages_for_analysis = []
        session_topics = []
        total_length = 0
        msg_count = 0
        valid_sessions = 0

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all parsing jobs
            future_to_path = {
                executor.submit(self._parse_session, session_path): session_path
                for session_path in selected
            }

            # Process results as they complete
            for i, future in enumerate(as_completed(future_to_path), 1):
                # Progress indicator
                print(f"    Analyzing sessions... ({i}/{len(selected)})", end="\r", file=sys.stderr)

                session_path = future_to_path[future]

                try:
                    messages = future.result()
                except Exception as e:
                    print(f"    Warning: Failed to parse {session_path}: {e}", file=sys.stderr)
                    continue

                if len(messages) < 5:  # Skip <5 turn micro-sessions
                    continue

                # Collect user messages
                user_msgs = [m for m in messages if m["role"] == "user" and m["content"].strip()]
                if not user_msgs:
                    continue

                valid_sessions += 1

                # Extract session topic: first user message + first assistant text
                first_user = user_msgs[0]["content"].strip()[:200]
                first_asst = ""
                for m in messages:
                    if m["role"] == "assistant" and m["content"].strip():
                        first_asst = m["content"].strip()[:200]
                        break
                session_topics.append({
                    "user_intent": first_user,
                    "assistant_summary": first_asst,
                })

                # First 3 + last 3 user messages (intent + conclusion)
                samples = user_msgs[:3] + user_msgs[-3:]
                for m in samples:
                    text = m["content"].strip()
                    if len(text) > 300:
                        text = text[:300] + "..."
                    all_user_messages.append(text)
                    total_length += len(m["content"])
                    msg_count += 1

                # Keep full messages for learning extraction
                all_messages_for_analysis.append(messages)

        # Print final newline after progress indicator
        print(file=sys.stderr)

        # Deduplicate and limit samples
        seen = set()
        unique_samples = []
        for msg in all_user_messages:
            key = msg[:80]
            if key not in seen:
                seen.add(key)
                unique_samples.append(msg)

        avg_len = total_length / msg_count if msg_count > 0 else 0.0

        return {
            "user_message_samples": unique_samples[:30],
            "avg_message_length": avg_len,
            "sessions_sampled": valid_sessions,
            "sessions_total": sessions_total,
            "sampled_messages": all_messages_for_analysis,
            "session_topics": session_topics,
        }

    def _parse_session(self, path: Path) -> list[dict]:
        """Parse a session JSONL file into messages.

        Reuses logic from core/hooks/lib/transcript.py but is self-contained
        to avoid import path issues.
        """
        messages = []
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = json.loads(line)
                        msg = self._extract_message(entry)
                        if msg:
                            messages.append(msg)
                    except json.JSONDecodeError:
                        continue
        except IOError:
            pass
        return messages

    def _extract_message(self, entry: dict) -> Optional[dict]:
        """Extract a message from a JSONL entry."""
        role = None
        content = ""
        timestamp = entry.get("timestamp", "")
        raw_content_blocks = None

        if "type" in entry:
            type_ = entry["type"]
            if type_ in ("human", "user"):
                role = "user"
            elif type_ == "assistant":
                role = "assistant"
            else:
                return None
            msg = entry.get("message", entry)
            content = self._extract_content(msg)
            # Preserve raw content blocks for assistant messages (tool_use extraction)
            if role == "assistant" and isinstance(msg, dict):
                raw = msg.get("content", [])
                if isinstance(raw, list):
                    raw_content_blocks = raw
        elif "role" in entry:
            role = "user" if entry["role"] in ("human", "user") else entry["role"]
            content = self._extract_content(entry)
            if role == "assistant":
                raw = entry.get("content", [])
                if isinstance(raw, list):
                    raw_content_blocks = raw

        # Allow assistant messages with only tool_use blocks (no text) to pass through
        if not role:
            return None
        if not content and not raw_content_blocks:
            return None

        result = {"role": role, "content": content, "timestamp": timestamp}
        if raw_content_blocks is not None:
            result["raw_content_blocks"] = raw_content_blocks
        return result

    def _extract_content(self, msg: dict) -> str:
        """Extract text content from a message object."""
        if isinstance(msg.get("content"), str):
            return msg["content"]

        if isinstance(msg.get("content"), list):
            parts = []
            for block in msg["content"]:
                if isinstance(block, str):
                    parts.append(block)
                elif isinstance(block, dict):
                    if block.get("type") == "text":
                        parts.append(block.get("text", ""))
            return "\n".join(parts)

        if isinstance(msg.get("message"), dict):
            return self._extract_content(msg["message"])

        return ""


# ── LearningExtractor ──────────────────────────────────────

class LearningExtractor:
    """Extract learning signals from sampled session messages.

    Uses the same 5 heuristics as transcript_analysis.py but self-contained.
    """

    # Bilingual patterns for learning signal detection
    CORRECTION_PATTERNS = [
        # Chinese
        r"不是这样", r"理解不对", r"我的意思是", r"没有让你",
        r"重新来", r"你误解了", r"不是我要的",
        r"(?:你|这)(?:搞|弄|理解)错了", r"(?:不对|错了)[，。]",
        # English
        r"that's not (?:what|how)", r"you misunderst",
        r"what I (?:meant|mean) (?:is|was)", r"start over",
        r"you (?:got|have) (?:it|that) wrong",
    ]

    LESSON_PATTERNS = [
        # Chinese - Original patterns
        r"(?:这次|这个)?(?:经验|教训)(?:是|就是)[：:]",
        r"以后(?:一定要|必须|记得|要|应该)(?:先|注意)",
        r"踩(?:了个|了一个)?坑",
        r"下次(?:要|应该|记得|注意)",
        r"(?:关键|重要)(?:的)?(?:发现|认知|理解)(?:是|就是)",
        # Chinese - Discovery patterns
        r"我发现", r"发现了", r"原来", r"才知道",
        # Chinese - Improvement patterns
        r"这样做更好", r"应该这样", r"正确的做法", r"更好的方式",
        # Chinese - Problem patterns
        r"问题在于", r"错误是", r"失败原因", r"为什么不行",
        # Chinese - Suggestion patterns
        r"建议", r"推荐", r"最好", r"优先",
        # Chinese - Contrast patterns
        r"而不是", r"不要", r"避免", r"别",
        # English - Original patterns
        r"(?:the )?(?:lesson|takeaway|learning)(?: here)? (?:is|was)",
        r"(?:from now on|going forward|always).+(?:make sure|remember)",
        r"(?:hit a (?:gotcha|pitfall|trap))",
        r"next time.+(?:should|need to|remember to)",
        # English - Discovery patterns
        r"found that", r"realized", r"turns out",
        # English - Improvement patterns
        r"better to", r"should instead", r"correct way",
        # English - Problem patterns
        r"problem (?:is|was)", r"mistake (?:is|was)", r"why it (?:failed|doesn't work)",
        # English - Suggestion patterns
        r"recommend", r"suggest", r"prefer",
        # English - Contrast patterns
        r"instead of", r"avoid", r"don't",
    ]

    FRAMEWORK_PATTERNS = [
        # Chinese
        r"(?:原则|法则|规则)[：:]", r"方法论[：:]",
        r"正确的流程[：:]", r"反模式[：:]",
        # English
        r"(?:principles?|rules?|guidelines?)\s*[:：]",
        r"(?:methodology|framework)\s*[:：]",
        r"(?:the )?(?:correct|right) (?:process|workflow)\s*[:：]",
    ]

    RETRY_PATTERNS = [
        # Chinese
        r"重新", r"再来", r"改一下", r"不行", r"重做",
        # English
        r"redo|start over|try again", r"one more time",
        r"that (?:doesn't|does not) work",
    ]

    def extract(self, all_session_messages: list[list[dict]]) -> list[dict]:
        """Analyze sampled sessions for learning signals.

        Args:
            all_session_messages: List of session message lists.

        Returns:
            List of learning candidate dicts.
        """
        candidates = []

        for messages in all_session_messages:
            if len(messages) < 3:
                continue

            candidates.extend(self._detect_corrections(messages))
            candidates.extend(self._detect_lessons(messages))
            candidates.extend(self._detect_frameworks(messages))
            candidates.extend(self._detect_retries(messages))

        # Deduplicate by summary
        seen = set()
        unique = []
        for c in candidates:
            key = c.get("summary", "")[:60]
            if key not in seen:
                seen.add(key)
                unique.append(c)

        # Return all candidates - let Phase 2 LLM do quality control
        # No confidence filtering here to maximize signal capture
        return unique

    def _detect_corrections(self, messages: list[dict]) -> list[dict]:
        results = []
        for i, m in enumerate(messages):
            if m["role"] != "user":
                continue
            content = m.get("content", "")
            for pattern in self.CORRECTION_PATTERNS:
                if re.search(pattern, content):
                    # Only check if there's a following assistant message
                    has_next = any(msg["role"] == "assistant" for msg in messages[i+1:])
                    if has_next:
                        next_asst = ""
                        for msg in messages[i+1:]:
                            if msg["role"] == "assistant":
                                next_asst = msg.get("content", "")[:100]
                                break
                        results.append({
                            "type": "correction_sequence",
                            "summary": f"User corrected: {content[:80]}",
                            "confidence": "high",
                            "evidence": f"{content[:80]} → {next_asst[:80]}",
                        })
                        break
            if len(results) >= 200:  # Increased per-session limit
                break
        return results

    def _detect_lessons(self, messages: list[dict]) -> list[dict]:
        results = []
        for m in messages:
            if m["role"] != "assistant":
                continue
            content = m.get("content", "")
            for pattern in self.LESSON_PATTERNS:
                match = re.search(pattern, content)
                if match:
                    # Extract context around the match
                    start = max(0, content.rfind("\n", 0, match.start()))
                    end = content.find("\n", match.end())
                    if end == -1:
                        end = min(len(content), match.end() + 100)
                    context = content[start:end].strip()[:150]
                    results.append({
                        "type": "explicit_lesson",
                        "summary": context,
                        "confidence": "high",
                        "evidence": context,
                    })
                    break
            if len(results) >= 50:  # Per-session limit to avoid noise
                break
        return results

    def _detect_frameworks(self, messages: list[dict]) -> list[dict]:
        results = []
        numbered_pattern = re.compile(
            r"(?:^|\n)\s*(?:\d+[\.\)、]|[一二三四五六七八九十]+[、.])\s*.{5,}"
        )
        for m in messages:
            if m["role"] != "assistant":
                continue
            content = m.get("content", "")
            has_signal = any(re.search(p, content) for p in self.FRAMEWORK_PATTERNS)
            if not has_signal:
                continue
            numbered_items = numbered_pattern.findall(content)
            if len(numbered_items) >= 3:
                title = ""
                for p in self.FRAMEWORK_PATTERNS:
                    match = re.search(p, content)
                    if match:
                        line_start = content.rfind("\n", 0, match.start()) + 1
                        line_end = content.find("\n", match.end())
                        if line_end == -1:
                            line_end = len(content)
                        title = content[line_start:line_end].strip()[:80]
                        break
                results.append({
                    "type": "framework_creation",
                    "summary": f"Framework: {title}",
                    "confidence": "medium",
                    "evidence": f"{title} ({len(numbered_items)} items)",
                })
            if len(results) >= 200:  # Increased per-session limit
                break
        return results

    def _detect_retries(self, messages: list[dict]) -> list[dict]:
        retry_count = 0
        for m in messages:
            if m["role"] != "user":
                continue
            content = m.get("content", "")
            if any(re.search(p, content) for p in self.RETRY_PATTERNS):
                retry_count += 1

        if retry_count >= 2:
            return [{
                "type": "retry_pattern",
                "summary": f"User requested retry {retry_count} times",
                "confidence": "medium",
                "evidence": f"Retry signals detected {retry_count} times in session",
            }]
        return []


# ── PlanExtractor ──────────────────────────────────────────

class PlanExtractor:
    """Extract work themes from ~/.claude/plans/"""

    def __init__(self, claude_dir: Path):
        self.plans_dir = claude_dir / "plans"

    def extract(self) -> list[str]:
        """Extract plan titles and first paragraphs."""
        if not self.plans_dir.exists():
            return []

        summaries = []
        for plan_file in sorted(self.plans_dir.glob("*.md"), reverse=True)[:20]:
            try:
                with open(plan_file, "r", encoding="utf-8") as f:
                    lines = []
                    for i, line in enumerate(f):
                        lines.append(line.rstrip())
                        if i >= 5:  # Read first 6 lines
                            break

                title = ""
                for line in lines:
                    stripped = line.strip()
                    if stripped.startswith("# "):
                        title = stripped[2:].strip()
                        break
                    elif stripped and not stripped.startswith("---"):
                        title = stripped[:80]
                        break

                if title:
                    summaries.append(title)
            except IOError:
                continue

        return summaries


# ── StatsExtractor ──────────────────────────────────────────

class StatsExtractor:
    """Parse stats-cache.json for usage patterns."""

    def __init__(self, claude_dir: Path):
        self.stats_file = claude_dir / "statsig" / "statsig.cache"
        self.alt_stats = claude_dir / "stats-cache.json"

    def extract(self) -> dict:
        """Extract usage statistics."""
        stats = {}

        # Try stats-cache.json first
        for path in [self.alt_stats, self.stats_file]:
            if not path.exists():
                continue
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    # Extract relevant metrics
                    if "daily_active" in data:
                        stats["daily_active_days"] = len(data["daily_active"])
                    if "total_sessions" in data:
                        stats["total_sessions"] = data["total_sessions"]
                    if "total_messages" in data:
                        stats["total_messages"] = data["total_messages"]
                    # If it has generic keys, just take the first few
                    if not stats:
                        for k, v in list(data.items())[:5]:
                            if isinstance(v, (int, float, str)):
                                stats[k] = v
                    break
            except (json.JSONDecodeError, IOError):
                continue

        return stats


# ── ProjectContextExtractor ──────────────────────────────

class ProjectContextExtractor:
    """Read CLAUDE.md / README.md from project directories for context."""

    def __init__(self, claude_dir: Path):
        self.claude_dir = claude_dir

    def extract(self, name_mapping: dict[str, str]) -> dict[str, str]:
        """Read project descriptions from CLAUDE.md or README.md.

        Args:
            name_mapping: {encoded_dir_name → real_cwd_path} from build_project_name_mapping()

        Returns:
            {humanized_project_name: excerpt_text}
        """
        result = {}
        for encoded_name, cwd_path in name_mapping.items():
            cwd = Path(cwd_path)
            if not cwd.exists() or not cwd.is_dir():
                continue

            project_name = humanize_project_name(encoded_name, name_mapping)
            excerpt = self._read_project_desc(cwd)
            if excerpt:
                result[project_name] = excerpt

        return result

    def _read_project_desc(self, cwd: Path) -> str:
        """Read first 50 lines of CLAUDE.md, fallback to README.md, limit 2000 chars."""
        for filename in ("CLAUDE.md", "README.md"):
            filepath = cwd / filename
            if not filepath.exists():
                continue
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    lines = []
                    for i, line in enumerate(f):
                        if i >= 50:
                            break
                        lines.append(line.rstrip())
                text = "\n".join(lines)
                if len(text) > 2000:
                    text = text[:2000] + "..."
                return text
            except IOError:
                continue
        return ""


# ── ToolUsageExtractor ────────────────────────────────────

# File extension → technology mapping
_EXT_TO_TECH = {
    "ts": "TypeScript", "tsx": "TypeScript/React", "js": "JavaScript",
    "jsx": "JavaScript/React", "py": "Python", "rs": "Rust", "go": "Go",
    "java": "Java", "kt": "Kotlin", "rb": "Ruby", "php": "PHP",
    "swift": "Swift", "cs": "C#", "cpp": "C++", "c": "C",
    "vue": "Vue.js", "svelte": "Svelte", "dart": "Dart",
    "sql": "SQL", "sh": "Shell", "zsh": "Shell",
    "css": "CSS", "scss": "SCSS", "less": "LESS",
    "html": "HTML", "md": "Markdown", "json": "JSON", "yaml": "YAML", "yml": "YAML",
    "toml": "TOML", "xml": "XML",
}

# Tool → work type mapping
_TOOL_TO_WORK_TYPE = {
    "Read": "code_review", "Edit": "coding", "Write": "coding",
    "Bash": "coding", "Grep": "code_review", "Glob": "code_review",
    "WebSearch": "research", "WebFetch": "research",
    "TaskCreate": "planning", "TaskUpdate": "planning", "TaskList": "planning",
    "EnterPlanMode": "planning", "ExitPlanMode": "planning",
    "NotebookEdit": "coding",
    "AskUserQuestion": "collaboration",
}


class ToolUsageExtractor:
    """Extract tool usage, file extensions, tech stack from assistant messages."""

    def extract(self, all_session_messages: list[list[dict]]) -> dict:
        """Parse raw_content_blocks from assistant messages.

        Returns:
            {tool_usage, file_extensions, tech_stack, work_type_signals}
        """
        tool_counts: Counter = Counter()
        ext_counts: Counter = Counter()
        work_type_counts: Counter = Counter()

        for messages in all_session_messages:
            for msg in messages:
                if msg.get("role") != "assistant":
                    continue
                raw_blocks = msg.get("raw_content_blocks", [])
                if not raw_blocks:
                    continue

                for block in raw_blocks:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") != "tool_use":
                        continue

                    tool_name = block.get("name", "")
                    if tool_name:
                        tool_counts[tool_name] += 1
                        wtype = _TOOL_TO_WORK_TYPE.get(tool_name, "other")
                        work_type_counts[wtype] += 1

                    # Extract file extensions from tool input
                    tool_input = block.get("input", {})
                    if isinstance(tool_input, dict):
                        for key in ("file_path", "path", "pattern"):
                            val = tool_input.get(key, "")
                            if isinstance(val, str) and "." in val:
                                ext = self._extract_ext(val)
                                if ext:
                                    ext_counts[ext] += 1

        # Build tech_stack from extensions
        tech_set = set()
        for ext in ext_counts:
            if ext in _EXT_TO_TECH:
                tech_set.add(_EXT_TO_TECH[ext])

        return {
            "tool_usage": dict(tool_counts.most_common(30)),
            "file_extensions": dict(ext_counts.most_common(20)),
            "tech_stack": sorted(tech_set),
            "work_type_signals": dict(work_type_counts),
        }

    def _extract_ext(self, path_str: str) -> str:
        """Extract file extension from a path string."""
        # Skip glob patterns like *.ts
        if path_str.startswith("*"):
            return ""
        parts = path_str.rsplit(".", 1)
        if len(parts) == 2:
            ext = parts[1].lower().split("/")[0].split("\\")[0]
            # Filter out non-extension strings
            if ext and len(ext) <= 10 and ext.isalnum():
                return ext
        return ""


# ── Project Name Normalization ─────────────────────────────────

# Common path prefixes to strip when humanizing project names
_STRIP_PREFIXES = ("Users", "home", "root", "var", "tmp", "opt")
_STRIP_DIRS = ("Desktop", "Documents", "Downloads", "Projects", "repos", "src", "workspace", "code", "dev")


def build_project_name_mapping(claude_dir: Path) -> dict[str, str]:
    """Scan project JSONL files to build {encoded_dir_name → real_cwd_path} mapping.

    Claude Code encodes project paths as directory names under ~/.claude/projects/,
    replacing /, _, spaces, and non-ASCII chars with '-'. This function reads the
    actual cwd from JSONL entries to recover the real path.
    """
    mapping = {}
    projects_dir = claude_dir / "projects"
    if not projects_dir.exists():
        return mapping

    for project_dir in projects_dir.iterdir():
        if not project_dir.is_dir():
            continue
        dir_name = project_dir.name
        if dir_name in mapping:
            continue

        # Find any JSONL file and read first entry with cwd
        for jsonl_file in project_dir.glob("*.jsonl"):
            try:
                with open(jsonl_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            entry = json.loads(line)
                            cwd = entry.get("cwd", "")
                            if cwd and cwd.startswith("/"):
                                mapping[dir_name] = cwd
                                break
                        except json.JSONDecodeError:
                            continue
                if dir_name in mapping:
                    break
            except IOError:
                continue

    return mapping


def _heuristic_decode_project_dir(encoded_name: str) -> str:
    """Best-effort decode of a Claude Code encoded directory name.

    Strips known prefixes like -Users-xxx-Desktop- to extract the project part.
    Falls back to the last meaningful segment.
    """
    if not encoded_name or not encoded_name.startswith("-"):
        return encoded_name

    # Split by '-', filter out empty parts
    parts = [p for p in encoded_name.split("-") if p]
    if not parts:
        return encoded_name

    # Strip known prefix segments (Users, username, Desktop, etc.)
    # Pattern: Users / <username> / Desktop|Documents|Downloads|... / <project>
    idx = 0
    if idx < len(parts) and parts[idx] in _STRIP_PREFIXES:
        idx += 1  # Skip "Users" / "home"
        if idx < len(parts):
            idx += 1  # Skip username
        # Skip known container dirs
        while idx < len(parts) and parts[idx] in _STRIP_DIRS:
            idx += 1

    remaining = parts[idx:]
    if remaining:
        return "-".join(remaining)

    # If everything was stripped, use the last part (likely username)
    return parts[-1]


def humanize_project_name(raw_name: str, name_mapping: dict[str, str] | None = None) -> str:
    """Convert a raw project identifier to a human-readable name.

    Handles three input types:
    1. Encoded dir names: -Users-david-Downloads-ego-prototype-5
    2. Real file paths:   /Users/david/Desktop/ego-prototype-5
    3. Already clean:     ego-prototype-5

    Args:
        raw_name: The raw project name/path to humanize.
        name_mapping: Optional {encoded_dir_name → real_cwd_path} mapping.

    Returns:
        A human-readable project name.
    """
    if not raw_name:
        return raw_name

    path_to_process = None

    # Step 1: If we have a mapping for this encoded name, use real path
    if name_mapping and raw_name in name_mapping:
        path_to_process = name_mapping[raw_name]

    # Step 2: If it's a real file path (starts with /)
    if path_to_process or (raw_name.startswith("/") and "/" in raw_name[1:]):
        real_path = path_to_process or raw_name
        parts = Path(real_path).parts  # ('/', 'Users', 'david', 'Desktop', 'ego')

        # Skip root and known prefixes
        meaningful = []
        skip = True
        for part in parts:
            if part == "/":
                continue
            if skip and (part in _STRIP_PREFIXES or part in _STRIP_DIRS):
                continue
            if skip and part not in _STRIP_PREFIXES and part not in _STRIP_DIRS:
                # This might be the username — skip it if followed by known dirs
                # Check if it looks like a username (between Users and Desktop)
                idx = list(parts).index(part)
                if idx >= 2 and parts[idx - 1] in _STRIP_PREFIXES:
                    # It's the username segment, skip it
                    continue
                skip = False
            if not skip:
                meaningful.append(part)

        if meaningful:
            # Use the last meaningful segment (the project name)
            return meaningful[-1]
        # Fallback: use last non-root part
        non_root = [p for p in parts if p != "/"]
        return non_root[-1] if non_root else raw_name

    # Step 3: Encoded dir name (starts with -)
    if raw_name.startswith("-"):
        return _heuristic_decode_project_dir(raw_name)

    # Step 4: Already clean or partial path like "Desktop/个人管理"
    if "/" in raw_name:
        parts = raw_name.split("/")
        # Filter out known container dirs
        meaningful = [p for p in parts if p and p not in _STRIP_DIRS]
        return meaningful[-1] if meaningful else parts[-1]

    return raw_name


# ── Active Projects ──────────────────────────────────────────

def detect_active_projects(claude_dir: Path, days: int = 14, name_mapping: dict[str, str] | None = None) -> list[str]:
    """Detect recently active projects by checking file modification times."""
    projects_dir = claude_dir / "projects"
    if not projects_dir.exists():
        return []

    cutoff = datetime.now() - timedelta(days=days)
    active = {}

    for jsonl_file in projects_dir.rglob("*.jsonl"):
        try:
            mtime = datetime.fromtimestamp(jsonl_file.stat().st_mtime)
            if mtime > cutoff:
                raw_name = jsonl_file.parent.name
                project_name = humanize_project_name(raw_name, name_mapping)
                if project_name not in active or mtime > active[project_name]:
                    active[project_name] = mtime
        except OSError:
            continue

    # Sort by recency
    sorted_projects = sorted(active.items(), key=lambda x: x[1], reverse=True)
    return [name for name, _ in sorted_projects[:10]]


# ── Main extraction orchestrator ──────────────────────────

def run_extraction(
    claude_dir: Optional[Path] = None,
    install_dir: Optional[Path] = None,
) -> EvidenceBundle:
    """Run all Phase 1 extractors and return an EvidenceBundle.

    Analyzes all sessions without timeout limit.

    Args:
        claude_dir: Path to ~/.claude (default: ~/.claude)
        install_dir: Path to PMS install directory (for user_name from config.json)

    Returns:
        Populated EvidenceBundle
    """
    if claude_dir is None:
        claude_dir = Path.home() / ".claude"

    bundle = EvidenceBundle()

    # Try to read user name from install dir config
    if install_dir:
        config_file = install_dir / "config.json"
        if config_file.exists():
            try:
                with open(config_file, "r", encoding="utf-8") as f:
                    config = json.load(f)
                bundle.user_name = config.get("user", {}).get("name", "")
            except (json.JSONDecodeError, IOError):
                pass

    # Build project name mapping early (needed by ProjectContextExtractor)
    name_mapping = build_project_name_mapping(claude_dir)

    # 1. History extraction
    print("  [1/7] Scanning history.jsonl...")
    history = HistoryExtractor(claude_dir)
    history_data = history.extract()

    bundle.project_distribution = history_data["project_distribution"]
    bundle.topic_keywords = history_data["topic_keywords"]
    bundle.detected_language = history_data["detected_language"]
    bundle.language_mix = history_data["language_mix"]
    bundle.total_messages = history_data["total_messages"]
    bundle.date_range = history_data["date_range"]
    bundle.temporal_patterns = history_data["temporal_patterns"]

    print(f"    Found {bundle.total_messages} messages, language: {bundle.detected_language}")

    # 2. Transcript sampling
    print("  [2/7] Sampling session transcripts...")
    sampler = TranscriptSampler(claude_dir)
    sample_data = sampler.sample()

    bundle.user_message_samples = sample_data["user_message_samples"]
    bundle.avg_message_length = sample_data["avg_message_length"]
    bundle.sessions_sampled = sample_data["sessions_sampled"]
    bundle.sessions_total = sample_data["sessions_total"]
    bundle.session_topics = sample_data.get("session_topics", [])

    print(f"    Sampled {bundle.sessions_sampled} / {bundle.sessions_total} sessions")

    # 3. Learning extraction
    print("  [3/7] Extracting learning signals...")
    learner = LearningExtractor()
    bundle.learning_candidates = learner.extract(sample_data.get("sampled_messages", []))
    print(f"    Found {len(bundle.learning_candidates)} learning candidates")

    # 4. Plan extraction
    print("  [4/7] Scanning plan files...")
    plans = PlanExtractor(claude_dir)
    bundle.plan_summaries = plans.extract()
    print(f"    Found {len(bundle.plan_summaries)} plan summaries")

    # 5. Stats + active projects
    print("  [5/7] Reading usage stats...")
    stats = StatsExtractor(claude_dir)
    bundle.usage_stats = stats.extract()
    bundle.active_projects = detect_active_projects(claude_dir, name_mapping=name_mapping)
    print(f"    Active projects (recent 2 weeks): {len(bundle.active_projects)}")

    # 6. Project context extraction
    print("  [6/7] Reading project CLAUDE.md files...")
    proj_ctx = ProjectContextExtractor(claude_dir)
    bundle.project_contexts = proj_ctx.extract(name_mapping)
    print(f"    Found descriptions for {len(bundle.project_contexts)} projects")

    # 7. Tool usage extraction
    print("  [7/7] Analyzing tool usage patterns...")
    tool_ext = ToolUsageExtractor()
    tool_data = tool_ext.extract(sample_data.get("sampled_messages", []))
    bundle.tool_usage = tool_data["tool_usage"]
    bundle.file_extensions = tool_data["file_extensions"]
    bundle.tech_stack = tool_data["tech_stack"]
    bundle.work_type_signals = tool_data["work_type_signals"]
    print(f"    Tech stack: {', '.join(bundle.tech_stack[:5]) or 'none detected'}")

    # 8. Load Claude Code insights (optional)
    print("  [8/8] Loading Claude Code insights...")
    try:
        from .insights_parser import get_insights_summary
        insights = get_insights_summary(claude_dir)
        if insights:
            bundle.insights_summary = insights
            project_count = len(insights.get('project_areas', []))
            friction_count = len(insights.get('friction_points', []))
            print(f"    ✓ Loaded insights: {project_count} project areas, "
                  f"{friction_count} friction points")
        else:
            print("    ℹ No recent insights data found (run /insights to generate)")
    except Exception as e:
        print(f"    ⚠ Failed to load insights: {e}", file=sys.stderr)
        # Continue execution, don't block bootstrap

    return bundle
