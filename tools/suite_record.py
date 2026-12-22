#!/usr/bin/env python3
"""suite_record.py: the record of the last passing run of the project's whole suite, bound to the content it tested.

Every project made from the base has it. The runner, tools/run_suite.py, writes the record;
.claude/hooks/guard_git.py reads it before a merge into the default branch, and the
start printout (tools/start.py) says whether the content now has a passing run.

The list of the suite's commands (commands()): tools/suite.json, {"commands": [...]}, one
command line each, which the runner splits into words as a shell would and runs without a
shell. A missing file or an empty list switches the suite's checks off. A file that holds no
such list raises ValueError, so that no reader takes a broken list for an empty one.

The content's digest (content_digest()). The tree git would write for the working folder as it
stands, every file git tracks or does not ignore but the tracking files, with no change to the
real index: the index copied into a temporary file, git add -A run on that copy, the tracking
files taken out of the copy (git update-index --force-remove), then git write-tree. The same
digest at a test run and at a commit means the same content. A commit's digest
(commit_digest()) counts a commit or a tree the same way, read into a temporary index (git
read-tree), e.g., the commit that a merge would make.

The tracking files are those that the skill close, section 4, item 3, names: with light
tracking, the to-do file TODO.md; with full tracking, the state file, its history, the to-do
table and the session records. The git guard's is_tracking() (.claude/hooks/guard_git.py) says
which files they are, from the paths and the tracking mode that tools/project_paths.py gives.
This tool loads both by their paths and keeps no list of its own. The tracking mode is that of
the content counted: for the working folder, its own .copier-answers.yml (tracking_full()); for
a commit or a tree, the .copier-answers.yml it holds, and whether it holds tools/backlog.py
(full_answer()). So content that switches to full tracking and adds a TODO.md of its own
counts that file, whatever the mode of the folder that counts it. The
digest leaves them out because each session's close commits them on the default branch after
the suite has run: with them in, content that a run tested would never match what lands. The
cost is that a test which reads them, e.g., a gate on the project's own records, may fail on a
later state of them that no digest shows.

The record (write_record(), recorded()): .claude/state/suite_passed.json at the top of the
repository or worktree where the run ran, which git ignores: {"digest", "time", "tests",
"commands"}. The runner writes it when every command of the list passed and the content had
the same digest at the run's start and end. A test run's settings (a conftest.py) may write it
too, after a passing run that full_run() counts as the whole suite: no -k, no -m, and no path
but the tests folder. records() reads the record of every worktree of the repository, since a
session may run the suite in one worktree and merge in another.

The failure note (NOTE): its one home. The runner prints it after a failing run, with the count
of the commands that failed in place of {n}.

A run in progress and the last run. Three more files of .claude/state/, at the top of the
worktree where the runner runs:
  - MARKER, suite_running.json: {"pid", "mark", "start", "log", "background"}, there while a
    run is in progress. claim() writes it whole and only where none is (a link of a full
    temporary file), so two starts cannot both take it; release() removes it for the run it
    names. alive() tells a marker's run from a stale one: its process answers (os.kill with
    signal 0) and is no zombie, and, where /proc gives a process's start (Linux; "mark"), it
    started when the marker says, so a process id taken again by another process is not read
    as the run. On Windows a marker is taken as live (None): there os.kill would end the
    process. markers() reads the marker of every worktree, as records() reads the records.
  - LAST_RUN, suite_last_run.json: the record of the last run, passing or not, which
    write_last_run() writes and last_run() reads; tools/run_suite.py gives its fields.
  - LOG, suite_run.log: the output of a run started detached (--background); a run that the
    session tracks as its task gives its output to that task.
RUN_ENV names the variable the runner sets, for its commands, to its own process id: the
close-out gate's check SU (tools/closeout.py) does not count the run it is a part of.

Usage: python3 tools/suite_record.py [--root DIR]
It prints the digest of the content now and the one recorded, then the run in progress, if
any, and the last run. Exit 0: the digests match. Exit 1: no record, or another content.
Exit 2: no git repository at the root.
"""
import argparse
import datetime
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

CODE_ROOT = pathlib.Path(__file__).resolve().parents[1]
STATE = pathlib.Path(".claude") / "state"
RECORD = STATE / "suite_passed.json"
MARKER = STATE / "suite_running.json"
LAST_RUN = STATE / "suite_last_run.json"
LOG = STATE / "suite_run.log"
RUN_ENV = "RUN_SUITE_PID"
LIST = pathlib.Path("tools") / "suite.json"
NOTE = ("{n} failed. For the coordinator: list each failure, with its cause, where the skill close keeps the "
        "session's test failures, and where a cause is a gap in the pipeline, propose a hook, a skill step or a "
        "rule to the owner now, on a card. An agent gives each cause in its report.")


def git(folder, *args, env=None):
    try:
        r = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, timeout=120, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def top_of(root):
    out = git(root, "rev-parse", "--show-toplevel")
    return pathlib.Path(out.strip()) if out else None


