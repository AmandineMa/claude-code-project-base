#!/usr/bin/env python3
"""file_report.py: files an agent's report word for word, from its transcript.

The coordinator files what an agent returns as it came: the agent's final report, saved
under one filing line, never retyped or summarised (the skill coordinator, section 8).
This script copies the report out of the agent's transcript, so that no copy passes
through the coordinator's hands.

Usage, from the project's root:
  python3 tools/file_report.py (--agent ID | --brief BRIEF) [--nth N] [--transcript FILE] [--written] OUT

  --agent ID         the agent's id, as in its transcript's name agent-<id>.jsonl, with or
                     without "agent-"
  --brief BRIEF      or the brief its launch message names, work/<task>/briefs/BRIEF_<name>.md;
                     exactly one agent of the session that ran it must have returned a report
  --nth N            the N-th report of the agent (1 for its first), for an agent resumed
                     after its first report; by default its last
  --transcript FILE  the session's transcript; by default the one file
                     ~/.claude/projects/*/<CLAUDE_CODE_SESSION_ID>.jsonl
  OUT                the file to write, work/<task>/reports/<TYPE>_<name>.md, from the
                     project's root or absolute inside it; <TYPE> is the report's kind in
                     capitals, e.g., VERIFY, BUILD or REVIEW
  --written          the agent wrote OUT itself: copy nothing, run only the checks below on it

What it takes. tools/relaunch.py reads the session's agents and their transcripts (its
docstring gives the layout). An agent's report is the "message" of a successful call of
the tool SubagentHandback, or, for an agent that ended its turn with text, the text of
that last message: the same rounds that tools/relaunch.py counts as "returned". The answer
of one of Claude Code's two read-only agents, "web-fetch" and "claude-code-guide"
(READ_ONLY_BUILT_INS in tools/check_agent_types.py), is not filed: it is no report, and
where it is used, the passage it rests on is quoted (the skill web-research).

What it writes. OUT holds one filing line, an empty line, then the report byte for byte
(UTF-8, nothing added, not even a final newline). The filing line is:
  Filed by tools/file_report.py on <date>: agent type <type>, agent <id>, brief <brief>, report <n> of <count>.
The agent type is the one Claude Code recorded in the agent's metadata file; the brief is
the one its launch message names ("none named" when it names none). After writing, the
script reads OUT back and checks that the part after the filing line equals the report.

It refuses to overwrite a file it did not write: an existing OUT is replaced only when its
first line is a filing line of this script. It prints OUT, the report's SHA-256 (first 16
hex digits) and line counts; never the report.

The checks at filing. Once the report is filed, or with --written on the report the agent
wrote, it prints one line per finding, "<CODE> <file>:<line> <message>", then
"FILING: CLEAN" or "FILING: <n> FINDINGS":
  OP  the report's opening, its lines before the first "## " heading (at most 12), names
      the agent type Claude Code recorded (any type of the project when none is
      recorded, as tools/check_agent_types.py lists them), a model family (Opus, Sonnet
      or Haiku), and a commit, 7 to 40 hex digits not set after "sha256"; and it names
      no model identifier ("claude-", a family word and a number). The standing block,
      .claude/skills/coordinator/standing_block.md, gives that opening.
  ED  with saved work orders: each file of the pipeline the agent changed with its edit
      tools (Write, Edit, MultiEdit, NotebookEdit; successful calls up to the end of the
      round filed), under .claude/, or CLAUDE.md or records/RULES.md, is one its plan
      entry writes ("writes" of the agent of its brief in work/<task>/PLAN_<task>.json:
      a file, or a folder and all below it). It reads the agent's own transcript, so
      another agent's change made at the same time is not counted against it. Not seen:
      a change made through a shell command. With no plan entry for the brief, a line
      says the check did not run.
  the gate's file checks (tools/closeout.py --file-checks: the checks its docstring names, those
      its settings enable), on the whole project, so that a finding meets the filing
      that brings it rather than the close.
  DO  a build report (BUILD_<name>.md): each entry of its section "Documentation to update"
      (the skill build, section 3) becomes a to-do item marked for the documentation, so that
      the next documentation round works from these items: where and in what form, and how an
      item already there is not added again, tools/backlog_core.py says (add_doc_items()). A
      line "# DOC: added ..." names each item added. A finding: a build report without that
      section, or an entry not added, with the reason (e.g., the default branch has no
      worktree: make it, then file again with --written).

Exit 0: filed, and the checks are clean. Exit 1: OUT exists and this script did not write
it, or the read-back differs; nothing is left half written. Exit 2: a usage error, a
transcript that cannot be read, no such agent, an agent of a read-only type, no report
found, or with --written no OUT. Exit 3: filed (or, with --written, read), with findings.
"""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project_paths as paths  # noqa: E402  the work folder: work/, or under the private folder

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODULE = pathlib.Path(__file__).resolve().parent / "relaunch.py"
MARK = "Filed by tools/file_report.py on "
OPENING_LINES = 12
FAMILY = re.compile(r"(?<![\w-])(?:opus|sonnet|haiku)(?![\w-])", re.I)
COMMIT = re.compile(r"(?<![\w/.-])(?=[0-9a-f]*\d)[0-9a-f]{7,40}(?![\w/-])")
MODEL_ID = re.compile(r"claude-[\w.-]*?(?:opus|sonnet|haiku)[\w.-]*", re.I)
EDIT_TOOLS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
PIPELINE = (".claude/", "CLAUDE.md", "records/RULES.md")   # a folder ends with "/"


