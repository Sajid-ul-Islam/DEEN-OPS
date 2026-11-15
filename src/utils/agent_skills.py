"""Agent Skills open specification implementation (agentskills.io).

Provides discovery, frontmatter parsing, specification validation,
progressive disclosure loading, and system prompt generation for Agent Skills.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import html
import os
from pathlib import Path
from typing import Any
import unicodedata
import yaml

MAX_SKILL_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 1024
MAX_COMPATIBILITY_LENGTH = 500

ALLOWED_FRONTMATTER_FIELDS = {
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
}


@dataclass
class SkillProperties:
    """Properties and metadata parsed from an Agent Skill."""

    name: str
    description: str
    path: Path
    body: str = ""
    license: str | None = None
    compatibility: str | None = None
    allowed_tools: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)


class SkillParseError(Exception):
    """Raised when a skill's SKILL.md cannot be parsed."""


class SkillValidationError(Exception):
    """Raised when a skill violates the agentskills.io specification."""


def find_skill_md(skill_dir: Path | str) -> Path | None:
    """Find the SKILL.md (or skill.md) file inside a skill directory."""
    path_dir = Path(skill_dir)
    for candidate in ("SKILL.md", "skill.md"):
        target = path_dir / candidate
        if target.exists() and target.is_file():
            return target
    return None


def parse_frontmatter(content: str) -> tuple[dict[str, Any], str]:
    """Parse YAML frontmatter and body from SKILL.md content.

    Returns:
        (metadata_dict, body_markdown)

    Raises:
        SkillParseError: If frontmatter is missing, unclosed, or invalid YAML.
    """
    if not content.startswith("---"):
        raise SkillParseError("SKILL.md must start with YAML frontmatter (---)")

    parts = content.split("---", 2)
    if len(parts) < 3:
        raise SkillParseError("SKILL.md frontmatter not properly closed with ---")

    frontmatter_raw = parts[1]
    body = parts[2].strip()

    try:
        data = yaml.safe_load(frontmatter_raw)
    except Exception as exc:
        raise SkillParseError(f"Invalid YAML in frontmatter: {exc}") from exc

    if not isinstance(data, dict):
        raise SkillParseError("SKILL.md frontmatter must be a YAML mapping")

    # Normalize metadata sub-dictionary to string values
    if "metadata" in data and isinstance(data["metadata"], dict):
        data["metadata"] = {str(k): str(v) for k, v in data["metadata"].items()}

    return data, body


def validate_metadata(
    metadata: dict[str, Any], skill_dir: Path | None = None
) -> list[str]:
    """Validate skill metadata dictionary against agentskills.io specification."""
    errors: list[str] = []

    # Check allowed fields
    extra_fields = set(metadata.keys()) - ALLOWED_FRONTMATTER_FIELDS
    if extra_fields:
        errors.append(
            f"Unexpected fields in frontmatter: {sorted(extra_fields)}. "
            f"Allowed fields: {sorted(ALLOWED_FRONTMATTER_FIELDS)}"
        )

    # Validate name
    name = metadata.get("name")
    if not name or not isinstance(name, str) or not name.strip():
        errors.append("Field 'name' must be a non-empty string")
    else:
        norm_name = unicodedata.normalize("NFKC", name.strip())
        if len(norm_name) > MAX_SKILL_NAME_LENGTH:
            errors.append(
                f"Skill name exceeds {MAX_SKILL_NAME_LENGTH} characters "
                f"({len(norm_name)} chars)"
            )
        if norm_name != norm_name.lower():
            errors.append(f"Skill name '{norm_name}' must be lowercase")
        if norm_name.startswith("-") or norm_name.endswith("-"):
            errors.append("Skill name cannot start or end with a hyphen")
        if "--" in norm_name:
            errors.append("Skill name cannot contain consecutive hyphens")
        if not all(c.isalnum() or c == "-" for c in norm_name):
            errors.append(
                f"Skill name '{norm_name}' contains invalid characters. "
                "Only lowercase alphanumeric and hyphens are allowed."
            )
        if skill_dir is not None:
            dir_name = unicodedata.normalize("NFKC", skill_dir.name)
            if dir_name != norm_name:
                errors.append(
                    f"Directory name '{skill_dir.name}' must match skill name '{norm_name}'"
                )

    # Validate description
    desc = metadata.get("description")
    if not desc or not isinstance(desc, str) or not desc.strip():
        errors.append("Field 'description' must be a non-empty string")
    elif len(desc) > MAX_DESCRIPTION_LENGTH:
        errors.append(
            f"Description exceeds {MAX_DESCRIPTION_LENGTH} characters "
            f"({len(desc)} chars)"
        )

    # Validate compatibility
    if "compatibility" in metadata:
        compat = metadata["compatibility"]
        if not isinstance(compat, str):
            errors.append("Field 'compatibility' must be a string")
        elif len(compat) > MAX_COMPATIBILITY_LENGTH:
            errors.append(
                f"Compatibility exceeds {MAX_COMPATIBILITY_LENGTH} characters "
                f"({len(compat)} chars)"
            )

    # Validate metadata map
    if "metadata" in metadata:
        meta = metadata["metadata"]
        if not isinstance(meta, dict):
            errors.append("Field 'metadata' must be a key-value mapping")
        else:
            for k, v in meta.items():
                if not isinstance(k, str) or not isinstance(v, str):
                    errors.append(
                        f"metadata entry '{k}' must be string key and string value"
                    )

    return errors


