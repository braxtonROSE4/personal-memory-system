#!/usr/bin/env python3
"""
Unit tests for core/bootstrap/ modules

Tests:
- EvidenceBundle serialization
- HistoryExtractor
- TranscriptSampler
- LearningExtractor
- PlanExtractor
- StatsExtractor
- is_at_default detection
- safe writing logic
- heuristic synthesis
- bootstrap notification in session-start
"""
import json
import os
import sys
from unittest.mock import patch
import pytest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.bootstrap.evidence import EvidenceBundle
from core.bootstrap.extractor import (
    HistoryExtractor,
    TranscriptSampler,
    LearningExtractor,
    PlanExtractor,
    StatsExtractor,
    ProjectContextExtractor,
    ToolUsageExtractor,
    _detect_language,
    _extract_keywords_zh,
    _extract_keywords_en,
    detect_active_projects,
    run_extraction,
    build_project_name_mapping,
    humanize_project_name,
    _heuristic_decode_project_dir,
)
from core.bootstrap.writer import (
    is_at_default,
    write_profile,
    write_style,
    write_preferences,
    write_lessons,
    write_domain_lessons,
    generate_report,
    save_report,
)
from core.bootstrap.prompt import heuristic_synthesis, build_system_prompt, build_user_prompt
from core.bootstrap.classifier import classify_lessons, classify_lessons_semantic, deduplicate_against_file


# ── EvidenceBundle Tests ──────────────────────────────────

class TestEvidenceBundle:
    """Test EvidenceBundle dataclass."""

    def test_default_values(self):
        bundle = EvidenceBundle()
        assert bundle.user_name == ""
        assert bundle.detected_language == "en"
        assert bundle.total_messages == 0
        assert bundle.project_distribution == {}

    def test_to_dict_roundtrip(self):
        bundle = EvidenceBundle(user_name="Alice", total_messages=100)
        d = bundle.to_dict()
        restored = EvidenceBundle.from_dict(d)
        assert restored.user_name == "Alice"
        assert restored.total_messages == 100

    def test_to_json_roundtrip(self):
        bundle = EvidenceBundle(
            user_name="Bob",
            detected_language="zh",
            project_distribution={"proj-a": 50},
        )
        json_str = bundle.to_json()
        restored = EvidenceBundle.from_json(json_str)
        assert restored.user_name == "Bob"
        assert restored.detected_language == "zh"
        assert restored.project_distribution == {"proj-a": 50}

    def test_to_prompt_context_size(self):
        """Prompt context should be under 40KB."""
        bundle = EvidenceBundle(
            user_name="Test",
            total_messages=1000,
            user_message_samples=["msg " * 50] * 30,
            topic_keywords={f"kw{i}": i for i in range(100)},
        )
        ctx = bundle.to_prompt_context()
        assert len(ctx) < 40000

    def test_to_prompt_context_contains_sections(self):
        bundle = EvidenceBundle(
            user_name="Alice",
            detected_language="en",
            total_messages=500,
            project_distribution={"myproject": 100},
            topic_keywords={"react": 20},
            user_message_samples=["How do I..."],
            plan_summaries=["Build feature X"],
            learning_candidates=[{"type": "correction", "summary": "test", "confidence": "high", "evidence": "..."}],
            project_contexts={"myproject": "# My Project\nA web app for testing"},
            tech_stack=["TypeScript", "Python"],
            work_type_signals={"coding": 50, "research": 20},
            session_topics=[{"user_intent": "Build a feature", "assistant_summary": "Sure, let me help"}],
        )
        ctx = bundle.to_prompt_context()
        assert "USER CONVERSATION HISTORY ANALYSIS" in ctx
        assert "PROJECT DISTRIBUTION" in ctx
        assert "TOPIC KEYWORDS" in ctx
        assert "USER MESSAGE SAMPLES" in ctx
        assert "PLAN FILE TITLES" in ctx
        assert "LEARNING SIGNAL CANDIDATES" in ctx
        assert "PROJECT DESCRIPTIONS" in ctx
        assert "TECHNOLOGY & TOOLS" in ctx
        assert "WORK TYPE DISTRIBUTION" in ctx
        assert "SESSION TOPICS" in ctx
        assert "Alice" in ctx

    def test_from_dict_ignores_unknown_fields(self):
        d = {"user_name": "X", "unknown_field": 42}
        bundle = EvidenceBundle.from_dict(d)
        assert bundle.user_name == "X"


# ── Language Detection Tests ──────────────────────────────

class TestLanguageDetection:
    """Test _detect_language()"""

    def test_chinese_text(self):
        lang, mix = _detect_language("这是一段中文测试文本")
        assert lang == "zh"
        assert mix["zh"] > 0.5

    def test_english_text(self):
        lang, mix = _detect_language("This is an English test text")
        assert lang == "en"
        assert mix["en"] > 0.5

    def test_empty_text(self):
        lang, mix = _detect_language("")
        assert lang == "en"

    def test_mixed_text(self):
        lang, mix = _detect_language("这是Chinese混合English的text")
        assert lang in ("zh", "en")
        assert mix["zh"] > 0
        assert mix["en"] > 0

    def test_numbers_only(self):
        lang, _ = _detect_language("12345 67890")
        assert lang == "en"  # Default


class TestKeywordExtraction:
    """Test keyword extraction functions."""

    def test_english_keywords(self):
        kw = _extract_keywords_en("React component design patterns for building applications")
        assert "react" in kw
        assert "component" in kw
        # Stop words excluded
        assert "for" not in kw

    def test_chinese_keywords(self):
        kw = _extract_keywords_zh("产品设计方法论和用户需求分析方法")
        assert len(kw) > 0
        # Should not contain single-char stop words
        for k in kw:
            assert len(k) >= 2

    def test_english_stop_words_filtered(self):
        kw = _extract_keywords_en("the is are was were have has do does")
        assert len(kw) == 0

    def test_empty_text(self):
        assert _extract_keywords_en("") == {}
        assert _extract_keywords_zh("") == {}


# ── HistoryExtractor Tests ────────────────────────────────

