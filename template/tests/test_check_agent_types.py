"""Tests of tools/check_agent_types.py: it passes on this project and on a clean project
with a listed type of its own, and reports each kind of fault planted in a copy; and its list
of Claude Code's two read-only agents."""
import importlib.util
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
NAME = "Demo O'Project"
BASE = ("opus-xhigh", "opus-high", "opus-medium", "verifier")
ROW = "| Agent type `scorer`: scores one item; reads the standing block: {reads} | `.claude/agents/scorer.md` |\n"
STANDING = "Before your first act, read `.claude/skills/coordinator/standing_block.md`.\n"


def agent(name, project=NAME, body=STANDING):
    desc = f"Fresh agent for {project}.".replace("'", "''")
    return f"---\nname: {name}\ndescription: '{desc}'\nmodel: opus\n---\n\n{body}"


def project(tmp_path, rows=(), agents=None, title=NAME):
    for tool in ("check_agent_types.py", "lint_skills.py"):
        (tmp_path / "tools").mkdir(exist_ok=True)
        shutil.copy(ROOT / "tools" / tool, tmp_path / "tools" / tool)
    (tmp_path / ".claude" / "agents").mkdir(parents=True)
    agents = {name: agent(name) for name in BASE} if agents is None else agents
    for name, text in agents.items():
        (tmp_path / ".claude" / "agents" / f"{name}.md").write_text(text, encoding="utf-8")
    table = "| Kind of information | Its only home |\n|---|---|\n" + "".join(rows)
    (tmp_path / "CLAUDE.md").write_text(f"# {title}\n\n## Where information lives\n\n{table}\n", encoding="utf-8")
    return tmp_path


def run(root, *args):
    r = subprocess.run([sys.executable, str(root / "tools" / "check_agent_types.py"), *args],
                       capture_output=True, text=True, cwd=root.parent)
    return r.returncode, r.stdout + r.stderr


def base_with(**extra):
    agents = {name: agent(name) for name in BASE}
    agents.update(extra)
    return agents


def test_this_project_passes():
    code, out = run(ROOT)
    assert code == 0, out
    assert "OK" in out


def test_clean_project_with_a_listed_type_passes(tmp_path):
    root = project(tmp_path, [ROW.format(reads="no")], base_with(scorer=agent("scorer", body="Score it.\n")))
    code, out = run(root)
    assert code == 0, out


def test_listed_type_reading_the_standing_block_passes(tmp_path):
    root = project(tmp_path, [ROW.format(reads="yes")], base_with(scorer=agent("scorer")))
    assert run(root)[0] == 0


def test_missing_base_type(tmp_path):
    agents = base_with()
    del agents["verifier"]
    code, out = run(project(tmp_path, agents=agents))
    assert code == 1
    assert "agent type `verifier` (a base type) has no definition" in out


def test_listed_type_without_definition(tmp_path):
    code, out = run(project(tmp_path, [ROW.format(reads="no")]))
    assert code == 1
    assert "agent type `scorer` (listed in CLAUDE.md's map) has no definition" in out


def test_description_of_another_project(tmp_path):
    agents = base_with()
    agents["opus-high"] = agent("opus-high", project="Some Other Project")
    code, out = run(project(tmp_path, agents=agents))
    assert code == 1
    assert ".claude/agents/opus-high.md: description does not say \"for Demo O'Project\"" in out


def test_unlisted_definition(tmp_path):
    code, out = run(project(tmp_path, agents=base_with(stray=agent("stray"))))
    assert code == 1
    assert "agent type `stray` is neither a base type nor listed" in out


def test_row_without_standing_block_answer(tmp_path):
    row = "| Agent type `scorer`: scores one item | `.claude/agents/scorer.md` |\n"
    code, out = run(project(tmp_path, [row], base_with(scorer=agent("scorer"))))
    assert code == 1
    assert "does not say \"reads the standing block: yes\"" in out


def test_row_and_definition_disagree(tmp_path):
    root = project(tmp_path, [ROW.format(reads="no")], base_with(scorer=agent("scorer")))
    code, out = run(root)
    assert code == 1
    assert "reads the standing block: no, but its definition names standing_block.md" in out


def test_row_naming_a_base_type(tmp_path):
    row = "| Agent type `verifier`: checks; reads the standing block: yes | `.claude/agents/verifier.md` |\n"
    code, out = run(project(tmp_path, [row]))
    assert code == 1
    assert "is a base type" in out


def test_unreadable_frontmatter(tmp_path):
    code, out = run(project(tmp_path, agents=base_with(broken="no frontmatter\n")))
    assert code == 1
    assert "broken.md: missing YAML frontmatter" in out


def test_project_option_overrides_the_title(tmp_path):
    root = project(tmp_path, title="Another Title")
    assert run(root)[0] == 1
    assert run(root, "--project", NAME)[0] == 0


def test_usage_errors(tmp_path):
    root = project(tmp_path)
    assert run(root, "--bogus")[0] == 2
    (root / "CLAUDE.md").write_text("No title here\n", encoding="utf-8")
    code, out = run(root)
    assert code == 2 and "no project name" in out
    (root / "CLAUDE.md").unlink()
    code, out = run(root)
    assert code == 2 and "no CLAUDE.md" in out


# --- project_types(): the list the launch guard reads -----------------------------------------------

def load(root):
    import importlib.util
    spec = importlib.util.spec_from_file_location("check_agent_types_copy", root / "tools" / "check_agent_types.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_project_types_are_the_base_types_then_the_listed_ones(tmp_path):
    root = project(tmp_path, [ROW.format(reads="no"), ROW.format(reads="yes").replace("scorer", "opus-high")])
    assert load(root).project_types(root) == [*BASE, "scorer"], "a row naming a base type adds nothing"
    (root / "CLAUDE.md").unlink()
    assert load(root).project_types(root) == list(BASE)


def test_the_docstring_names_the_start_hook_and_the_launch_guard():
    text = (ROOT / "tools" / "check_agent_types.py").read_text(encoding="utf-8")
    assert ".claude/hooks/session_start.py" in text and ".claude/hooks/guard_launch.py" in text
    for hook in ("session_start.py", "guard_launch.py"):
        assert (ROOT / ".claude" / "hooks" / hook).is_file(), hook


def test_the_two_read_only_agents_are_listed_once_and_are_not_project_types(tmp_path):
    spec = importlib.util.spec_from_file_location("check_agent_types", ROOT / "tools" / "check_agent_types.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.READ_ONLY_BUILT_INS == ("web-fetch", "claude-code-guide")
    assert module.is_read_only("web-fetch") and module.is_read_only("claude-code-guide")
    for kind in ("Explore", "general-purpose", "opus-high", "Web-Fetch", None, ""):
        assert not module.is_read_only(kind), kind
    root = project(tmp_path)
    assert not set(module.READ_ONLY_BUILT_INS) & set(module.project_types(root))
