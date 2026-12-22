#!/usr/bin/env python3
"""PreToolUse hook on the Agent tool: a launch message names what the agent needs, and a
brief whose earlier agent stopped is launched again only with that agent's transcript and
notes folder named, so the new agent continues.

Every launch message names four things (the skill coordinator, section 7, item 2), and
this hook refuses a launch whose message lacks one:
  - the commit the agent reads: a word of 7 to 40 hexadecimal digits that git finds as a
    commit of this repository. Where git cannot read the repository, the word is enough;
    where the repository has no commit yet, none is asked;
  - the line "Scratch folder: <full path>" ("Notes folder:" too, in any letter case, the
    path absolute or starting "~/", in backticks or not), as tools/relaunch.py reads it;
  - the agent type the launch gives ("subagent_type"), as a word anywhere in the message,
    in any letter case. A launch with no agent type is refused by the launch guard
    (guard_launch.py) or, where it exists, the plan hook; this check then asks for none;
  - the line "Files you write: <paths>" (in any letter case), with the files the agent
    writes, its report among them. files_you_write() below is the one reading of that
    line: the return hook (.claude/hooks/agent_return.py) loads it to find the report it
    checks.
A launch of one of Claude Code's two read-only agents, "web-fetch" and "claude-code-guide"
(READ_ONLY_BUILT_INS in tools/check_agent_types.py), is not checked at all: it carries out
no brief and needs none of the four. Where that tool is missing, every
launch is checked.

Then the relaunch rule. It refuses a launch whose prompt names a brief
(work/<task>/briefs/BRIEF_<name>.md; the work folder may sit under the private folder that
tools/project_paths.py names) that an earlier agent of this session ran without
returning its report, unless the prompt names that agent's transcript and its notes
folder, each by its full path. The refusal
also covers an earlier agent still running: the launch is then a duplicate, and the
coordinator waits for its report. A launch that names no brief, or whose briefs have no
such agent, goes through. tools/relaunch.py reads the agents and holds the rule;
tools/check_relaunch.py makes the same relaunch check where no hook runs; it does not
check the four things above, which are then checked by reading the message.

Two checks of the brief itself (they too are left to reading where no hook runs):
  - the brief must be in the commit the message names: git finds the brief's path, from the
    top of its repository, in one of the commits the message names. A brief that gives the
    agent a scratch folder (the same "Scratch folder:" line) must give the launch's own;
  - once per brief and session, a launch of a brief whose earlier agent of this session
    returned its report is refused: the same launch again goes ahead. The briefs refused
    once are kept in .claude/state/relaunched_<session id>.json. An agent has returned when
    tools/relaunch.py reads it as finished (state()); the hook gives it the session's mode,
    "auto" when the input's "permission_mode" is "auto", so that in auto mode only a hand-back
    ends an agent's work, and a text that ends a round is a pause.
Each refusal is written to the hooks' log, tools/hook_log.py.

Reads the hook's JSON on stdin: "tool_name", "transcript_path", "permission_mode" and
"tool_input" with "prompt" and "subagent_type" (Claude Code's hooks page, the common input
fields and the Agent tool's input). Without a transcript, the four things are checked and
the relaunch rule is not (a skip, below).
Exit 0: the launch goes through. Exit 2: it is refused, the reason on stderr, which Claude
Code gives back to Claude.

Its own fault, or an input it cannot read, refuses the launch, and the refusal names the
error, which the log records (tools/hook_log.py, fault()). Three places let a launch go
without one of the checks, each said and logged by skipped(): an agent transcript of
the session that cannot be read (tools/relaunch.py, Unreadable), so the relaunch rule is
not checked; an input with no "transcript_path" for a launch that names a brief, the same;
and an error inside the check of the brief's commit, so that check is not made. A session
transcript that does not exist yet has no earlier agents, and lets the launch through.

Limits. A hexadecimal word that is a commit of the repository passes, whether or not it
is the commit the agent is meant to read. The agent type passes wherever its name stands,
e.g., "a fresh verifier" names the type "verifier". The paths on the line "Files you
write:" are not checked here: the return hook checks the report among them.
"""
import importlib.util
import io
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
MODULE = ROOT / "tools" / "relaunch.py"
COMMIT = re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{7,40}(?![0-9A-Za-z])")
FILES = re.compile(r"files you write:[ \t]*([^\n]*)", re.I)
NAMED = re.compile(r"[^\s`'\"<>()\[\]{},;]+")
TRAILING = ".,;:!?"


