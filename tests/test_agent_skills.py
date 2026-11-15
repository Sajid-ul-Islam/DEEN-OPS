"""Tests for Agent Skills specification engine and validator (agentskills.io)."""

from __future__ import annotations

from pathlib import Path
import pytest

from src.utils.agent_skills import (
    SkillParseError,
    SkillProperties,
    SkillValidationError,
    discover_skills,
    find_skill_md,
    parse_frontmatter,
    read_skill_properties,
    to_prompt,
    validate_metadata,
    validate_skill,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_find_skill_md(tmp_path: Path):
    """Verify find_skill_md finds SKILL.md and skill.md."""
    # Empty dir
    assert find_skill_md(tmp_path) is None

    # Uppercase
    skill_file = tmp_path / "SKILL.md"
    skill_file.write_text("---\nname: test\ndescription: test\n---\nBody")
    assert find_skill_md(tmp_path) == skill_file

    # Lowercase fallback
    skill_file.unlink()
    lower_file = tmp_path / "skill.md"
    lower_file.write_text("---\nname: test\ndescription: test\n---\nBody")
    assert find_skill_md(tmp_path) == lower_file


def test_parse_frontmatter_valid():
    """Verify valid YAML frontmatter parses correctly."""
    content = (
        "---\n"
        "name: my-skill\n"
        "description: Fast text processing\n"
        "metadata:\n"
        "  version: '1.0'\n"
        "---\n"
        "# Instructions\n"
        "Do step 1."
    )
    meta, body = parse_frontmatter(content)
    assert meta["name"] == "my-skill"
    assert meta["description"] == "Fast text processing"
    assert meta["metadata"] == {"version": "1.0"}
    assert body == "# Instructions\nDo step 1."


def test_parse_frontmatter_errors():
    """Verify parse errors for invalid YAML or unclosed frontmatter."""
    with pytest.raises(SkillParseError, match="must start with"):
        parse_frontmatter("No frontmatter")

    with pytest.raises(SkillParseError, match="not properly closed"):
        parse_frontmatter("---\nname: unclosed")

    with pytest.raises(SkillParseError, match="Invalid YAML"):
        parse_frontmatter("---\nname: [unclosed list\n---")


def test_validate_metadata_rules(tmp_path: Path):
    """Verify specification rules for name, description, compatibility, and extra fields."""
    skill_dir = tmp_path / "good-skill"
    skill_dir.mkdir()

    # Valid metadata
    valid_meta = {
        "name": "good-skill",
        "description": "Valid description for agent skill.",
        "compatibility": "Python 3.10+",
        "metadata": {"version": "1.0"},
    }
    assert validate_metadata(valid_meta, skill_dir=skill_dir) == []

    # Invalid name: uppercase
    errs = validate_metadata({"name": "Bad-Name", "description": "desc"})
    assert any("must be lowercase" in e for e in errs)

    # Invalid name: special chars
    errs = validate_metadata({"name": "bad_name!", "description": "desc"})
    assert any("invalid characters" in e for e in errs)

    # Invalid name: consecutive hyphens
    errs = validate_metadata({"name": "bad--name", "description": "desc"})
    assert any("consecutive hyphens" in e for e in errs)

    # Name dir mismatch
    errs = validate_metadata(
        {"name": "mismatched-name", "description": "desc"}, skill_dir=skill_dir
    )
    assert any("must match skill name" in e for e in errs)

    # Unexpected fields
    errs = validate_metadata(
        {
            "name": "good-skill",
            "description": "desc",
            "invalid_field": "disallowed",
        },
        skill_dir=skill_dir,
    )
    assert any("Unexpected fields in frontmatter" in e for e in errs)

    # Long description
    errs = validate_metadata(
        {"name": "good-skill", "description": "x" * 1050}, skill_dir=skill_dir
    )
    assert any("Description exceeds" in e for e in errs)


def test_validate_workspace_skills():
    """Verify that all skills in .agents/skills/ in this repo are 100% compliant."""
    skills_dir = REPO_ROOT / ".agents" / "skills"
    assert skills_dir.exists()

    for child in skills_dir.iterdir():
        if child.is_dir() and find_skill_md(child):
            errors = validate_skill(child)
            assert not errors, f"Skill '{child.name}' failed validation: {errors}"


def test_discover_skills_and_properties(tmp_path: Path):
    """Verify skills discovery and read_skill_properties."""
    skills = discover_skills([REPO_ROOT / ".agents" / "skills"])
    names = {s.name for s in skills}
    assert "verify-deen-ops" in names
    assert "visualization" in names

    # Read properties directly
    vis_dir = REPO_ROOT / ".agents" / "skills" / "visualization"
    vis_skill = read_skill_properties(vis_dir)
    assert vis_skill.name == "visualization"
    assert "Plotly" in vis_skill.description
    assert vis_skill.metadata.get("version") == "0.1.0"
    assert len(vis_skill.body) > 100

    # Missing name/description raises SkillValidationError
    bad_dir = tmp_path / "bad-skill"
    bad_dir.mkdir()
    (bad_dir / "SKILL.md").write_text("---\ncompatibility: py\n---\nbody")
    with pytest.raises(SkillValidationError):
        read_skill_properties(bad_dir)


def test_to_prompt_xml_generation():
    """Verify <available_skills> XML generation matches agentskills.io format."""
    skill = SkillProperties(
        name="test-skill",
        description="A test & demo skill <with special chars>",
        path=Path("d:/skills/test-skill/SKILL.md"),
    )
    xml = to_prompt([skill])
    assert "<available_skills>" in xml
    assert "<skill>" in xml
    assert "<name>\ntest-skill\n</name>" in xml
    assert "A test &amp; demo skill &lt;with special chars&gt;" in xml
    assert "<location>" in xml
    assert "test-skill/SKILL.md" in xml
    assert "</location>" in xml
    assert "</available_skills>" in xml