def load(path, name):
    """A module of this project's code, loaded by its path. sys.path and sys.dont_write_bytecode are
    left as they were: tests/conftest.py calls this tool inside the test run."""
    saved = list(sys.path), sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path[:], sys.dont_write_bytecode = saved


def tracking_test(full):
    """The test of a tracking file, a path relative to the top -> bool: the git guard's is_tracking()
    on the paths of tools/project_paths.py, in the tracking mode that full(that module) gives, True
    with full tracking. None when either file cannot be loaded."""
    try:
        paths = load(CODE_ROOT / "tools" / "project_paths.py", "project_paths_for_digest")
        is_tracking = load(CODE_ROOT / ".claude" / "hooks" / "guard_git.py", "guard_git_for_digest").is_tracking
    except Exception:  # a file missing or broken: no digest, as without git
        return None
    mode = full(paths)
    return lambda rel: is_tracking(rel, paths, mode)


def commands(root=CODE_ROOT):
    """The command lines of the list, tools/suite.json under `root`: [] when the file is missing or its
    list is empty, the suite's checks then off. Raises ValueError when the file holds no such list."""
    path = pathlib.Path(root) / LIST
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as e:
        raise ValueError(f"{LIST} cannot be read ({type(e).__name__}: {e})") from None
    try:
        data = json.loads(text)
    except ValueError as e:
        raise ValueError(f"{LIST} is not JSON ({e})") from None
    found = data.get("commands") if isinstance(data, dict) else None
    if not isinstance(found, list) or not all(isinstance(c, str) and c.strip() for c in found):
        raise ValueError(f'{LIST} holds no list "commands" of command lines, e.g., '
                         '{"commands": ["python3 -m pytest -q"]}')
    return [c.strip() for c in found]


def _digest(top, fill, full):
    """The tree of a temporary index that fill(env) fills, the tracking files taken out of it in the mode
    that `full` gives (tracking_test()); None when a git step fails, or without the test of a tracking
    file."""
    is_tracking = tracking_test(full)
    if is_tracking is None:
        return None
    with tempfile.TemporaryDirectory() as folder:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(folder, "index"))
        if not fill(env):
            return None
        listed = git(top, "ls-files", "-z", env=env)
        if listed is None:
            return None
        left_out = [f for f in listed.split("\0") if f and is_tracking(f)]
        if left_out and git(top, "update-index", "--force-remove", "--", *left_out, env=env) is None:
            return None
        tree = git(top, "write-tree", env=env)
    return tree.strip() if tree else None


def content_digest(root=CODE_ROOT):
    """The tree of the working folder's content as git would write it, the tracking files left out;
    None without git, or without the test of a tracking file."""
    top = top_of(root)
    index = git(top, "rev-parse", "--path-format=absolute", "--git-path", "index") if top else None
    if index is None:
        return None

    def fill(env):
        if os.path.isfile(index.strip()):   # its time kept: git reads again a file written in the index's second
            shutil.copy2(index.strip(), env["GIT_INDEX_FILE"])
        return git(top, "add", "-A", env=env) is not None
    return _digest(top, fill, lambda paths: paths.tracking_full(top))


def commit_digest(root, commit):
    """The digest of a commit's or a tree's content, `commit` as git names it, counted as content_digest()
    counts the working folder's, in the tracking mode of the answers the commit holds; None without git,
    or when git cannot read it."""
    top = top_of(root)
    if top is None:
        return None

    def full(paths):
        answers = git(top, "show", f"{commit}:{paths.ANSWERS}") or ""
        return paths.full_answer(answers, git(top, "cat-file", "-e", f"{commit}:{paths.BACKLOG_SCRIPT}") is not None)
    return _digest(top, lambda env: git(top, "read-tree", commit, env=env) is not None, full)


def state_file(root, name):
    """A file of .claude/state/ (`name`, e.g. RECORD) at the top of the repository or worktree of `root`, or
    under `root` itself without git."""
    return (top_of(root) or pathlib.Path(root)) / name


def record_path(root=CODE_ROOT):
    return state_file(root, RECORD)


def write_record(root, digest, tests=None, commands=None):
    path = record_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"digest": digest, "tests": tests, "time": datetime.datetime.now().isoformat(timespec="seconds")}
    if commands is not None:
        data["commands"] = list(commands)
    path.write_text(json.dumps(data), encoding="utf-8")


