#!/usr/bin/env python3
"""PreToolUse hook on Bash: a commit message carries no session link.

Claude Code's cloud sessions are told to end every commit message with a
"Claude-Session: <link>" line. The link opens only for the owner, yet anyone who can
read the repository sees it. This project's commit messages carry no such line; they
keep "Co-Authored-By".

Commands are read by the shared reader in .claude/hooks/guard_bash.py, and git calls in
them the way .claude/hooks/guard_git.py finds them. It therefore follows "cd <folder>", git's
own options before "commit" (e.g., "-C <path>" or "-c <key>=<value>"), "bash -c" and
"$( )"; g''it counts as git. It refuses a git commit
(exit 2, the reason on stderr, which Claude Code gives back to Claude) when the message
holds a line that starts with "Claude-Session:", in any letter case, whichever way the
message comes:
- "-m <text>", "-m<text>", "--message=<text>", "--message <text>", one or more times,
  combined short flags too ("-am <text>");
- a here-document anywhere in the command, e.g., "-m "$(cat <<'EOF' ... EOF)"" or
  "-F - <<EOF ... EOF"; a here-string, "-F - <<< <text>";
- "-F <file>", "--file=<file>", "--file <file>", or "-F - < <file>": the file is read in
  the folder the commit runs in;
- "--trailer "Claude-Session: ..."".

It also refuses a commit whose message it cannot read, and its message says how to give
one it can read:
- a -F file that does not exist or cannot be opened, or whose name or folder is held in a
  shell variable;
- a -F file that an earlier call of the same command writes or names, e.g.,
  "printf ... > m.txt && git commit -F m.txt": the hook runs before the command, so the
  file is written in a Bash call of its own first;
- a -m text with a shell variable, or the output of a command other than "cat" of a
  here-document; "-F -" with nothing given on standard input that the hook can read.

Limits. A message taken from another commit (-C, -c, --fixup, --squash) or from a template
is not read. Nor is a file that a script or another program writes during the command.

Faults. The hook refuses a commit it cannot check (exit 2). Its reason names this guard,
what went wrong and how to repair it:
- a Bash command that it cannot split into words, whatever it names, e.g., with a quote
  left open, or with shells nested deeper than 3. A shell given such a command runs the
  lines before the broken one;
- git that cannot name the commit's repository for the log's row, since it does not start,
  stays silent for 10 seconds or fails: the log gets a fault row (tools/hook_log.py,
  fault());
- an input other than a JSON object, one with no tool name, or a Bash command that is
  not a text: then every Bash call is refused;
- an error inside its own code.
It runs on Bash alone, so Edit and Write can repair its file. Should the hook fail to
start, or stop at its 30-second timeout, the field "onFailure" of its settings entry
decides: unset lets the commit through, "block" refuses it (see "Block the action when a
hook fails" on the hooks page).

Input fields read (Claude Code's hooks reference, "PreToolUse input"): tool_name,
tool_input.command, cwd. Each refusal is written to the hooks' log, tools/hook_log.py, whose counts the close prints.
Each such row names the act "Bash git commit", with the commit's repository, so that a
retry that passes is paired with it.
"""
import io
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
SESSION_LINE = re.compile(r"^[ \t]*Claude-Session[ \t]*:", re.I | re.M)
SESSION_TRAILER = re.compile(r"^\s*Claude-Session\s*[:=]", re.I)
# git commit's short options that take a value (attached or as the next word).
COMMIT_VALUE_SHORT = set("mFCct")
WRITES = {">", ">>", ">|", "&>", "&>>", "<>", ">&"}   # redirections that write a file
EXPANSION = re.compile(r"\$[A-Za-z0-9_{@*#?$!(-]|`")

UNPARSABLE = ("Refused by the commit message guard: it cannot split this command into words ({error}), so it "
              "cannot read the message of a git commit in it. A shell runs the lines before a broken one. Close "
              "each quote and bracket, or split the command, then run it again.")
FAULT = ("Refused by the commit message guard, .claude/hooks/guard_commit_message.py: it failed inside its own "
         "checks, or its input is broken ({error}). It refuses each call it cannot check. The guard runs on the "
         "Bash tool alone: if it refuses every commit, repair .claude/hooks/guard_commit_message.py with the Edit "
         "or Write tool, which it does not stop, and tell the owner what failed.")
REASON = ("The commit message holds a \"Claude-Session:\" line. This project's commit messages carry no "
          "session link: anyone who can read the repository sees it, and it opens only for the owner. "
          "Remove that line and commit again; keep the \"Co-Authored-By:\" line.")
WRITTEN = ("Refused by the commit message guard: this command writes the message file {path} before its git commit "
           "({how}). The guard runs before the command, so it cannot read the message the commit will take. Write "
           "the file in a Bash call of its own, then run the commit in the next call.")
