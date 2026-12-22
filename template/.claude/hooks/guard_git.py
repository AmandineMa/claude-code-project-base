#!/usr/bin/env python3
"""PreToolUse hook on Bash: git commits and pushes.

The hook reads each Bash command, with the reader of .claude/hooks/guard_bash.py, and
refuses eleven kinds of git call. It passes no command on a look at its raw text: the reader
reads g''it as git (guard_bash.py, "How the hook reads a command").

1. A forced push: git push with --force, -f, --force-with-lease, --force-if-includes or
   --mirror, or with a refspec that starts with "+". A forced push rewrites history that is
   already pushed, which the rules forbid on every branch (the skill close, section 4).
   It passes only when its destination is a folder on this machine outside this project,
   e.g., a test repository in a scratch folder.
2. An agent's commit or push. When the hook fires inside an agent, the input carries
   "agent_id" (Claude Code's hooks page, "Common input fields"), and the hook refuses:
   - git commit, merge, cherry-pick, revert, am, rebase and pull, in this project's
     repository (any of its worktrees too), or in a folder the hook cannot read;
   - git push, unless its destination is a folder on this machine outside this project.
   An agent commits nothing and pushes nothing (the standing block, item 3). A commit in
   an agent's own copy in a scratch folder, which is another repository, goes ahead. The
   main session, and a session started with --agent, carry no "agent_id".
3. Tracking files off the default branch, with full tracking only. The tracking files are
   records/STATE.md, records/STATE_HISTORY.md, records/BACKLOG.json and the session records
   under records/sessions/, under the private folder when one is set (tools/project_paths.py).
   That folder's README.md is not one: the base writes it, as a file of the pipeline, so a
   wip/ branch may commit it. Under light tracking, TODO.md, the to-do file, is a tracking
   file too (is_tracking()), which the merge check of item 11 leaves out; this item checks none.
   In this project's repository, the hook refuses a git commit:
   - on a wip/ branch, when the commit holds a tracking file. The branch wip/base-update is
     the exception: there the base update, tools/switch_tracking.py and, after a change
     of the private folder, tools/move_live_files.py change them. A commit that ends a merge
     (MERGE_HEAD exists) may hold a tracking file as the merged branch holds it, unchanged:
     the merge of the default branch into a wip/ branch that the skill close, section 4,
     item 5, asks for brings the default branch's tracking files (as_merged());
   - on the default branch, when the commit holds tracking files and other files, unless it
     ends a merge (MERGE_HEAD exists).
   The default branch is the answer "default_branch" of .copier-answers.yml. Full tracking
   is its answer "tracking", or else the presence of tools/backlog.py (tools/project_paths.py,
   tracking_full()).
4. On the branch wip/base-update of this project's repository: a git commit while a
   conflict marker of copier remains in a committed file, i.e. a line that starts with
   "<<<<<<< before updating" or ">>>>>>> after updating", or while a .rej file remains,
   tracked or not (files git ignores are not looked at).
5. A push, merge, pull or commit of the main session on a branch other than the default
   branch, a wip/ branch or a hold/ branch (records/RULES.md, section 9.7; for a commit, the
   skill close, section 4, item 1): a push whose destination branch is another one, a push of
   every branch (--all, --branches), the deletion of the default branch, and a merge, pull or
   commit while another branch is checked out. A push to a folder on this machine outside
   this project, a tag, a merge --abort, --continue or --quit, a commit --dry-run, and a
   merge, pull or commit on a detached HEAD (no branch, e.g., a rebase under way) go ahead.
   Not checked here: a cherry-pick, revert or am, which make commits too.
6. A sweep by the main session in this project's repository (the skill close, section 4):
   git add -A, --all or -u with no path, a git add or commit of a folder (".", the top, any
   folder that exists), of a glob ("*", "?", "[") or of a pathspec magic (":/" ...), and git
   commit -a. Files are staged by name.
7. A push, merge, pull or commit of the main session in this project's repository whose
   result another command hides (the skill close, section 4): its output goes into a pipe,
   it runs in the background (&), inside a command substitution, or another command of the
   same line follows it, also around a bash -c that holds it. The same holds when the Bash
   call itself runs in the background ("run_in_background": true in its input). A dry run
   goes ahead.
8. Inside an agent, in this project's repository (any of its worktrees): a git stash other
   than stash list and stash show, any git restore, a git checkout of paths ("--", ".",
   -p, a tree and paths, or one word that names no commit), git reset --hard, and git clean
   other than a dry run (the standing block, item 3). These change the folder the coordinator
   and other agents share.
9. The record-first guard, with full tracking: the main session's first commit, until the
   session's record exists (tools/start.py, record_missing(), gives the rule and its limits).
   Where the check cannot run (tools/start.py is missing, or this session has no start
   marker), the commit goes ahead, with a "skipped" row in the hooks' log
   (tools/hook_log.py, skipped()).
10. A commit of the main session that changes the rules file (RULES_FILES: records/RULES.md,
   and in the base its template, template/records/RULES.md.jinja), until the coordinator's own
   text in this session shows the owner each changed entry before and after (records/RULES.md,
   section 7, item 5; the owner's ruling, "Hook at the commit"). The change is the commit's
   diff of the file against HEAD (against HEAD's parent with --amend): each line it removes
   and each line it adds. The shown text is every text block of the main session's replies in
   the transcript that the input's "transcript_path" names, read by tools/transcript.py: the
   whole session, its summaries included, since the file keeps the rows from before a summary,
   and nothing an agent or a tool wrote. A line counts as shown when the text holds it, runs of
   spaces and the marks of a quotation (">") aside; a line of the template counts when its
   words between Jinja tags ({{ }} and {% %}) appear in order, and a line of the rendered
   file when it matches a shown line of the template, with or without the text that a
   condition of the line holds, which a render drops when its option is off. Not asked: a
   new rules file (no copy in HEAD), a removed line that comes back as an added one with
   only its spaces or its "(version N)" changed, and a line of fewer than three characters
   or of Jinja tags alone. Where the transcript cannot be read, or the commit's paths
   cannot, the commit is refused with the reason. The transcript file may lag the session's
   latest text (the hooks page, "Common input fields"), so the refusal adds: lines shown in
   this turn count from the next turn.
11. The merge check, while tools/suite.json lists one command of the suite or more: the
   main session's git merge into the default branch, and its git push of the default branch,
   when no passing run of the suite tested the content that would land (the runner,
   tools/run_suite.py, records each passing run). The content is counted as
   tools/suite_record.py counts it (commit_digest()), the tracking files left out, as the
   tracking mode of the content's own .copier-answers.yml names them: for a merge, the source
   commit when the default branch is its ancestor, else the tree that git merge-tree
   --write-tree gives; for a push, the pushed commit. The check reads the records of
   all the repository's worktrees (records()), since a session runs its suite in the work
   branch's folder and merges in the default branch's. It passes when one of them holds that
   digest, and when the content is the same as what the branch already holds: the merge's
   HEAD, or the remote's branch as last fetched, so that a push of the tracking files alone,
   which each session's close makes, goes ahead in a fresh container too. Its refusal names
   the digest, the records found or their absence, and what became of the run it needs.
   When it refuses for want of a passing run, it starts that run itself (start_run()),
   detached, as python3 tools/run_suite.py --background starts one, and does not wait for it:
   the hook's own time limit is 30 seconds. The run starts in the worktree that has the commit
   to land checked out (for a merge, the branch named; for a push, the commit pushed), with
   that worktree's own runner. It starts only where that worktree's content, its files not yet
   committed included, has the digest of what would land. No run starts in these cases, and
   the refusal says why and what to do:
   - a run is in progress in a worktree of the repository (its runner's marker names a live
     run), since one run at a time is enough: the same command, once that run has ended, goes
     ahead or starts the run;
   - the last run there failed on this same content;
   - that worktree's content differs: files not committed, or a merge whose other side
     brings more than tracking files;
   - no worktree has that commit checked out.
   Once the run has passed, the same command goes ahead. A run started by a command tried by
   mistake is stopped with kill and its process id, which the refusal gives; the runner then
   records the run as interrupted and removes its marker. A merge of two or more
   branches in one command is refused, since its content is not counted. Not checked, as they
   land no commit now: a merge that stops on a conflict, a merge --no-commit or --squash, and
   --abort, --continue and --quit; a later commit on the default branch is checked when it is
   pushed. A pull is not checked: it fetches its own content first. A merge strategy (-s,
   -X) is not read. A list that cannot be read refuses the merge or push, with its error;
   with an empty list or no file, nothing is checked. Where tools/suite_record.py is missing
   beside a list, the call goes ahead with a "skipped" row in the hooks' log.

It asks the owner, by a permission prompt, before a merge or pull of the base-update branch
(wip/base-update) or of the setup branch (wip/project-setup): the skills base-update and
project-setup merge each only on the owner's yes.

Each refusal is written to the hooks' log, tools/hook_log.py, whose counts the close prints.
The row keys the refusal by the git call and its repository, e.g., "Bash git push"; a retry
of that call there that goes through gets a "passed" row.

What a commit holds: its staged files, and the files that a git add, rm or mv earlier in
the same command will stage (the hook runs before the command); with -a, the changed
tracked files too; with paths, the changed files among them, added to the staged ones with
-i; with --amend, the files of the commit it replaces too. A commit with --dry-run, and a
push with -n or --dry-run, go ahead.

Input fields read (the hooks page, "Common input fields" and "PreToolUse input"):
tool_name, tool_input.command, cwd, agent_id, session_id, transcript_path, and
run_in_background in tool_input.

Answers. Exit 0: the call goes on; before a merge of the base-update or setup branch, the
hook prints a JSON answer "ask" (the hooks page, "PreToolUse decision control"). Exit 2:
the call is refused, and the reason on stderr goes back to Claude. Where the hook cannot
read the folder of a git call (a shell variable, "cd -", popd, --git-dir or GIT_DIR), it
refuses, and its message asks for the folder as a literal path: a commit, an agent's git
call, and a push, merge, pull or add of the main session.

Limits. The hook does not see git run from inside a script or through an alias (git ci),
nor a folder made by the same command (git worktree add ../wt && cd ../wt && git commit):
a commit there is not checked, and an agent's push from there is refused, even from its own
test repository.

Faults. The hook refuses a call it cannot check, and its reason names this guard and what
went wrong:
- a Bash command that its reader cannot parse, whatever it names, e.g., one with an
  unclosed quote or with shells nested deeper than 3. The shell would refuse only the line
  that holds the fault, after running the lines before it;
- git that does not start, answers nothing for 10 seconds, or fails on a read that a check
  needs: a failed read never stands for "nothing found". The log keeps it as a fault
  (tools/hook_log.py, fault());
- an input that is not a JSON object with a tool name, or a Bash call with no command text;
- an error inside its checks, or its reader, guard_bash.py, missing or failing to load.
While such a fault lasts, every Bash call may be refused. The hook runs on Bash only, so
the Edit and Write tools still repair its file and its reader's. A fault it cannot catch
(a syntax error in this file, a hook that does not start or runs past its timeout) also
refuses the call: the settings give this hook "onFailure": "block" (the hooks page, "Block
the action when a hook fails"; Claude Code v2.1.295 or later). The settings also turn off
Claude Code's PowerShell tool ("env": CLAUDE_CODE_USE_POWERSHELL_TOOL "0"), on by default on
Windows with Git Bash: a hook that matches only Bash never fires for it (the hooks page,
"PowerShell"), and this hook reads commands written for Bash.
"""
import io
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
reader = None   # guard_bash.py beside this file, the reader of Bash commands and repositories; verdict() loads it

GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
COMMITTING = {"commit", "merge", "cherry-pick", "revert", "am", "rebase", "pull"}
STAGING = {"add", "stage", "rm", "mv"}
PUSH_VALUE = {"--repo", "--receive-pack", "--exec", "-o", "--push-option"}
FORCE_OPTIONS = {"--force", "--force-with-lease", "--force-if-includes", "--mirror"}
COMMIT_LONG_VALUE = {"--message", "--file", "--reuse-message", "--reedit-message", "--fixup", "--squash", "--author",
                     "--date", "--cleanup", "--template", "--trailer", "--pathspec-from-file"}
COMMIT_SHORT_VALUE = set("mFCct")
COMMIT_SHORT_ATTACHED = set("uS")
MARKER = r"^(<{7} before updating|>{7} after updating)"
SHOWN = 5
RULES_FILES = ("records/RULES.md", "template/records/RULES.md.jinja")   # paths from the repository's top
JINJA = re.compile(r"\{\{.*?\}\}|\{%.*?%\}")
IF_SPAN = re.compile(r"\{%-?\s*if\b.*?%\}.*?\{%-?\s*endif\s*-?%\}")   # a condition and the text it holds
VERSION_IN_LINE = re.compile(r"\(version [\d.]+\)")
SHORT_LINE = 3
QUOTE_MARK = re.compile(r"^[ \t]*(?:>[ \t]?)+", re.M)
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")   # as tools/start.py reads a session id

FORCE = ("Refused: a forced push (--force, -f, --force-with-lease, --force-if-includes, --mirror, or a refspec that "
         "starts with \"+\") rewrites history that is already pushed, which the rules forbid on every branch "
         "(the skill close, section 4). Push without force. When the remote has moved, follow the skill close, "
         "section 4, item 6: rebase only your own unpushed commits, or push them to a hold/ branch and tell the owner.")
AGENT_COMMIT = ("Refused: an agent makes no commit (git {sub}) in this project's repository; the coordinator commits "
                "and pushes (the standing block, item 3). Leave your change in the working tree, and give it in your "
                "report.")
AGENT_PUSH = ("Refused: an agent pushes nothing; the coordinator pushes (the standing block, item 3). Give what you "
              "would push in your report. A push to a test repository in your scratch folder goes ahead when its "
              "destination is written as a literal folder outside this project.")
UNKNOWN_FOLDER = ("Refused: the hook cannot read the folder this git {sub} runs in (a shell variable, \"cd -\", popd, "
                  "--git-dir or GIT_DIR), so it cannot check which repository and branch it changes. Write the folder "
                  "as a literal path: cd /full/path && git {sub} ..., or git -C /full/path {sub} ...")
UNKNOWN_PATHS = ("Refused: the hook cannot read the paths this git commit, or a git add before it, names (a shell "
                 "variable, or --pathspec-from-file), so it cannot check them for tracking files. Write the paths in "
                 "full.")
UNPARSABLE = ("Refused: the hook cannot parse this command ({error}), so it cannot check the git calls in it. The "
              "shell refuses only the line that holds such a fault, and runs the lines before it. Close each quote "
              "and bracket, or split the command, then run it again.")
FAULT = ("Refused by the git guard, .claude/hooks/guard_git.py: it failed inside its own checks, or its input is "
         "broken ({error}). It refuses each call it cannot check. The guard runs on the Bash tool only: if it "
         "refuses every git call, repair .claude/hooks/guard_git.py, or its reader .claude/hooks/guard_bash.py, "
         "with the Edit or Write tool, which it does not stop, and tell the owner what failed.")


class GitCall:
    """One git call: its subcommand, the words after it, and its folder (None when unknown)."""

    def __init__(self, sub, args, folder):
        self.sub, self.args, self.folder = sub, args, folder


def git_call(call):
    """The GitCall of a simple command, or None when it runs no git subcommand."""
    k = reader.find(call, {"git"})
    if k is None:
        return None
    words, folder = call.words, call.folder
    if any(re.match(r"(GIT_DIR|GIT_WORK_TREE)=", w) for w in words[:k]):
        folder = None
    j = k + 1
    while j < len(words) and words[j].startswith("-"):
        opt = words[j]
        if opt.split("=", 1)[0] in ("--git-dir", "--work-tree"):
            folder = None
        if opt in GIT_VALUE_OPTIONS:
            if j + 1 >= len(words):
                return None
            if opt == "-C" and folder is not None:
                folder = reader.folder_of(folder, words[j + 1])
            j += 2
        else:
            j += 1
    if j >= len(words):
        return None
    return GitCall(str(words[j]), words[j + 1:], folder)


# --- pushes ----------------------------------------------------------------------------------