def validate_skill(skill_dir: Path | str) -> list[str]:
    """Validate a skill directory against agentskills.io specification."""
    path = Path(skill_dir)
    if not path.exists():
        return [f"Path does not exist: {path}"]
    if not path.is_dir():
        return [f"Not a directory: {path}"]

    skill_md = find_skill_md(path)
    if skill_md is None:
        return [f"Missing required file SKILL.md in {path}"]

    try:
        content = skill_md.read_text(encoding="utf-8")
        metadata, _ = parse_frontmatter(content)
    except SkillParseError as err:
        return [str(err)]

    return validate_metadata(metadata, skill_dir=path)


def read_skill_properties(skill_dir: Path | str) -> SkillProperties:
    """Read SkillProperties from a skill directory (Tier 1 & 2 Progressive Disclosure)."""
    path = Path(skill_dir)
    skill_md = find_skill_md(path)
    if skill_md is None:
        raise SkillParseError(f"SKILL.md not found in {path}")

    content = skill_md.read_text(encoding="utf-8")
    metadata, body = parse_frontmatter(content)

    name = metadata.get("name", "")
    description = metadata.get("description", "")
    if not name or not description:
        raise SkillValidationError(f"Missing name or description in {skill_md}")

    return SkillProperties(
        name=str(name).strip(),
        description=str(description).strip(),
        path=skill_md,
        body=body,
        license=metadata.get("license"),
        compatibility=metadata.get("compatibility"),
        allowed_tools=metadata.get("allowed-tools"),
        metadata=metadata.get("metadata", {}),
    )


def discover_skills(
    search_paths: list[Path | str] | None = None,
) -> list[SkillProperties]:
    """Discover all valid skills across workspace and global paths."""
    if search_paths is None:
        # Default discovery hierarchy
        home = Path(os.path.expanduser("~"))
        repo_root = Path(__file__).resolve().parent.parent.parent
        search_paths = [
            repo_root / ".agents" / "skills",
            repo_root / "skills",
            home / ".agents" / "skills",
            home / ".gemini" / "config" / "skills",
            home / ".claude" / "skills",
        ]

    discovered: dict[str, SkillProperties] = {}

    for search_dir in search_paths:
        p = Path(search_dir)
        if not p.exists() or not p.is_dir():
            continue

        for child in p.iterdir():
            if child.is_dir():
                skill_md = find_skill_md(child)
                if skill_md and skill_md.exists():
                    try:
                        props = read_skill_properties(child)
                        # Workspace takes precedence over global
                        if props.name not in discovered:
                            discovered[props.name] = props
                    except Exception:
                        continue

    return list(discovered.values())


def to_prompt(skills: list[SkillProperties] | list[Path | str]) -> str:
    """Generate the official <available_skills> XML block for agent prompts.

    Format recommended by agentskills.io and Anthropic / Claude Code / Codex.
    """
    if not skills:
        return "<available_skills>\n</available_skills>"

    lines = ["<available_skills>"]

    for item in skills:
        if isinstance(item, SkillProperties):
            props = item
        else:
            props = read_skill_properties(item)

        lines.append("<skill>")
        lines.append("<name>")
        lines.append(html.escape(props.name))
        lines.append("</name>")
        lines.append("<description>")
        lines.append(html.escape(props.description))
        lines.append("</description>")
        lines.append("<location>")
        lines.append(str(props.path.resolve()).replace("\\", "/"))
        lines.append("</location>")
        lines.append("</skill>")

    lines.append("</available_skills>")
    return "\n".join(lines)
