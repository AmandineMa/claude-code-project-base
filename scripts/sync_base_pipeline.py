#!/usr/bin/env python3
"""Keep this repository's own pipeline in step with its template.

The repository is a Copier template (`template/`), and it also runs the pipeline that
template ships: its root holds the rules, hooks, agents, skills and tools of a project
made from it. Those root files are generated: this script renders the template with the
fixed answers of `base_answers.yml` and writes the result into the root. They are never
edited by hand; a change goes into `template/`, then this script runs again.

Usage, from anywhere:
    python3 scripts/sync_base_pipeline.py            write the root's pipeline files
    python3 scripts/sync_base_pipeline.py --check    write nothing; list each drift
    [--root DIR]                                     another folder than this repository's root
                                                     (the tests use a copy)

Exit 0: in step (or written). Exit 1 (--check): a drift, one line per file. Exit 2: the
render failed (copier missing included), or an adaptation below no longer finds its anchor
in the render.

The render: `copier copy --vcs-ref HEAD --defaults --data-file base_answers.yml`, from this
repository into a scratch folder. `--vcs-ref HEAD` includes uncommitted changes of
`template/`, as tests/test_render.py does.

Three kinds of root file:
1. Generated (GENERATED_DIRS, GENERATED_FILES): written from the render on every run and
   compared byte for byte by --check. A file in a generated folder that the render no
   longer holds is removed (--check reports it). Five are adapted on the way, each by a
   function below that asserts it found its anchor:
   - `.claude/settings.json`: the render's settings, plus what the root needs because
     `template/` holds the same skills unrendered (merge_settings);
   - `.github/workflows/ci.yml` becomes `.github/workflows/pipeline.yml`, beside the
     root's own `ci.yml`, which runs the base's suite: it runs on a push to main only, and
     without its test step (adapt_workflow);
   - `tools/closeout.json`: the gate's settings, plus the root's own exemptions, each with
     its reason, kept in `scripts/base_closeout.json` (merge_closeout);
   - `CLAUDE.md`: the rendered file, keeping the root's own text in the sections that the
     skill `project-setup` fills in a project, and the root's own rows of the map
     (merge_claude_md);
   - `work/README.md`: the rendered file, keeping the root's own table of documents between
     the two marker lines of tools/doc_index.py (merge_work_readme).
2. Seeded (SEEDED): the live records, the project's own allow list and its list of the
   suite's commands, the files that
   copier.yml's `_skip_if_exists` lists: written from the render only when missing, then
   the root's own, as copier update treats them in a project. --check reports one only
   when it is missing, so a template change to a seeded file does not reach the root.
3. Everything else at the root (template/, tests/, docs/, the task folders of work/,
   README.md, copier.yml, records/STATE.md ...) is the root's own and never touched. Rendered files with no root
   twin (NO_TWIN): a project's tests/, which tests/test_render.py runs in each render, and
   .copier-answers.yml, since no copier copy made this root (scripts/base_closeout.json).

Why copies, not symlinks: a `.jinja` file has to be rendered, so a link to it would carry
the unrendered text; the tools and hooks find the project through
`Path(__file__).resolve()`, so a linked tool would act on `template/` instead of the root;
and a checkout without symlink support (Windows by default) turns a link into a text file.
One mechanism for every kind keeps the check simple: what this script would write is what
the root must hold.
"""
import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

BASE = pathlib.Path(__file__).resolve().parents[1]     # the template repository
ANSWERS = BASE / "base_answers.yml"
SKIP_PARTS = {"__pycache__", ".pytest_cache"}