def push_parts(args, full=False):
    """(forced, dry run, the repository word or None) of git push's words; with full, also the refspecs
    and the flags "all", "delete" and "tags"."""
    forced = dry = False
    flags = {"all": False, "delete": False, "tags": False}
    positional, repo_word = [], None
    j = 0
    while j < len(args):
        a = args[j]
        j += 1
        if a == "--":
            positional += args[j:]
            break
        if not a.startswith("-") or a == "-":
            positional.append(a)
            continue
        name = a.split("=", 1)[0]
        if name in ("--all", "--branches", "--delete", "--tags"):
            flags["delete" if name == "--delete" else "tags" if name == "--tags" else "all"] = True
        if name in FORCE_OPTIONS:
            forced = True
        elif name == "--dry-run":
            dry = True
        elif name == "--repo":
            if "=" in a:
                repo_word = reader.make_word(a.split("=", 1)[1], a.dynamic)
            elif j < len(args):
                repo_word = args[j]
                j += 1
        elif name in PUSH_VALUE:
            j += 0 if "=" in a else 1
        elif not a.startswith("--"):
            for n, ch in enumerate(a[1:], start=1):
                if ch == "d":
                    flags["delete"] = True
                if ch == "f":
                    forced = True
                elif ch == "n":
                    dry = True
                elif ch == "o":
                    j += 1 if n == len(a) - 1 else 0
                    break
    refspecs = positional if repo_word is not None else positional[1:]
    forced = forced or any(p.startswith("+") for p in refspecs)
    if repo_word is None and positional:
        repo_word = positional[0]
    if full:
        return forced, dry, repo_word, refspecs, flags
    return forced, dry, repo_word


def destination(gc, repo_word):
    """The folder on this machine that a push goes to, or None when it goes to another host or the
    hook cannot tell."""
    if gc.folder is None or (repo_word is not None and repo_word.dynamic):
        return None
    r = reader.repo(gc.folder)
    if r is None:
        return None
    name = push_remote(gc, r, repo_word)
    url = name
    for key in (f"remote.{name}.pushurl", f"remote.{name}.url"):
        code, out = reader.git(gc.folder, "config", "--get", key)
        if code == 0 and out.strip():
            url = out.strip()
            break
    if url.startswith("file://"):
        url = url[len("file://"):]
    elif re.match(r"[A-Za-z][A-Za-z0-9+.-]*://", url) or re.match(r"[^/]+:", url):
        return None
    url = os.path.expanduser(url)
    return os.path.realpath(url if os.path.isabs(url) else os.path.join(gc.folder, url))


def push_remote(gc, r, repo_word):
    """The remote a push names, else the branch's push remote, else origin: a remote's name, a URL or a path."""
    if repo_word is not None:
        return str(repo_word)
    keys = (f"branch.{r.branch}.pushRemote", "remote.pushDefault", f"branch.{r.branch}.remote") if r.branch else ()
    for key in keys:
        code, out = reader.git(gc.folder, "config", "--get", key)
        if code == 0 and out.strip():
            return out.strip()
    return "origin"


def outside_project(path):
    """True when the folder `path` lies outside this project's folder and is not its repository."""
    root = os.path.realpath(ROOT)
    if path == root or path.startswith(root + os.sep):
        return False
    return not reader.in_project(reader.repo(path))


def check_force(gc):
    if gc.sub != "push":
        return None
    forced, dry, repo_word = push_parts(gc.args)
    if not forced or dry:
        return None
    dest = destination(gc, repo_word)
    return None if dest is not None and outside_project(dest) else FORCE


def check_agent(gc, agent):
    if not agent:
        return None
    if gc.sub in COMMITTING:
        if gc.sub == "commit" and commit_parts(gc.args)["dry_run"]:
            return None
        if gc.folder is None:
            return UNKNOWN_FOLDER.format(sub=gc.sub)
        return AGENT_COMMIT.format(sub=gc.sub) if reader.in_project(reader.repo(gc.folder)) else None
    if gc.sub == "push":
        forced, dry, repo_word = push_parts(gc.args)
        if dry:
            return None
        dest = destination(gc, repo_word)
        return None if dest is not None and outside_project(dest) else AGENT_PUSH
    return None


# --- commits ---------------------------------------------------------------------------------

def commit_parts(args):
    """{"all", "include", "amend", "dry_run": bool, "paths": [the paths named] or None when unknown}."""
    parts = {"all": False, "include": False, "amend": False, "dry_run": False, "paths": []}
    after = False
    j = 0
    while j < len(args):
        a = args[j]
        j += 1
        if after or not a.startswith("-") or a == "-":
            if parts["paths"] is not None:
                parts["paths"] = None if a.dynamic else parts["paths"] + [str(a)]
            continue
        if a == "--":
            after = True
            continue
        if a.startswith("--"):
            name = a.split("=", 1)[0]
            key = {"--all": "all", "--include": "include", "--amend": "amend", "--dry-run": "dry_run"}.get(name)
            if key:
                parts[key] = True
            if name == "--pathspec-from-file":
                parts["paths"] = None
            if name in COMMIT_LONG_VALUE and "=" not in a:
                j += 1
            continue
        for n, ch in enumerate(a[1:], start=1):
            if ch == "a":
                parts["all"] = True
            elif ch == "i":
                parts["include"] = True
            elif ch in COMMIT_SHORT_VALUE:
                j += 1 if n == len(a) - 1 else 0
                break
            elif ch in COMMIT_SHORT_ATTACHED:
                break
    return parts


def listed(folder, *args):
    """The NUL-separated names git prints, or None when git fails."""
    code, out = reader.git(folder, *args)
    return None if code != 0 else [p for p in out.split("\0") if p]


def names(folder, *args):
    """The NUL-separated names git prints. Raises GitUnavailable when git fails: no answer from git is not
    "nothing found"."""
    return [p for p in reader.git_read(folder, *args)[1].split("\0") if p]


def committed(gc, r, parts, pending):
    """The files the commit will hold, as paths from the repository's top; None when unknown.
    `pending` holds what an earlier git add, rm or mv of the same command stages (None: unknown)."""
    specs = parts["paths"]
    if specs is None:
        return None
    if specs and not parts["include"]:
        got = listed(gc.folder, "diff", "--name-only", "--no-renames", "--no-relative", "-z", "HEAD", "--", *specs)
        if got is None:   # no commit yet
            got = listed(gc.folder, "ls-files", "--full-name", "-z", "--", *specs)
        if got is not None and pending is None:
            got = None
        elif got is not None and pending:   # new files the earlier git add stages and the paths name
            new = listed(gc.folder, "ls-files", "--others", "--full-name", "-z", "--", *specs)
            got = None if new is None else got + [p for p in new if p in pending]
    else:
        got = listed(r.top, "diff", "--cached", "--name-only", "--no-renames", "-z")
        if got is not None and specs:
            more = listed(gc.folder, "diff", "--name-only", "--no-renames", "--no-relative", "-z", "--", *specs)
            got = None if more is None else got + more
        if got is not None and parts["all"]:
            more = listed(r.top, "diff", "--name-only", "--no-renames", "-z")
            got = None if more is None else got + more
        if got is not None:
            got = None if pending is None else got + sorted(pending)
    if got is None:
        return None
    files = set(got)
    if parts["amend"]:
        files.update(names(r.top, "diff-tree", "--no-commit-id", "--name-only", "--no-renames", "-r", "--root",
                           "-z", "HEAD"))
    return files


def as_merged(top, path):
    """True when a commit that ends a merge takes the tracking file `path` as the merged branch (MERGE_HEAD) holds
    it: the same content staged, or absent from both. (git commit -a is refused by item 6 as a sweep.)"""
    theirs = reader.git(top, "rev-parse", "-q", "--verify", f"MERGE_HEAD:{path}")
    mine = reader.git(top, "rev-parse", "-q", "--verify", f":0:{path}")
    if (theirs[0] == 0) != (mine[0] == 0):
        return False
    return theirs[0] != 0 or theirs[1].strip() == mine[1].strip()


def staged_by(gc, r):
    """The files a git add, rm or mv stages, as paths from the repository's top; None when unknown."""
    specs, every, tracked_only, force, after = [], False, False, False, False
    for a in gc.args:
        if after or not a.startswith("-") or a == "-":
            if a.dynamic:
                return None
            specs.append(str(a))
        elif a == "--":
            after = True
        elif a.startswith("--"):
            name = a.split("=", 1)[0]
            if name == "--pathspec-from-file":
                return None
            every |= name == "--all"
            tracked_only |= name == "--update"
            force |= name == "--force"
        else:
            every |= "A" in a
            tracked_only |= "u" in a
            force |= "f" in a
    if gc.sub == "mv":
        moved = set(names(gc.folder, "ls-files", "--full-name", "-z", "--", *specs[:-1]))
        target = os.path.join(gc.folder, specs[-1]) if specs else None
        if target and os.path.isdir(target):
            moved |= {os.path.relpath(os.path.join(target, os.path.basename(s)), r.top) for s in specs[:-1]}
        elif target:
            moved.add(os.path.relpath(target, r.top))
        return moved
    if gc.sub == "rm":
        return set(names(gc.folder, "ls-files", "--full-name", "-z", "--", *specs))
    if not (specs or every or tracked_only):
        return set()
    options = ["-m", "-d"] + ([] if tracked_only else ["-o"]) + ([] if force else ["--exclude-standard"])
    return set(names(gc.folder if specs else r.top, "ls-files", *options, "--full-name", "-z", "--", *specs))


