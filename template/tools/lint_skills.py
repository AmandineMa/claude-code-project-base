#!/usr/bin/env python3
"""Lint the project's skills, agents and settings, and the files the base renders.

Run from anywhere: python3 tools/lint_skills.py

Checks:
- Every .claude/skills/<folder>/SKILL.md starts with YAML frontmatter holding a
  non-empty `name`, equal to its folder, and a non-empty `description`.
- Every .claude/agents/*.md starts with frontmatter holding a non-empty `name`
  and `description`.
- .claude/settings.json is valid JSON: an object, `permissions.allow` a list when
  present, `hooks` an object when present.
- Every hook command that runs a script under $CLAUDE_PROJECT_DIR names a file that exists.
- No template syntax of Copier is left in a file the base renders into the project: a
  double brace that opens on a name or a quote, or a brace-percent tag that opens on a
  keyword of Jinja (if, else, endif, for, raw, set ...), each closed on the same line
  (JINJA_LEFT). Copier renders only the files whose name ends in .jinja and copies the
  others as they are, so such a tag in one of them reaches the project unrendered.
  Read: .claude/agents/, .claude/hooks/, .claude/skills/, .claude/settings.json,
  .github/workflows/, tools/, CLAUDE.md, AGENTS.md, PIPELINE.md, GLOSSARY.md, .gitignore,
  records/RULES.md, and the README.md of the sessions folder and of the work folder
  (tools/project_paths.py).
  Left out, so that it does not misfire: tests/ (a project's own tests may hold such a
  tag; the base's render test reads the template's); the live records, the task folders
  and every other folder (a record may quote a tag); a double brace right after a dollar
  sign (an expression of GitHub's workflows); the keys of a JSON file, which are names.
  The base's own repository is itself a rendered project whose template/ holds Jinja on
  purpose: no path read lies under template/, and its root's settings hide a template
  skill under that skill's folder name, which holds Jinja, in a key.
  A misfire left: a project's own file in those folders that writes such a tag on
  purpose, e.g. a Python f-string whose doubled brace comes right before a name; build
  that string another way, as the base's own code does. Another: a text read here
  (CLAUDE.md, AGENTS.md, PIPELINE.md, a skill or an agent) that quotes such a tag, e.g.
  a project's notes on its own Jinja templates. It has no exemption: the lint fails
  until the quote is reworded or moved to a file not read here.

Standard library only, with tools/project_paths.py for the two folders: the frontmatter
reader takes the simple YAML that skills and agents use (`key: value`, quoted values, `>`
and `|` blocks, indented continuation lines). Exit 0 on success, 1 with a list of
failures otherwise.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

errors: list[str] = []

KEY_RE = re.compile(r"^([A-Za-z0-9_-]+):(?:\s+(.*))?$")
HOOK_PATH_RE = re.compile(r"""\$\{?CLAUDE_PROJECT_DIR\}?"?/([^"'\s]+)""")
# Template syntax of Copier, a tag closed on its line: a double brace that opens on a name or a quote (but
# not after a dollar sign: GitHub's workflows), or a brace-percent tag that opens on a keyword of Jinja.
JINJA_LEFT = re.compile(r"(?<!\$)\{\{-?\s*[A-Za-z_'\"][^{}\n]*?\}\}"
                        r"|\{%-?\s*(?:if|elif|else|endif|for|endfor|raw|endraw|set|endset|macro|endmacro|call|endcall|"
                        r"filter|endfilter|include|import|from|with|endwith|block|endblock|extends)\b[^\n]*?%\}")
JSON_KEY = re.compile(r'^\s*("(?:[^"\\\n]|\\.)*")\s*:')
RENDERED = [".claude/agents", ".claude/hooks", ".claude/skills", ".claude/settings.json", ".github/workflows", "tools",
            "CLAUDE.md", "AGENTS.md", "PIPELINE.md", "GLOSSARY.md", ".gitignore", "records/RULES.md"]