class TestHistoryExtractor:
    """Test HistoryExtractor."""

    def test_missing_file(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        extractor = HistoryExtractor(claude_dir)
        result = extractor.extract()
        assert result["total_messages"] == 0

    def test_basic_extraction(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        history = claude_dir / "history.jsonl"
        entries = [
            json.dumps({"type": "human", "message": {"content": "帮我写PRD"}, "project": "/home/user/webapp", "timestamp": "2026-01-01T10:00:00"}),
            json.dumps({"type": "human", "message": {"content": "分析竞品"}, "project": "/home/user/webapp", "timestamp": "2026-01-02T10:00:00"}),
            json.dumps({"type": "human", "message": {"content": "Fix bug"}, "project": "/home/user/other", "timestamp": "2026-01-03T10:00:00"}),
        ]
        history.write_text("\n".join(entries))

        extractor = HistoryExtractor(claude_dir)
        result = extractor.extract()
        assert result["total_messages"] == 3
        assert "webapp" in str(result["project_distribution"])

    def test_date_range(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        history = claude_dir / "history.jsonl"
        entries = [
            json.dumps({"type": "human", "message": {"content": "first"}, "timestamp": "2026-01-01T10:00:00"}),
            json.dumps({"type": "human", "message": {"content": "last"}, "timestamp": "2026-03-01T10:00:00"}),
        ]
        history.write_text("\n".join(entries))

        extractor = HistoryExtractor(claude_dir)
        result = extractor.extract()
        assert "2026-01-01" in result["date_range"]["earliest"]
        assert "2026-03-01" in result["date_range"]["latest"]

    def test_nested_content_extraction(self, tmp_path):
        """Test that nested {"message": {"content": "..."}} is properly extracted."""
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        history = claude_dir / "history.jsonl"
        entries = []
        # Create enough messages to trigger sampling (every 3rd)
        for i in range(6):
            entries.append(json.dumps({
                "type": "human",
                "message": {"content": f"产品需求分析第{i}步"},
                "timestamp": f"2026-01-0{i+1}T10:00:00",
            }))
        history.write_text("\n".join(entries))

        extractor = HistoryExtractor(claude_dir)
        result = extractor.extract()
        assert result["detected_language"] == "zh"

    def test_handles_malformed_lines(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        history = claude_dir / "history.jsonl"
        history.write_text("not json\n{bad json\n" + json.dumps({"type": "human", "message": "test", "timestamp": "2026-01-01T10:00:00"}) + "\n")

        extractor = HistoryExtractor(claude_dir)
        result = extractor.extract()
        assert result["total_messages"] == 1  # Only valid line counted


# ── TranscriptSampler Tests ───────────────────────────────

class TestTranscriptSampler:
    """Test TranscriptSampler."""

    def test_missing_projects_dir(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        sampler = TranscriptSampler(claude_dir)
        result = sampler.sample()
        assert result["sessions_total"] == 0
        assert result["sessions_sampled"] == 0

    def test_samples_sessions(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        projects_dir = claude_dir / "projects" / "testproj"
        projects_dir.mkdir(parents=True)

        # Create a session with enough turns
        session = projects_dir / "session1.jsonl"
        entries = []
        for i in range(10):
            entries.append(json.dumps({"type": "human", "message": {"content": f"User message {i}"}, "timestamp": f"2026-01-01T{10+i}:00:00"}))
            entries.append(json.dumps({"type": "assistant", "message": {"content": f"Assistant reply {i}"}, "timestamp": f"2026-01-01T{10+i}:00:30"}))
        session.write_text("\n".join(entries))

        sampler = TranscriptSampler(claude_dir, timeout_seconds=10)
        result = sampler.sample()
        assert result["sessions_total"] >= 1
        assert result["sessions_sampled"] >= 1
        assert len(result["user_message_samples"]) > 0

    def test_skips_tiny_sessions(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        projects_dir = claude_dir / "projects" / "testproj"
        projects_dir.mkdir(parents=True)

        # Tiny session (< 200 bytes)
        tiny = projects_dir / "tiny.jsonl"
        tiny.write_text(json.dumps({"type": "human", "message": {"content": "hi"}}))

        sampler = TranscriptSampler(claude_dir)
        result = sampler.sample()
        assert result["sessions_total"] == 0  # Tiny file skipped


# ── LearningExtractor Tests ──────────────────────────────

class TestLearningExtractor:
    """Test LearningExtractor."""

    def test_detects_correction(self):
        messages = [
            {"role": "assistant", "content": "I think X is the answer."},
            {"role": "user", "content": "不是这样的，you got it wrong"},
            {"role": "assistant", "content": "Sorry, you're right. The correct answer is Y."},
        ]
        extractor = LearningExtractor()
        results = extractor.extract([messages])
        assert any(r["type"] == "correction_sequence" for r in results)

    def test_detects_explicit_lesson(self):
        messages = [
            {"role": "user", "content": "What happened?"},
            {"role": "assistant", "content": "以后一定要先做需求分析，这是关键的发现"},
            {"role": "user", "content": "OK"},
            {"role": "assistant", "content": "Let me continue."},
        ]
        extractor = LearningExtractor()
        results = extractor.extract([messages])
        assert any(r["type"] == "explicit_lesson" for r in results)

    def test_detects_retry_pattern(self):
        messages = [
            {"role": "assistant", "content": "Here's draft 1"},
            {"role": "user", "content": "重新来一遍"},
            {"role": "assistant", "content": "Here's draft 2"},
            {"role": "user", "content": "再来一次"},
            {"role": "assistant", "content": "Here's draft 3"},
        ]
        extractor = LearningExtractor()
        results = extractor.extract([messages])
        assert any(r["type"] == "retry_pattern" for r in results)

    def test_empty_sessions(self):
        extractor = LearningExtractor()
        results = extractor.extract([])
        assert results == []

    def test_filters_low_confidence(self):
        """Only high/medium confidence should be returned."""
        extractor = LearningExtractor()
        # Short session, unlikely to generate any results
        messages = [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "hello"},
        ]
        results = extractor.extract([messages])
        for r in results:
            assert r["confidence"] in ("high", "medium")


# ── PlanExtractor Tests ───────────────────────────────────

class TestPlanExtractor:
    """Test PlanExtractor."""

    def test_missing_plans_dir(self, tmp_path):
        extractor = PlanExtractor(tmp_path / ".claude")
        assert extractor.extract() == []

    def test_extracts_titles(self, tmp_path):
        plans_dir = tmp_path / ".claude" / "plans"
        plans_dir.mkdir(parents=True)
        (plans_dir / "plan1.md").write_text("# My Feature Plan\n\nSome details...\n")
        (plans_dir / "plan2.md").write_text("# Another Plan\n\nMore details...\n")

        extractor = PlanExtractor(tmp_path / ".claude")
        titles = extractor.extract()
        assert len(titles) == 2
        assert "My Feature Plan" in titles
        assert "Another Plan" in titles

    def test_extracts_first_line_if_no_heading(self, tmp_path):
        plans_dir = tmp_path / ".claude" / "plans"
        plans_dir.mkdir(parents=True)
        (plans_dir / "plan.md").write_text("This is the first line\n\nMore...\n")

        extractor = PlanExtractor(tmp_path / ".claude")
        titles = extractor.extract()
        assert len(titles) == 1
        assert "This is the first line" in titles[0]


# ── StatsExtractor Tests ──────────────────────────────────

class TestStatsExtractor:
    """Test StatsExtractor."""

    def test_missing_files(self, tmp_path):
        extractor = StatsExtractor(tmp_path / ".claude")
        assert extractor.extract() == {}

    def test_reads_stats_cache(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        stats = claude_dir / "stats-cache.json"
        stats.write_text(json.dumps({"total_sessions": 42, "total_messages": 1000}))

        extractor = StatsExtractor(claude_dir)
        result = extractor.extract()
        assert result.get("total_sessions") == 42


# ── ProjectContextExtractor Tests ────────────────────────

class TestProjectContextExtractor:
    """Test ProjectContextExtractor."""

    def test_reads_claude_md(self, tmp_path):
        """Should read CLAUDE.md from project directory."""
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()

        # Create a project directory with CLAUDE.md
        project_dir = tmp_path / "my-project"
        project_dir.mkdir()
        (project_dir / "CLAUDE.md").write_text("# My Project\n\nA web application for managing tasks.\n")

        mapping = {"-Users-test-Desktop-my-project": str(project_dir)}
        extractor = ProjectContextExtractor(claude_dir)
        result = extractor.extract(mapping)

        assert len(result) >= 1
        # Should contain the CLAUDE.md content
        found = False
        for name, excerpt in result.items():
            if "web application" in excerpt or "My Project" in excerpt:
                found = True
        assert found

    def test_fallback_to_readme(self, tmp_path):
        """Should fallback to README.md when CLAUDE.md is missing."""
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()

        project_dir = tmp_path / "my-project"
        project_dir.mkdir()
        (project_dir / "README.md").write_text("# My Project\n\nA CLI tool for data processing.\n")

        mapping = {"-Users-test-Desktop-my-project": str(project_dir)}
        extractor = ProjectContextExtractor(claude_dir)
        result = extractor.extract(mapping)

        assert len(result) >= 1
        found = False
        for name, excerpt in result.items():
            if "CLI tool" in excerpt or "data processing" in excerpt:
                found = True
        assert found

    def test_missing_project_dir(self, tmp_path):
        """Should handle missing project directories gracefully."""
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()

        mapping = {"-Users-test-Desktop-nonexistent": "/nonexistent/path"}
        extractor = ProjectContextExtractor(claude_dir)
        result = extractor.extract(mapping)

        assert result == {}

    def test_empty_mapping(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()

        extractor = ProjectContextExtractor(claude_dir)
        result = extractor.extract({})
        assert result == {}

    def test_truncates_long_content(self, tmp_path):
        """Should truncate content to 2000 chars."""
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()

        project_dir = tmp_path / "big-project"
        project_dir.mkdir()
        (project_dir / "CLAUDE.md").write_text("A" * 3000)

        mapping = {"-Users-test-Desktop-big-project": str(project_dir)}
        extractor = ProjectContextExtractor(claude_dir)
        result = extractor.extract(mapping)

        for name, excerpt in result.items():
            assert len(excerpt) <= 2010  # 2000 + "..."


# ── ToolUsageExtractor Tests ─────────────────────────────

class TestToolUsageExtractor:
    """Test ToolUsageExtractor."""

    def test_extracts_tool_usage(self):
        """Should count tool_use blocks from assistant messages."""
        sessions = [[
            {"role": "user", "content": "Help me edit this file"},
            {"role": "assistant", "content": "Sure", "raw_content_blocks": [
                {"type": "text", "text": "Let me edit that."},
                {"type": "tool_use", "name": "Edit", "input": {"file_path": "/tmp/test.py"}},
                {"type": "tool_use", "name": "Read", "input": {"file_path": "/tmp/test.py"}},
            ]},
            {"role": "user", "content": "Now run tests"},
            {"role": "assistant", "content": "Running", "raw_content_blocks": [
                {"type": "tool_use", "name": "Bash", "input": {"command": "pytest"}},
                {"type": "tool_use", "name": "Edit", "input": {"file_path": "/tmp/test.ts"}},
            ]},
        ]]

        extractor = ToolUsageExtractor()
        result = extractor.extract(sessions)

        assert result["tool_usage"]["Edit"] == 2
        assert result["tool_usage"]["Read"] == 1
        assert result["tool_usage"]["Bash"] == 1

    def test_extracts_file_extensions(self):
        """Should extract file extensions from tool inputs."""
        sessions = [[
            {"role": "assistant", "content": "", "raw_content_blocks": [
                {"type": "tool_use", "name": "Edit", "input": {"file_path": "/tmp/app.tsx"}},
                {"type": "tool_use", "name": "Read", "input": {"file_path": "/src/main.py"}},
                {"type": "tool_use", "name": "Read", "input": {"file_path": "/src/utils.py"}},
            ]},
        ]]

        extractor = ToolUsageExtractor()
        result = extractor.extract(sessions)

        assert result["file_extensions"]["tsx"] == 1
        assert result["file_extensions"]["py"] == 2

    def test_infers_tech_stack(self):
        """Should map file extensions to technology names."""
        sessions = [[
            {"role": "assistant", "content": "", "raw_content_blocks": [
                {"type": "tool_use", "name": "Edit", "input": {"file_path": "/src/app.tsx"}},
                {"type": "tool_use", "name": "Edit", "input": {"file_path": "/src/server.py"}},
                {"type": "tool_use", "name": "Edit", "input": {"file_path": "/src/util.ts"}},
            ]},
        ]]

        extractor = ToolUsageExtractor()
        result = extractor.extract(sessions)

        assert "TypeScript/React" in result["tech_stack"]
        assert "Python" in result["tech_stack"]
        assert "TypeScript" in result["tech_stack"]

    def test_work_type_signals(self):
        """Should classify tools into work types."""
        sessions = [[
            {"role": "assistant", "content": "", "raw_content_blocks": [
                {"type": "tool_use", "name": "Edit", "input": {}},
                {"type": "tool_use", "name": "Write", "input": {}},
                {"type": "tool_use", "name": "WebSearch", "input": {}},
                {"type": "tool_use", "name": "TaskCreate", "input": {}},
            ]},
        ]]

        extractor = ToolUsageExtractor()
        result = extractor.extract(sessions)

        assert result["work_type_signals"]["coding"] == 2
        assert result["work_type_signals"]["research"] == 1
        assert result["work_type_signals"]["planning"] == 1

    def test_empty_sessions(self):
        """Should handle empty session list."""
        extractor = ToolUsageExtractor()
        result = extractor.extract([])

        assert result["tool_usage"] == {}
        assert result["file_extensions"] == {}
        assert result["tech_stack"] == []
        assert result["work_type_signals"] == {}

    def test_ignores_non_assistant_messages(self):
        """Should only process assistant messages."""
        sessions = [[
            {"role": "user", "content": "test", "raw_content_blocks": [
                {"type": "tool_use", "name": "Edit", "input": {}},
            ]},
        ]]

        extractor = ToolUsageExtractor()
        result = extractor.extract(sessions)

        assert result["tool_usage"] == {}


# ── Active Projects Tests ─────────────────────────────────

class TestDetectActiveProjects:
    """Test detect_active_projects()."""

    def test_no_projects_dir(self, tmp_path):
        result = detect_active_projects(tmp_path / ".claude")
        assert result == []

    def test_detects_recent_projects(self, tmp_path):
        projects_dir = tmp_path / ".claude" / "projects" / "my-project"
        projects_dir.mkdir(parents=True)
        (projects_dir / "session.jsonl").write_text("{}")

        result = detect_active_projects(tmp_path / ".claude", days=30)
        assert len(result) >= 1


# ── Project Name Normalization Tests ─────────────────────

class TestProjectNameNormalization:
    """Test humanize_project_name() and related functions."""

    # -- humanize_project_name: encoded dir names --

    def test_standard_encoded_name(self):
        result = humanize_project_name("-Users-david-Downloads-my-prototype-5")
        assert result == "my-prototype-5"

    def test_encoded_name_desktop(self):
        result = humanize_project_name("-Users-davidcitro-Desktop-my-app")
        assert result == "my-app"

    def test_encoded_name_documents(self):
        result = humanize_project_name("-Users-alice-Documents-project-x")
        assert result == "project-x"

    def test_encoded_name_home_only(self):
        """When only home dir is present, fallback to username."""
        result = humanize_project_name("-Users-davidcitro")
        assert result == "davidcitro"

    # -- humanize_project_name: with mapping (CJK recovery) --

    def test_chinese_name_with_mapping(self):
        mapping = {"-Users-testuser-Desktop-----": "/Users/testuser/Desktop/我的项目"}
        result = humanize_project_name("-Users-testuser-Desktop-----", mapping)
        assert result == "我的项目"

    def test_mapping_deep_path(self):
        mapping = {"-Users-bob-Projects-work-repo": "/Users/bob/Projects/work/repo"}
        result = humanize_project_name("-Users-bob-Projects-work-repo", mapping)
        assert result == "repo"

    # -- humanize_project_name: real file paths --

    def test_real_path_standard(self):
        result = humanize_project_name("/Users/david/Desktop/my-prototype-5")
        assert result == "my-prototype-5"

    def test_real_path_chinese(self):
        result = humanize_project_name("/Users/testuser/Desktop/我的项目")
        assert result == "我的项目"

    def test_real_path_deep(self):
        result = humanize_project_name("/Users/alice/Documents/Projects/my-app")
        assert result == "my-app"

    # -- humanize_project_name: already clean names --

    def test_already_clean(self):
        assert humanize_project_name("my-prototype-5") == "my-prototype-5"

    def test_simple_name(self):
        assert humanize_project_name("myproject") == "myproject"

    def test_empty_string(self):
        assert humanize_project_name("") == ""

    # -- humanize_project_name: partial paths from history --

    def test_partial_path_desktop(self):
        result = humanize_project_name("Desktop/我的项目")
        assert result == "我的项目"

    def test_partial_path_documents(self):
        result = humanize_project_name("Documents/my-project")
        assert result == "my-project"

    # -- _heuristic_decode_project_dir --

    def test_heuristic_strips_users_prefix(self):
        result = _heuristic_decode_project_dir("-Users-john-Desktop-app")
        assert result == "app"

    def test_heuristic_home_prefix(self):
        result = _heuristic_decode_project_dir("-home-user-repos-tool")
        assert result == "tool"

    def test_heuristic_non_encoded(self):
        result = _heuristic_decode_project_dir("plain-name")
        assert result == "plain-name"

    def test_heuristic_empty(self):
        result = _heuristic_decode_project_dir("")
        assert result == ""

    # -- build_project_name_mapping --

    def test_build_mapping_from_jsonl(self, tmp_path):
        projects_dir = tmp_path / ".claude" / "projects" / "-Users-test-Desktop-myapp"
        projects_dir.mkdir(parents=True)
        session = projects_dir / "session.jsonl"
        session.write_text(json.dumps({"cwd": "/Users/test/Desktop/myapp", "type": "human", "message": "hello"}) + "\n")

        mapping = build_project_name_mapping(tmp_path / ".claude")
        assert "-Users-test-Desktop-myapp" in mapping
        assert mapping["-Users-test-Desktop-myapp"] == "/Users/test/Desktop/myapp"

    def test_build_mapping_empty(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        mapping = build_project_name_mapping(claude_dir)
        assert mapping == {}

    def test_build_mapping_no_cwd(self, tmp_path):
        projects_dir = tmp_path / ".claude" / "projects" / "proj"
        projects_dir.mkdir(parents=True)
        session = projects_dir / "session.jsonl"
        session.write_text(json.dumps({"type": "human", "message": "hi"}) + "\n")

        mapping = build_project_name_mapping(tmp_path / ".claude")
        assert "proj" not in mapping

    # -- Regression: heuristic_synthesis should not output encoded paths --

    def test_heuristic_synthesis_no_encoded_paths(self):
        """Profile output should not contain -Users- encoded paths."""
        bundle = EvidenceBundle(
            user_name="David",
            detected_language="en",
            active_projects=["my-prototype-5", "personal-memory-system"],
            project_distribution={"my-prototype-5": 80, "personal-memory-system": 20},
            topic_keywords={"code": 10, "api": 5},
        )
        result = heuristic_synthesis(bundle)
        assert "-Users-" not in result["profile"]
        assert "-Users-" not in result["preferences"]

    def test_detect_active_projects_with_mapping(self, tmp_path):
        """detect_active_projects should return humanized names."""
        encoded_name = "-Users-test-Desktop-----"
        projects_dir = tmp_path / ".claude" / "projects" / encoded_name
        projects_dir.mkdir(parents=True)
        session = projects_dir / "session.jsonl"
        session.write_text(json.dumps({"cwd": "/Users/test/Desktop/我的项目"}) + "\n")

        mapping = {encoded_name: "/Users/test/Desktop/我的项目"}
        result = detect_active_projects(tmp_path / ".claude", days=30, name_mapping=mapping)
        assert len(result) >= 1
        assert result[0] == "我的项目"

    def test_history_extractor_normalizes_project_names(self, tmp_path):
        """HistoryExtractor._process_entry should normalize project paths."""
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        history = claude_dir / "history.jsonl"
        entries = [
            json.dumps({"type": "human", "message": "test", "cwd": "/Users/david/Desktop/my-prototype-5", "timestamp": "2026-01-01T10:00:00"}),
            json.dumps({"type": "human", "message": "test2", "cwd": "/Users/david/Desktop/my-prototype-5", "timestamp": "2026-01-02T10:00:00"}),
        ]
        history.write_text("\n".join(entries))

        extractor = HistoryExtractor(claude_dir)
        result = extractor.extract()
        # Should not have "Desktop/my-prototype-5" as key
        keys = list(result["project_distribution"].keys())
        for key in keys:
            assert "Desktop/" not in key
            assert "/Users/" not in key


# ── is_at_default Tests ───────────────────────────────────

class TestIsAtDefault:
    """Test is_at_default() detection."""

    def test_template_file_is_default(self, tmp_path):
        f = tmp_path / "test.md"
        f.write_text("## Work\n\n- TBD\n\n## Content\n\n- TBD\n\n## Tool\n\n- TBD\n")
        assert is_at_default(f) is True

    def test_chinese_template_is_default(self, tmp_path):
        f = tmp_path / "test.md"
        f.write_text("## 工作偏好\n\n- 待补充\n\n## 内容偏好\n\n- 待补充\n\n## 工具偏好\n\n- 待补充\n")
        assert is_at_default(f) is True

    def test_edited_file_not_default(self, tmp_path):
        f = tmp_path / "test.md"
        f.write_text("## Work\n\n- I prefer vim\n- Use dark theme\n")
        assert is_at_default(f) is False

    def test_mixed_content_below_threshold(self, tmp_path):
        f = tmp_path / "test.md"
        f.write_text("## Work\n\n- I use vim\n- TBD\n")
        assert is_at_default(f, threshold=3) is False
        assert is_at_default(f, threshold=1) is True

    def test_missing_file(self, tmp_path):
        assert is_at_default(tmp_path / "nonexistent.md") is False

    def test_empty_file(self, tmp_path):
        f = tmp_path / "empty.md"
        f.write_text("")
        assert is_at_default(f) is True

    def test_tbd_bracket_markers(self, tmp_path):
        f = tmp_path / "test.md"
        f.write_text("Name: [TBD]\nRole: [TBD]\nStage: [待填写]\n")
        assert is_at_default(f) is True


# ── Safe Writing Tests ────────────────────────────────────

class TestSafeWriting:
    """Test safe writing functions."""

    def _make_template_profile(self, path, lang="en"):
        me = path / "_me"
        me.mkdir(parents=True, exist_ok=True)
        if lang == "zh":
            (me / "profile.md").write_text("# 用户档案\n\n## 基本信息\n\n- 姓名：TBD\n- 角色：TBD\n- 公司：TBD\n")
        else:
            (me / "profile.md").write_text("# Profile\n\n## Basic Information\n\n- Name: TBD\n- Role: TBD\n- Company: TBD\n")

    def _make_template_preferences(self, path, lang="en"):
        me = path / "_me"
        me.mkdir(parents=True, exist_ok=True)
        if lang == "zh":
            (me / "preferences.md").write_text("# 偏好\n\n## 工作偏好\n\n- 待补充\n\n## 内容偏好\n\n- 待补充\n\n## 工具偏好\n\n- 待补充\n")
        else:
            (me / "preferences.md").write_text("# Prefs\n\n## Work Preferences\n\n- TBD\n\n## Content Preferences\n\n- TBD\n\n## Tool Preferences\n\n- TBD\n")

    def _make_template_style(self, path, lang="en"):
        me = path / "_me"
        me.mkdir(parents=True, exist_ok=True)
        if lang == "zh":
            (me / "writing-style.md").write_text(
                "# 写作风格\n\n**一句话概括**：TBD\n\n### 表达偏好\n\n- 待补充\n\n### 避免的表达\n\n- TBD\n- TBD\n"
            )
        else:
            (me / "writing-style.md").write_text(
                "# Style\n\n**One-line summary**: TBD\n\n### Expression Preferences\n\n- TBD\n\n### Expressions to Avoid\n\n- TBD\n- TBD\n"
            )

    def _make_template_lessons(self, path, lang="en"):
        me = path / "_me"
        me.mkdir(parents=True, exist_ok=True)
        if lang == "zh":
            (me / "lessons.md").write_text("# 经验教训库\n\n| 编号 | 经验 | 来源 | 适用场景 | 关键词 |\n|------|------|------|---------|--------|\n\n")
        else:
            (me / "lessons.md").write_text("# Lessons\n\n| ID | Lesson | Source | Scenario | Keywords |\n|----|--------|--------|----------|----------|\n\n")

    def test_write_profile_at_default(self, tmp_path):
        self._make_template_profile(tmp_path)
        result = write_profile(tmp_path, "## Basic Info\n\n- Name: Alice\n- Role: PM\n")
        assert result["action"] == "written"

    def test_write_profile_already_edited(self, tmp_path):
        me = tmp_path / "_me"
        me.mkdir()
        (me / "profile.md").write_text("# Profile\n\n- Name: Real User\n- Role: Developer\n")
        result = write_profile(tmp_path, "## New Content")
        assert result["action"] == "skipped"
        assert "already edited" in result["reason"]

    def test_write_profile_missing_file(self, tmp_path):
        me = tmp_path / "_me"
        me.mkdir()
        result = write_profile(tmp_path, "content")
        assert result["action"] == "skipped"
        assert "does not exist" in result["reason"]

    def test_write_profile_empty_content(self, tmp_path):
        self._make_template_profile(tmp_path)
        result = write_profile(tmp_path, "")
        assert result["action"] == "skipped"

    def test_write_preferences_at_default(self, tmp_path):
        self._make_template_preferences(tmp_path)
        result = write_preferences(tmp_path, "## Work\n\n- Vim\n- Dark theme\n")
        assert result["action"] == "written"

    def test_write_style_at_default(self, tmp_path):
        self._make_template_style(tmp_path)
        result = write_style(tmp_path, "**One-line summary**: Concise and direct\n\n### Expression Preferences\n\n- Short sentences\n")
        assert result["action"] == "written"

    def test_write_lessons_to_empty_table(self, tmp_path):
        self._make_template_lessons(tmp_path)
        lesson_rows = "| G1 | Test lesson 1 | bootstrap | testing | test |\n| G2 | Test lesson 2 | bootstrap | testing | test |"
        result = write_lessons(tmp_path, lesson_rows)
        assert result["action"] == "written"
        assert "2 lessons" in result["reason"]

        # Verify content
        content = (tmp_path / "_me" / "lessons.md").read_text()
        assert "| G1 |" in content
        assert "| G2 |" in content

    def test_write_lessons_skips_existing(self, tmp_path):
        me = tmp_path / "_me"
        me.mkdir()
        (me / "lessons.md").write_text(
            "# Lessons\n\n| ID | Lesson |\n|----|--------|\n| G1 | Existing lesson |\n"
        )
        result = write_lessons(tmp_path, "| G2 | New lesson |")
        assert result["action"] == "skipped"
        assert "already has lessons" in result["reason"]

    def test_write_lessons_no_content(self, tmp_path):
        self._make_template_lessons(tmp_path)
        result = write_lessons(tmp_path, "")
        assert result["action"] == "skipped"


# ── Heuristic Synthesis Tests ─────────────────────────────

class TestHeuristicSynthesis:
    """Test heuristic_synthesis() fallback."""

    def test_english_synthesis(self):
        bundle = EvidenceBundle(
            user_name="Alice",
            detected_language="en",
            project_distribution={"web-app": 50},
            topic_keywords={"react": 20, "component": 15, "api": 10},
            avg_message_length=100,
            active_projects=["web-app"],
        )
        result = heuristic_synthesis(bundle)
        assert "profile" in result
        assert "writing_style" in result
        assert "preferences" in result
        assert "lessons" in result
        assert "Alice" in result["profile"]

    @patch("core.bootstrap.classifier._classify_with_llm", return_value=None)
    def test_chinese_synthesis(self, mock_llm):
        bundle = EvidenceBundle(
            user_name="小明",
            detected_language="zh",
            project_distribution={"webapp": 80},
            topic_keywords={"产品": 30, "PRD": 25},
            avg_message_length=150,
            active_projects=["webapp"],
            learning_candidates=[
                {"type": "correction", "summary": "PRD写不好时先检查上游需求是否清晰", "confidence": "high"},
            ],
        )
        result = heuristic_synthesis(bundle)
        assert "小明" in result["profile"]
        assert "产品经理" in result["profile"]
        # With keyword fallback, PRD keyword routes to product domain
        assert "domain_lessons" in result
        has_lessons = bool(result["lessons"].strip()) or bool(result["domain_lessons"].get("product"))
        assert has_lessons, "Expected lessons in general or product bucket"

    def test_role_inference_developer(self):
        bundle = EvidenceBundle(
            detected_language="en",
            topic_keywords={"code": 50, "bug": 30, "api": 25, "function": 20},
        )
        result = heuristic_synthesis(bundle)
        assert "Developer" in result["profile"]

    def test_empty_evidence(self):
        bundle = EvidenceBundle()
        result = heuristic_synthesis(bundle)
        assert "profile" in result
        assert "TBD" in result["profile"]

    def test_style_based_on_message_length(self):
        # Short messages
        bundle = EvidenceBundle(detected_language="en", avg_message_length=30)
        result = heuristic_synthesis(bundle)
        assert "Minimalist" in result["writing_style"] or "short" in result["writing_style"].lower()

        # Long messages
        bundle2 = EvidenceBundle(detected_language="en", avg_message_length=250)
        result2 = heuristic_synthesis(bundle2)
        assert "Detailed" in result2["writing_style"] or "thorough" in result2["writing_style"].lower()

    def test_profile_with_project_contexts(self):
        """Profile should contain project descriptions when project_contexts is available."""
        bundle = EvidenceBundle(
            user_name="Test",
            detected_language="en",
            active_projects=["my-app", "my-lib"],
            project_distribution={"my-app": 50, "my-lib": 30},
            project_contexts={
                "my-app": "# My App\n\nA web application for task management.",
                "my-lib": "# My Library\n\nA shared utility library.",
            },
            topic_keywords={"code": 10},
        )
        result = heuristic_synthesis(bundle)
        profile = result["profile"]
        assert "my-app" in profile
        assert "my-lib" in profile
        # Should have descriptions, not just bare names
        assert "task management" in profile.lower() or "web application" in profile.lower()

    def test_profile_developer_has_tech_stack(self):
        """Developer role should have tech stack section."""
        bundle = EvidenceBundle(
            detected_language="en",
            topic_keywords={"code": 50, "bug": 30, "api": 25},
            tech_stack=["TypeScript", "Python", "React"],
            work_type_signals={"coding": 100, "research": 10},
        )
        result = heuristic_synthesis(bundle)
        profile = result["profile"]
        assert "Tech Stack" in profile
        assert "TypeScript" in profile

    def test_profile_non_developer_no_tech_stack(self):
        """Non-developer role should NOT have tech stack section."""
        bundle = EvidenceBundle(
            detected_language="en",
            topic_keywords={"产品": 30, "PRD": 25, "需求": 20},
            tech_stack=["TypeScript"],
            work_type_signals={"planning": 50, "research": 30},
        )
        result = heuristic_synthesis(bundle)
        profile = result["profile"]
        assert "Tech Stack" not in profile

    def test_work_pattern_in_profile(self):
        """Profile should contain work pattern percentages."""
        bundle = EvidenceBundle(
            detected_language="en",
            topic_keywords={"code": 10},
            work_type_signals={"coding": 60, "research": 25, "planning": 15},
        )
        result = heuristic_synthesis(bundle)
        profile = result["profile"]
        assert "Work Pattern" in profile
        assert "%" in profile

    def test_profile_new_structure_sections(self):
        """Profile should contain the new section structure."""
        bundle = EvidenceBundle(
            user_name="Test",
            detected_language="en",
            active_projects=["proj-a"],
            project_distribution={"proj-a": 50},
            topic_keywords={"code": 10},
            work_type_signals={"coding": 50},
        )
        result = heuristic_synthesis(bundle)
        profile = result["profile"]
        assert "## Basic Information" in profile
        assert "## Products & Projects" in profile
        assert "## Current Work Focus" in profile
        assert "## Work Pattern" in profile


# ── Classifier Tests ─────────────────────────────────────

class TestClassifier:
    """Test classify_lessons() domain routing."""

    def test_classify_product_lesson(self):
        candidates = [
            {"summary": "PRD writing should define product features before listing requirements", "type": "correction", "confidence": "high"},
        ]
        result = classify_lessons(candidates)
        assert len(result["product"]) == 1
        assert len(result["general"]) == 0
        assert len(result["growth"]) == 0

    def test_classify_growth_lesson(self):
        candidates = [
            {"summary": "SEO growth strategy needs to focus on marketing conversion funnel", "type": "lesson", "confidence": "high"},
        ]
        result = classify_lessons(candidates)
        assert len(result["growth"]) == 1
        assert len(result["general"]) == 0

    def test_classify_general_lesson(self):
        candidates = [
            {"summary": "Keep documentation concise and well-organized", "type": "lesson", "confidence": "medium"},
        ]
        result = classify_lessons(candidates)
        assert len(result["general"]) == 1
        assert len(result["product"]) == 0
        assert len(result["growth"]) == 0

    def test_classify_mixed_signals_picks_stronger(self):
        """When both domains match, pick the one with more keyword hits."""
        candidates = [
            {
                "summary": "The PRD requirement document should cover product feature design and user flow to improve conversion",
                "type": "lesson",
                "confidence": "high",
            },
        ]
        result = classify_lessons(candidates)
        # product has more keyword hits (PRD, requirement, product, feature, design, user flow) vs growth (conversion = 1)
        assert len(result["product"]) == 1
        assert len(result["growth"]) == 0

    def test_classify_empty_candidates(self):
        result = classify_lessons([])
        assert result == {"general": [], "product": [], "growth": []}

    def test_semantic_fallback_to_keyword(self):
        """classify_lessons_semantic falls back to keyword matching when LLM is unavailable."""
        candidates = [
            {"summary": "PRD writing should define product features first", "type": "correction"},
        ]
        # Even if LLM is unavailable, should still produce valid classification
        result = classify_lessons_semantic(candidates)
        assert "general" in result
        assert "product" in result
        assert "growth" in result
        total = len(result["product"]) + len(result["growth"]) + len(result["general"])
        assert total == 1

    def test_semantic_empty_candidates(self):
        result = classify_lessons_semantic([])
        assert result == {"general": [], "product": [], "growth": []}

    def test_classify_uses_evidence_field(self):
        """Evidence text should also be considered for classification."""
        candidates = [
            {
                "summary": "This approach proved very effective",
                "type": "lesson",
                "evidence": ["Discovered while discussing SEO growth strategy and marketing acquisition channels"],
            },
        ]
        result = classify_lessons(candidates)
        assert len(result["growth"]) == 1

    def test_classify_multiple_candidates(self):
        """Multiple candidates should be independently classified."""
        candidates = [
            {"summary": "PRD requirement definitions should be clear and specific", "type": "correction"},
            {"summary": "SEO keyword research and marketing strategy matter", "type": "lesson"},
            {"summary": "Keep code clean and readable", "type": "lesson"},
        ]
        result = classify_lessons(candidates)
        # "PRD" + "requirement" → product (>= 2 hits)
        assert len(result["product"]) >= 1
        # "SEO" + "marketing" → growth (>= 2 hits)
        assert len(result["growth"]) >= 1
        total = len(result["product"]) + len(result["growth"]) + len(result["general"])
        assert total == 3

    def test_deduplicate_exact_match(self, tmp_path):
        """Lesson with same summary as existing should be filtered."""
        f = tmp_path / "test.md"
        f.write_text(
            "# Test\n\n| ID | Lesson | Source | Impact |\n|------|------|------|------|\n"
            "| L1 | PRD should define supported features first | practice | important |\n"
        )
        lessons = [{"summary": "PRD should define supported features first"}]
        filtered, next_id = deduplicate_against_file(lessons, f, "L")
        assert len(filtered) == 0
        assert next_id == 2

    def test_deduplicate_partial_overlap(self, tmp_path):
        """Lesson with >60% word overlap should be filtered."""
        f = tmp_path / "test.md"
        f.write_text(
            "| ID | Lesson |\n|------|------|\n"
            "| G1 | Keep documentation concise clear and consistently styled |\n"
        )
        # High overlap with existing
        lessons = [{"summary": "Keep documentation concise clear and consistently"}]
        filtered, next_id = deduplicate_against_file(lessons, f, "G")
        assert len(filtered) == 0

    def test_deduplicate_no_match(self, tmp_path):
        """Lesson without overlap should pass through."""
        f = tmp_path / "test.md"
        f.write_text(
            "| ID | Lesson |\n|------|------|\n"
            "| L1 | PRD should define supported features first |\n"
        )
        lessons = [{"summary": "SEO strategy should focus on long-tail keywords"}]
        filtered, next_id = deduplicate_against_file(lessons, f, "L")
        assert len(filtered) == 1
        assert next_id == 2

    def test_deduplicate_empty_file(self, tmp_path):
        """Empty file should pass all lessons through."""
        f = tmp_path / "test.md"
        f.write_text("# Empty\n")
        lessons = [{"summary": "test lesson"}]
        filtered, next_id = deduplicate_against_file(lessons, f, "L")
        assert len(filtered) == 1
        assert next_id == 1

    def test_deduplicate_skips_placeholder_rows(self, tmp_path):
        """Placeholder rows (TBD) should not count as existing entries for dedup or max_id."""
        f = tmp_path / "test.md"
        f.write_text(
            "| ID | Lesson |\n|------|------|\n"
            "| GR1 | TBD |\n"
            "| GR2 | TBD |\n"
        )
        lessons = [{"summary": "test growth lesson"}]
        filtered, next_id = deduplicate_against_file(lessons, f, "GR")
        assert len(filtered) == 1
        assert next_id == 1  # Placeholders don't count for max_id


# ── Domain Lessons Writing Tests ─────────────────────────

class TestWriteDomainLessons:
    """Test write_domain_lessons() for domain CLAUDE.md files."""

    def _make_product_claude_md(self, path):
        """Create a Product/PRD/CLAUDE.md with lesson table."""
        product_dir = path / "Product" / "PRD"
        product_dir.mkdir(parents=True)
        (product_dir / "CLAUDE.md").write_text(
            "# PRD Writing Guide\n\n"
            "## Lessons Learned\n\n"
            "### Writing Methodology\n\n"
            "| ID | Lesson | Source | Impact |\n"
            "|------|------|------|------|\n"
            "| L1 | Define supported features before listing constraints | practice | avoid confusion |\n"
        )

    def _make_growth_claude_md(self, path):
        """Create a Growth/CLAUDE.md with placeholder lesson table."""
        growth_dir = path / "Growth"
        growth_dir.mkdir(parents=True)
        (growth_dir / "CLAUDE.md").write_text(
            "# Growth Strategy\n\n"
            "## Lessons Learned\n\n"
            "### Growth Strategy\n\n"
            "| ID | Lesson | Source | Impact |\n"
            "|------|------|------|------|\n"
            "| GR1 | TBD | — | — |\n"
            "\n"
            "### Channel Operations\n\n"
            "| ID | Lesson | Source | Impact |\n"
            "|------|------|------|------|\n"
            "| GR2 | TBD | — | — |\n"
        )

    def test_append_to_product_claude_md(self, tmp_path):
        self._make_product_claude_md(tmp_path)
        lessons = [
            {"summary": "Classify error handling by feedback method", "type": "correction"},
        ]
        result = write_domain_lessons(tmp_path, "product", lessons)
        assert result["action"] == "written"
        assert "1 lessons" in result["reason"]

        content = (tmp_path / "Product" / "PRD" / "CLAUDE.md").read_text()
        assert "| L2 |" in content
        assert "Classify error handling by feedback method" in content

    def test_append_to_growth_claude_md(self, tmp_path):
        self._make_growth_claude_md(tmp_path)
        lessons = [
            {"summary": "Long-tail SEO keyword strategy is effective", "type": "lesson"},
            {"summary": "KOL partnerships need clear ROI metrics", "type": "lesson"},
            {"summary": "Content marketing requires consistent output", "type": "lesson"},
        ]
        result = write_domain_lessons(tmp_path, "growth", lessons)
        assert result["action"] == "written"

        content = (tmp_path / "Growth" / "CLAUDE.md").read_text()
        # First two should replace GR1 and GR2 placeholders
        assert "TBD | — | —" not in content
        # Third one should be appended as GR3
        assert "| GR3 |" in content

    def test_replaces_placeholder_row(self, tmp_path):
        self._make_growth_claude_md(tmp_path)
        lessons = [
            {"summary": "Lesson that replaces a placeholder", "type": "lesson"},
        ]
        result = write_domain_lessons(tmp_path, "growth", lessons)
        assert result["action"] == "written"

        content = (tmp_path / "Growth" / "CLAUDE.md").read_text()
        # GR1 placeholder should be replaced
        assert "Lesson that replaces a placeholder" in content
        # GR2 placeholder should still exist (only 1 lesson to write)
        assert content.count("| TBD |") == 1

    def test_skips_missing_domain_dir(self, tmp_path):
        # No Product/PRD/CLAUDE.md exists
        lessons = [{"summary": "test", "type": "lesson"}]
        result = write_domain_lessons(tmp_path, "product", lessons)
        assert result["action"] == "skipped"
        assert "does not exist" in result["reason"]

    def test_skips_no_table_found(self, tmp_path):
        """CLAUDE.md without lesson table should be skipped."""
        product_dir = tmp_path / "Product" / "PRD"
        product_dir.mkdir(parents=True)
        (product_dir / "CLAUDE.md").write_text("# PRD Rules\n\nNo lesson table here.\n")

        lessons = [{"summary": "test", "type": "lesson"}]
        result = write_domain_lessons(tmp_path, "product", lessons)
        assert result["action"] == "skipped"
        assert "not found" in result["reason"]

    def test_correct_id_numbering(self, tmp_path):
        """IDs should start from max existing + 1."""
        product_dir = tmp_path / "Product" / "PRD"
        product_dir.mkdir(parents=True)
        (product_dir / "CLAUDE.md").write_text(
            "# PRD\n\n## Lessons Learned\n\n"
            "| ID | Lesson | Source | Impact |\n"
            "|------|------|------|------|\n"
            "| L1 | Lesson one | source1 | impact1 |\n"
            "| L2 | Lesson two | source2 | impact2 |\n"
            "| L5 | Lesson five | source5 | impact5 |\n"
        )
        lessons = [{"summary": "New lesson", "type": "lesson"}]
        result = write_domain_lessons(tmp_path, "product", lessons)
        assert result["action"] == "written"

        content = (tmp_path / "Product" / "PRD" / "CLAUDE.md").read_text()
        # Should be L6, not L3 or L1
        assert "| L6 |" in content

    def test_skips_empty_lessons(self, tmp_path):
        self._make_product_claude_md(tmp_path)
        result = write_domain_lessons(tmp_path, "product", [])
        assert result["action"] == "skipped"
        assert "no lessons" in result["reason"]

    def test_unknown_domain(self, tmp_path):
        result = write_domain_lessons(tmp_path, "unknown_domain", [{"summary": "test"}])
        assert result["action"] == "skipped"
        assert "unknown domain" in result["reason"]


# ── Prompt Building Tests ─────────────────────────────────

class TestPromptBuilding:
    """Test prompt construction."""

    def test_system_prompt_english(self):
        prompt = build_system_prompt("en")
        assert "user profile analysis" in prompt.lower()
        assert "JSON" in prompt
        assert "PROJECT DESCRIPTIONS" in prompt
        assert "WORK TYPE DISTRIBUTION" in prompt

    def test_system_prompt_chinese(self):
        prompt = build_system_prompt("zh")
        assert "用户画像" in prompt
        assert "JSON" in prompt
        assert "PROJECT DESCRIPTIONS" in prompt
        assert "WORK TYPE DISTRIBUTION" in prompt

    def test_user_prompt_contains_evidence(self):
        bundle = EvidenceBundle(user_name="Test", total_messages=100)
        prompt = build_user_prompt(bundle)
        assert "Test" in prompt
        assert "100" in prompt
        assert "JSON" in prompt


# ── Report Generation Tests ───────────────────────────────

class TestReportGeneration:
    """Test report generation and saving."""

    def test_generate_report(self):
        report = generate_report(
            Path("/tmp/test"),
            [{"file": "profile.md", "action": "written", "reason": "test"}],
            {"total_messages": 100},
            "heuristic",
            5.0,
        )
        assert report["files_written"] == 1
        assert report["phase2_method"] == "heuristic"
        assert report["duration_seconds"] == 5.0

    def test_save_report_creates_files(self, tmp_path):
        report = {"test": True, "files_written": 1}
        report_path = save_report(tmp_path, report)

        assert report_path.exists()
        assert (tmp_path / ".bootstrap-complete").exists()
        assert json.loads(report_path.read_text())["test"] is True


# ── run_extraction Integration Test ──────────────────────

class TestRunExtraction:
    """Test the full extraction pipeline."""

    def test_empty_claude_dir(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        (claude_dir / "plans").mkdir()

        bundle = run_extraction(claude_dir=claude_dir)
        assert bundle.total_messages == 0
        assert bundle.sessions_total == 0

    def test_with_history_and_sessions(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        (claude_dir / "projects" / "proj").mkdir(parents=True)
        (claude_dir / "plans").mkdir()

        # History
        history = claude_dir / "history.jsonl"
        entries = [
            json.dumps({"type": "human", "message": "test msg", "timestamp": "2026-01-01T10:00:00"})
            for _ in range(10)
        ]
        history.write_text("\n".join(entries))

        # Session
        session = claude_dir / "projects" / "proj" / "s1.jsonl"
        s_entries = []
        for i in range(6):
            s_entries.append(json.dumps({"type": "human", "message": {"content": f"msg {i}"}}))
            s_entries.append(json.dumps({"type": "assistant", "message": {"content": f"reply {i}"}}))
        session.write_text("\n".join(s_entries))

        install_dir = tmp_path / "install"
        install_dir.mkdir()
        (install_dir / "config.json").write_text(json.dumps({"user": {"name": "TestUser"}}))

        bundle = run_extraction(claude_dir=claude_dir, install_dir=install_dir, timeout_seconds=10)
        assert bundle.total_messages == 10
        assert bundle.user_name == "TestUser"


# ── Bootstrap Notification Tests ──────────────────────────

class TestBootstrapNotification:
    """Test session-start.py bootstrap notification."""

    def _import_session_start(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "session_start",
            Path(__file__).parent.parent.parent / "core" / "hooks" / "session-start.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_no_signal_file(self, tmp_path):
        ss = self._import_session_start()
        result = ss.check_bootstrap_complete(tmp_path, "en")
        assert result == ""

    def test_signal_file_with_report(self, tmp_path):
        ss = self._import_session_start()

        (tmp_path / ".bootstrap-complete").write_text("2026-03-04T10:00:00")
        report = {
            "files_written": 2,
            "files": [
                {"file": "profile.md", "action": "written", "reason": "replaced"},
                {"file": "lessons.md", "action": "written", "reason": "added 3 lessons"},
            ],
            "evidence_summary": {"total_messages": 500, "sessions_sampled": 30},
            "phase2_method": "claude-p",
        }
        (tmp_path / ".bootstrap-report.json").write_text(json.dumps(report))

        result = ss.check_bootstrap_complete(tmp_path, "en")
        assert "Bootstrap Complete" in result
        assert "profile.md" in result
        assert "lessons.md" in result
        # Signal file should be deleted
        assert not (tmp_path / ".bootstrap-complete").exists()

    def test_signal_file_zh(self, tmp_path):
        ss = self._import_session_start()

        (tmp_path / ".bootstrap-complete").write_text("2026-03-04T10:00:00")
        report = {"files_written": 1, "files": [{"file": "profile.md", "action": "written", "reason": "test"}],
                  "evidence_summary": {"total_messages": 100, "sessions_sampled": 10}, "phase2_method": "heuristic"}
        (tmp_path / ".bootstrap-report.json").write_text(json.dumps(report))

        result = ss.check_bootstrap_complete(tmp_path, "zh")
        assert "Bootstrap 完成" in result

    def test_no_files_written(self, tmp_path):
        ss = self._import_session_start()

        (tmp_path / ".bootstrap-complete").write_text("2026-03-04T10:00:00")
        report = {"files_written": 0, "evidence_summary": {"total_messages": 100}}
        (tmp_path / ".bootstrap-report.json").write_text(json.dumps(report))

        result = ss.check_bootstrap_complete(tmp_path, "en")
        assert "already been edited" in result.lower() or "No files were overwritten" in result

    def test_no_history(self, tmp_path):
        ss = self._import_session_start()

        (tmp_path / ".bootstrap-complete").write_text("2026-03-04T10:00:00")
        report = {"files_written": 0, "evidence_summary": {"total_messages": 0}}
        (tmp_path / ".bootstrap-report.json").write_text(json.dumps(report))

        result = ss.check_bootstrap_complete(tmp_path, "en")
        assert "No conversation history" in result

    def test_one_time_notification(self, tmp_path):
        """Signal file is deleted after first read — second call returns empty."""
        ss = self._import_session_start()

        (tmp_path / ".bootstrap-complete").write_text("2026-03-04T10:00:00")
        (tmp_path / ".bootstrap-report.json").write_text(json.dumps({"files_written": 1, "files": [], "evidence_summary": {}, "phase2_method": "heuristic"}))

        result1 = ss.check_bootstrap_complete(tmp_path, "en")
        assert result1 != ""

        result2 = ss.check_bootstrap_complete(tmp_path, "en")
        assert result2 == ""