def note_staging(gc, pending):
    """Add what a git add, rm or mv of this project's repository stages to `pending`, by top folder."""
    r = reader.repo(gc.folder) if gc.folder else None
    if r is None or not reader.in_project(r):
        return
    before = pending.get(r.top, set())
    files = staged_by(gc, r)
    pending[r.top] = None if before is None or files is None else before | files


def tracking_full():
    """True with full tracking, as tools/project_paths.py reads it (tracking_full())."""
    return reader.paths_module().tracking_full(ROOT)


def is_tracking(path, paths, full=None):
    """A tracking file (GLOSSARY.md, "Tracking files"): the state file, its history, the to-do table or a session
    record; with light tracking, the to-do file too (todo() and tracking_full() of `paths`, the module
    tools/project_paths.py). `full`: the tracking mode of the content the path belongs to, where it is not this
    folder's, e.g., a commit's (tools/suite_record.py); None reads this folder's. The sessions folder's README.md
    is a file of the pipeline. Other tools load this file by its path and call this function alone, without the
    reader of commands."""
    sessions = paths.sessions() + "/"
    if path in (paths.state(), paths.state_history(), paths.backlog()) or (
            path.startswith(sessions) and path != sessions + "README.md"):
        return True
    return path == paths.todo() and not (paths.tracking_full() if full is None else full)


def shown(names):
    names = sorted(names)
    return ", ".join(names[:SHOWN]) + (f" and {len(names) - SHOWN} more" if len(names) > SHOWN else "")


def marker_lines(top, *args):
    """["path:line"] of each conflict marker git grep finds from the top folder, with `args`. git grep exits 1
    when it finds none; any other failure raises GitUnavailable."""
    code, out = reader.git_read(top, "grep", "-n", "-I", "-E", "-e", MARKER, *args, ok=(0, 1))
    return [":".join(line.split(":", 2)[:2]) for line in out.splitlines()] if code == 0 else []


def leftovers(r, parts, pending, files):
    """The conflict markers and .rej files that would remain at a commit on wip/base-update.
    The commit takes from the working tree: every tracked file with -a; the files it names; the
    files that an earlier git add, rm or mv of the same command stages. It takes the rest from
    the staged files."""
    taken = set(pending or ()) | (set(files or ()) if parts["paths"] else set())
    if parts["all"]:
        found = marker_lines(r.top)
    else:
        found = [hit for hit in marker_lines(r.top, "--cached") if hit.rsplit(":", 1)[0] not in taken]
    if taken:
        found += marker_lines(r.top, "--untracked", "--", *sorted(taken))
    found += names(r.top, "ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", "*.rej")
    return sorted(set(found))


def check_commit(gc, pending):
    """The reasons to refuse a git commit for the tracking files and for leftovers of a base update."""
    if gc.sub != "commit":
        return []
    parts = commit_parts(gc.args)
    if parts["dry_run"]:
        return []
    if gc.folder is None:
        return [UNKNOWN_FOLDER.format(sub="commit")]
    r = reader.repo(gc.folder)
    if r is None or r.branch is None or not reader.in_project(r):
        return []
    if r.branch == reader.BASE_UPDATE_BRANCH:
        files = committed(gc, r, parts, pending.get(r.top, set())) if parts["paths"] else None
        left = leftovers(r, parts, pending.get(r.top, set()), files)
        if not left:
            return []
        return [f"Refused: conflict markers or .rej files of the base update remain: {shown(left)}. Resolve each "
                "conflict (the skill base-update, section 2, step 6): keep the project's deliberate content, delete "
                "the markers and the .rej files, mark each file with git add, then commit again."]
    if not tracking_full():
        return []
    default = reader.default_branch(str(ROOT), r.top)
    wip, on_default = r.branch.startswith("wip/"), r.branch == default
    if not (wip or on_default):
        return []
    files = committed(gc, r, parts, pending.get(r.top, set()))
    if files is None:
        return [UNKNOWN_PATHS]
    paths = reader.paths_module()
    tracked = {f for f in files if is_tracking(f, paths)}
    named = default or "the default branch"
    if wip and tracked and not parts["amend"] and \
            reader.git(r.top, "rev-parse", "-q", "--verify", "MERGE_HEAD")[0] == 0:
        tracked = {f for f in tracked if not as_merged(r.top, f)}
    if wip and tracked:
        return [f"Refused: this commit on the branch {r.branch} holds tracking files: {shown(tracked)}. Tracking files "
                f"are committed only on {named}, in commits that hold only them. "
                f"Unstage them (git restore --staged <file>), commit the rest here, and commit them in a worktree of "
                f"{named} (the skill close, section 4, item 3)."]
    others = files - tracked
    if on_default and tracked and others and reader.git(r.top, "rev-parse", "-q", "--verify", "MERGE_HEAD")[0] != 0:
        return [f"Refused: this commit on {r.branch} holds tracking files ({shown(tracked)}) together with other files "
                f"({shown(others)}). Tracking files are committed in commits that hold only them (the skill close, "
                "section 4, item 3). Commit the tracking files on their own, and the other files in a commit of their own."]
    return []


# --- the branches of a push, merge or pull (item 5) --------------------------------------------

ASKED_BRANCHES = ("wip/base-update", "wip/project-setup")
OWN_BRANCH = ("Refused: the main session pushes, merges and pulls only on {default}, a wip/ branch or a hold/ "
              "branch (records/RULES.md, section 9.7); {what}. Move the work to {default} or a wip/<task> branch "
              "first (CLAUDE.md, \"At the start of a session\", for a session that started on a branch of its own).")
COMMIT_BRANCH = ("Refused: the main session commits only on {default}, a wip/ branch or a hold/ branch, as it pushes "
                 "(the skill close, section 4, item 1; records/RULES.md, section 9.7); this git commit runs on {branch}. "
                 "Check the branch before each commit with git branch --show-current, and commit for another branch in "
                 "a worktree of it: git worktree add <folder> <branch>. A session that started on a branch of its own "
                 "moves to {default} or a wip/<task> branch first (CLAUDE.md, \"At the start of a session\").")
UNKNOWN_BRANCH = ("Refused: the hook cannot read the branch this git push names (a shell variable), so it cannot "
                  "check that it is {default}, a wip/ branch or a hold/ branch. Write the branch in full.")
SWEEP = ("Refused: {form} stages files by a sweep, which takes in the files of an agent still at work "
         "(the skill close, section 4). Stage the files by name: git add <file> <file> ..., then git commit.")
HIDDEN = ("Refused: the result of this git {sub} is hidden by {how} (the skill close, section 4). Run each "
          "push, merge, pull and commit as a command of its own, read its own exit status, and push one branch "
          "per command.")
AGENT_SHARED = ("Refused: an agent does not run git {form} in this project's repository: it changes the folder the "
                "coordinator and other agents share (the standing block, item 3). Leave the working tree as it is; "
                "work on a copy in your scratch folder if you need one.")
ASK_MERGE = ("This git {sub} brings {branch} into {target}. The skills base-update and project-setup merge it only on "
             "the owner's yes: allowing this call gives it.")


def allowed_branch(name, default):
    return name == default or name.startswith("wip/") or name.startswith("hold/")


def is_tag(folder, name):
    return reader.git(folder, "show-ref", "--verify", "-q", f"refs/tags/{name}")[0] == 0


