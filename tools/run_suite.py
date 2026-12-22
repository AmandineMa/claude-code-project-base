#!/usr/bin/env python3
"""run_suite.py: runs the project's whole suite, the commands of its list, and records each run.

The list is tools/suite.json, {"commands": [...]}: the project's own file, which copier writes
once and a base update leaves as the project has it. The runner reads it through
tools/suite_record.py (commands()). Each command runs in turn from the top of the run's own
copy (below), split into words as a shell would split it, without a shell. A command that
fails does not stop the others, so one run shows every failure.

How to start it. By default, as a tracked background task of the session: Claude Code's own
background task (the Bash tool with run_in_background), given a time limit of 2 hours
(TRACKED_LIMIT). The session's interface shows such a task.
The runner itself then runs in the foreground of that task, its output shown as it comes.

The detached start, --background, is for a run that may pass 2 hours, a tool without
tracked tasks, and the merge check, which starts the run it waits for this way
(.claude/hooks/guard_git.py, item 11). The runner then starts the run as a process of its own session (as setsid and
nohup start one: a hangup does not stop it), its output going to the log,
.claude/state/suite_run.log, and returns at once. It prints the run's process, the log, the
commit it tests, where its result will be, and how long the last run took. Such a run is not
stopped by the end of the call that started it, nor by a limit on that call's time, but the
session's interface does not show it. The process is this script again, started with
--in-background and the commit to test (--commit), options only the start passes. A restart
of the machine stops a run of either kind; its marker is then stale (below).

How long a run takes is the project's own figure: the record of the last run gives it. When
the last run took at least LIMIT_SHARE of TRACKED_LIMIT, a start in the foreground says that a
tracked task may stop the run at its limit, and names --background.

Its own copy. A run tests the last commit of the folder it starts in, in a copy of its own:
a git worktree of that commit, detached, which the run makes in the system's temporary
folder (copy_folder(): COPY_PREFIX and a digest of the folder's path, one copy per folder,
since one run at a time runs there) and removes at its end, after a failure or a signal
too. So a file written in the folder during the run, e.g., a record or a card's answer,
changes neither what the run tests nor its record. A copy left by a run stopped outright
(kill -9, a restart) is removed by the next start. A start refuses (exit 4) while the
folder holds changes to its content that no commit holds, the tracking files left out: a run
of the commit would not test them, and its pass could not clear their merge. Commit them
first. The copy holds only what git tracks: a command that needs a file git ignores, e.g., a
virtual environment inside the folder, or a submodule, finds none there.

The marker. While a run is in progress, .claude/state/suite_running.json names its process,
its start and its log (tools/suite_record.py, claim()). The run removes it when it ends, on a
failure, an error of its own and a signal it catches too: SIGINT, SIGTERM, and SIGHUP in the
foreground. A start while the marker's run is live is refused, naming that run (exit 3). A
marker whose process no longer runs is stale (the run was killed, or the machine restarted): the
next start says so and replaces it. The close-out gate fails while a marker is there (its
check SU, tools/closeout.py).

The record of every run. Each run writes .claude/state/suite_last_run.json in the folder it
starts in: its result ("passed", "failed", "content changed", "could not start", or
"interrupted" by a signal or an error of its own), "start", "end" and "duration_seconds", the
commit it tests ("commit"), each command with its exit code ("commands", null for one that
could not start), the commit's digest ("digest") and, once every command passed, the digest
of the copy's content at the end ("digest_end", else null), "why" where the result needs it,
and the log ("log", null in the foreground). "content changed" says that the commands
changed the files of their own copy, e.g., a test that writes into the project. A list that
cannot be read, a commit or a digest that cannot be taken, or a copy that cannot be made,
gives "could not start". An empty list runs nothing and records nothing; nor does a refused
start.

The record of a passing run. When every command passed and the copy's content still has the
commit's digest at the run's end (tools/suite_record.py, commit_digest() and
content_digest(): the tracking files left out), it also writes .claude/state/suite_passed.json
in the folder the run started in, with the commit's digest (write_record()). Before a merge
into the default branch, or a push of it, .claude/hooks/guard_git.py looks for such a record
of the content that would land, and refuses without one; that refusal starts the run,
detached, in a worktree that has that content checked out.

The commands run with RUN_SUITE_PID set to the run's process id (tools/suite_record.py,
RUN_ENV), so that a test which runs the gate does not count the run it belongs to, and with
PWD set to the copy.

After a failing run, it prints the failure note of tools/suite_record.py (NOTE). With an empty
list, or no file, it says that the suite's checks are off and runs nothing.

Usage: python3 tools/run_suite.py [--background]
  (by default as a tracked background task of the session, with a time limit of 2 hours)
Exit 0: every command passed and the run is recorded, or the checks are off; with
--background, the run has started. Exit 1: a command failed or could not start, the commands
changed their copy, or a signal stopped it. Exit 2: its own fault: the list cannot be read,
the commit or the content's digest cannot be taken (no git, or no commit yet), the copy
cannot be made, an error in its code, or the command line is wrong. Exit 3: refused, since a
run is in progress. Exit 4: refused, since the folder holds changes no commit holds.
"""
import argparse
import datetime
import hashlib
import os
import pathlib
import shlex
import signal
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import suite_record  # noqa: E402  the list, the digest, the records, the marker and the failure note