class Refused(Exception):
    """A usage error, or no report to file: exit 2."""


def load(path=MODULE, name="relaunch"):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rel(p):
    try:
        return pathlib.Path(p).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)


def out_path(given):
    p = pathlib.Path(os.path.expanduser(given))
    p = (p if p.is_absolute() else ROOT / p).resolve()
    try:
        inside = p.relative_to(ROOT).as_posix()
    except ValueError:
        raise Refused(f"OUT {given} is not inside the project {ROOT}")
    below = paths.in_work(inside)
    form = load(MODULE.with_name("closeout.py"), "closeout_for_filing").RECORD_FORMS["reports"]
    if below is None or len(below) != 3 or below[1] != "reports" or not form.fullmatch(below[2]):
        raise Refused(f"OUT {given} is not of the form {paths.work()}/<task>/reports/<TYPE>_<name>.md "
                      "(TYPE in capitals, e.g., VERIFY)")
    return p


def pick_agent(rl, agents, a):
    if a.agent:
        want = a.agent if a.agent.startswith("agent-") else "agent-" + a.agent
        found = [x for x in agents if x["id"] == want]
        if not found:
            raise Refused(f"no agent {want} in this session")
        return found[0]
    brief = rl.resolve(a.brief, ROOT)
    mine = [x for x in agents if brief in x["briefs"]]
    if not mine:
        raise Refused(f"no agent of this session names the brief {rel(brief)} in its launch message")
    done = [x for x in mine if x["reports"]]
    if not done:
        raise Refused(f"the {len(mine)} agent(s) of the brief {rel(brief)} returned no report")
    if len(done) > 1:
        raise Refused(f"{len(done)} agents of the brief {rel(brief)} returned a report ("
                      + ", ".join(x["id"] for x in done) + "); name one with --agent")
    return done[0]


def project_types():
    """The agent types of the project, as tools/check_agent_types.py gives them."""
    return load(MODULE.with_name("check_agent_types.py"), "agent_types_for_filing").project_types(ROOT)


def opening_findings(text, recorded, shown, offset):
    """OP: the report's opening names the agent type, a model family and a commit, and no model identifier."""
    lines = text.splitlines()
    end = next((i for i, x in enumerate(lines) if x.startswith("## ")), len(lines))
    lines = lines[:min(end, OPENING_LINES)]
    body, out = "\n".join(lines), []
    try:
        wanted = [recorded] if recorded else project_types()
    except Exception as e:   # the project's list of types cannot be read: say so, never skip in silence
        wanted, out = [], [("OP", shown, offset + 1, f"the project's agent types cannot be read: {type(e).__name__}: {e}")]
    if wanted and not any(re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(t), body) for t in wanted):
        named = f"the type Claude Code recorded, {recorded}" if recorded else "a type of the project: " + ", ".join(wanted)
        out.append(("OP", shown, offset + 1, f"the opening names no agent type ({named})"))
    if not FAMILY.search(body):
        out.append(("OP", shown, offset + 1, "the opening names no model family (Opus, Sonnet or Haiku)"))
    if not any(not re.search(r"sha256\W{0,3}$", body[:m.start()], re.I) for m in COMMIT.finditer(body)):
        out.append(("OP", shown, offset + 1, "the opening names no commit read (7 to 40 hex digits)"))
    for i, line in enumerate(lines):
        for m in MODEL_ID.finditer(line):
            if re.search(r"\d", m.group(0)):
                out.append(("OP", shown, offset + i + 1, f"the opening names a model identifier, {m.group(0)}: "
                            "a report names the model family, never the identifier"))
    return out