def pushed_branches(gc, r, refspecs, flags):
    """[(the destination branch, deleted, its source as the refspec names it)] of a push; None when a word is a
    shell variable."""
    if not refspecs:
        return [] if flags["tags"] or r.branch is None else [(r.branch, False, r.branch)]
    out = []
    for spec in refspecs:
        if spec.dynamic:
            return None
        text = str(spec).lstrip("+")
        if flags["delete"]:
            src, dst, deleted = "", text, True
        elif ":" in text:
            src, dst = text.split(":", 1)
            deleted = src == ""
        else:
            src = dst = text
            deleted = False
        if dst in ("HEAD", "@") or (not dst and src in ("HEAD", "@")):
            dst = r.branch or ""
        if dst.startswith("refs/tags/") or (":" not in text and not flags["delete"] and is_tag(gc.folder, src)):
            continue
        out.append((dst[len("refs/heads/"):] if dst.startswith("refs/heads/") else dst, deleted, src))
    return out


def check_branches(gc, call_agent):
    """Item 5: the refusal of a push, merge, pull or commit on another branch; None when it goes ahead."""
    if call_agent or gc.sub not in ("push", "merge", "pull", "commit") or gc.folder is None:
        return None
    if gc.sub == "commit" and commit_parts(gc.args)["dry_run"]:
        return None
    r = reader.repo(gc.folder)
    if r is None or not reader.in_project(r):
        return None
    default = reader.default_branch(str(ROOT), r.top) or "main"
    if gc.sub == "commit":
        if r.branch is None or allowed_branch(r.branch, default):
            return None
        return COMMIT_BRANCH.format(default=default, branch=r.branch)
    if gc.sub in ("merge", "pull"):
        if any(a in ("--abort", "--continue", "--quit") for a in gc.args) or r.branch is None:
            return None
        if allowed_branch(r.branch, default):
            return None
        return OWN_BRANCH.format(default=default, what=f"this git {gc.sub} runs on {r.branch}")
    forced, dry, repo_word, refspecs, flags = push_parts(gc.args, full=True)
    if dry:
        return None
    dest = destination(gc, repo_word)
    if dest is not None and outside_project(dest):
        return None
    if flags["all"]:
        return OWN_BRANCH.format(default=default, what="this push sends every branch")
    branches = pushed_branches(gc, r, refspecs, flags)
    if branches is None:
        return UNKNOWN_BRANCH.format(default=default)
    for name, deleted, _ in branches:
        if deleted and name != default:
            continue
        if deleted:
            return OWN_BRANCH.format(default=default, what=f"this push deletes {default}")
        if not allowed_branch(name, default):
            return OWN_BRANCH.format(default=default, what=f"this push goes to the branch {name}")
    return None


def asked_merge(gc, call_agent):
    """The question to put before a merge or pull of the base-update or setup branch, or None."""
    if call_agent or gc.sub not in ("merge", "pull") or gc.folder is None:
        return None
    r = reader.repo(gc.folder)
    if r is None or not reader.in_project(r):
        return None
    for a in gc.args:
        name = str(a)
        for branch in ASKED_BRANCHES:
            if name in (branch, f"origin/{branch}", f"refs/heads/{branch}") or name.endswith(f":{branch}"):
                return ASK_MERGE.format(sub=gc.sub, branch=branch, target=r.branch or "this folder")
    return None


# --- the merge check (item 11) --------------------------------------------------------------------

MERGE_VALUE = {"-m", "-F", "-s", "-X", "--message", "--file", "--strategy", "--strategy-option", "--into-name"}
MERGE_SHORT_VALUE = set("mFsX")
MERGE_HELD = {"--no-commit", "--squash", "--abort", "--continue", "--quit"}
NO_RUN = ("Refused: this git {sub} would bring onto {default} content that no passing run of the whole suite has "
          "tested, and the suite passes before every merge into {default} (the merge check of .claude/hooks/"
          "guard_git.py). The content's digest, the tracking files left out: {digest}. {found} {start}")
START_SECONDS = 15   # the runner's start returns once the run is detached; the hook's own limit is 30 seconds
RUN_STARTED = ("So the merge check has started that run itself, detached, in {folder}, whose files are exactly this "
               "content: {run}. Once it has passed, run this same git {sub} again, which then goes ahead. While it "
               "runs, its marker {marker} is there; python3 tools/suite_record.py --root {folder} prints its state, "
               "then its result. The run tests the last commit in a copy of its own, so a file written in that "
               "folder while it runs, a card's answer included, changes nothing it tests (the skill close, section "
               "4). If this git {sub} was a mistake, stop the run: kill {pid}.")
RUN_GOING = ("A run of the suite is already in progress in {folder} ({run}), so the merge check started none: one "
             "run at a time. Run this same git {sub} again once that run has ended: it goes ahead if a passing run "
             "tested this content; otherwise the merge check then starts a run on it, unless the last run there "
             "failed on it.")
NO_START = "The merge check started no run, since {why}. {then}"
THEN_AGAIN = "then run this git {sub} again: the merge check then starts the run there."
NO_RECORD = "No worktree of this repository holds a record of a passing run (.claude/state/suite_passed.json)."
OTHER_RECORDS = "The passing runs recorded tested other content: {runs}."
BROKEN_LIST = ("Refused: the list of the suite's commands cannot be read ({error}), so the hook cannot tell whether "
               "this git {sub} into {default} needs a passing run. Fix tools/suite.json, or empty its list to switch "
               "the suite's checks off.")
UNKNOWN_MERGE = ("Refused: the hook cannot tell what this git merge brings into {default} ({why}), so it cannot check "
                 "that a passing run of the suite tested it. Merge one branch per command, written in full.")


def resolve(folder, name):
    """The commit that `name` names in the folder's repository, or None when it names none."""
    code, out = reader.git(folder, "rev-parse", "--verify", "-q", name + "^{commit}")
    return out.strip() if code == 0 and out.strip() else None


def merge_parts(args):
    """(the commits a git merge names, as written, or None when a shell variable names one; True when it lands
    no commit now: --no-commit, --squash, and --abort, --continue and --quit, which end a merge already
    begun; True with --ff-only)."""
    named, held, ff_only, j = [], False, False, 0
    while j < len(args):
        a = args[j]
        j += 1
        if a == "--":
            named += args[j:]
            break
        if not a.startswith("-") or a == "-":
            named.append(a)
            continue
        name = a.split("=", 1)[0]
        held = held or name in MERGE_HELD
        ff_only = ff_only or name == "--ff-only"
        if a.startswith("--"):
            j += 1 if name in MERGE_VALUE and "=" not in a else 0
            continue
        for n, ch in enumerate(a[1:], start=1):
            if ch in MERGE_SHORT_VALUE:
                j += 1 if n == len(a) - 1 else 0
                break
            if ch == "S":
                break
    if any(w.dynamic for w in named):
        return None, held, ff_only
    return ["@{-1}" if w == "-" else str(w) for w in named], held, ff_only


def merge_landing(gc, r, default):
    """[(the commit or tree that would land on the default branch, what the branch holds now, the commit merged)]
    of a git merge; [] when it lands nothing now, or not on the default branch; a reason in words when it cannot
    be read."""
    if r.branch != default:
        return []
    named, held, ff_only = merge_parts(gc.args)
    if held:
        return []
    if named is None:
        return "a shell variable names the branch"
    if len(named) > 1:
        return f"it names {len(named)} branches, which git merges in one commit"
    source = resolve(gc.folder, named[0] if named else "@{upstream}")
    if source is None:
        return []   # git refuses the merge itself
    head = resolve(gc.folder, "HEAD")
    if head is None:
        return [(source, None, source)]   # the branch's first commit
    if reader.git_read(gc.folder, "merge-base", "--is-ancestor", source, head, ok=(0, 1))[0] == 0:
        return []   # merged already
    if reader.git_read(gc.folder, "merge-base", "--is-ancestor", head, source, ok=(0, 1))[0] == 0:
        return [(source, head, source)]   # a fast-forward
    if ff_only:
        return []   # git refuses it
    code, out = reader.git_read(gc.folder, "merge-tree", "--write-tree", "--no-messages", head, source, ok=(0, 1))
    return [] if code == 1 else [(out.split()[0], head, source)]   # 1: a conflict stops the merge