WAIT = 30   # seconds the background process waits for the marker that names it
TRACKED_LIMIT = 7200   # seconds: the time limit a tracked background task of the session is given, 2 hours
LIMIT_SHARE = 0.9      # a last run that took this share of TRACKED_LIMIT or more: the start names --background
COPY_PREFIX = "run_suite_copy_"   # the name of a run's copy in the system's temporary folder, before a digest
NO_DIGEST = ("the commit or the content's digest cannot be taken (no git repository, no commit yet, or git "
             "failed), so no run can be recorded")


class Stopped(Exception):
    """A signal the run catches: the run ends as interrupted, its marker removed."""


class NoRun(Exception):
    """A start that runs nothing, its reason said: the runner's exit code."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


class CannotStart(Exception):
    """A run that cannot start once its marker is taken: its reason, for its record."""


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def run(command, env, folder):
    """The exit code of one command line, run from `folder` without a shell; None, with its error said, when
    it cannot start."""
    print(f"run_suite: {command}", flush=True)
    try:
        return subprocess.run(shlex.split(command), cwd=folder, env=env).returncode
    except (OSError, ValueError) as e:   # no such program, or a line that cannot be split into words
        print(f"run_suite: {command}: could not start ({type(e).__name__}: {e})", flush=True)
        return None


def last_line():
    """How long the last run took, in one sentence; "" without a record of it."""
    last = suite_record.last_run(ROOT) or {}
    took = last.get("duration_seconds")
    if not isinstance(took, (int, float)):
        return ""
    return (f"The last run took {suite_record.duration_text(took)} ({last.get('result', 'no result')}, started "
            f"{last.get('start', '?')}).")


def limit_line():
    """The advice to start a long run detached: "" unless the last run took LIMIT_SHARE of TRACKED_LIMIT or more."""
    took = (suite_record.last_run(ROOT) or {}).get("duration_seconds")
    if not isinstance(took, (int, float)) or took < LIMIT_SHARE * TRACKED_LIMIT:
        return ""
    return (f"A tracked background task of the session stops at its time limit, "
            f"{TRACKED_LIMIT // 3600} hours, and this run may pass it: start it detached instead, "
            "python3 tools/run_suite.py --background.")


def busy():
    """The run in progress, in words, or None. A stale marker is said and removed."""
    found = suite_record.marker(ROOT)
    if found is None:
        return None
    if suite_record.alive(found) is False:
        print(f"run_suite: a stale marker, {suite_record.state_file(ROOT, suite_record.MARKER)}: its run "
              f"({suite_record.described(found)}) ended without removing it, killed or stopped by a restart; "
              "replaced.", flush=True)
        suite_record.clear(ROOT, found)
        return None
    return suite_record.described(found)


def refuse(what):
    print(f"run_suite: refused: a run of the suite is in progress, {what}. Wait until it ends; its marker, "
          f"{suite_record.state_file(ROOT, suite_record.MARKER)}, goes then. If no such process runs, remove the "
          "marker and start again.", file=sys.stderr)
    return 3


def take_marker(data):
    """None once the marker names this run; else the run in progress, in words."""
    for _ in range(3):
        if suite_record.claim(ROOT, data):
            return None
        found = busy()
        if found is not None:
            return found
    return "another start took the marker meanwhile"


def could_not_start(why, advice=""):
    """Records a run that could not start, says why, and gives exit 2."""
    at = now()
    suite_record.write_last_run(ROOT, {"result": "could not start", "start": at, "end": at, "duration_seconds": 0,
                                       "commands": [], "digest": None, "digest_end": None, "why": why, "log": None,
                                       "pid": os.getpid()})
    print(f"run_suite: {why}.{' ' + advice if advice else ''}", file=sys.stderr)
    return 2


def last_commit():
    """The commit the folder is at; None without git or without a commit."""
    out = suite_record.git(ROOT, "rev-parse", "--verify", "-q", "HEAD^{commit}")
    return out.strip() if out and out.strip() else None


def to_test():
    """(the last commit, its digest), checked before a start: the folder's content is that commit's, the
    tracking files left out. Raises NoRun: 2, recorded as a run that could not start, when the commit or a digest
    cannot be taken; 4, recorded nowhere, when the folder holds changes no commit holds."""
    commit = last_commit()
    digest = suite_record.commit_digest(ROOT, commit) if commit else None
    folder = suite_record.content_digest(ROOT) if digest else None
    if folder is None:
        raise NoRun(could_not_start(NO_DIGEST))
    if folder != digest:
        print(f"run_suite: refused: this folder holds changes to its content that no commit holds (its digest "
              f"{folder}; the last commit's, {commit[:12]}, {digest}). The runner tests the last commit, in a copy "
              "of its own, so a run now would not test them, and its pass could not clear their merge. Commit "
              "them, or remove those that are not part of the work, then start it again; git status lists them "
              "(the tracking files do not count).", file=sys.stderr)
        raise NoRun(4)
    return commit, digest


def copy_folder():
    """The folder of the copy of this folder's runs: in the system's temporary folder, named by COPY_PREFIX and a
    digest of the folder's path, so that a start finds the copy an earlier run left."""
    top = suite_record.top_of(ROOT) or ROOT
    name = COPY_PREFIX + hashlib.sha256(str(top).encode("utf-8")).hexdigest()[:12]
    return pathlib.Path(tempfile.gettempdir()) / name


