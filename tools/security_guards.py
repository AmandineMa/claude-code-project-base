#!/usr/bin/env python3
"""Guards on the project's riskiest settings: pre-approved permissions and hooks.

Run from anywhere: python3 tools/security_guards.py

These guards make a dangerous change loud, not impossible: a change that needs a new
permission, hook or ignore negation must add it to an allowlist in the same commit, so
the widening is explicit and reviewable.

Two allowlists are read:
- the base's own, in this file (ALLOWED_PERMISSIONS, ALLOWED_HOOKS,
  ALLOWED_IGNORE_NEGATIONS). A later "copier update" may change them: do not edit them;
- the project's own, tools/security_allow.json (PROJECT_ALLOW), written once by the base
  and then left to the project, so that an update has nothing to merge there. It holds
  three lists, "permissions", "hooks" and "ignore_negations"; each entry is an object
  {"entry": ..., "reason": ...}, the entry written exactly as the settings or .gitignore
  hold it (a hook as "<Event>:<command>"), and the reason saying what it runs, reads and
  writes. A missing file adds nothing. A file that is not valid JSON, a list that is not a
  list, or an entry without both a text entry and a reason is a failure: a guard fails
  closed.

Checks:
1. .claude/settings.json: every permissions.allow entry is in ALLOWED_PERMISSIONS.
   This catches widening such as Bash(*) or Bash(curl:*), which would run commands
   without a prompt.
2. .claude/settings.json: every hook command is in ALLOWED_HOOKS, as "<Event>:<command>".
   A hook runs by itself when its event fires, with no prompt and no model decision in
   between, so it is more dangerous than a pre-approved permission: opening a cloned
   repository is enough to run it.
3. .gitignore: the rules in REQUIRED_IGNORE_RULES are all present, and no negation
   (!pattern) outside ALLOWED_IGNORE_NEGATIONS re-includes what they exclude.
Each check also accepts the entries of the project's own list.

Standard library only. Exit 0 on success, 1 with a list of failures otherwise.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
errors: list[str] = []

# The exact permission entries the base ships: its own tool scripts only. The project
# adds its own in tools/security_allow.json, never here.
ALLOWED_PERMISSIONS = {
    "Bash(python3 tools/backlog.py:*)",
    # Reads one plan, the agent types and the briefs' presence; writes nothing.
    "Bash(python3 tools/check_plan.py:*)",
    # Reads .claude/agents/*.md and the agent types CLAUDE.md lists; writes nothing.
    "Bash(python3 tools/check_agent_types.py:*)",
    # Reads one marker file in .claude/state/, and runs Claude Code with --version (the running one,
    # /proc/$CLAUDE_PID/exe, else claude on the PATH); writes nothing.
    "Bash(python3 tools/check_hooks.py:*)",
    # Runs git status and git rev-parse, hashes the changed files; writes only the snapshot file it is given.
    "Bash(python3 tools/check_only_report_changed.py:*)",
    # Reads the session's transcripts and prints the earlier agents of a brief; writes nothing.
    "Bash(python3 tools/check_relaunch.py:*)",
    # Reads the project's files and tools/closeout.json, runs the project's own checks and git; may write a copy
    # of the default branch (git archive) to a temporary folder outside the project, removed after the run;
    # writes nothing in the project.
    "Bash(python3 tools/closeout.py:*)",
    # Reads Markdown files and the allow list beside it; writes nothing.
    "Bash(python3 tools/check_style.py:*)",
    # Reads one file or standard input and prints the internal codes it finds; writes nothing.
    "Bash(python3 tools/detect_codes.py:*)",
    # Reads the files under work/; writes only the table between its two marker lines in work/README.md.
    "Bash(python3 tools/doc_index.py:*)",
    # Reads the session's transcripts; writes one report, only as work/<task>/reports/<TYPE>_<name>.md,
    # never over a file it did not write; makes no network call.
    "Bash(python3 tools/file_report.py:*)",
    "Bash(python3 tools/lint_skills.py:*)",
    # Reads the job records and the files named; writes one list, never inside .claude/ and never
    # over a file it did not write itself; makes no network call.
    "Bash(python3 tools/list_owner_remarks.py:*)",
    # Reads the repository; writes the delivery's zip files, parts and READMEs only into the folder it is given; makes no network call.
    "Bash(python3 tools/make_delivery.py:*)",
    # Reads the session's transcript and the project's settings; writes nothing.
    "Bash(python3 tools/measure_context.py:*)",
    "Bash(python3 tools/security_guards.py:*)",
    # Reads one robots.txt file over the network; writes nothing.
    "Bash(python3 tools/robots_check.py:*)",
    # Runs git fetch, git merge --ff-only of the default branch and git ls-remote of the base, and the
    # start checks; writes the session's record and one file in .claude/state/.
    "Bash(python3 tools/start.py:*)",
    # Reads the hooks' log in .claude/state/; writes nothing.
    "Bash(python3 tools/hook_log.py:*)",
    # Runs git to take the digest of the content (git write-tree stores the tree's objects) and reads the
    # record of the last passing run in .claude/state/; writes nothing else.
    "Bash(python3 tools/suite_record.py:*)",
    # Writes the other tracking mode's files from the current ones, and records/TRACKING_ARCHIVE.md;
    # refuses to overwrite a file; makes no network call.
    "Bash(python3 tools/switch_tracking.py:*)",
}

# The hook commands the base ships, as "<Event>:<command>"; the project adds its own in
# tools/security_allow.json. Each runs a script of
# this repository that reads its JSON input, the transcript or the repository. None makes a
# network call, except three: guard_bash.py and after_fetch.py, through tools/robots_check.py,
# and session_start.py, through tools/start.py (git fetch and git ls-remote of the base).
# Most write nothing, or only in .claude/state/ (gitignored): the session's markers and
# records, and the hooks' log (tools/hook_log.py). The writes outside it are named on each
# entry: session_start.py fast-forwards the default branch and starts the session's record;
# after_agent.py and after_card.py add entries to a job record, and agent_return.py, outside auto
# mode, a note on a report that fails its checks; after_agent.py adds a line to the session's
# record; after_card.py records a plan's approval; after_bash.py rebuilds the index of current
# documents; agent_return.py, at a finished return on a wip/ branch, commits the agent's changed
# files.
# session_start.py also runs tools/check_agent_types.py; agent_return.py runs tools/check_style.py
# and tools/closeout.py --file-checks on a report, and the git guard before its commit;
# guard_checker_writes.py, guard_skill.py and after_write.py (through tools/changed_files.py),
# check_relaunch_hook.py and stop_guard.py run git to read the repository.
ALLOWED_HOOKS = {
    'SessionStart:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 1; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/session_start.py"',
    'SessionStart:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 1; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/context_watch.py"',
    'UserPromptSubmit:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 1; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/context_watch.py"',
    # Reads the owner's message, GLOSSARY.md and the job record this session wrote last; runs
    # tools/check_plan.py --plain on its plan; writes only in .claude/state/.
    'UserPromptSubmit:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 1; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/owner_message.py"',
    # Reads the skill a typed command opens; writes only in .claude/state/.
    'UserPromptExpansion:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 1; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/guard_skill.py"',
    'PreToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/check_plan_hook.py"',
    # Reads the AskUserQuestion tool's input; loads .claude/hooks/stop_guard.py's code check and
    # tools/lean_check.py; refuses a question that holds an internal code or a lean without its reason.
    'PreToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/check_question_hook.py"',
    # Reads the Agent tool's input, CLAUDE.md's map and tools/check_agent_types.py; refuses a launch that
    # sets a model, or names neither a project agent type nor one of Claude Code's two read-only agents.
    'PreToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/guard_launch.py"',
    'PreToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/check_relaunch_hook.py"',
    # Reads the input of the tool that opens a fresh session (mcp__<server>__create_session), this session's
    # effort level, from the hook input or, where it has none, from the session's transcript, and its model,
    # from the transcript (tools/transcript.py), and the record of tools/next_session.py; refuses a call that
    # sets no effort, or a model or level other than those the owner named, else this session's; writes only the
    # hooks' log.
    'PreToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/guard_session_effort.py"',
    'PreToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/guard_checker_writes.py"',
    # Reads the file tools' path; refuses a hand edit of .copier-answers.yml and of the to-do table.
    'PreToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/guard_files.py"',
    # Reads the Bash command and the commit message file it names, and runs git to read each commit's
    # repository; refuses a commit whose message holds a "Claude-Session:" line, or whose message it
    # cannot read.
    'PreToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/guard_commit_message.py"',
    # Reads the Bash command; runs git in the folder it names to read the branch, the staged and changed
    # files and the remotes; reads .copier-answers.yml, and, at a commit that changes the rules file, the
    # session's transcript (tools/transcript.py). Refuses a forced push, an agent's commit or push, tracking
    # files committed off the default branch or with other files, a commit on wip/base-update that leaves
    # conflict markers or .rej files, and a merge into the default branch, or a push of it, whose content no
    # passing run of the suite tested: it reads tools/suite.json and each worktree's record of a passing run,
    # and takes the content's digest. Writes nothing but the tree objects git write-tree stores.
    'PreToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/guard_git.py"',
    # Reads the Bash command, .copier-answers.yml and the branch and HEAD of the folder a copier update runs in,
    # and the list of the suite's commands, tools/suite.json (tools/suite_record.py).
    # Before a curl or wget with a browser's User-Agent it runs tools/robots_check.py, which fetches that site's
    # robots.txt over the network. Refuses copier update on the default branch, a change of tracking whose new
    # files are not committed, a fetch robots.txt does not allow, and a run of the whole suite by hand in the
    # project's repository; asks the owner before copier update or recopy with --trust.
    # Writes nothing.
    'PreToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/guard_bash.py"',
    # Reads the tool's input and the session's record of skills opened, rebuilt from the session's transcript
    # when it is missing; refuses once the first act of a kind before its skill is opened; before a Bash
    # command it lets go, runs git to record the repository's state (tools/changed_files.py); writes only in
    # .claude/state/.
    'PreToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/guard_skill.py"',
    # Reads an agent's launch message, its brief and the saved plan; refuses a reader agent's Read of a
    # file its brief does not give; writes only the hooks' log.
    'PreToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/guard_read.py"',
    # The same hook when an agent hands back its report: reads the agent's transcript, its launch message and
    # its reports; runs tools/check_style.py and tools/closeout.py --file-checks on each report; denies the
    # hand-back once when one fails; writes only in .claude/state/ (the mark of its denial).
    'PreToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 1; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/agent_return.py"',
    'PostToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/answer_not_option.py"',
    # A WebFetch's result, as on PostToolUseFailure: a refused page comes as a normal result.
    'PostToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/after_fetch.py"',
    # Reads the card's questions and answers; adds them to the job record; with a plan's fingerprint and
    # its approval, records the approval through tools/check_plan.py.
    'PostToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/after_card.py"',
    # Reads the Agent tool's input and response and the brief; adds the launch to the job record, or a
    # read-only agent's launch to the session's record.
    'PostToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/after_agent.py"',
    # Reads the file written, or after a Bash command the files it wrote (git's status, through
    # tools/changed_files.py), and runs git to read the last commit; runs the gate's file checks
    # (tools/closeout.py); writes only in .claude/state/.
    'PostToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/after_write.py"',
    # Reads the Bash command and its output and runs git to read the commit, the merge or the push;
    # after a merge into the default branch, runs tools/doc_index.py, which rewrites the index of
    # current documents; writes otherwise only in .claude/state/.
    'PostToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/after_bash.py"',
    # Reads the file sent and, for an archive, the names it holds; writes only in .claude/state/.
    'PostToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/after_send.py"',
    # Records the skill a Skill call or a Read of a SKILL.md opened; after a Bash command, runs git to read the
    # files it wrote (tools/changed_files.py) and, once per kind of act, names the skill to open for a file
    # written before its skill was opened (the file stays written); writes only in .claude/state/.
    'PostToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/guard_skill.py"',
    'PostToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/web_search_notice.py"',
    'PostToolUse:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/guard_checker_writes.py"',
    'PostToolUseFailure:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/guard_checker_writes.py"',
    # After a refused WebFetch, runs tools/robots_check.py, which fetches that site's robots.txt over the
    # network; writes nothing.
    'PostToolUseFailure:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 2; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/after_fetch.py"',
    'Stop:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 1; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/stop_guard.py"',
    # Reads the agent's transcript, launch message and reports; outside auto mode, runs tools/check_style.py
    # and tools/closeout.py --file-checks on each report, and adds a note to the job record when one fails;
    # queues a note for the coordinator in .claude/state/. At a finished return on a wip/ branch, runs the
    # git guard on the commit, then git add and git commit --only of the agent's changed files, by name.
    'SubagentStop:run() { [ -f "$1" ] && exec python3 "$1"; echo "Hook file missing, not run: $1" >&2; exit 1; }; run "$CLAUDE_PROJECT_DIR/.claude/hooks/agent_return.py"',
}

# Ignore rules that must never disappear from .gitignore.
REQUIRED_IGNORE_RULES = [
    # Machine-local Claude Code settings and ad-hoc permission approvals.
    ".claude/settings.local.json",
    # Per-session state: the hooks-on markers and the checkers' snapshots.
    ".claude/state/",
]

# Negation (re-include) rules the base ships; the project adds its own in
# tools/security_allow.json. .gitignore is
# order-sensitive: a later !pattern re-includes a path an earlier rule excluded.
ALLOWED_IGNORE_NEGATIONS: set[str] = set()

# The project's own allowlists (see the docstring).
PROJECT_ALLOW = ROOT / "tools" / "security_allow.json"
PROJECT_LISTS = ("permissions", "hooks", "ignore_negations")


def project_allow() -> dict[str, set[str]]:
    """The project's own entries, by list; a fault of the file is recorded as a failure."""
    found: dict[str, set[str]] = {name: set() for name in PROJECT_LISTS}
    if not PROJECT_ALLOW.exists():
        return found
    where = "tools/security_allow.json"
    try:
        data = json.loads(PROJECT_ALLOW.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        errors.append(f"{where}: unreadable or invalid JSON: {exc}")
        return found
    if not isinstance(data, dict):
        errors.append(f"{where}: the top-level JSON value must be an object")
        return found
    for name in PROJECT_LISTS:
        entries = data.get(name, [])
        if not isinstance(entries, list):
            errors.append(f"{where}: {name!r} must be a list")
            continue
        for item in entries:
            entry = item.get("entry") if isinstance(item, dict) else None
            reason = item.get("reason") if isinstance(item, dict) else None
            if not isinstance(entry, str) or not entry or not isinstance(reason, str) or not reason.strip():
                errors.append(f"{where}: every {name!r} entry must be an object with a text \"entry\" and its "
                              f"\"reason\": {json.dumps(item)}")
                continue
            found[name].add(entry)
    return found


def _hook_commands(event: str, entries: object):
    """Yield "<Event>:<command>" for every command a hook event would run.

    Fails closed: a shape this does not recognise yields a marker that cannot be in
    the allowlist, so an unfamiliar hook layout is rejected rather than skipped.
    """
    unrecognised = f"{event}:<unrecognised hook shape>"
    if not isinstance(entries, list):
        yield unrecognised
        return
    for entry in entries:
        inner = entry.get("hooks") if isinstance(entry, dict) else None
        if not isinstance(inner, list):
            yield unrecognised
            continue
        for hook in inner:
            if not isinstance(hook, dict) or not isinstance(hook.get("command"), str):
                yield unrecognised
            elif hook.get("args"):
                yield f"{event}:{hook['command']} <args: {json.dumps(hook['args'])}>"
            else:
                yield f"{event}:{hook['command']}"


def check_settings(project: dict[str, set[str]]) -> None:
    allowed_hooks = ALLOWED_HOOKS | project["hooks"]
    allowed_permissions = ALLOWED_PERMISSIONS | project["permissions"]
    path = ROOT / ".claude" / "settings.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f".claude/settings.json: unreadable or invalid JSON: {exc}")
        return
    if not isinstance(data, dict):
        errors.append(".claude/settings.json: the top-level JSON value must be an object")
        return

    # Checked before the permissions, so a malformed permissions block cannot skip it.
    hooks = data.get("hooks", {})
    if hooks:
        if not isinstance(hooks, dict):
            errors.append(".claude/settings.json: hooks must be an object")
        else:
            for event, entries in hooks.items():
                for command in _hook_commands(str(event), entries):
                    if command not in allowed_hooks:
                        errors.append(
                            f".claude/settings.json: hook not in the reviewed allowlist: {command!r}. "
                            "A hook runs by itself when its event fires, without a prompt. If it is "
                            "intended, add it to \"hooks\" in tools/security_allow.json, with its reason, "
                            "in the same commit, so the addition is explicit and reviewable."
                        )

    permissions = data.get("permissions", {})
    if not isinstance(permissions, dict):
        errors.append(".claude/settings.json: permissions must be an object")
        return
    allow = permissions.get("allow", [])
    if not isinstance(allow, list) or not all(isinstance(entry, str) for entry in allow):
        errors.append(".claude/settings.json: permissions.allow must be a list of strings")
        return
    for entry in allow:
        if entry not in allowed_permissions:
            errors.append(
                f".claude/settings.json: permission not in the reviewed allowlist: {entry!r}. "
                "A pre-approved permission runs without a prompt. If it is intended, add it to "
                "\"permissions\" in tools/security_allow.json, with its reason, in the same commit."
            )
    for entry in sorted(allowed_permissions - set(allow)):
        # Not an error: settings may drop an entry; the allowlist should then be pruned.
        print(f"note: allowlisted permission not present in settings.json: {entry!r}")


def check_gitignore(project: dict[str, set[str]]) -> None:
    allowed_negations = ALLOWED_IGNORE_NEGATIONS | project["ignore_negations"]
    path = ROOT / ".gitignore"
    try:
        lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    except OSError as exc:
        errors.append(f".gitignore: unreadable: {exc}")
        return
    rules = set(lines)
    for rule in REQUIRED_IGNORE_RULES:
        if rule not in rules:
            errors.append(
                f".gitignore: required rule missing: {rule!r}. If it moved or was renamed on "
                "purpose, update REQUIRED_IGNORE_RULES in tools/security_guards.py in the same commit."
            )
    for line in lines:
        if line.startswith("!") and line not in allowed_negations:
            errors.append(
                f".gitignore: negation rule not in the reviewed allowlist: {line!r}. A negation "
                "re-includes a path an earlier rule excluded. If it is intended, add it to "
                "\"ignore_negations\" in tools/security_allow.json, with its reason, in the same commit."
            )


def main() -> int:
    project = project_allow()
    check_settings(project)
    check_gitignore(project)
    if errors:
        print(f"security_guards: {len(errors)} failure(s)")
        for err in errors:
            print(f"  - {err}")
        return 1
    print("security_guards: OK (permissions allowlist, hooks allowlist, gitignore rules; "
          "the base's lists and tools/security_allow.json)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
