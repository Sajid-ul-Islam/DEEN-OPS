"""Agent Skills Specification Validator and Prompt Generator (agentskills.io).

CLI usage:
    py scripts/validate_skills.py validate [path]
    py scripts/validate_skills.py list
    py scripts/validate_skills.py prompt
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

# Ensure repository root is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.utils.agent_skills import (  # noqa: E402
    discover_skills,
    find_skill_md,
    to_prompt,
    validate_skill,
)


def run_validation(target_path: Path | None = None) -> int:
    """Validate one or all skills in the repository."""
    skills_dir = REPO_ROOT / ".agents" / "skills"
    targets: list[Path] = []

    if target_path:
        targets = [target_path]
    elif skills_dir.exists():
        targets = [p for p in skills_dir.iterdir() if p.is_dir() and find_skill_md(p)]

    if not targets:
        print(f"No skills found to validate in {skills_dir}")
        return 0

    print(f"Validating {len(targets)} skill(s) against agentskills.io spec...\n")
    total_errors = 0

    for skill_path in sorted(targets):
        errors = validate_skill(skill_path)
        if errors:
            total_errors += len(errors)
            print(f"❌ FAIL: {skill_path.name}")
            for err in errors:
                print(f"   - {err}")
        else:
            print(f"✅ PASS: {skill_path.name}")

    print("\n" + "=" * 50)
    if total_errors > 0:
        print(f"Validation FAILED: {total_errors} specification error(s) found.")
        return 1

    print(f"Validation SUCCESS: All {len(targets)} skill(s) conform to agentskills.io!")
    return 0


def run_list() -> int:
    """List all discovered skills in workspace and global directories."""
    skills = discover_skills()
    print(f"Discovered {len(skills)} skill(s):\n")
    for s in skills:
        version = s.metadata.get("version", "n/a")
        print(f"• {s.name} (v{version})")
        print(f"  Path: {s.path}")
        print(f"  Description: {s.description[:100]}...\n")
    return 0


def run_prompt() -> int:
    """Output <available_skills> XML prompt block."""
    skills = discover_skills([REPO_ROOT / ".agents" / "skills"])
    xml_output = to_prompt(skills)
    print(xml_output)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Agent Skills Specification Validator (agentskills.io)"
    )
    subparsers = parser.add_subparsers(dest="command")

    val_parser = subparsers.add_parser("validate", help="Validate skills against spec")
    val_parser.add_argument(
        "path", nargs="?", type=Path, help="Optional path to a specific skill directory"
    )

    subparsers.add_parser("list", help="List discovered skills")
    subparsers.add_parser("prompt", help="Generate <available_skills> prompt XML")

    args = parser.parse_args()

    if args.command == "validate" or args.command is None:
        target = getattr(args, "path", None)
        sys.exit(run_validation(target))
    elif args.command == "list":
        sys.exit(run_list())
    elif args.command == "prompt":
        sys.exit(run_prompt())
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