def drop_copy(folder):
    """Removes a copy with its worktree's entry (git worktree remove --force): True once it is gone; else
    False, with the command that removes it by hand said."""
    if suite_record.git(ROOT, "worktree", "remove", "--force", "--force", str(folder)) is not None:
        return True
    print(f"run_suite: the copy {folder} could not be removed: remove it with git worktree remove --force "
          f"{folder}, or with rm -r where git does not know it as a worktree; the next start tries again.",
          flush=True)
    return False


def make_copy(commit):
    """The copy of `commit`, made afresh in copy_folder(): a detached git worktree, after the removal of a copy
    that an earlier run left there. Raises CannotStart."""
    folder = copy_folder()
    if folder.exists() and not drop_copy(folder):
        raise CannotStart(f"the copy that an earlier run left, {folder}, cannot be removed")
    if suite_record.git(ROOT, "worktree", "add", "--force", "--detach", "--quiet", str(folder), commit) is None:
        raise CannotStart(f"its copy cannot be made: git worktree add --detach {folder} {commit} failed in {ROOT}")
    return folder


def catch(names):
    """Each named signal raises Stopped from here on, so that the run ends through its record and the
    marker's removal; the previous handlers, to restore."""
    def handler(signum, frame):
        raise Stopped(signal.Signals(signum).name)
    return {s: signal.signal(getattr(signal, s), handler) for s in names if hasattr(signal, s)}


