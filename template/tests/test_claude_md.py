"""Tests of the start-here files: CLAUDE.md and records/RULES.md stay short and keep the map.
Their size limits live in the gate's settings, tools/closeout.json (checks CM and RS), and are
read through the gate itself, so the test and the gate hold one limit."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import closeout  # noqa: E402


def test_claude_md_exists_is_short_and_has_the_map():
    path = ROOT / "CLAUDE.md"
    assert path.is_file()
    text = path.read_text(encoding="utf-8")
    assert any(line.strip() == "## Where information lives" for line in text.splitlines())


def test_claude_md_and_rules_are_within_their_sizes():
    findings, _ = closeout.run(ROOT, only=["CM", "RS"])
    assert findings == []