def edited(rl, rows, end):
    """The files the agent's edit tools changed, up to row `end`: each path once, in order."""
    calls, out = {}, []
    for r in rows[:end + 1]:
        for b in rl.blocks_of(r):
            if r.get("type") == "assistant" and b.get("type") == "tool_use" and b.get("name") in EDIT_TOOLS:
                given = b.get("input") if isinstance(b.get("input"), dict) else {}
                if isinstance(given.get(EDIT_TOOLS[b["name"]]), str):
                    calls[b.get("id")] = given[EDIT_TOOLS[b["name"]]]
            elif r.get("type") == "user" and b.get("type") == "tool_result" and b.get("tool_use_id") in calls \
                    and b.get("is_error") is not True:
                out.append(calls[b["tool_use_id"]])
    return list(dict.fromkeys(out))


def planned_writes(briefs):
    """The "writes" of the saved plans' agents whose brief is one of `briefs`; None when no plan names one."""
    found = None
    for plan in sorted((ROOT / paths.work()).glob("*/PLAN_*.json")):
        try:
            data = json.loads(plan.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        agents = data.get("agents") if isinstance(data, dict) else None
        for a in agents if isinstance(agents, list) else []:
            if isinstance(a, dict) and a.get("brief") in briefs and isinstance(a.get("writes"), list):
                found = (found or []) + [w.strip().rstrip("/") for w in a["writes"] if isinstance(w, str)]
    return found


def edit_findings(rl, agent, n):
    """ED: the files of the pipeline the agent changed, against its plan entry's writes; and a note."""
    rows = rl.read_rows(pathlib.Path(agent["transcript"]))
    end = rl.rounds(rows)[n - 1]["row"]
    changed = [rel(p) for p in edited(rl, rows, end)]
    changed = [p for p in changed if p in PIPELINE or any(p.startswith(d) for d in PIPELINE if d.endswith("/"))]
    briefs = [rel(b) for b in agent["briefs"]]
    writes = planned_writes(briefs)
    if writes is None:
        return [], (f"ED: no saved plan names the brief ({', '.join(briefs) or 'none named'}): its changes of "
                    f"settings, hooks, rules and skills ({len(changed)} found) are not checked")
    out = [("ED", p, 0, f"the agent changed this file of the pipeline, which its plan entry does not list in "
            f"writes (brief {', '.join(briefs)}): an agent edits no settings, hooks, rules or skills unless its brief "
            "names them as files it writes") for p in changed
           if not any(p == w or p.startswith(w + "/") for w in writes)]
    return out, f"ED: {len(changed)} changed file(s) of the pipeline read against the plan entry"


def gate_findings():
    """The gate's file checks on the project, as tools/closeout.py --file-checks runs them."""
    try:
        gate = load(MODULE.with_name("closeout.py"), "closeout_for_filing")
        return gate.run(ROOT, only=gate.file_checks(ROOT))[0]
    except Exception as e:   # a settings error, or a gate that cannot load: a finding, never a silent skip
        return [("X", "tools/closeout.py", 0, f"the gate's file checks could not run: {type(e).__name__}: {e}")]


def doc_findings(text, shown):
    """DO: for a build report, the to-do items of its section on the documentation; (findings, lines on the items)."""
    if not pathlib.PurePosixPath(shown).name.startswith("BUILD_"):
        return [], []
    import backlog_core as bc
    entries = bc.doc_entries(text)
    if entries is None:
        return [("DO", shown, 0, f"the build report has no section headed \"{bc.DOC_HEADING}\" (the skill build, "
                 "section 3), so no to-do item for the documentation is added")], []
    try:
        import start
        added, failed = bc.add_doc_items(entries, shown, start.tracking_full(ROOT), ROOT)
    except Exception as e:   # git cannot answer, or the to-do file cannot be read: a finding, never a silent skip
        return [("DO", shown, 0, f"the to-do items for the documentation could not be added: {type(e).__name__}: "
                 f"{e}")], []
    return [("DO", shown, 0, f"not added to the to-do items: {bc.doc_title(entry)} ({why})")
            for entry, why in failed], added


def checks(rl, agent, n, text, shown, offset):
    """Run the checks at filing and print their findings; the exit code: 0 clean, 3 with findings."""
    findings = opening_findings(text, agent["type"], shown, offset)
    try:
        found, note = edit_findings(rl, agent, n)
    except (rl.Unreadable, IndexError) as e:
        found, note = [("ED", rel(agent["transcript"]), 0, f"the agent's edits cannot be read: {e}")], None
    docs, added = doc_findings(text, shown)
    findings += found + gate_findings() + docs
    for code, f, line, msg in findings:
        print(f"{code} {f}:{line} {msg}")
    if note:
        print(f"# {note}")
    for line in added:
        print(f"# DOC: {line}")
    print(f"FILING: {len(findings)} FINDINGS" if findings else "FILING: CLEAN")
    return 3 if findings else 0


def main():
    ap = argparse.ArgumentParser(description="Files an agent's report word for word, from its transcript.")
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--agent")
    who.add_argument("--brief")
    ap.add_argument("--nth", type=int)
    ap.add_argument("--transcript")
    ap.add_argument("--written", action="store_true")
    ap.add_argument("out")
    a = ap.parse_args()
    rl = load()
    try:
        out = out_path(a.out)
        transcript = a.transcript
        if transcript is None:
            transcript, why = rl.default_transcript()
            if why:
                raise Refused(why)
        if not pathlib.Path(os.path.expanduser(transcript)).is_file():
            raise Refused(f"the transcript {transcript} is not a file")
        try:
            agents = rl.earlier_agents(transcript, ROOT)
        except rl.Unreadable as e:
            raise Refused(str(e))
        agent = pick_agent(rl, agents, a)
        if load(MODULE.with_name("check_agent_types.py"), "agent_types_for_filing").is_read_only(agent["type"]):
            raise Refused(f"the agent {agent['id']} is Claude Code's read-only agent {agent['type']}: its answer is "
                          "not filed as a report. Where you use it, quote the passage it rests on (the skill "
                          "web-research)")
        reports = agent["reports"]
        if not reports:
            raise Refused(f"the agent {agent['id']} returned no report")
        n = len(reports) if a.nth is None else a.nth
        if not 1 <= n <= len(reports):
            raise Refused(f"--nth {a.nth}: the agent {agent['id']} returned {len(reports)} report(s)")
        report = reports[n - 1]
        if not report and not a.written:
            raise Refused(f"report {n} of the agent {agent['id']} holds no text")
        if a.written and not out.is_file():
            part = out.with_name(paths.in_progress(out.name))
            raise Refused(f"--written: {rel(out)} is not a file"
                          + (f"; the report is still under its work-in-progress name, {rel(part)}: its agent "
                             "renames it as its last act. Read it, and rename it if it is whole"
                             if part.is_file() else ""))
    except Refused as e:
        print(f"file_report.py: {e}", file=sys.stderr)
        return 2

    if a.written:
        text = out.read_text(encoding="utf-8", errors="replace")
        filed = text.startswith(MARK)
        return checks(rl, agent, n, text.split("\n", 2)[2] if filed and text.count("\n") >= 2 else text, rel(out),
                      2 if filed else 0)
    if out.exists():
        try:
            first = out.read_text(encoding="utf-8").split("\n", 1)[0]
        except (OSError, UnicodeDecodeError):
            first = ""
        if not first.startswith(MARK):
            print(f"file_report.py: {rel(out)} exists and this script did not write it (its first line is not a "
                  "filing line); nothing written. Choose another name.", file=sys.stderr)
            return 1
    brief = ", ".join(rel(b) for b in agent["briefs"]) or "none named"
    line = (f"{MARK}{datetime.date.today().isoformat()}: agent type {agent['type'] or 'not recorded'}, "
            f"agent {agent['id']}, brief {brief}, report {n} of {len(reports)}.")
    head = (line + "\n\n").encode("utf-8")
    body = report.encode("utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_bytes(head + body)
    back = tmp.read_bytes()
    if not back.startswith(head) or back[len(head):] != body:
        tmp.unlink()
        print(f"file_report.py: the read-back of {rel(out)} differs from the report; nothing written", file=sys.stderr)
        return 1
    os.replace(tmp, out)
    digest = hashlib.sha256(body).hexdigest()[:16]
    print(f"file_report.py: filed {rel(out)}: report {n} of {len(reports)} of {agent['id']}, sha256 {digest}, "
          f"{len(report.splitlines())} lines of report, {len(back.splitlines())} lines in the file; "
          "read back byte for byte")
    return checks(rl, agent, n, report, rel(out), 2)


if __name__ == "__main__":
    sys.exit(main())