GENERATED_DIRS = [".claude/agents", ".claude/hooks", ".claude/skills", "tools"]
GENERATED_FILES = {                     # path in the render -> path at the root
    ".claude/settings.json": ".claude/settings.json",
    ".github/workflows/ci.yml": ".github/workflows/pipeline.yml",
    "records/RULES.md": "records/RULES.md",
    "PIPELINE.md": "PIPELINE.md",
    ".gitignore": ".gitignore",          # the security guard requires its rules
    "CLAUDE.md": "CLAUDE.md",
    "AGENTS.md": "AGENTS.md",            # the pointer for other agent tools, as in a project
    "GLOSSARY.md": "GLOSSARY.md",        # the pipeline's words; a new word goes into the template's copy
    "records/sessions/README.md": "records/sessions/README.md",
    "work/README.md": "work/README.md",  # its table of documents is the root's, kept by tools/doc_index.py
}
SEEDED = [                               # each is in copier.yml's _skip_if_exists
    "records/STATE_HISTORY.md",
    "records/BACKLOG.json",
    "tools/security_allow.json",         # the project's own allow list
    "tools/suite.json",                  # the project's own list of the suite's commands
]
# Rendered paths (a file, or a folder and all below it) that have no root twin, with the reason.
NO_TWIN = {
    "tests": "a project's own suite: tests/test_render.py runs it in each render; the root's tests/ is the base's",
    ".copier-answers.yml": "no copier copy made this root (scripts/base_closeout.json)",
}

# The root's own settings of the close-out gate, added to the rendered tools/closeout.json.
CLOSEOUT_ADDITIONS = BASE / "scripts/base_closeout.json"

# The root's own sections of CLAUDE.md: the ones the skill project-setup fills in a project.
OWN_SECTIONS = ["What this project is", "The owner's standing preferences"]
MAP_SECTION = "Where information lives"


class AnchorError(Exception):
    """An adaptation no longer finds what it changes: the template changed under it."""


def render(dest):
    cmd = ["copier", "copy", "--vcs-ref", "HEAD", "--defaults", "--quiet",
           "--data-file", str(ANSWERS), str(BASE), str(dest)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True)
    except FileNotFoundError as exc:
        raise RuntimeError(f"copier not found (pip install copier): {exc}") from exc
    if r.returncode != 0:
        raise RuntimeError(f"copier copy failed:\n{r.stdout}\n{r.stderr}")


def files_under(folder):
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.rglob("*")
                  if p.is_file() and not SKIP_PARTS & set(p.relative_to(folder).parts))


def skill_names(skills_dir):
    """Folders that hold a SKILL.md: the skills Claude Code loads from there."""
    if not skills_dir.is_dir():
        return []
    return sorted(p.name for p in skills_dir.iterdir() if (p / "SKILL.md").is_file())


def merge_settings(text, root_skills):
    """The rendered settings, plus two entries for the skills `template/` holds unrendered.

    Claude Code's skills page: a nested `<subdir>/.claude/skills/` loads once Claude works on
    files under it, and "When a nested skill's directory name matches another skill's name,
    both stay available", the nested one listed as `template:<name>` with "an instruction to
    invoke the one whose directory holds the files it's working on". So a session editing
    `template/` would be steered to the template's source copy. A deny rule `Skill(<name>)`
    is an exact match ("Permission syntax: `Skill(name)` for exact match"), so
    `Skill(template:<name>)` refuses the nested copy and leaves the root's `<name>`. A nested
    skill whose name matches no root skill is listed under its own name; `skillOverrides`
    "off" hides it ("Hidden" from Claude and from the `/` menu), under its folder's name and
    under the name its SKILL.md declares, since the folder's name holds Jinja in template/.
    """
    data = json.loads(text)
    nested = skill_names(BASE / "template/.claude/skills")
    deny = [f"Skill(template:{n})" for n in nested if n in root_skills]
    off = {}
    for n in nested:
        if n not in root_skills:
            off[n] = "off"
            declared = re.search(r"^name:\s*(\S+)\s*$", (BASE / "template/.claude/skills" / n / "SKILL.md").read_text(encoding="utf-8"), re.M)
            if declared:
                off[declared.group(1)] = "off"
    if not deny:
        raise AnchorError("settings: no template skill shares a name with a root skill")
    perms = data.setdefault("permissions", {})
    perms["deny"] = sorted(set(perms.get("deny", [])) | set(deny))
    overrides = data.setdefault("skillOverrides", {})
    overrides.update(off)
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def sub_once(pattern, repl, text, what):
    new, n = re.subn(pattern, repl, text, flags=re.M)
    if n != 1:
        raise AnchorError(f"{what}: expected 1 match of {pattern!r}, found {n}")
    return new


