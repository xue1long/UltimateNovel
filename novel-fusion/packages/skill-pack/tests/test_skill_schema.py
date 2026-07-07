"""
Tests for skill_schema.py — novel.inputs/parameters parsing and validation.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from skill_schema import (
    InputType,
    ParameterType,
    parse_skill_md,
    validate_skill_md,
    SkillCraft,
    SkillInput,
    SkillManifest,
    SkillNovel,
    SkillParameter,
    SkillWritingSystem,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

MINIMAL_FRONTMATTER = textwrap.dedent("""\
    ---
    name: minimal-skill
    novel:
      mode: structure
    ---
    """)

COMPLEX_FRONTMATTER = textwrap.dedent("""\
    ---
    name: three-act-structure
    zh_name: "三幕式结构"
    en_name: "Three-Act Structure"
    description: |
      Classic three-act narrative structure: Setup · Confrontation · Resolution.
    triggers:
      - three-act
      - classic-structure
    novel:
      mode: structure
      inputs:
        - name: genre
          type: enum
          values: [literary, sci-fi, fantasy, thriller, romance]
          default: literary
          required: true
        - name: protagonist_count
          type: integer
          default: 1
          min: 1
          max: 5
        - name: has_subplot
          type: boolean
          default: false
        - name: target_length
          type: enum
          values: [short-story, novella, novel, epic]
          default: novel
      parameters:
        - name: tension_curve
          type: curve
          default: pyramid
          range: [pyramid, rising, episodic, double]
        - name: chapter_count
          type: curve
          default: moderate
          range: [short, moderate, long]
      craft:
        requires:
          - dialogue-attribution
          - pacing
          - anti-ai-slop-prose
      writing_system:
        requires: false
        sections:
          - voice
          - pacing
    ---
    """)

PARTIAL_FRONTMATTER_MISSING_NAME = textwrap.dedent("""\
    ---
    novel:
      mode: structure
    ---
    """)

PARTIAL_FRONTMATTER_MISSING_MODE = textwrap.dedent("""\
    ---
    name: some-skill
    novel:
      inputs:
        - name: bad_input
          type: not_valid_type
    ---
    """)

PARTIAL_FRONTMATTER_BAD_INPUT_TYPE = textwrap.dedent("""\
    ---
    name: bad-input-skill
    novel:
      mode: structure
      inputs:
        - name: genre
          type: not_a_type
    ---
    """)


@pytest.fixture
def minimal_skill_file(tmp_path: Path) -> Path:
    f = tmp_path / "SKILL.md"
    f.write_text(MINIMAL_FRONTMATTER, encoding="utf-8")
    return f


@pytest.fixture
def complex_skill_file(tmp_path: Path) -> Path:
    f = tmp_path / "SKILL.md"
    f.write_text(COMPLEX_FRONTMATTER, encoding="utf-8")
    return f


@pytest.fixture
def missing_name_file(tmp_path: Path) -> Path:
    f = tmp_path / "SKILL.md"
    f.write_text(PARTIAL_FRONTMATTER_MISSING_NAME, encoding="utf-8")
    return f


@pytest.fixture
def missing_mode_file(tmp_path: Path) -> Path:
    f = tmp_path / "SKILL.md"
    f.write_text(PARTIAL_FRONTMATTER_MISSING_MODE, encoding="utf-8")
    return f


@pytest.fixture
def bad_input_type_file(tmp_path: Path) -> Path:
    f = tmp_path / "SKILL.md"
    f.write_text(PARTIAL_FRONTMATTER_BAD_INPUT_TYPE, encoding="utf-8")
    return f


# ---------------------------------------------------------------------------
# SkillInput tests
# ---------------------------------------------------------------------------

class TestSkillInput:
    def test_from_dict_enum(self):
        data = {"name": "genre", "type": "enum", "values": ["a", "b"], "default": "a", "required": True}
        inp = SkillInput.from_dict(data)
        assert inp.name == "genre"
        assert inp.type == InputType.ENUM
        assert inp.values == ["a", "b"]
        assert inp.default == "a"
        assert inp.required is True

    def test_from_dict_integer(self):
        data = {"name": "count", "type": "integer", "default": 5, "min": 1, "max": 10}
        inp = SkillInput.from_dict(data)
        assert inp.type == InputType.INTEGER
        assert inp.min == 1
        assert inp.max == 10

    def test_from_dict_boolean(self):
        inp = SkillInput.from_dict({"name": "flag", "type": "boolean", "default": False})
        assert inp.type == InputType.BOOLEAN
        assert inp.default is False

    def test_to_dict_roundtrip(self):
        inp = SkillInput(name="x", type=InputType.STRING, default="hello")
        assert SkillInput.from_dict(inp.to_dict()) == inp


# ---------------------------------------------------------------------------
# SkillParameter tests
# ---------------------------------------------------------------------------

class TestSkillParameter:
    def test_from_dict_curve(self):
        data = {"name": "curve", "type": "curve", "default": "rising", "range": ["flat", "rising"]}
        param = SkillParameter.from_dict(data)
        assert param.name == "curve"
        assert param.type == ParameterType.CURVE
        assert param.default == "rising"
        assert param.range == ["flat", "rising"]

    def test_to_dict_roundtrip(self):
        param = SkillParameter(name="hue", type=ParameterType.HUE, default=180)
        assert SkillParameter.from_dict(param.to_dict()) == param


# ---------------------------------------------------------------------------
# SkillCraft tests
# ---------------------------------------------------------------------------

class TestSkillCraft:
    def test_from_dict_with_requires(self):
        craft = SkillCraft.from_dict({"requires": ["pacing", "anti-ai-slop-prose"]})
        assert craft.requires == ["pacing", "anti-ai-slop-prose"]

    def test_from_dict_none(self):
        craft = SkillCraft.from_dict(None)
        assert craft.requires == []


# ---------------------------------------------------------------------------
# SkillWritingSystem tests
# ---------------------------------------------------------------------------

class TestSkillWritingSystem:
    def test_from_dict_full(self):
        ws = SkillWritingSystem.from_dict({"requires": True, "sections": ["voice", "pacing"]})
        assert ws.requires is True
        assert ws.sections == ["voice", "pacing"]

    def test_from_dict_none(self):
        ws = SkillWritingSystem.from_dict(None)
        assert ws.requires is False
        assert ws.sections == []


# ---------------------------------------------------------------------------
# SkillNovel tests
# ---------------------------------------------------------------------------

class TestSkillNovel:
    def test_from_dict_full(self):
        data = {
            "mode": "voice",
            "inputs": [{"name": "tone", "type": "enum", "values": ["cold", "warm"], "default": "cold"}],
            "parameters": [{"name": "curve", "type": "curve", "default": "varied"}],
            "craft": {"requires": ["anti-ai-slop-prose"]},
            "writing_system": {"requires": True},
        }
        novel = SkillNovel.from_dict(data)
        assert novel.mode == "voice"
        assert len(novel.inputs) == 1
        assert novel.inputs[0].name == "tone"
        assert len(novel.parameters) == 1
        assert novel.parameters[0].name == "curve"
        assert novel.craft.requires == ["anti-ai-slop-prose"]
        assert novel.writing_system.requires is True

    def test_from_dict_none(self):
        novel = SkillNovel.from_dict(None)
        assert novel.mode == "structure"
        assert novel.inputs == []


# ---------------------------------------------------------------------------
# SkillManifest tests
# ---------------------------------------------------------------------------

class TestSkillManifest:
    def test_from_dict_full(self):
        manifest = SkillManifest.from_dict({
            "name": "test-skill",
            "zh_name": "测试技能",
            "en_name": "Test Skill",
            "triggers": ["test"],
            "novel": {"mode": "structure", "inputs": [], "parameters": []},
        })
        assert manifest.name == "test-skill"
        assert manifest.zh_name == "测试技能"
        assert manifest.en_name == "Test Skill"
        assert manifest.triggers == ["test"]
        assert manifest.novel.mode == "structure"

    def test_to_dict_roundtrip(self):
        original = SkillManifest(
            name="roundtrip-test",
            zh_name="往返测试",
            triggers=["test"],
            novel=SkillNovel(
                mode="voice",
                inputs=[SkillInput(name="x", type=InputType.STRING, default="y")],
                parameters=[SkillParameter(name="z", type=ParameterType.CURVE, default="v")],
            ),
        )
        restored = SkillManifest.from_dict(original.to_dict())
        assert restored.name == original.name
        assert restored.zh_name == original.zh_name
        assert restored.novel.mode == original.novel.mode
        assert restored.novel.inputs[0].name == "x"
        assert restored.novel.parameters[0].name == "z"


# ---------------------------------------------------------------------------
# parse_skill_md tests
# ---------------------------------------------------------------------------

class TestParseSkillMd:
    def test_parse_minimal(self, minimal_skill_file: Path):
        manifest = parse_skill_md(minimal_skill_file)
        assert manifest.name == "minimal-skill"
        assert manifest.novel.mode == "structure"
        assert manifest.novel.inputs == []
        assert manifest.novel.parameters == []

    def test_parse_complex(self, complex_skill_file: Path):
        manifest = parse_skill_md(complex_skill_file)
        assert manifest.name == "three-act-structure"
        assert manifest.zh_name == "三幕式结构"
        assert manifest.en_name == "Three-Act Structure"
        assert len(manifest.triggers) == 2
        assert manifest.novel.mode == "structure"
        assert len(manifest.novel.inputs) == 4
        assert len(manifest.novel.parameters) == 2
        assert manifest.novel.craft.requires == ["dialogue-attribution", "pacing", "anti-ai-slop-prose"]
        assert manifest.novel.writing_system.requires is False
        assert manifest.novel.writing_system.sections == ["voice", "pacing"]

    def test_parse_file_not_found(self, tmp_path: Path):
        with pytest.raises(FileNotFoundError):
            parse_skill_md(tmp_path / "nonexistent.SKILL.md")

    def test_parse_no_frontmatter(self, tmp_path: Path):
        f = tmp_path / "bad.SKILL.md"
        f.write_text("No frontmatter here", encoding="utf-8")
        with pytest.raises(ValueError, match="No YAML frontmatter"):
            parse_skill_md(f)


# ---------------------------------------------------------------------------
# validate_skill_md tests
# ---------------------------------------------------------------------------

class TestValidateSkillMd:
    def test_validate_minimal_valid(self, minimal_skill_file: Path):
        assert validate_skill_md(minimal_skill_file) is True

    def test_validate_complex_valid(self, complex_skill_file: Path):
        assert validate_skill_md(complex_skill_file) is True

    def test_validate_missing_name(self, missing_name_file: Path):
        assert validate_skill_md(missing_name_file) is False

    def test_validate_missing_mode(self, missing_mode_file: Path):
        assert validate_skill_md(missing_mode_file) is False

    def test_validate_bad_input_type(self, bad_input_type_file: Path):
        assert validate_skill_md(bad_input_type_file) is False

    def test_validate_nonexistent_file(self, tmp_path: Path):
        assert validate_skill_md(tmp_path / "nonexistent.SKILL.md") is False
