#!/usr/bin/env python3
"""check_agent_types.py: are the project's agent types defined, and defined for this project?

The start hook, .claude/hooks/session_start.py, runs this check when a session starts or
resumes and prints its result; run it by hand where no hook runs:
  python3 tools/check_agent_types.py [--root DIR] [--project NAME]
The launch guard, .claude/hooks/guard_launch.py, reads the same list of types
(project_types() below) and refuses a launch as any other type, but for the two read-only
agents below and another type built into Claude Code on the owner's words: without saved
work orders, quoted in the launch message on the line the guard's docstring gives; with
them, the guard leaves such a type to the plan hook, which reads the words in the plan.

Claude Code's two read-only agents. READ_ONLY_BUILT_INS below lists the two agent types
built into Claude Code that only read and answer the coordinator: "web-fetch", which reads
a web page, and "claude-code-guide", which answers a question on Claude Code. Anthropic's
page on subagents (https://code.claude.com/docs/en/sub-agents.md, "Built-in subagents")
lists both. They run with no plan, no brief and no report (the skill coordinator, section 3).
This list is their one home: the launch hooks, the hooks after a launch and a return, the
skill guard, tools/file_report.py and the reply check read it through is_read_only(). They
are not the project's types, so this check does not look for their definitions.

The agent types the project accepts:
- the four base types: opus-xhigh, opus-high, opus-medium and verifier;
- each type the project lists in CLAUDE.md's map, "Where information lives".

How a project lists a type of its own. One row of the map, whose first cell starts
with "Agent type `<name>`" and says "reads the standing block: yes" or "reads the
standing block: no"; its second cell is the type's definition file:
  | Agent type `scorer`: scores one item against the checklist; reads the standing block: no | `.claude/agents/scorer.md` |
"yes" means the agent reads `.claude/skills/coordinator/standing_block.md` before its
first act, so its definition names that file; "no" means it does not, so it does not.

A type's definition is a file .claude/agents/*.md whose frontmatter `name` is the type.
The project's name is the title of CLAUDE.md (its first line, "# <name>"), or --project.

Findings, one line each:
- a base type or a listed type with no definition in .claude/agents/;
- a definition whose description does not say "for <project name>" (a copy from
  another project, or one not yet rendered for this one);
- a definition of a type that is neither a base type nor listed in the map;
- a listed row that does not say "reads the standing block: yes" or "no", or names a
  base type, or names a type twice; a definition that disagrees with its row's
  "reads the standing block";
- a definition whose frontmatter cannot be read (the reasons of tools/lint_skills.py).

Exit 0 when clean, 1 with the findings, 2 on a usage error (a bad argument, no
CLAUDE.md, or no project name).
"""

import argparse
import importlib.util
import re
import sys
from pathlib import Path

BASE_TYPES = ("opus-xhigh", "opus-high", "opus-medium", "verifier")
# Claude Code's two read-only agents: they run with no plan, no brief and no report (see the docstring).
READ_ONLY_BUILT_INS = ("web-fetch", "claude-code-guide")
STANDING = "standing_block.md"
ROW = re.compile(r"^\|\s*Agent type `([^`]+)`(.*?)\|")
READS = re.compile(r"reads the standing block:\s*(yes|no)\b", re.IGNORECASE)
HERE = Path(__file__).resolve().parent