UNREAD = ("Refused by the commit message guard: it cannot read the message {what} ({why}), so it cannot check it for "
          "a \"Claude-Session:\" line. Write the message in the command (-m, or -F - with a here-document), or "
          "in a file written in a Bash call of its own and named by its literal path, then commit.")
NO_GIT = ("Refused by the commit message guard, .claude/hooks/guard_commit_message.py: git gave it no answer it "
          "can use ({error}), so it cannot name the repository of this commit. Run the call again once git "
          "answers; if git is missing or keeps failing, tell the owner.")

reader = gg = None   # guard_bash.py, the reader of Bash commands, and guard_git.py, its reader of git calls


def load_readers():
    """guard_bash.py and guard_git.py beside this file, loaded inside the guard's try."""
    global reader, gg
    if reader is None:
        import guard_bash as reader
        import guard_git as gg
        gg.reader = reader


def message_parts(args):
    """(the -m texts, the -F files, the --trailer values) of one git commit's words, as words of the reader."""
    texts, files, trailers, k = [], [], [], 0
    while k < len(args):
        a = args[k]
        nxt = args[k + 1] if k + 1 < len(args) else None
        if a == "--":
            break
        for long, bucket in (("--message", texts), ("--file", files), ("--trailer", trailers)):
            if a == long:
                if nxt is not None:
                    bucket.append(nxt)
                k += 1
                break
            if a.startswith(long + "="):
                bucket.append(reader.make_word(a[len(long) + 1:], a.dynamic, a.inner))
                break
        else:
            if a.startswith("-") and not a.startswith("--") and len(a) > 1:
                for n, ch in enumerate(a[1:], start=1):
                    if ch in COMMIT_VALUE_SHORT:
                        rest = a[n + 1:]
                        value = reader.make_word(rest, a.dynamic, a.inner) if rest else nxt
                        if not rest:
                            k += 1
                        if value is not None:
                            if ch == "m":
                                texts.append(value)
                            elif ch == "F":
                                files.append(value)
                        break
        k += 1
    return texts, files, trailers


def heredoc_text(word):
    """True when each expansion in the word is a "$(cat <<EOF ... EOF)" whose here-document the guard reads."""
    rest = str(word)
    for inner in word.inner:
        try:
            found = reader.calls(inner, None)
        except reader.Unparsable:
            return False
        if not found or any([str(w) for w in c.words] != ["cat"] or
                            not any(op in ("<<", "<<-") for op, _ in c.redirects) for c in found):
            return False
        rest = rest.replace("$(" + inner + ")", "", 1).replace("`" + inner + "`", "", 1)
    return not EXPANSION.search(rest)


def same_path(a, b):
    return a == b or os.path.realpath(a) == os.path.realpath(b)


def written_before(path, earlier):
    """How a call before the commit in the same command writes or names the file `path`, in words; or None."""
    for call in earlier:
        for op, target in call.redirects:
            if op not in WRITES:
                continue
            if target.dynamic:
                return f"a redirection to {target}, a name held in a shell variable, may be it"
            where = reader.folder_of(call.folder, target)
            if where and same_path(where, path):
                return f"a redirection {op} {target}"
        if not call.words:
            continue
        for w in call.words[1:]:
            for text in [str(w)] + ([str(w).rsplit("=", 1)[1]] if "=" in str(w) else []):
                if w.dynamic or not text:
                    continue
                where = reader.folder_of(call.folder, reader.make_word(text))
                if where is None and os.path.basename(text) == os.path.basename(path):
                    return f"{os.path.basename(str(call.words[0]))} names {text} from a folder the guard cannot read"
                if where and same_path(where, path):
                    return f"{os.path.basename(str(call.words[0]))} names it"
    return None