def push_landing(gc, r, default):
    """[(the commit that would land on the default branch, the remote's default branch as last fetched or
    None, the same commit)] of a git push; [] when it lands nothing there (a dry run, a push to a test
    repository outside the project, a deletion, or a push that item 5 reads)."""
    forced, dry, repo_word, refspecs, flags = push_parts(gc.args, full=True)
    if dry or flags["all"]:
        return []
    dest = destination(gc, repo_word)
    if dest is not None and outside_project(dest):
        return []
    branches = pushed_branches(gc, r, refspecs, flags)
    if not branches:
        return []   # none, or a shell variable, which item 5 refuses
    base = None
    if repo_word is None or not repo_word.dynamic:
        remote = push_remote(gc, r, repo_word)
        if reader.git(gc.folder, "config", "--get", f"remote.{remote}.url")[0] == 0:
            base = resolve(gc.folder, f"refs/remotes/{remote}/{default}")
    out = []
    for name, deleted, source in branches:
        commit = resolve(gc.folder, source) if name == default and not deleted and source else None
        if commit is not None:
            out.append((commit, base, commit))
    return out


def check_suite(gc, skips):
    """Item 11, the merge check: the refusal of the main session's merge into the default branch, or push of
    it, whose content no passing run of the suite tested; None when it goes ahead. Where it cannot run
    (tools/suite_record.py missing beside a list), a sentence goes into `skips`."""
    if gc.sub not in ("merge", "push") or gc.folder is None:
        return None
    r = reader.repo(gc.folder)
    if r is None or not reader.in_project(r):
        return None
    if not (ROOT / "tools" / "suite_record.py").is_file():
        if (ROOT / "tools" / "suite.json").is_file():
            skips.append("the merge check did not run: tools/suite_record.py is missing")
        return None
    record = tool("suite_record")
    try:
        listed, broken = record.commands(ROOT), None
    except ValueError as error:
        listed, broken = None, error
    if listed == []:
        return None   # the suite's checks are off
    default = reader.default_branch(str(ROOT), r.top) or "main"
    landing = merge_landing(gc, r, default) if gc.sub == "merge" else push_landing(gc, r, default)
    if not landing:
        return None
    if broken is not None:
        return BROKEN_LIST.format(error=broken, sub=gc.sub, default=default)
    if isinstance(landing, str):
        return UNKNOWN_MERGE.format(default=default, why=landing)
    runs = None
    for commit, base, source in landing:
        digest = record.commit_digest(r.top, commit)
        if digest is None:
            raise reader.GitUnavailable(f"the digest of {commit} could not be taken in {r.top}")
        if base is not None and record.commit_digest(r.top, base) == digest:
            continue   # nothing new lands, e.g., a push of the tracking files alone
        runs = record.records(r.top) if runs is None else runs
        if runs is None:
            raise reader.GitUnavailable(f"git worktree list failed in {r.top}")
        if any(found.get("digest") == digest for _, found in runs):
            continue
        listed_runs = "; ".join(f"{found.get('digest', 'no digest')} ({found.get('time', 'no time')}), in {folder}"
                                for folder, found in runs)
        found = OTHER_RECORDS.format(runs=listed_runs) if runs else NO_RECORD
        return NO_RUN.format(sub=gc.sub, default=default, digest=digest, found=found,
                             start=start_run(r, record, source, digest, gc.sub, default))
    return None


def start_run(r, record, source, digest, sub, default):
    """The merge check's start of the run it waits for (item 11), in words for its refusal. The run starts in a
    worktree of the repository that has the commit `source` checked out and whose content has the digest
    `digest`, unless a run is in progress in any worktree; launch() starts it there. `record` is
    tools/suite_record.py."""
    folders = record.worktrees(r.top)
    if folders is None:
        return NO_START.format(why="git could not list the worktrees of this repository",
                               then=f"Run this git {sub} again once git answers.")
    for folder, found, live in record.markers(r.top):
        if live is not False:
            return RUN_GOING.format(folder=folder, run=record.described(found), sub=sub)
    held = [pathlib.Path(f) for f in folders if resolve(str(f), "HEAD") == source]
    if not held:
        return NO_START.format(why=f"no worktree of this repository has the commit to land, {source[:12]}, checked "
                               "out, so no folder holds exactly this content",
                               then="Check out the branch to land in a worktree of its own (git worktree add <folder> "
                               "<branch>), " + THEN_AGAIN.format(sub=sub))
    sums = {}
    for folder in held:
        sums[folder] = record.content_digest(folder)
        if sums[folder] == digest:
            return launch(folder, record, digest, sub)
    folder = held[0]
    if sums[folder] is None:
        return NO_START.format(why=f"git could not take the digest of the content of {folder}",
                               then=f"Run this git {sub} again once git answers.")
    if sums[folder] != record.commit_digest(folder, "HEAD"):
        return NO_START.format(why=f"{folder}, which has the commit to land checked out, also holds changes not yet "
                               "committed, so a run there would test other content",
                               then="Commit them, or remove the ones that are not part of the work, "
                               + THEN_AGAIN.format(sub=sub))
    return NO_START.format(why=f"{default} holds commits that the branch in {folder} lacks and that change more than "
                           "the tracking files, so no folder holds the content of this merge",
                           then=f"Merge {default} into that branch in {folder} (git merge {default}), "
                           + THEN_AGAIN.format(sub=sub))