def load_lint():
    """tools/lint_skills.py, whose frontmatter reader this script shares."""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("lint_skills", HERE / "lint_skills.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def listed_types(claude_md, findings):
    """The types CLAUDE.md's map lists: name -> True (reads the standing block) or False."""
    types = {}
    for n, line in enumerate(claude_md.splitlines(), 1):
        m = ROW.match(line)
        if not m:
            continue
        name, rest = m.group(1).strip(), m.group(2)
        reads = READS.search(rest)
        if name in BASE_TYPES:
            findings.append(f"CLAUDE.md:{n}: agent type `{name}` is a base type; the map lists only the project's own types")
        elif name in types:
            findings.append(f"CLAUDE.md:{n}: agent type `{name}` is listed twice")
        elif not reads:
            findings.append(f"CLAUDE.md:{n}: agent type `{name}`: the row does not say "
                            "\"reads the standing block: yes\" or \"reads the standing block: no\"")
            types[name] = None
        else:
            types[name] = reads.group(1).lower() == "yes"
    return types


def is_read_only(kind):
    """True for one of Claude Code's two read-only agents, READ_ONLY_BUILT_INS."""
    return kind in READ_ONLY_BUILT_INS


def project_types(root):
    """The agent types the project accepts, in order: the base types, then each type CLAUDE.md's map
    lists. Only the base types when CLAUDE.md cannot be read. The launch guard reads this."""
    try:
        text = (Path(root) / "CLAUDE.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return list(BASE_TYPES)
    return list(BASE_TYPES) + [n for n in listed_types(text, []) if n not in BASE_TYPES]


def check(root, project=None):
    """(findings, project name); raises SystemExit(2) on a usage error."""
    claude = root / "CLAUDE.md"
    if not claude.is_file():
        print(f"check_agent_types.py: no CLAUDE.md in {root}", file=sys.stderr)
        raise SystemExit(2)
    text = claude.read_text(encoding="utf-8")
    if not project:
        first = text.splitlines()[0] if text else ""
        project = first[2:].strip() if first.startswith("# ") else ""
    if not project:
        print("check_agent_types.py: no project name (CLAUDE.md's first line is not \"# <name>\"; "
              "give --project NAME)", file=sys.stderr)
        raise SystemExit(2)

    findings = []
    listed = listed_types(text, findings)
    lint = load_lint()
    lint.ROOT = root
    defined = {}
    for path in sorted((root / ".claude" / "agents").glob("*.md")):
        lint.errors.clear()
        data = lint.frontmatter(path)
        if data is None or not data.get("name"):
            findings.extend(lint.errors or [f"{lint.rel(path)}: frontmatter has no name"])
            continue
        name = data["name"]
        if name in defined:
            findings.append(f"{lint.rel(path)}: agent type `{name}` is also defined in {lint.rel(defined[name][0])}")
            continue
        defined[name] = (path, data.get("description", ""))

    wanted = f"for {project}"
    for name in list(BASE_TYPES) + sorted(listed):
        if name not in defined:
            where = "a base type" if name in BASE_TYPES else "listed in CLAUDE.md's map"
            findings.append(f"agent type `{name}` ({where}) has no definition in .claude/agents/")
    for name, (path, desc) in sorted(defined.items()):
        if name not in BASE_TYPES and name not in listed:
            findings.append(f"{lint.rel(path)}: agent type `{name}` is neither a base type nor listed in "
                            "CLAUDE.md's map (a row \"Agent type `<name>`\")")
        # A single-quoted YAML value doubles its apostrophes; the reader keeps them doubled.
        if wanted not in desc and wanted.replace("'", "''") not in desc:
            findings.append(f"{lint.rel(path)}: description does not say \"{wanted}\"")
        if listed.get(name) is not None:
            names_it = STANDING in path.read_text(encoding="utf-8")
            if names_it != listed[name]:
                findings.append(f"{lint.rel(path)}: CLAUDE.md's map says agent type `{name}` reads the standing "
                                f"block: {'yes' if listed[name] else 'no'}, but its definition "
                                f"{'does not name' if listed[name] else 'names'} {STANDING}")
    return findings, project


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check the project's agent types against .claude/agents/.")
    ap.add_argument("--root", type=Path, default=HERE.parent, help="the project folder (default: this tool's project)")
    ap.add_argument("--project", help="the project name (default: the title of CLAUDE.md)")
    args = ap.parse_args(argv)
    findings, project = check(args.root.resolve(), args.project)
    if findings:
        print(f"check_agent_types.py: {len(findings)} finding(s) for {project}:")
        for f in findings:
            print(f"- {f}")
        print("Tell the owner before you launch any agent.")
        return 1
    print(f"check_agent_types.py: OK, every agent type is defined for {project}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
