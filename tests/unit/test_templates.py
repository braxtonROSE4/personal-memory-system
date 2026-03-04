#!/usr/bin/env python3
"""
Unit tests for template files

Validates template files are well-formed
"""
import pytest
import re
from pathlib import Path


@pytest.fixture
def templates_dir():
    return Path("/Users/user/Desktop/personal-memory-system/templates")


class TestTemplateFiles:
    """Validate template file quality"""

    def test_all_templates_exist(self, templates_dir):
        """All expected template files exist"""
        expected = [
            "_me/lessons.md.template",
            "_me/preferences.md.template",
            "_me/profile.md.template",
            "_me/response-format.md.template",
            "_me/workflows.md.template",
            "_me/writing-style.md.template",
        ]
        for path in expected:
            assert (templates_dir / path).exists(), f"Missing: {path}"

    def test_profile_template_has_placeholders(self, templates_dir):
        """Profile template contains expected placeholders"""
        content = (templates_dir / "_me" / "profile.md.template").read_text()
        assert "{{USER_NAME}}" in content
        assert "{{USER_ROLE}}" in content

    def test_all_placeholders_have_matching_close(self, templates_dir):
        """All conditional blocks have matching close tags"""
        for template_file in templates_dir.rglob("*.template"):
            content = template_file.read_text()
            opens = re.findall(r'\{\{#(\w+)\}\}', content)
            closes = re.findall(r'\{\{/(\w+)\}\}', content)
            for tag in opens:
                assert tag in closes, f"Unclosed conditional {{{{#{tag}}}}} in {template_file}"

    def test_bug10_lessons_template_has_format(self, templates_dir):
        """Bug #10 fixed: lessons.md.template has format examples"""
        content = (templates_dir / "_me" / "lessons.md.template").read_text()
        # Count non-comment, non-empty lines
        meaningful_lines = [
            l for l in content.split("\n")
            if l.strip() and not l.strip().startswith("#") and not l.strip().startswith(">") and not l.strip().startswith("<!--")
        ]
        # Fixed: template now has table headers and usage instructions
        assert len(meaningful_lines) > 0, "Template should have format examples"

    def test_domain_templates_exist(self, templates_dir):
        """Domain template files exist"""
        assert (templates_dir / "domains" / "Product" / "PRD" / "content-index.md.template").exists()
        assert (templates_dir / "domains" / "Growth" / "content-index.md.template").exists()

    def test_no_template_has_syntax_errors(self, templates_dir):
        """All templates are readable UTF-8"""
        for template_file in templates_dir.rglob("*.template"):
            content = template_file.read_text(encoding="utf-8")
            assert isinstance(content, str)