def files_you_write(text):
    """The paths on the message's first line "Files you write:", as written, each with closing punctuation
    set aside; None when the message has no such line. A path is a word with a "/" or a file's suffix."""
    m = FILES.search(text or "")
    if not m:
        return None
    words = (w.rstrip(TRAILING) for w in NAMED.findall(m.group(1)))
    return [w for w in words if "/" in w or re.search(r"\.\w+$", w)]


def rel(p):
    try:
        return str(pathlib.Path(p).relative_to(ROOT))
    except ValueError:
        return str(p)


def load():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("relaunch", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_only(kind):
    """True for one of Claude Code's two read-only agents; False where tools/check_agent_types.py is missing."""
    path = ROOT / "tools" / "check_agent_types.py"
    if not path.is_file():
        return False
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("check_agent_types", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.is_read_only(kind)


def git(*args):
    """git's output in this repository, or None when it fails or cannot run."""
    try:
        r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def names_a_commit(prompt):
    """True when the message holds a word that git finds as a commit of this repository; the word
    alone counts where git cannot read the repository, and nothing is asked where it has no commit."""
    words = list(dict.fromkeys(COMMIT.findall(prompt)))[:20]
    if git("rev-parse", "--git-dir") is None:
        return bool(words)
    if git("rev-parse", "-q", "--verify", "HEAD") is None:
        return True
    return any(git("cat-file", "-e", w + "^{commit}") is not None for w in words)


def missing_parts(prompt, kind, rl):
    """What the launch message does not name, of the four things every launch message names."""
    missing = []
    if not names_a_commit(prompt):
        missing.append("the commit the agent reads (a word of 7 to 40 hexadecimal digits that is a commit of "
                       "this repository)")
    if not rl.NOTES.search(prompt):
        missing.append("the line \"Scratch folder: <full path>\", with the agent's notes folder, its path absolute "
                       "or starting \"~/\"")
    if isinstance(kind, str) and kind and not re.search(rf"(?<![\w-]){re.escape(kind)}(?![\w-])", prompt, re.I):
        missing.append(f"the agent type, {json.dumps(kind)}")
    if files_you_write(prompt) is None:
        missing.append("the line \"Files you write: <paths>\", with the files the agent writes, its report among them")
    return missing


def brief_in_commit(prompt, briefs, rl):
    """The reasons a named brief is not in a commit the message names, or the message gives the agent
    another scratch folder than the launch's own."""
    reasons = []
    words = [w for w in dict.fromkeys(COMMIT.findall(prompt)) if git("cat-file", "-e", w + "^{commit}") is not None]
    launch = rl.NOTES.search(prompt)
    launch_notes = rl.clean(launch.group(1)) if launch else None
    for brief in briefs:
        top = git("-C", str(brief.parent), "rev-parse", "--show-toplevel") if brief.parent.is_dir() else None
        top = pathlib.Path(top.decode().strip()) if top else ROOT
        try:
            path = brief.relative_to(top.resolve()).as_posix()
        except ValueError:
            continue
        if words and not any(git("-C", str(top), "cat-file", "-e", f"{w}:{path}") is not None for w in words):
            reasons.append(f"the brief {rel(brief)} is not in the commit the message names ({', '.join(words)}). "
                           "Commit the brief first, then name that commit (the skill coordinator, section 7, item 2).")
        try:
            text = brief.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        given = {rl.clean(m.group(1)) for m in rl.NOTES.finditer(text)}
        if launch_notes and given and launch_notes not in given:
            reasons.append(f"the brief {rel(brief)} gives the agent the scratch folder {', '.join(sorted(given))}, "
                           f"and the launch message gives {launch_notes}. Give one scratch folder: the launch's.")
    return reasons


def returned_once(briefs, agents, session):
    """The reason to refuse, once per brief and session, a brief whose earlier agent returned its
    report; None when there is none or it was refused once already."""
    done = [b for b in briefs if any(b in a["briefs"] and a["returned"] for a in agents)]
    if not done or not (isinstance(session, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", session)):
        return None
    state = ROOT / ".claude" / "state" / f"relaunched_{session}.json"
    try:
        seen = json.loads(state.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        seen = []
    new = [str(b) for b in done if str(b) not in seen]
    if not new:
        return None
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps(seen + new), encoding="utf-8")
    names = ", ".join(rel(b) for b in done if str(b) in new)
    return (f"an earlier agent of this session ran {names} and returned its report. A second run does the same work "
            "again: file the first report (the skill coordinator, section 8) and launch again only for a new reason, "
            "e.g., a brief corrected since. This refusal is given once per brief: the same launch again goes ahead.")


def hook_log():
    spec = importlib.util.spec_from_file_location("hook_log", ROOT / "tools" / "hook_log.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def log(data, reason):
    """The refusal, or a pass after one, in the hooks' log (tools/hook_log.py). A log that cannot be loaded
    is said on the error output, as record() says a failed write; the hook's answer stays."""
    try:
        module = hook_log()
    except Exception as error:   # said, never swallowed
        print(f"check_relaunch_hook: the hooks' log could not be loaded ({type(error).__name__}: {error}).",
              file=sys.stderr)
        return
    module.record("check_relaunch_hook", data, reason, ROOT)


def skip(data, reason):
    """A launch let go without one of the checks: said on the error output and logged (skipped())."""
    hook_log().skipped("check_relaunch_hook", data, reason, ROOT)


def main():
    data = json.loads(sys.stdin.read())
    if data.get("tool_name") != "Agent":
        return 0
    ti = data.get("tool_input") or {}
    prompt = ti.get("prompt")
    if not isinstance(prompt, str) or read_only(ti.get("subagent_type")):
        return 0
    rl = load()
    reasons = []
    missing = missing_parts(prompt, ti.get("subagent_type"), rl)
    if missing:
        reasons.append("the launch message does not name " + "; nor ".join(missing) + ". Every launch message "
                       "names the brief, the commit the agent reads, its scratch folder on a line of its own, its "
                       "agent type, and the files it writes on a line of their own (the skill coordinator, section 7, "
                       "item 2).")
    transcript = data.get("transcript_path")
    briefs = rl.named_briefs(prompt, ROOT)
    agents = []
    try:
        reasons += brief_in_commit(prompt, briefs, rl)
    except Exception as e:   # that check is not made: a logged skip, the other checks go on
        skip(data, f"the check of the brief's commit failed ({type(e).__name__}: {e}), so it is not made")
    if briefs and not (isinstance(transcript, str) and transcript.strip()):
        skip(data, "the input gives no transcript_path, so the relaunch rule is not checked")
    elif briefs:
        auto = True if data.get("permission_mode") == "auto" else None
        try:
            agents = rl.earlier_agents(transcript, ROOT, auto)
        except rl.Unreadable as e:   # the relaunch rule is not checked: a logged skip, the checks above stand
            skip(data, f"the relaunch rule is not checked: {e}")
            agents = []
        found = rl.unmet(prompt, briefs, agents)
        if found:
            reasons.append(rl.reason(found, rel))
    if agents and not reasons:
        again = returned_once(briefs, agents, data.get("session_id"))
        if again:
            reasons.append(again)
    log(data, "\n\n".join(reasons) or None)
    if reasons:
        print("Refused by the relaunch hook: " + "\n\n".join(reasons), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        code = main()
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        print(f"Refused by the relaunch hook: not checked ({type(error).__name__}: {error}). Where no hook runs, "
              "python3 tools/check_relaunch.py makes the same check.", file=sys.stderr)
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("check_relaunch_hook", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"check_relaunch_hook: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