def read_message(path, what):
    """The text of a message file; raises Unreadable with the reason when it cannot be read."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except FileNotFoundError:
        raise Unreadable(UNREAD.format(what=what, why="it does not exist")) from None
    except OSError as e:
        raise Unreadable(UNREAD.format(what=what, why=f"{type(e).__name__}: {e.strerror or e}")) from None


class Unreadable(ValueError):
    """A message the guard cannot read; its text is the refusal."""


def message_file(word, gc, earlier):
    """The text of a -F file, or of the file "<" gives to -F -. Raises Unreadable."""
    path = reader.folder_of(gc.folder, word)
    if path is None:
        why = "its name is held in a shell variable" if word.dynamic else \
            "the folder of this git commit is unknown: a shell variable, \"cd -\", popd, --git-dir or GIT_DIR"
        raise Unreadable(UNREAD.format(what=f"file {word}", why=why))
    how = written_before(path, earlier)
    if how:
        raise Unreadable(WRITTEN.format(path=path, how=how))
    return read_message(path, f"file {path}")


def check_commit(gc, call, earlier, bodies):
    """The reason to refuse one git commit, or None. Raises Unreadable for a message the guard cannot read."""
    texts, files, trailers = message_parts(gc.args)
    for t in trailers:
        if t.dynamic:
            raise Unreadable(UNREAD.format(what=f"trailer {t}", why="it is held in a shell variable"))
        if SESSION_TRAILER.match(t):
            return REASON
    found = list(bodies)   # every here-document of the command: a -m "$(cat <<EOF ...)", -F - <<EOF, a file
    found += [str(t) for t in texts]
    if any(SESSION_LINE.search(t) for t in found):
        return REASON   # the line itself is the reason, before any other
    for t in texts:
        if t.dynamic and not heredoc_text(t):
            raise Unreadable(UNREAD.format(what=f"text {t}", why="it holds a shell variable, or the output of a "
                                                                   "command other than cat of a here-document"))
    for f in files:
        if str(f) != "-" or f.dynamic:
            found.append(message_file(f, gc, earlier))
            continue
        given = [(op, w) for op, w in call.redirects if op in ("<", "<<<", "<<", "<<-")]
        if not given:
            raise Unreadable(UNREAD.format(what="on standard input (-F -)", why="no here-document, here-string or "
                                                                               "file gives it on this call"))
        op, w = given[-1]
        if op == "<<<":
            if w.dynamic and not heredoc_text(w):
                raise Unreadable(UNREAD.format(what=f"here-string {w}", why="it holds a shell variable"))
            found.append(str(w))
        elif op == "<":
            found.append(message_file(w, gc, earlier))
    return REASON if any(SESSION_LINE.search(t) for t in found) else None


def refused(data):
    """(the reason to refuse this call or None, [(act, folder, its reason or None)] for the hooks' log).
    Every Bash command is read: "git" may be written in a form the reader reads and a look at the raw text
    misses, e.g., with quotes inside it. A broken input or a fault of its own raises; the caller of main()
    refuses the call."""
    if data.get("tool_name") != "Bash":
        return None, []
    ti = data.get("tool_input")
    command = ti.get("command") if isinstance(ti, dict) else None
    if not isinstance(command, str):
        raise ValueError("the Bash call's input holds no command text")
    load_readers()
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else None
    try:
        bodies = reader.split_heredocs(command)[1]
        found = reader.calls(command, cwd)
    except reader.Unparsable as e:   # a shell runs the lines before a broken one: refused, not passed
        reason = UNPARSABLE.format(error=e)
        return reason, [(None, None, reason)]
    reasons, acts = [], {(None, None): None}   # the input's own act, for an earlier refusal of a broken command
    for n, call in enumerate(found):
        gc = gg.git_call(call)
        if gc is None or gc.sub != "commit":
            continue
        try:
            reason = check_commit(gc, call, found[:n], bodies)
        except Unreadable as e:
            reason = str(e)
        if reason and reason not in reasons:
            reasons.append(reason)
        r = reader.repo(gc.folder) if gc.folder else None
        key = ("Bash git commit", r.top if r else gc.folder)
        acts[key] = acts.get(key) or reason   # an act refused once in the command is refused
    return (" ".join(reasons) or None), [(a, f, why) for (a, f), why in acts.items()]


def log(data, acts):
    """Write each act's refusal, or its pass after a refusal, to the hooks' log (tools/hook_log.py). An input
    without a session id is not logged. A log that cannot be loaded or written is said on stderr; the answer
    stays as it is."""
    session = data.get("session_id")
    if not isinstance(session, str) or not session:
        return
    try:
        hook_log = tool_log()
    except Exception as error:
        print(f"The hooks' log could not be written ({type(error).__name__}: {error}).", file=sys.stderr)
        return
    for act, folder, reason in acts:
        if hook_log.record("guard_commit_message", data, reason, ROOT, act=act, repo=folder) is not None:
            return   # the failed write is said once


def tool_log():
    tools = str(ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import hook_log
    return hook_log


def main():
    data = json.load(sys.stdin)
    if not isinstance(data, dict) or not isinstance(data.get("tool_name"), str):
        raise ValueError("the hook's input is not a JSON object with a tool_name")
    try:
        reason, acts = refused(data)
    except Exception as error:   # git without an answer: refused, and logged as a fault of the hook
        if reader is None or not isinstance(error, reader.GitUnavailable):
            raise
        print(NO_GIT.format(error=error), file=sys.stderr)
        return tool_log().fault("guard_commit_message", data, error, ROOT, default=2)
    log(data, acts)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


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
            code = hook_log.fault("guard_commit_message", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"guard_commit_message: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
