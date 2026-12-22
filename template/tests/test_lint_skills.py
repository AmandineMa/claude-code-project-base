"""Tests of tools/lint_skills.py: it passes on this project and catches planted faults."""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
LINT = ROOT / "tools" / "lint_skills.py"

SKILL = "---\nname: demo\ndescription: >\n  What the demo skill holds,\n  and when to use it.\n---\n\n# Demo\n"
AGENT = "---\nname: helper\ndescription: \"A fresh agent.\"\nmodel: opus\n---\n\nBody.\n"
SETTINGS = {"permissions": {"allow": []}, "hooks": {"Stop": [{"hooks": [
    {"type": "command", "command": 'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/guard.py"'}]}]}}


def make(tmp_path, skill=SKILL, agent=AGENT, settings=None, hook=True):
    (tmp_path / "tools").mkdir()
    shutil.copy(LINT, tmp_path / "tools" / "lint_skills.py")
    shutil.copy(ROOT / "tools" / "project_paths.py", tmp_path / "tools" / "project_paths.py")
    (tmp_path / ".claude" / "skills" / "demo").mkdir(parents=True)
    (tmp_path / ".claude" / "skills" / "demo" / "SKILL.md").write_text(skill, encoding="utf-8")
    (tmp_path / ".claude" / "agents").mkdir()
    (tmp_path / ".claude" / "agents" / "helper.md").write_text(agent, encoding="utf-8")
    (tmp_path / ".claude" / "hooks").mkdir()
    if hook:
        (tmp_path / ".claude" / "hooks" / "guard.py").write_text("", encoding="utf-8")
    text = settings if isinstance(settings, str) else json.dumps(settings or SETTINGS)
    (tmp_path / ".claude" / "settings.json").write_text(text, encoding="utf-8")
    return lint(tmp_path)


def lint(root):
    r = subprocess.run([sys.executable, str(root / "tools" / "lint_skills.py")], capture_output=True, text=True)
    return r.returncode, r.stdout


def test_this_project_passes():
    code, out = lint(ROOT)
    assert code == 0, out


def test_a_clean_copy_passes(tmp_path):
    code, out = make(tmp_path)
    assert code == 0, out


def test_name_must_equal_folder(tmp_path):
    code, out = make(tmp_path, skill=SKILL.replace("name: demo", "name: other"))
    assert code == 1 and "differs from its folder" in out


def test_skill_without_description_fails(tmp_path):
    code, out = make(tmp_path, skill="---\nname: demo\n---\n")
    assert code == 1 and "'description'" in out


def test_skill_without_frontmatter_fails(tmp_path):
    code, out = make(tmp_path, skill="# Demo\n")
    assert code == 1 and "missing YAML frontmatter" in out


def test_agent_without_name_fails(tmp_path):
    code, out = make(tmp_path, agent="---\ndescription: x\n---\n")
    assert code == 1 and "helper.md" in out and "'name'" in out


def test_invalid_settings_fail(tmp_path):
    code, out = make(tmp_path, settings="{not json")
    assert code == 1 and "settings.json" in out


def test_hook_script_must_exist(tmp_path):
    code, out = make(tmp_path, hook=False)
    assert code == 1 and "missing file: .claude/hooks/guard.py" in out


# Template syntax of Copier, each tag split so that no render of this file reads it.
NAME, WHEN, END = "{" + "{ project_name }}", "{" + "%- if question_check == 'full' %}", "{" + "% endif %}"
LEFT = {
    "CLAUDE.md": f"# Start\n\nThe project {NAME}.\n",
    "tools/check.py": 'x = "a"\nprint(f"{x}^' + "{" + '{commit}}")\n',     # an f-string that keeps a doubled brace
    ".claude/hooks/guard.py": f"# {WHEN}\n",
    "records/RULES.md": f"# Rules\n\n{END}\n",
    "work/README.md": f"# Work\n\n" + "{" + "{ '7' if x else '6' }}\n",
}


@pytest.mark.parametrize("rel", sorted(LEFT))
def test_template_syntax_left_in_a_rendered_file_fails(tmp_path, rel):
    assert make(tmp_path)[0] == 0
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / rel).write_text(LEFT[rel], encoding="utf-8")
    code, out = lint(tmp_path)
    line = LEFT[rel].count("\n", 0, LEFT[rel].index("{"))
    assert code == 1 and f"{rel}:{line + 1}: template syntax of Copier left" in out, out


def test_template_syntax_where_it_belongs_passes(tmp_path):
    """Not Copier's, or not a rendered file: tests, records, the base's template/ folder, a workflow's
    expression, a key of a JSON file, a regular expression or a lone double brace in code."""
    files = {
        "tests/test_x.py": f"TAG = '{NAME}'\n",
        "records/STATE.md": f"Quoted: {WHEN}.\n",
        "work/task/JOB_task.md": f"Quoted: {NAME}.\n",
        "template/CLAUDE.md.jinja": f"# {NAME}\n{WHEN}x{END}\n",
        ".github/workflows/ci.yml": "on: push\nrun: echo $" + "{" + "{ github.ref }}\n",
        "tools/check.py": 'JINJA = r"\\{%-?\\s*if\\b.*?%\\}"\nOPEN = "{" + "{"\nprint("{' + '{")\n',
    }
    settings = dict(SETTINGS, skillOverrides={WHEN + "cards" + END: "off"})
    assert make(tmp_path, settings=json.dumps(settings, indent=2))[0] == 0
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    code, out = lint(tmp_path)
    assert code == 0, out