def adapt_workflow(text):
    """The project's CI, run at the root on a push to main only, and without its test step: the
    root's own ci.yml runs the base's suite, once (proposal 9 of work/base-v0.2/reports/WEIGH_split.md)."""
    text = sub_once(r"^on:\n(?:  .*\n)+", "on:\n  push:\n    branches: [main]\n", text, "workflow trigger")
    text = sub_once(r"^[ \t]*- run: python3 -m pip install pytest\n", "", text, "workflow install")
    text = sub_once(r"^[ \t]*- run: python3 -m pytest -q\n", "", text, "workflow test step")
    text = sub_once(r"^# renders, the guards on permissions and hooks, and the tests of the tools and hooks\.$",
                    "# renders, and the guards on permissions and hooks; the root's ci.yml runs the tests.", text,
                    "workflow comment")
    return text


def merge_closeout(text):
    """The rendered gate settings, each list of scripts/base_closeout.json appended to the
    same list of its check (e.g., SF's `exempt`): the root's own exemptions, with reasons."""
    data = json.loads(text)
    additions = json.loads(CLOSEOUT_ADDITIONS.read_text(encoding="utf-8"))
    for check, lists in additions.items():
        if check.startswith("_"):
            continue
        for key, entries in lists.items():
            if check not in data or not isinstance(data[check].get(key), list):
                raise AnchorError(f"closeout.json: no list {check}.{key} in the render")
            data[check][key] = data[check][key] + [e for e in entries if e not in data[check][key]]
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def sections(text):
    """{heading: body} of the `## ` sections; a body runs to the next `## ` heading."""
    out, current = {}, None
    for line in text.splitlines(keepends=True):
        m = re.match(r"## (.+?)\s*$", line)
        if m:
            current = m.group(1)
            out[current] = ""
        elif current is not None:
            out[current] += line
    return out


def merge_claude_md(rendered, current):
    """The rendered CLAUDE.md with the root's own section bodies and its own map rows."""
    if current is None:
        return rendered
    mine = sections(current)
    theirs = sections(rendered)
    for name in OWN_SECTIONS + [MAP_SECTION]:
        if name not in theirs:
            raise AnchorError(f"CLAUDE.md: the render has no section '## {name}'")
    out = rendered
    for name in OWN_SECTIONS:
        if name in mine:
            out = out.replace(f"## {name}\n{theirs[name]}", f"## {name}\n{mine[name]}", 1)
    if MAP_SECTION in mine:
        rows = [l for l in theirs[MAP_SECTION].splitlines(keepends=True) if l.startswith("|")]
        extra = [l for l in mine[MAP_SECTION].splitlines(keepends=True)
                 if l.startswith("|") and l not in rows]
        if extra:
            out = out.replace(rows[-1], rows[-1] + "".join(extra), 1)
    return out


def merge_work_readme(rendered, current, doc_index):
    """The rendered work/README.md with the root's own table of documents: the text between the
    two marker lines that tools/doc_index.py (`doc_index`, its text in the render) writes."""
    marks = [re.search(r'^%s = "(.+)"$' % name, doc_index, re.M) for name in ("START", "END")]
    if not all(marks):
        raise AnchorError("tools/doc_index.py: the render has no START or END marker")
    start, end = (m.group(1) for m in marks)

    def inner(text):
        i = text.find(start)
        j = text.find(end, i + 1) if i >= 0 else -1
        return (i + len(start), j) if i >= 0 and j >= 0 else None

    theirs = inner(rendered)
    if theirs is None:
        raise AnchorError("work/README.md: the render has no table markers")
    mine = inner(current) if current is not None else None
    if mine is None:
        return rendered
    return rendered[:theirs[0]] + current[mine[0]:mine[1]] + rendered[theirs[1]:]