def run_all(commands, commit, digest=None, log=None):
    """One run of the commands on `commit`, in a copy of its own, its marker already taken: its record, then the
    copy and the marker removed. `digest` is the commit's, where the start took it. Its exit code."""
    started, clock = now(), time.monotonic()
    rec = {"result": "interrupted", "start": started, "commit": commit, "commands": [], "digest": digest,
           "digest_end": None, "log": log, "pid": os.getpid()}
    caught = catch(("SIGTERM",) if log else ("SIGTERM", "SIGHUP"))
    code, copy = 1, None
    try:
        rec["digest"] = digest = digest or (suite_record.commit_digest(ROOT, commit) if commit else None)
        if digest is None:
            raise CannotStart(NO_DIGEST)
        copy = make_copy(commit)
        env = dict(os.environ, PWD=str(copy), **{suite_record.RUN_ENV: str(os.getpid())})
        for command in commands:
            rec["running"] = command
            exit_code = run(command, env, copy)
            rec["running"] = None
            rec["commands"].append({"command": command, "exit": exit_code})
        failed = [f"{c['command']} ({'could not start' if c['exit'] is None else 'exit %d' % c['exit']})"
                  for c in rec["commands"] if c["exit"] != 0]
        if failed:
            rec["result"] = "failed"
            print("run_suite: failed: " + "; ".join(failed) + ". The passing record is not written.")
            print(suite_record.NOTE.format(n=f"{len(failed)} of {len(commands)} suite commands"))
        else:
            end = rec["digest_end"] = suite_record.content_digest(copy)
            if end != digest:
                rec["result"] = "content changed"
                rec["why"] = (f"the commands changed the files of their own copy (digest {digest} at its start, "
                              f"{end} at its end), e.g., a test that writes into the project")
                print(f"run_suite: every command passed, but {rec['why']}, so the passing record is not written.")
            else:
                suite_record.write_record(ROOT, digest, commands=commands)
                rec["result"], code = "passed", 0
                print(f"run_suite: passed. Recorded for the content {digest}, the commit {commit[:12]}, in "
                      f"{suite_record.record_path(ROOT)}.")
    except CannotStart as e:
        rec["result"], rec["why"], code = "could not start", str(e), 2
        print(f"run_suite: {e}.", file=sys.stderr)
    except (Stopped, KeyboardInterrupt) as e:
        rec["why"] = f"stopped by {str(e) or 'SIGINT'}" + (f" during {rec['running']}" if rec.get("running") else "")
        print(f"run_suite: {rec['why']}.", file=sys.stderr)
        code = 1
    except Exception as e:   # its own error: recorded and said, the marker still removed
        rec["why"] = f"an error of the runner: {type(e).__name__}: {e}"
        print(f"run_suite: {rec['why']}.", file=sys.stderr)
        code = 2
    finally:
        for name in caught:   # a second signal must not stop the clean-up
            signal.signal(getattr(signal, name), signal.SIG_IGN)
        rec.pop("running", None)
        if copy is not None:
            drop_copy(copy)
        rec["end"], rec["duration_seconds"] = now(), round(time.monotonic() - clock, 1)
        try:
            suite_record.write_last_run(ROOT, rec)
        finally:
            suite_record.release(ROOT, os.getpid())
            for name, before in caught.items():
                signal.signal(getattr(signal, name), before)
    print(f"run_suite: the run took {suite_record.duration_text(rec['duration_seconds'])}; its record: "
          f"{suite_record.state_file(ROOT, suite_record.LAST_RUN)}.", flush=True)
    return code