def launch(folder, record, digest, sub):
    """Starts the run in `folder` with its own runner, tools/run_suite.py --background, which returns once the run
    is detached; the refusal's words on it. No run starts when the last run there failed on this same content."""
    last = record.last_run(folder) or {}
    if last.get("digest") == digest and last.get("result") == "failed":
        return NO_START.format(why=f"the last run in {folder} tested this same content and failed (started "
                               f"{last.get('start', '?')}; its record {record.state_file(folder, record.LAST_RUN)})",
                               then=f"Fix each failure, commit, then run this git {sub} again: the merge check then "
                               "starts a run on the new content. To run the suite on this same content once more "
                               "(e.g., after a failure that did not come from the content), start it there by hand: "
                               "python3 tools/run_suite.py.")
    runner = pathlib.Path(folder) / "tools" / "run_suite.py"
    if not runner.is_file():
        return NO_START.format(why=f"{folder} has no runner, tools/run_suite.py, so no run can be recorded there",
                               then="Restore it, " + THEN_AGAIN.format(sub=sub))
    try:
        done = subprocess.run([sys.executable, str(runner), "--background"], cwd=str(folder), capture_output=True,
                              text=True, timeout=START_SECONDS, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return NO_START.format(why=f"the runner, started in {folder}, did not answer within {START_SECONDS} seconds",
                               then=f"python3 tools/suite_record.py --root {folder} says whether a run is in progress; "
                               f"run this git {sub} again once it has passed.")
    except OSError as error:
        return NO_START.format(why=f"the runner could not start in {folder} ({type(error).__name__}: {error})",
                               then="Start it there by hand: python3 tools/run_suite.py.")
    if done.returncode == 3:
        return RUN_GOING.format(folder=folder, run=record.described(record.marker(folder) or {}), sub=sub)
    if done.returncode != 0:
        said = [line for line in (done.stdout + done.stderr).splitlines() if line.strip()]
        return NO_START.format(why=f"the runner, started in {folder}, did not start the run (exit {done.returncode}: "
                               f"{said[-1] if said else 'no output'})", then=f"Fix what it says, then run this git "
                               f"{sub} again.")
    found = record.marker(folder) or record.last_run(folder) or {}   # a quick run may have ended already
    return RUN_STARTED.format(folder=folder, run=record.described(found), sub=sub, pid=found.get("pid", "?"),
                              marker=record.state_file(folder, record.MARKER))


# --- sweeps and hidden results (items 6 and 7) ---------------------------------------------------

def sweep_form(gc, folder):
    """The sweep a git add or commit makes, in words, or None."""
    specs = []
    if gc.sub in ("add", "stage"):
        every = update = after = False
        for a in gc.args:
            if after or not a.startswith("-") or a == "-":
                specs.append(a)
            elif a == "--":
                after = True
            elif a.startswith("--"):
                name = a.split("=", 1)[0]
                every |= name in ("--all", "--no-ignore-removal")
                update |= name == "--update"
            else:
                every |= "A" in a
                update |= "u" in a
        if every:
            return "git add -A"
        if update and not specs:
            return "git add -u"
    elif gc.sub == "commit":
        parts = commit_parts(gc.args)
        if parts["all"]:
            return "git commit -a"
        specs = [reader.make_word(p) for p in parts["paths"] or []]
    else:
        return None
    for spec in specs:
        if getattr(spec, "dynamic", False):
            continue
        text = str(spec)
        if text.startswith(":") or any(c in text for c in "*?["):
            return f"git {gc.sub} {text}"
        if os.path.isdir(os.path.join(folder, text)):
            return f"git {gc.sub} {text}" + (" (the whole folder)" if text not in (".", "./") else "")
    return None


def check_sweep(gc, call_agent):
    if call_agent or gc.sub not in ("add", "stage", "commit") or gc.folder is None:
        return None
    r = reader.repo(gc.folder)
    if r is None or not reader.in_project(r):
        return None
    form = sweep_form(gc, gc.folder)
    return SWEEP.format(form=form) if form else None


def hiding(call, background=False):
    """How a command's result is hidden from its own exit status, in words, or None. `background` is the
    Bash call's own "run_in_background"."""
    c = call
    while c is not None:
        if c.captured:
            return "a command substitution, $( ) or backticks"
        if c.ending in ("|", "|&"):
            return "a pipe"
        if c.ending == "&":
            return "running it in the background (&)"
        if c.later:
            return "another command on the same line after it"
        c = c.parent
    return "running the Bash call in the background (run_in_background)" if background else None


def check_hidden(gc, call, call_agent, background=False):
    if call_agent or gc.sub not in ("push", "merge", "pull", "commit") or gc.folder is None:
        return None
    if (gc.sub == "commit" and commit_parts(gc.args)["dry_run"]) or (gc.sub == "push" and push_parts(gc.args)[1]):
        return None
    r = reader.repo(gc.folder)
    if r is None or not reader.in_project(r):
        return None
    how = hiding(call, background)
    return HIDDEN.format(sub=gc.sub, how=how) if how else None


def check_folder(gc, call_agent):
    """The refusal of a push, merge, pull or add of the main session whose folder the hook cannot read: items 5
    to 7 need its repository and branch. A commit's is check_commit()'s; an agent's, check_agent()'s."""
    if call_agent or gc.folder is not None or gc.sub not in ("push", "merge", "pull", "add", "stage"):
        return None
    return UNKNOWN_FOLDER.format(sub=gc.sub)


# --- an agent's change of the shared folder (item 8) -------------------------------------------

def shared_change(gc):
    """The form of git that changes the shared working folder, or None."""
    args = [str(a) for a in gc.args]
    if gc.sub == "stash":
        return None if args and args[0] in ("list", "show") else "stash" + (f" {args[0]}" if args else "")
    if gc.sub == "restore":
        return "restore"
    if gc.sub == "reset":
        return "reset --hard" if "--hard" in args else None
    if gc.sub == "clean":
        dry = any(a == "--dry-run" or (a.startswith("-") and not a.startswith("--") and "n" in a) for a in args)
        return None if dry else "clean"
    if gc.sub == "checkout":
        words, j = [], 0
        while j < len(args):
            a = args[j]
            if a == "--" or a in ("-p", "--patch") or a.startswith("--pathspec-from-file"):
                return "checkout of paths"
            if a in ("-b", "-B", "--orphan"):
                return None
            if not a.startswith("-"):
                words.append(a)
            j += 1
        if "." in words or len(words) > 1:
            return "checkout of paths"
        if len(words) == 1 and gc.folder and reader.git(gc.folder, "rev-parse", "-q", "--verify",
                                                         words[0] + "^{commit}")[0] != 0:
            return "checkout of paths"
    return None


def check_shared(gc, call_agent):
    if not call_agent or gc.sub not in ("stash", "restore", "reset", "clean", "checkout"):
        return None
    form = shared_change(gc)
    if form is None:
        return None
    if gc.folder is None:
        return UNKNOWN_FOLDER.format(sub=gc.sub)
    return AGENT_SHARED.format(form=form) if reader.in_project(reader.repo(gc.folder)) else None


# --- the rules file shown before the commit (item 10) ------------------------------------------

RULES_UNSHOWN = ("Refused: this commit changes the rules file ({files}), and your text in this session does not yet "
                 "show the owner each changed entry before and after (records/RULES.md, section 7, item 5; the "
                 "owner's ruling: the git guard refuses such a commit until then). Not yet in your text: {lines}. "
                 "Show the owner, in a message of yours, each changed entry as it was and as it will be, each line "
                 "whole (git diff --cached -- {first} gives them; a change of spaces alone or of the version number "
                 "need not be shown), then run the commit again. The hook reads the transcript file, which may lag "
                 "your latest text: if you showed the lines in this turn, commit in the next turn.")
RULES_UNREAD = ("Refused: this commit changes the rules file ({files}), and the hook cannot read this session's "
                "transcript ({why}), so it cannot see that your text showed the owner each changed entry before and "
                "after (records/RULES.md, section 7, item 5). Show them the change in a message, and ask them to make "
                "this commit or to say how to go on.")


def squeezed(text):
    """The text with each run of white space made one space, and no space at either end."""
    return " ".join(text.split())


def rules_base(r, amend):
    """The commit the change is read against: HEAD, or its parent with --amend; None before the first commit,
    or when HEAD has no parent at an --amend (every file is then new). Raises GitUnavailable when git fails."""
    base = "HEAD^" if amend else "HEAD"
    code, _ = reader.git_read(r.top, "rev-parse", "-q", "--verify", f"{base}^" + "{commit}", ok=(0, 1))
    return base if code == 0 else None


def changed_lines(r, rel, from_tree, base):
    """[(sign, line)] of the rules file's change at this commit, "-" removed and "+" added: the working tree's copy
    when the commit takes it from there, else the staged one; [] when the file is new; None when git fails."""
    if not names(r.top, "ls-tree", "-z", "--name-only", base, "--", rel):
        return []   # no copy before: a new rules file is not a change to show
    args = ["diff", "--no-color", "--no-ext-diff", "-U0", "--no-renames"] + ([] if from_tree else ["--cached"])
    code, out = reader.git(r.top, *args, base, "--", rel)
    if code != 0:
        return None
    pairs, in_hunk = [], False
    for line in out.splitlines():
        if line.startswith("@@"):
            in_hunk = True
        elif in_hunk and line[:1] in ("-", "+"):
            pairs.append((line[0], line[1:]))
    return pairs


def to_show(pairs):
    """The lines the owner must be shown: each removed and each added line, but the blank and short ones, and a
    removed line that comes back as an added one with only its spaces or its version number changed."""
    key = lambda line: VERSION_IN_LINE.sub("(version N)", squeezed(line))
    removed = [key(line) for sign, line in pairs if sign == "-"]
    added = [key(line) for sign, line in pairs if sign == "+"]
    out = []
    for sign, line in pairs:
        if len(squeezed(JINJA.sub("", line))) < SHORT_LINE:
            continue   # a blank or short line, or one of Jinja tags alone, is no entry's text
        other = added if sign == "-" else removed
        if key(line) in other:
            other.remove(key(line))   # each line of the other side pairs once
            continue
        out.append((sign, squeezed(line)))
    return out


def coordinator_text(data):
    """The text of the main session's replies in the transcript, joined; raises OSError or ValueError with the
    reason when it cannot be read."""
    path = data.get("transcript_path")
    if not isinstance(path, str) or not path:
        raise ValueError("the hook's input names no transcript_path")
    if not (ROOT / "tools" / "transcript.py").is_file():
        raise ValueError("tools/transcript.py, its reader, is missing")
    texts = []
    for row in tool("transcript").read_rows(path):
        msg = row.get("message")
        if row.get("type") != "assistant" or row.get("isSidechain") or not isinstance(msg, dict):
            continue
        for block in msg.get("content") if isinstance(msg.get("content"), list) else ():
            if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str):
                texts.append(block["text"])
    return "\n".join(texts)


def shown_in(line, text, patterns):
    """True when the squeezed text holds the line: whole; or, for a line of the template, its words between
    Jinja expressions, in order; or, for a line of the rendered file, a shown line of the template matches it."""
    if line in text:
        return True
    pieces = [squeezed(p) for p in JINJA.split(line) if squeezed(p)]
    if len(pieces) > 1 or (pieces and pieces[0] != line):
        at = 0
        for piece in pieces:
            at = text.find(piece, at)
            if at < 0:
                break
            at += len(piece)
        else:
            return True
    return any(p.search(line) for p in patterns)