def expected(root, listing=None):
    """{root path: bytes} of every generated file, and {root path: bytes} of the seeds. A list given
    as `listing` receives the path of each file of the render."""
    with tempfile.TemporaryDirectory(prefix="base_pipeline_") as tmp:
        dest = pathlib.Path(tmp) / "render"
        render(dest)
        if listing is not None:
            listing += [f.relative_to(dest).as_posix() for f in files_under(dest)]
        gen = {}
        for d in GENERATED_DIRS:
            for f in files_under(dest / d):
                gen[f.relative_to(dest).as_posix()] = f.read_bytes()
        for src, dst in GENERATED_FILES.items():
            gen[dst] = (dest / src).read_bytes()
        seeds = {s: (dest / s).read_bytes() for s in SEEDED}
        for s in SEEDED:
            gen.pop(s, None)
        claude = root / "CLAUDE.md"
        current = claude.read_text(encoding="utf-8") if claude.is_file() else None
        gen["CLAUDE.md"] = merge_claude_md(gen["CLAUDE.md"].decode("utf-8"), current).encode("utf-8")
        gen[".claude/settings.json"] = merge_settings(gen[".claude/settings.json"].decode("utf-8"),
                                                 set(skill_names(dest / ".claude/skills"))).encode("utf-8")
        gen[".github/workflows/pipeline.yml"] = adapt_workflow(gen[".github/workflows/pipeline.yml"].decode("utf-8")).encode("utf-8")
        gen["tools/closeout.json"] = merge_closeout(gen["tools/closeout.json"].decode("utf-8")).encode("utf-8")
        readme = root / "work/README.md"
        gen["work/README.md"] = merge_work_readme(
            gen["work/README.md"].decode("utf-8"), readme.read_text(encoding="utf-8") if readme.is_file() else None,
            (dest / "tools/doc_index.py").read_text(encoding="utf-8")).encode("utf-8")
    return gen, seeds


def stale(root, gen):
    """Files in the generated folders at the root that the render no longer holds."""
    out = []
    for d in GENERATED_DIRS:
        for f in files_under(root / d):
            rel = f.relative_to(root).as_posix()
            if rel not in gen and rel not in SEEDED:
                out.append(rel)
    return out


def drift(root, gen, seeds):
    out = []
    for rel, data in sorted(gen.items()):
        p = root / rel
        if not p.is_file():
            out.append(f"MISSING {rel}")
        elif p.read_bytes() != data:
            out.append(f"CHANGED {rel}")
    out += [f"EXTRA {rel}" for rel in stale(root, gen)]
    out += [f"MISSING {rel} (a seeded record)" for rel in seeds if not (root / rel).is_file()]
    return out


def write(root, gen, seeds):
    for rel in stale(root, gen):
        (root / rel).unlink()
        print(f"removed {rel}")
    for rel, data in sorted(gen.items()):
        p = root / rel
        if p.is_file() and p.read_bytes() == data:
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        print(f"wrote {rel}")
    for rel, data in seeds.items():
        p = root / rel
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            print(f"seeded {rel}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing; list each drift")
    ap.add_argument("--root", type=pathlib.Path, default=BASE, help="the folder that holds the pipeline files")
    args = ap.parse_args(argv)
    root = args.root.resolve()
    try:
        gen, seeds = expected(root)
    except (AnchorError, RuntimeError) as exc:
        print(f"sync_base_pipeline: {exc}", file=sys.stderr)
        return 2
    if args.check:
        found = drift(root, gen, seeds)
        for line in found:
            print(line)
        if found:
            print(f"DRIFT: {len(found)} file(s) differ from a fresh render. "
                  "Change template/, never the root's copy, then run: python3 scripts/sync_base_pipeline.py")
            return 1
        print(f"IN STEP: {len(gen)} generated files match a fresh render")
        return 0
    write(root, gen, seeds)
    print("sync_base_pipeline: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
