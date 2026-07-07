"""
Skill-manifest schema for novel.inputs/parameters YAML frontmatter.

Matches ADR-0096 §5 SKILL.md OD-compatible extension schema.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

import yaml


class InputType(str, Enum):
    """Valid types for SkillInput.type."""

    STRING = "string"
    INTEGER = "integer"
    BOOLEAN = "boolean"
    ENUM = "enum"


class ParameterType(str, Enum):
    """Valid types for SkillParameter.type."""

    HUE = "hue"
    SPACING = "spacing"
    FONT_SCALE = "font-scale"
    OPACITY = "opacity"
    CURVE = "curve"


@dataclass
class SkillInput:
    """A typed input parameter for a skill."""

    name: str
    type: InputType
    default: Any = None
    required: bool = False
    min: int | float | None = None
    max: int | float | None = None
    values: list[Any] | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SkillInput:
        """Construct from a YAML/dict mapping."""
        return cls(
            name=data["name"],
            type=InputType(data["type"]),
            default=data.get("default"),
            required=data.get("required", False),
            min=data.get("min"),
            max=data.get("max"),
            values=data.get("values"),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize back to a dict suitable for YAML emission."""
        out: dict[str, Any] = {"name": self.name, "type": self.type.value}
        if self.default is not None:
            out["default"] = self.default
        if self.required:
            out["required"] = True
        if self.min is not None:
            out["min"] = self.min
        if self.max is not None:
            out["max"] = self.max
        if self.values is not None:
            out["values"] = self.values
        return out


@dataclass
class SkillParameter:
    """A named parameter with a constrained range."""

    name: str
    type: ParameterType
    default: Any = None
    range: list[Any] | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SkillParameter:
        return cls(
            name=data["name"],
            type=ParameterType(data["type"]),
            default=data.get("default"),
            range=data.get("range"),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"name": self.name, "type": self.type.value}
        if self.default is not None:
            out["default"] = self.default
        if self.range is not None:
            out["range"] = self.range
        return out


@dataclass
class SkillCraft:
    """Craft-axis requirements."""

    requires: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> SkillCraft:
        if data is None:
            return cls()
        return cls(requires=data.get("requires", []))

    def to_dict(self) -> dict[str, Any]:
        return {"requires": self.requires}


@dataclass
class SkillWritingSystem:
    """Writing-system axis metadata."""

    requires: bool = False
    sections: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> SkillWritingSystem:
        if data is None:
            return cls()
        return cls(
            requires=data.get("requires", False),
            sections=data.get("sections", []),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "requires": self.requires,
            "sections": self.sections,
        }


@dataclass
class SkillNovel:
    """The novel.inputs/parameters block inside SKILL.md frontmatter."""

    mode: str = "structure"
    inputs: list[SkillInput] = field(default_factory=list)
    parameters: list[SkillParameter] = field(default_factory=list)
    craft: SkillCraft = field(default_factory=SkillCraft)
    writing_system: SkillWritingSystem = field(default_factory=SkillWritingSystem)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> SkillNovel:
        if data is None:
            return cls()
        return cls(
            mode=data.get("mode", "structure"),
            inputs=[SkillInput.from_dict(i) for i in data.get("inputs", [])],
            parameters=[SkillParameter.from_dict(p) for p in data.get("parameters", [])],
            craft=SkillCraft.from_dict(data.get("craft")),
            writing_system=SkillWritingSystem.from_dict(data.get("writing_system")),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "inputs": [i.to_dict() for i in self.inputs],
            "parameters": [p.to_dict() for p in self.parameters],
            "craft": self.craft.to_dict(),
            "writing_system": self.writing_system.to_dict(),
        }


@dataclass
class SkillManifest:
    """
    Complete SKILL.md frontmatter manifest.

    Corresponds to ADR-0096 §5 YAML frontmatter schema.
    """

    name: str
    zh_name: str | None = None
    en_name: str | None = None
    description: str | None = None
    triggers: list[str] = field(default_factory=list)
    novel: SkillNovel = field(default_factory=SkillNovel)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SkillManifest:
        """Construct from a YAML/dict mapping."""
        novel_data = data.get("novel", {})
        return cls(
            name=data.get("name", ""),
            zh_name=data.get("zh_name"),
            en_name=data.get("en_name"),
            description=data.get("description"),
            triggers=data.get("triggers", []),
            novel=SkillNovel.from_dict(novel_data),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"name": self.name}
        if self.zh_name is not None:
            out["zh_name"] = self.zh_name
        if self.en_name is not None:
            out["en_name"] = self.en_name
        if self.description is not None:
            out["description"] = self.description
        if self.triggers:
            out["triggers"] = self.triggers
        out["novel"] = self.novel.to_dict()
        return out


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

FRONTMATTER_PATTERN = r"^---\n(.*?)\n---"


def parse_skill_md(path: Path) -> SkillManifest:
    """
    Read a SKILL.md file and extract the YAML frontmatter as a SkillManifest.

    Parameters
    ----------
    path:
        Path to a SKILL.md file.

    Returns
    -------
    SkillManifest

    Raises
    ------
    FileNotFoundError
        If the file does not exist.
    ValueError
        If the file has no valid YAML frontmatter block.
    """
    text = path.read_text(encoding="utf-8")
    import re

    m = re.match(FRONTMATTER_PATTERN, text, re.DOTALL)
    if not m:
        raise ValueError(f"No YAML frontmatter found in {path}")
    raw = yaml.safe_load(m.group(1))
    return SkillManifest.from_dict(raw)


def validate_skill_md(path: Path) -> bool:
    """
    Check that a SKILL.md file has all required fields per ADR-0096 §5.

    Required fields:
        - name (str)
        - novel.mode (str)
        - novel.inputs is a list
        - novel.parameters is a list

    Each input must have: name, type.
    Each parameter must have: name, type.

    Returns True if valid, False otherwise.
    """
    try:
        manifest = parse_skill_md(path)
    except Exception:
        return False

    if not manifest.name:
        return False
    if not manifest.novel:
        return False
    if not manifest.novel.mode:
        return False

    for inp in manifest.novel.inputs:
        if not inp.name or not inp.type:
            return False

    for param in manifest.novel.parameters:
        if not param.name or not param.type:
            return False

    return True