def template_patterns(text):
    """A pattern for each line of the shown text that holds a Jinja expression: its words in order, an
    expression standing for any words; for a line with a condition, a second one without the condition's
    text, which a render drops when its option is off."""
    out = []
    for line in text.splitlines():
        if JINJA.search(line):
            for form in dict.fromkeys((line, IF_SPAN.sub("", line))):   # with the conditional text, and without
                parts = [re.escape(squeezed(p)) for p in JINJA.split(squeezed(form))]
                if sum(len(p) for p in parts) >= SHORT_LINE:
                    out.append(re.compile(r"\s*.*?\s*".join(parts)))
    return out


def check_rules(gc, pending, data):
    """Item 10: the refusal of a commit that changes the rules file before each changed entry was shown."""
    if gc.sub != "commit" or gc.folder is None:
        return None
    parts = commit_parts(gc.args)
    if parts["dry_run"]:
        return None
    r = reader.repo(gc.folder)
    if r is None or not reader.in_project(r):
        return None
    base = rules_base(r, parts["amend"])
    if base is None:
        return None
    differ = set()
    for staged_only in (["--cached"], []):
        got = listed(r.top, "diff", *staged_only, "--name-only", "--no-renames", "-z", base, "--", *RULES_FILES)
        differ = None if got is None or differ is None else differ | set(got)
    if differ == set():
        return None   # the rules file is as it was, staged and in the working tree
    staged = pending.get(r.top, set())
    files = committed(gc, r, parts, staged)
    if files is None:
        return UNKNOWN_PATHS
    rules = [f for f in RULES_FILES if f in files and (differ is None or f in differ)]
    if not rules:
        return None
    named = set(names(gc.folder, "ls-files", "--full-name", "-z", "--", *parts["paths"])) if parts["paths"] else set()
    needed = []
    for rel in rules:
        from_tree = parts["all"] or rel in staged or rel in named
        pairs = changed_lines(r, rel, from_tree, base)
        if pairs is None:
            return RULES_UNREAD.format(files=", ".join(rules), why=f"git cannot read the change of {rel}")
        needed += to_show(pairs)
    if not needed:
        return None
    try:
        raw = coordinator_text(data)
    except (OSError, ValueError) as e:
        return RULES_UNREAD.format(files=", ".join(rules), why=str(e) or type(e).__name__)
    unquoted = QUOTE_MARK.sub("", raw)   # a line wrapped inside a quotation is still the line
    text, patterns = squeezed(raw) + "\n" + squeezed(unquoted), template_patterns(unquoted)
    missing = [(sign, line) for sign, line in needed if not shown_in(line, text, patterns)]
    if not missing:
        return None
    lines = "; ".join(f"{'before' if sign == '-' else 'after'}: \"{line[:120]}\"" for sign, line in missing[:SHOWN])
    if len(missing) > SHOWN:
        lines += f"; and {len(missing) - SHOWN} more"
    return RULES_UNSHOWN.format(files=", ".join(rules), lines=lines, first=rules[0])


# --- the record-first guard (item 9) -----------------------------------------------------------

def check_record(gc, call_agent, session, skips):
    """Item 9: the refusal of the main session's first commit before its record exists. Where the check
    cannot run, with full tracking (no tools/start.py, or no start marker for this session), a sentence
    goes into `skips`."""
    if call_agent or gc.sub != "commit" or gc.folder is None or commit_parts(gc.args)["dry_run"]:
        return None
    r = reader.repo(gc.folder)
    if r is None or not reader.in_project(r):
        return None
    valid = isinstance(session, str) and SESSION_ID.fullmatch(session)   # Claude Code's input always has one
    if not (ROOT / "tools" / "start.py").is_file():
        if valid and tracking_full():
            skips.append("the record-first check did not run: tools/start.py is missing")
        return None
    start = tool("start")
    reason = start.record_missing(session, ROOT)
    if reason is None and valid and start.tracking_full(ROOT) and start.read_marker(ROOT, session) is None:
        skips.append("the record-first check did not run: this session has no start marker, so tools/start.py "
                     "did not run in it, or its marker cannot be read")
    return reason


def tool(name):
    """A tool of this project's tools/ folder, loaded by its path."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"_tool_{name}", ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT / "tools"))
    spec.loader.exec_module(module)
    return module


def load_reader():
    """guard_bash.py beside this file, loaded once, inside the guard's try: a fault in it gets the repair message."""
    global reader
    if reader is None:
        import guard_bash as reader
    return reader


def verdict(data):
    """(the reason to refuse the call or None, the question to ask the owner or None, [(act, folder, its reason
    or None)] for the hooks' log, [what the hook could not check]). Every Bash command is read: a program's
    name may be written in a form the reader reads and a look at the raw text misses, e.g., with quotes
    inside it. A fault of its own raises; main()'s caller refuses the call."""
    if data.get("tool_name") != "Bash":
        return None, None, [], []
    ti = data.get("tool_input")
    command = ti.get("command") if isinstance(ti, dict) else None
    if not isinstance(command, str):
        raise ValueError("the Bash call's input holds no command text")
    load_reader()
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else None
    agent = data.get("agent_id")
    background = ti.get("run_in_background") is True
    try:
        found = reader.calls(command, cwd)
    except reader.Unparsable as e:   # the shell runs the lines before a broken one: refused, not passed
        reason = UNPARSABLE.format(error=e)
        return reason, None, [(None, None, reason)], []
    reasons, pending, asked, skips = [], {}, None, []
    acts = {(None, None): None}   # the input's own act, for an earlier refusal of a command it could not parse
    session = data.get("session_id")
    for call in found:
        gc = git_call(call)
        if gc is None:
            continue
        if gc.sub in STAGING and not agent:
            note_staging(gc, pending)
        checks = [check_force(gc), check_agent(gc, agent), check_folder(gc, agent), check_branches(gc, agent),
                  check_sweep(gc, agent), check_hidden(gc, call, agent, background), check_shared(gc, agent)]
        checks += [] if agent else check_commit(gc, pending) + [check_record(gc, agent, session, skips),
                                                                check_rules(gc, pending, data), check_suite(gc, skips)]
        own = [reason for reason in checks if reason]
        for reason in own:
            if reason not in reasons:
                reasons.append(reason)
        r = reader.repo(gc.folder) if gc.folder else None
        key = (f"Bash git {gc.sub}", r.top if r else gc.folder)
        acts[key] = acts.get(key) or (own[0] if own else None)   # an act refused once in the command is refused
        asked = asked or asked_merge(gc, agent)
    return (" ".join(reasons) or None), asked, [(a, f, why) for (a, f), why in acts.items()], skips


NO_GIT = ("Refused by the git guard, .claude/hooks/guard_git.py: git gave it no answer it can use ({error}), so it "
          "cannot check this call; a failed read is not read as \"nothing found\". Run the call again once git "
          "answers; if git is missing or keeps failing, tell the owner.")


def main():
    data = json.load(sys.stdin)
    if not isinstance(data, dict) or not isinstance(data.get("tool_name"), str):
        raise ValueError("the hook's input is not a JSON object with a tool_name")
    try:
        reason, asked, acts, skips = verdict(data)
    except Exception as error:   # git without an answer: refused, and logged as a fault of the hook
        if reader is None or not isinstance(error, reader.GitUnavailable):
            raise
        print(NO_GIT.format(error=error), file=sys.stderr)
        return tool("hook_log").fault("guard_git", data, error, ROOT, default=2)
    log(data, acts)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    for why in skips:
        try:
            skipped = tool("hook_log").skipped
        except Exception as error:   # the log's own fault does not refuse the call
            print(f"guard_git: skipped its check: {why}. The hooks' log could not be written "
                  f"({type(error).__name__}: {error}).", file=sys.stderr)
            continue
        skipped("guard_git", data, why, ROOT)
    if asked:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                                 "permissionDecisionReason": asked}}))
    return 0


def log(data, acts):
    """Write each act's refusal, or its pass after a refusal, to the hooks' log (tools/hook_log.py), with the
    folder it acts in. An input without a session id is not logged. A log that cannot be loaded or written is
    said on stderr; the answer stays as it is."""
    session = data.get("session_id")
    if not isinstance(session, str) or not session:
        return
    try:
        record = tool("hook_log").record
    except Exception as error:
        print(f"The hooks' log could not be written ({type(error).__name__}: {error}).", file=sys.stderr)
        return
    for act, folder, reason in acts:
        if record("guard_git", data, reason, ROOT, act=act, repo=folder) is not None:
            return   # the failed write is said once


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        code = main()
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        print(FAULT.format(error=f"{type(error).__name__}: {error}"), file=sys.stderr)
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("guard_git", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"guard_git: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
