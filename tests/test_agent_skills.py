"""Structural tests for the portable Agent Skills documentation."""

from pathlib import Path
import re

import osrs_math
from osrs_math import GIMClient
from osrsdps import DpsClient
from osrswiki import Wiki


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SKILLS_ROOT = PROJECT_ROOT / ".agents" / "skills"
EXPECTED_REFERENCES = {
    "osrs-wiki": {"api.md", "bucket.md", "pitfalls.md"},
    "osrs-account": {"gim-client.md"},
    "osrs-math": {"probability.md", "drops.md", "xp.md", "farming.md", "cli.md"},
    "osrs-dps": {"dps-client.md"},
    "osrs-development": {"testing.md"},
}
FRONTMATTER_RE = re.compile(
    r"^---\nname: (?P<name>[a-z0-9-]+)\n"
    r"description: (?P<description>[^\n]+)\n---\n"
)
MARKDOWN_LINK_RE = re.compile(r"\[[^]]+\]\((?P<target>[^)]+\.md)\)")


def test_expected_skills_and_references_exist():
    found = {path.parent.name for path in SKILLS_ROOT.glob("*/SKILL.md")}
    assert found == set(EXPECTED_REFERENCES)

    for name, expected in EXPECTED_REFERENCES.items():
        references = SKILLS_ROOT / name / "references"
        found_references = {path.name for path in references.glob("*.md")}
        assert found_references == expected


def test_skill_frontmatter_is_portable_and_matches_directory():
    for skill_path in SKILLS_ROOT.glob("*/SKILL.md"):
        match = FRONTMATTER_RE.match(skill_path.read_text(encoding="utf-8"))
        assert match is not None, f"Invalid frontmatter in {skill_path}"
        assert match.group("name") == skill_path.parent.name
        assert len(match.group("description")) <= 1024


def test_all_markdown_links_resolve_inside_project():
    for path in SKILLS_ROOT.rglob("*.md"):
        for match in MARKDOWN_LINK_RE.finditer(path.read_text(encoding="utf-8")):
            target = (path.parent / match.group("target")).resolve()
            assert target.is_relative_to(PROJECT_ROOT)
            assert target.is_file(), f"Broken link in {path}: {match.group('target')}"


def test_canonical_docs_do_not_use_known_harness_specific_skill_commands():
    canonical_paths = [
        PROJECT_ROOT / "AGENTS.md",
        PROJECT_ROOT / "README.md",
        *SKILLS_ROOT.rglob("*.md"),
    ]
    canonical_text = "\n".join(
        path.read_text(encoding="utf-8") for path in canonical_paths
    )
    for harness_specific_command in (".pi/", "/skill:", "/reload"):
        assert harness_specific_command not in canonical_text


def test_documented_public_methods_exist():
    cases = [
        (
            SKILLS_ROOT / "osrs-wiki" / "references" / "api.md",
            r"`wiki\.([a-zA-Z_]\w*)\(",
            Wiki,
        ),
        (
            SKILLS_ROOT / "osrs-account" / "references" / "gim-client.md",
            r"`c\.([a-zA-Z_]\w*)\(",
            GIMClient,
        ),
        (
            SKILLS_ROOT / "osrs-dps" / "references" / "dps-client.md",
            r"\bdps\.([a-zA-Z_]\w*)\(",
            DpsClient,
        ),
    ]
    for path, pattern, public_api in cases:
        documented = set(re.findall(pattern, path.read_text(encoding="utf-8")))
        assert documented, f"No documented methods found in {path}"
        missing = sorted(name for name in documented if not hasattr(public_api, name))
        assert not missing, f"Stale methods in {path}: {missing}"

    math_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (SKILLS_ROOT / "osrs-math" / "references").glob("*.md")
    )
    documented_math = set(re.findall(r"\bm\.([a-zA-Z_]\w*)\(", math_text))
    missing_math = sorted(
        name for name in documented_math if not hasattr(osrs_math, name)
    )
    assert documented_math
    assert not missing_math, f"Stale osrs_math methods: {missing_math}"


def test_agents_policy_routes_to_every_skill():
    policy = (PROJECT_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for name in EXPECTED_REFERENCES:
        assert f".agents/skills/{name}/SKILL.md" in policy
