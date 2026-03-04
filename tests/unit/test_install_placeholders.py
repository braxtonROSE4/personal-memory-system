#!/usr/bin/env python3
"""
Unit tests for placeholder replacement logic in install.py

Tests the replace_placeholders() function (lines 62-94)
"""
import pytest
import sys
from pathlib import Path

# Add scripts to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))
from install import replace_placeholders


class TestPlaceholderReplacement:
    """Test placeholder replacement logic"""

    def test_simple_placeholder(self):
        """U01: Simple {{KEY}} replacement"""
        content = "Hello {{USER_NAME}}"
        replacements = {"USER_NAME": "Alice"}
        result = replace_placeholders(content, replacements)
        assert result == "Hello Alice"

    def test_multiple_same_key(self):
        """U02: Same key appears multiple times"""
        content = "{{X}} and {{X}}"
        replacements = {"X": "Y"}
        result = replace_placeholders(content, replacements)
        assert result == "Y and Y"

    def test_conditional_block_true(self):
        """U03: Conditional block with True value"""
        content = "{{#ENABLED}}kept{{/ENABLED}}"
        replacements = {"ENABLED": True}
        result = replace_placeholders(content, replacements)
        assert result == "kept"
        assert "{{#ENABLED}}" not in result
        assert "{{/ENABLED}}" not in result

    def test_conditional_block_false(self):
        """U04: Conditional block with False value"""
        content = "{{#ENABLED}}removed{{/ENABLED}}"
        replacements = {"ENABLED": False}
        result = replace_placeholders(content, replacements)
        assert result == ""

    def test_nested_conditional_blocks(self):
        """U05: Nested conditional blocks"""
        content = (
            "{{#PRODUCT}}Product content{{/PRODUCT}}\n"
            "{{#GROWTH}}Growth content{{/GROWTH}}"
        )
        replacements = {"PRODUCT": True, "GROWTH": False}
        result = replace_placeholders(content, replacements)
        assert "Product content" in result
        assert "Growth content" not in result

    def test_conditional_with_trailing_newline(self):
        """U06: Conditional block deletion removes trailing newline"""
        content = "Line1\n{{#DISABLED}}removed{{/DISABLED}}\nLine2"
        replacements = {"DISABLED": False}
        result = replace_placeholders(content, replacements)
        # After block deletion, should be "Line1\nLine2"
        assert result == "Line1\nLine2"

    def test_unreplaced_placeholder_cleaned(self):
        """U07: Bug #2 fixed - unreplaced placeholders are removed"""
        content = "Hello {{UNKNOWN}}"
        replacements = {}
        result = replace_placeholders(content, replacements)
        # Fixed: unreplaced placeholders are removed
        assert "{{UNKNOWN}}" not in result
        assert result == "Hello "

    def test_mixed_replacements(self):
        """U08: Mix of simple and conditional replacements"""
        content = (
            "Name: {{USER_NAME}}\n"
            "{{#SHOW_ROLE}}Role: {{USER_ROLE}}{{/SHOW_ROLE}}"
        )
        replacements = {
            "USER_NAME": "Bob",
            "USER_ROLE": "Engineer",
            "SHOW_ROLE": True
        }
        result = replace_placeholders(content, replacements)
        assert "Name: Bob" in result
        assert "Role: Engineer" in result

    def test_adjacent_conditional_blocks(self):
        """U09: Adjacent conditional blocks"""
        content = (
            "{{#A}}ContentA{{/A}}"
            "{{#B}}ContentB{{/B}}"
        )
        replacements = {"A": True, "B": False}
        result = replace_placeholders(content, replacements)
        assert result == "ContentA"

    def test_empty_conditional_block(self):
        """U10: Empty conditional block"""
        content = "{{#ENABLED}}{{/ENABLED}}"
        replacements = {"ENABLED": True}
        result = replace_placeholders(content, replacements)
        assert result == ""


class TestEdgeCases:
    """Edge cases for placeholder replacement"""

    def test_empty_content(self):
        """Empty content string"""
        result = replace_placeholders("", {"KEY": "value"})
        assert result == ""

    def test_empty_replacements(self):
        """Empty replacements dict"""
        content = "No placeholders here"
        result = replace_placeholders(content, {})
        assert result == "No placeholders here"

    def test_malformed_conditional_missing_end(self):
        """Malformed conditional: missing end tag"""
        content = "{{#ENABLED}}content"
        replacements = {"ENABLED": False}
        # Should not crash, but behavior is undefined
        result = replace_placeholders(content, replacements)
        # At minimum, should not raise exception
        assert isinstance(result, str)

    def test_numeric_replacement_value(self):
        """Numeric value in replacement"""
        content = "Count: {{COUNT}}"
        replacements = {"COUNT": 42}
        result = replace_placeholders(content, replacements)
        assert result == "Count: 42"
