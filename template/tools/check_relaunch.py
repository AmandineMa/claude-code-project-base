#!/usr/bin/env python3
"""check_relaunch.py: the relaunch rule where no hook runs.

It prints, for each brief, the earlier agents of the session that ran it and returned no
report, each with its transcript and its notes folder: the two paths a new launch of the
brief must name. Given a launch message, it makes the relaunch check alone: not the launch
hook's checks of the commit, the scratch folder and the agent type
(.claude/hooks/check_relaunch_hook.py).

Usage:
  python3 tools/check_relaunch.py [--transcript FILE] BRIEF [BRIEF ...]
  python3 tools/check_relaunch.py [--transcript FILE] --message FILE [BRIEF ...]

  --transcript FILE  the session's transcript; by default the one file
                     ~/.claude/projects/*/<CLAUDE_CODE_SESSION_ID>.jsonl
  --message FILE     the launch message to check ("-" reads standard input); its briefs
                     are those it names, and any BRIEF given besides
  BRIEF              a brief's path, work/<task>/briefs/BRIEF_<name>.md, from the
                     repository's root when it is not absolute; work/ is the work folder
                     of tools/project_paths.py (work/, or under the private folder)

Without --message, the check is that of a launch message that names neither path.

Output: a line per brief and per agent, then "VERDICT: PASS" (exit 0) or "VERDICT: FAIL"
with the reason (exit 1). Exit 2: wrong arguments, no transcript found, or a transcript
that cannot be read. What is read, and the rule: tools/relaunch.py.
"""
import argparse
import importlib.util
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project_paths as paths  # noqa: E402  the work folder, named in the messages

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODULE = pathlib.Path(__file__).resolve().parent / "relaunch.py"


def load():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("relaunch", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rel(p):
    try:
        return str(pathlib.Path(p).relative_to(ROOT))
    except ValueError:
        return str(p)


def main():
    ap = argparse.ArgumentParser(description="The relaunch rule where no hook runs.")
    ap.add_argument("--transcript")
    ap.add_argument("--message")
    ap.add_argument("briefs", nargs="*")
    a = ap.parse_args()
    if not a.briefs and a.message is None:
        ap.error("give a brief, or --message")
    rl = load()
    transcript = a.transcript
    if transcript is None:
        transcript, why = rl.default_transcript()
        if why:
            print(f"check_relaunch.py: {why}", file=sys.stderr)
            return 2
    if not pathlib.Path(os.path.expanduser(transcript)).is_file():
        print(f"check_relaunch.py: the transcript {transcript} is not a file", file=sys.stderr)
        return 2
    message = ""
    if a.message is not None:
        try:
            message = sys.stdin.read() if a.message == "-" else pathlib.Path(a.message).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            print(f"check_relaunch.py: the message {a.message} cannot be read ({e})", file=sys.stderr)
            return 2
    briefs = rl.named_briefs(message, ROOT)
    for b in a.briefs:
        p = rl.resolve(b, ROOT)
        if p not in briefs:
            briefs.append(p)
    if not briefs:
        print(f"check_relaunch.py: the message names no brief ({paths.work()}/<task>/briefs/BRIEF_<name>.md), "
              "and none is given",
              file=sys.stderr)
        return 2
    try:
        agents = rl.earlier_agents(transcript, ROOT)
    except rl.Unreadable as e:
        print(f"check_relaunch.py: {e}", file=sys.stderr)
        return 2
    print(f"check_relaunch.py: transcript {transcript}; {len(agents)} earlier agent(s) in "
          f"{rl.subagents_folder(transcript)}")
    for b in briefs:
        mine = [x for x in agents if b in x["briefs"]]
        owed = rl.owed(b, agents)
        print(f"brief {rel(b)}: {len(mine)} earlier agent(s), {len(owed)} without a report since the last that "
              "returned one")
        for x in mine:
            state = "returned its report" if x["returned"] else "returned no report"
            print(f"  agent {x['id']}, launched {x['launched'] or 'at an unknown time'}: {state}")
            if x in owed:
                print(f"    transcript: {x['transcript']}")
                print(f"    notes folder: {x['notes'] or 'none named in its launch message'}")
    found = rl.unmet(message, briefs, agents)
    if found:
        print("VERDICT: FAIL")
        print(rl.reason(found, rel))
        return 1
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