def recorded(root=CODE_ROOT):
    try:
        data = json.loads(record_path(root).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def worktrees(root=CODE_ROOT):
    """The folder of each worktree of the repository at `root`, the main one first; None without git."""
    out = git(root, "worktree", "list", "--porcelain")
    if out is None:
        return None
    return [pathlib.Path(line[len("worktree "):]) for line in out.splitlines() if line.startswith("worktree ")]


def records(root=CODE_ROOT):
    """[(a worktree's folder, its record)] for each worktree of the repository at `root` that holds a
    record; None without git."""
    folders = worktrees(root)
    if folders is None:
        return None
    return [(folder, found) for folder in folders for found in [recorded(folder)] if found is not None]


def read_json(path):
    """The object a file of .claude/state/ holds; None when the file is missing; {} when it holds no object
    or cannot be read."""
    try:
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def marker(root=CODE_ROOT):
    """The marker of the run in progress in the worktree of `root`: None when there is none; {} when its
    file cannot be read, which no live run leaves (claim() writes it whole)."""
    return read_json(state_file(root, MARKER))


def process_mark(pid):
    """The start of process `pid` as Linux counts it (/proc/<pid>/stat, field 22); "zombie" for a process
    that has ended but not yet been waited for; None where /proc does not give it."""
    try:
        text = pathlib.Path(f"/proc/{int(pid)}/stat").read_text(encoding="ascii", errors="replace")
        fields = text[text.rindex(")") + 2:].split()
        return "zombie" if fields[0] == "Z" else fields[19]
    except (OSError, ValueError, IndexError):
        return None


def alive(found):
    """True when the run a marker names still runs; False when it does not, or the marker names no process;
    None on Windows, where it cannot be told without ending the process (a marker is taken as live)."""
    pid = found.get("pid") if isinstance(found, dict) else None
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    if os.name == "nt":
        return None
    try:
        os.kill(pid, 0)
    except PermissionError:
        pass   # the process runs, as another user
    except OSError:
        return False
    mark = process_mark(pid)
    if mark == "zombie":
        return False
    return not (found.get("mark") and mark and found["mark"] != mark)


def claim(root, data):
    """Writes the marker `data` in the worktree of `root`, whole and at once, where no marker is: True;
    False when one is there already."""
    path = state_file(root, MARKER)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".suite_running_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
        try:
            os.link(temporary, path)
        except FileExistsError:
            return False
        except OSError:   # a file system without links: an exclusive creation, written at once
            try:
                with open(path, "x", encoding="utf-8") as f:
                    f.write(json.dumps(data))
            except FileExistsError:
                return False
        return True
    finally:
        os.unlink(temporary)


def release(root, pid):
    """Removes the marker of the worktree of `root` when it names process `pid`; another run's stays."""
    found = marker(root)
    if found and found.get("pid") == pid:
        state_file(root, MARKER).unlink(missing_ok=True)


def clear(root, found):
    """Removes a stale marker, `found` as marker() read it, unless another start has replaced it since."""
    if marker(root) == found:
        state_file(root, MARKER).unlink(missing_ok=True)


def markers(root=CODE_ROOT):
    """[(a worktree's folder, its marker, alive())] for each worktree of the repository at `root` that holds a
    marker; without git, the folder `root` alone."""
    folders = worktrees(root) or [pathlib.Path(root)]
    return [(folder, found, alive(found)) for folder in folders for found in [marker(folder)] if found is not None]


def write_last_run(root, data):
    path = state_file(root, LAST_RUN)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


def last_run(root=CODE_ROOT):
    """The record of the last run in the worktree of `root`; None without one."""
    found = read_json(state_file(root, LAST_RUN))
    return found or None


def duration_text(seconds):
    """A duration in words: "45 s", "3 min 12 s", "1 h 4 min"."""
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds} s"
    if seconds < 3600:
        return f"{seconds // 60} min {seconds % 60} s"
    return f"{seconds // 3600} h {seconds % 3600 // 60} min"


def described(found):
    """A run's marker in words: its process, its start and its log."""
    log = found.get("log") or "the output of the call that started it"
    return f"process {found.get('pid', '?')}, started {found.get('start', 'at an unknown time')}, its output in {log}"


def full_run(args, keyword, markexpr, tests_folder, cwd):
    """True when pytest's arguments run the whole suite: no -k, no -m, and no path but the tests folder."""
    if keyword or markexpr:
        return False
    paths = [a for a in args if not str(a).startswith("-")]
    return all(pathlib.Path(cwd, p).resolve() == pathlib.Path(tests_folder).resolve() for p in paths)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=str(CODE_ROOT))
    args = ap.parse_args(argv)
    now = content_digest(args.root)
    if now is None:
        print(f"suite_record: {args.root} is not in a git repository", file=sys.stderr)
        return 2
    rec = recorded(args.root) or {}
    print(f"content now: {now}\nlast full run that passed: {rec.get('digest', 'none')} ({rec.get('time', 'no record')})")
    found = marker(args.root)
    if found is not None:
        state = "a stale marker, whose process no longer runs" if alive(found) is False else "a run in progress"
        print(f"{state}: {described(found)}")
    last = last_run(args.root)
    if last:
        took = last.get("duration_seconds")
        took = duration_text(took) if isinstance(took, (int, float)) else "an unknown time"
        print(f"last run: {last.get('result', 'no result')}, started {last.get('start', '?')}, took {took}"
              + (f", its output in {last['log']}" if last.get("log") else ""))
    return 0 if rec.get("digest") == now else 1


if __name__ == "__main__":
    sys.exit(main())