def rel(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def frontmatter(path: Path) -> dict | None:
    """The frontmatter's top-level keys and their text, or None after recording an error."""
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    if not text.startswith("---\n"):
        errors.append(f"{rel(path)}: missing YAML frontmatter (the file must start with ---)")
        return None
    end = text.find("\n---", 3)
    if end == -1:
        errors.append(f"{rel(path)}: unterminated YAML frontmatter")
        return None
    data: dict[str, str] = {}
    current = None
    parts: list[str] = []

    def flush():
        if current is not None:
            data[current] = unquote(" ".join(p for p in parts if p))

    for n, line in enumerate(text[4:end].split("\n"), 2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0] in " \t":
            if current is None:
                errors.append(f"{rel(path)}: line {n}: indented line before any key")
                return None
            parts.append(line.strip())
            continue
        m = KEY_RE.match(line)
        if not m:
            errors.append(f"{rel(path)}: line {n}: frontmatter line is not 'key: value': {line[:60]!r}")
            return None
        flush()
        current = m.group(1)
        if current in data:
            errors.append(f"{rel(path)}: frontmatter key '{current}' repeated")
        value = (m.group(2) or "").strip()
        parts = [] if re.fullmatch(r"[>|][+-]?", value) else [value]
    flush()
    return data


def check_skill(path: Path) -> None:
    data = frontmatter(path)
    if data is None:
        return
    for key in ("name", "description"):
        if not data.get(key):
            errors.append(f"{rel(path)}: frontmatter missing required key '{key}'")
    folder = path.parent.name
    if data.get("name") and data["name"] != folder:
        errors.append(f"{rel(path)}: name {data['name']!r} differs from its folder {folder!r}")


def check_agent(path: Path) -> None:
    data = frontmatter(path)
    if data is None:
        return
    for key in ("name", "description"):
        if not data.get(key):
            errors.append(f"{rel(path)}: frontmatter missing required key '{key}'")


def hook_commands(hooks: dict):
    for event, entries in hooks.items():
        if not isinstance(entries, list):
            errors.append(f".claude/settings.json: hooks.{event} must be a list")
            continue
        for entry in entries:
            inner = entry.get("hooks") if isinstance(entry, dict) else None
            if not isinstance(inner, list):
                errors.append(f".claude/settings.json: hooks.{event}: an entry without a 'hooks' list")
                continue
            for hook in inner:
                if not isinstance(hook, dict):
                    errors.append(f".claude/settings.json: hooks.{event}: a hook that is not an object")
                    continue
                parts = [hook.get("command", "")] + [a for a in hook.get("args", []) if isinstance(a, str)]
                yield event, " ".join(p for p in parts if isinstance(p, str))


def check_settings() -> None:
    path = ROOT / ".claude" / "settings.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f".claude/settings.json: {exc}")
        return
    if not isinstance(data, dict):
        errors.append(".claude/settings.json: expected the top-level JSON value to be an object")
        return
    permissions = data.get("permissions", {})
    if not isinstance(permissions, dict):
        errors.append(".claude/settings.json: expected permissions to be an object")
    elif "allow" in permissions and not isinstance(permissions["allow"], list):
        errors.append(".claude/settings.json: expected permissions.allow to be a list")
    hooks = data.get("hooks", {})
    if not isinstance(hooks, dict):
        errors.append(".claude/settings.json: expected hooks to be an object")
        return
    for event, command in hook_commands(hooks):
        for script in HOOK_PATH_RE.findall(command):
            if not (ROOT / script).is_file():
                errors.append(f".claude/settings.json: hooks.{event} runs a missing file: {script}")


def rendered_files() -> list[Path]:
    """The files the base renders into the project that the check of template syntax reads."""
    # Imported here, not at the top: tools/check_agent_types.py loads this file for its frontmatter reader.
    sys.path.insert(0, str(ROOT / "tools"))
    import project_paths as paths  # the sessions folder and the work folder, under the private folder when set
    out: list[Path] = []
    for name in RENDERED + [f"{paths.sessions()}/README.md", paths.work_index()]:
        path = ROOT / name
        if path.is_file():
            out.append(path)
        elif path.is_dir():
            out += sorted(p for p in path.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return list(dict.fromkeys(out))


def check_template_syntax() -> int:
    """Record each line that holds template syntax of Copier; return the count of files read."""
    files = rendered_files()
    for path in files:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            continue   # not text
        for n, line in enumerate(lines, 1):
            key = JSON_KEY.match(line) if path.suffix == ".json" else None
            for m in JINJA_LEFT.finditer(line):
                if key and m.start() >= key.start(1) and m.end() <= key.end(1):
                    continue
                errors.append(f"{rel(path)}:{n}: template syntax of Copier left in a rendered file "
                              f"(it renders only files ending .jinja): {m.group(0)[:60]!r}")
                break
    return len(files)


def main() -> int:
    skills = sorted(ROOT.glob(".claude/skills/*/SKILL.md"))
    agents = sorted(ROOT.glob(".claude/agents/*.md"))
    if not skills:
        errors.append("no .claude/skills/*/SKILL.md found - the tree moved or the skills are missing")
    for skill in skills:
        check_skill(skill)
    for agent in agents:
        check_agent(agent)
    check_settings()
    rendered = check_template_syntax()

    if errors:
        print(f"lint_skills: {len(errors)} failure(s)")
        for err in errors:
            print(f"  - {err}")
        return 1
    print(f"lint_skills: OK ({len(skills)} skills, {len(agents)} agents, settings.json, {rendered} rendered files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