def foreground(commands):
    line = " ".join(x for x in (last_line(), limit_line()) if x)
    if line:
        print(f"run_suite: {len(commands)} {'command' if len(commands) == 1 else 'commands'}. {line}", flush=True)
    commit, digest = to_test()
    found = take_marker({"pid": os.getpid(), "mark": suite_record.process_mark(os.getpid()), "start": now(),
                         "log": None, "background": False})
    return refuse(found) if found else run_all(commands, commit, digest)


def start_background(commands):
    """Starts the run as a process of its own session, its marker naming it; returns at once."""
    log = suite_record.state_file(ROOT, suite_record.LOG)
    commit, _ = to_test()
    found = busy()
    if found is not None:
        return refuse(found)
    log.parent.mkdir(parents=True, exist_ok=True)
    detach = ({"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
              if os.name == "nt" else {"start_new_session": True})
    with open(log, "w", encoding="utf-8") as out:
        out.write(f"run_suite: started in the background at {now()}\n")
        out.flush()
        child = subprocess.Popen([sys.executable, str(pathlib.Path(__file__).resolve()), "--in-background",
                                  "--commit", commit],
                                 cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                 env=dict(os.environ, PYTHONUNBUFFERED="1"), close_fds=True, **detach)
    data = {"pid": child.pid, "mark": suite_record.process_mark(child.pid), "start": now(), "log": str(log),
            "background": True}
    if not suite_record.claim(ROOT, data):   # another start came between: this one gives way
        child.kill()
        child.wait()
        return refuse(suite_record.described(suite_record.marker(ROOT) or {}))
    print(f"run_suite: started in the background, {suite_record.described(data)}. It tests the last commit, "
          f"{commit[:12]}, in a copy of its own, {copy_folder()}. The run is over when its marker, "
          f"{suite_record.state_file(ROOT, suite_record.MARKER)}, is gone; its result, its duration and each "
          f"command's exit code are then in {suite_record.state_file(ROOT, suite_record.LAST_RUN)} "
          "(python3 tools/suite_record.py prints them). The session's interface does not show a detached run: "
          "by default the suite runs as a tracked background task of the session, with a time limit of "
          f"{TRACKED_LIMIT // 3600} hours, and starts detached only past that limit or in a tool "
          "without tracked tasks." + (" " + last_line() if last_line() else ""))
    return 0


def in_background(commands, commit):
    """The background process: it waits for the marker that names it, then runs, with no hangup."""
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
    deadline = time.monotonic() + WAIT
    while (suite_record.marker(ROOT) or {}).get("pid") != os.getpid():
        if time.monotonic() > deadline:
            print(f"run_suite: no marker names this process after {WAIT} s, so it runs nothing.")
            return 2
        time.sleep(0.05)
    return run_all(commands, commit or last_commit(), log=str(suite_record.state_file(ROOT, suite_record.LOG)))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Runs the project's whole suite and records each run.")
    ap.add_argument("--background", action="store_true",
                    help="start the run detached from this call, its output in .claude/state/suite_run.log: for a "
                         "run past the 2 hours of a tracked background task, or a tool without tracked tasks")
    ap.add_argument("--in-background", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--commit", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    try:
        try:
            commands = suite_record.commands(ROOT)
        except ValueError as e:
            return could_not_start(str(e), "Fix the list, or empty it to switch the suite's checks off.")
        if not commands:
            print(f"run_suite: the list of the suite's commands, {suite_record.LIST}, is empty or missing: the "
                  "suite's checks are off, so nothing runs and the git guard checks no merge.")
            return 0
        if args.in_background:
            return in_background(commands, args.commit)
        return start_background(commands) if args.background else foreground(commands)
    except NoRun as stop:
        return stop.code
    finally:
        if args.in_background:   # the list changed since the start: the marker that names this process goes
            suite_record.release(ROOT, os.getpid())


if __name__ == "__main__":
    sys.exit(main())
