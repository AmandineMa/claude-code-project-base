#!/usr/bin/env python3
"""PreToolUse hook on Bash: copier, a fetch with a browser's User-Agent, and a run of the whole suite by hand.

The hook reads each Bash command and acts on four kinds of call in it.

1. A curl or wget call that sends a browser's User-Agent (a value that holds "Mozilla/"),
   as in the retry with browser headers of the skill web-research, section 3.2. The hook
   runs the robots check, python3 tools/robots_check.py <address>, on each http(s) address
   of the call first. It refuses the call unless each check exits 0. It also refuses a call
   whose address it cannot read, e.g., an address held in a shell variable: its message asks
   for the address in full.
2. copier update, or copier recopy, unless it runs with --pretend. The hook refuses it:
   - while the branch of the folder it updates is the default branch: the answer
     "default_branch" of that folder's .copier-answers.yml, else the remote's HEAD, else main
     or master where the repository has that branch. A base update runs on the branch
     wip/base-update (the skill base-update, section 1);
   - when it changes the tracking ("-d tracking=<mode>", or a --data-file that sets it) and
     the new mode's file is not committed: TODO.md for light tracking, records/STATE.md for
     full tracking, under the private folder when one is set (tools/project_paths.py). The
     update deletes the old mode's files, so tools/switch_tracking.py runs first and its
     files are committed. A new mode the hook cannot read is refused too, e.g., a value in a
     shell variable or a data file it cannot open: its message asks for the value in full.
3. copier update or copier recopy with --trust, or with its other name --UNSAFE, with or
   without --pretend. The hook answers "ask": Claude Code then puts the call to the owner in
   a permission prompt. --trust lets the base run code of its own, and an update passes it
   only with the owner's yes (the skill base-update, section 1). A copier copy with --trust
   goes ahead: it renders the base into a folder of its own, such as a scratch folder.
4. A run of the project's whole suite by hand, while tools/suite.json lists one command or
   more: a call of a command of that list (tools/suite_record.py, commands()), alone or inside
   a compound command, whatever the Bash call's time limit or run_in_background. The hook
   refuses it, and its message names the runner, python3 tools/run_suite.py, with its two
   starts. The runner runs the list on the last commit, checked out in a folder of its own, and
   records the run for the merge check (guard_git.py, item 11). The runner's own start, with or
   without --background, goes ahead.
   A call runs a command of the list when it holds each word of the command in its order, its
   program read by its base name (/usr/bin/python3 as python3). Other words may stand before,
   between and after those words. The call is no run of the whole suite, and goes ahead, when
   a word it adds does one of these (whole_run()):
   - selects tests or runs none: -k, a second -m, --deselect, --ignore, --ignore-glob, --lf,
     --last-failed, --collect-only, --co, -h, --help or --version (NARROWING);
   - names a test file or a test: a file, or a word that ends in .py or holds "::";
   - names a folder other than the top folder of the call's repository or its tests folder
     (TESTS_FOLDER), or holds "/" and names nothing.
   A word that names nothing and holds no "/", e.g., the 4 of "-n 4", is an option's value.
   A call that names no folder counts the folder it runs in. So a call that adds only the top
   folder or tests/ is the whole suite, e.g., python3 -m pytest -q tests where the list holds
   python3 -m pytest -q: the base's pytest.ini tests that folder alone (testpaths), and each
   project made from the base keeps its tests there.
   The check applies in this project's repository and each of its worktrees. A call in a
   folder outside them goes ahead, e.g., an agent's clone in a scratch folder, where builders
   and checkers test their own copies. Nothing is refused while the list is empty, missing or
   cannot be read (the runner and the merge check say so), nor where tools/suite_record.py or
   tools/run_suite.py is missing.

How the hook reads a command. The functions below are the project's one reader of Bash
commands for hooks. The hooks of git calls import them: guard_git.py, guard_commit_message.py
and after_bash.py. They read quotes, escapes, $'...' with its escapes decoded, $"...",
here-documents (their text is not a command; a "<<" inside quotes or a comment is text, and
a quote open at a line's end carries to the next), the separators ; && || | & and new lines,
groups in brackets, and "cd <folder>" or "pushd <folder>" before a call. They also read
the commands inside "$( )", inside "bash -c '...'" (or sh, zsh, dash) and after "eval", to
a depth of 3 shells (DEPTH). A word that holds a shell variable or "$( )" is unknown; "~",
$HOME and $CLAUDE_PROJECT_DIR are read. The hook reads every Bash command whatever its text,
so a program's name with quotes inside it, e.g., cu''rl, is read as curl.

Input fields read (Claude Code's hooks page, "Common input fields" and "PreToolUse input"):
tool_name, tool_input.command, cwd. The page also says that "cwd" follows Claude's "cd" and
its worktree.

Answers. Exit 0 with nothing printed: the call goes on. Exit 0 with a JSON object on
stdout whose "permissionDecision" is "ask": the owner is asked ("PreToolUse decision
control"). Exit 2: the call is refused, and the reason on stderr goes back to Claude. A
refusal outranks an "ask" in the same command. Each refusal is written to the hooks' log, tools/hook_log.py, whose counts the close prints.
Its row names the act refused, e.g., "Bash curl", "Bash copier update" with the
repository it updates, or "Bash suite run" with the repository it runs in; the log adds a pass
when that act goes through later.

Limits. The hook does not see a command run from inside a script or an alias, a fetch
made by another program (e.g., Python), or an address without "http://" or "https://".
The robots checks of one call share 50 seconds (ROBOTS_BUDGET), inside the hook's 60. An
address left with less than 5 seconds is refused, and the message asks for one address per
call. Item 4 reads a call as the list writes its command. A call that writes it otherwise goes
ahead, e.g., with python for python3 or -v for -q, and so does a call whose folder or added
word the hook cannot read, e.g., one held in a shell variable. The hook reads a narrowing
option by its name, not its value, so a -k that selects every test (-k '') goes ahead; and
it reads the folder the call runs in, so a call from a folder outside the project that names
the project or its tests folder by its path goes ahead too.

Faults. What the hook cannot check, it refuses, with a reason that names the Bash guard
and the fault:
- a Bash command that it cannot parse, whatever it names, or whose shells are nested deeper
  than 3. A parse error is no refusal by itself: the shell runs the lines before the broken
  one;
- a copier update or recopy, or a run of the whole suite, whose repository git cannot read:
  git does not start, stays silent past GIT_SECONDS (10 seconds), or fails.
  tools/hook_log.py, fault(), logs it as a fault;
- a broken input: no JSON object, no tool name, or a Bash call whose command is missing or
  not a text;
- an error inside one of its checks.
While the fault lasts it may refuse each such call. The edit tools are not its matcher, so
Edit or Write repairs this file. The hooks of git calls load this file, so a fault here can
refuse git calls too. Beyond what it catches, its settings entry sets "onFailure": "block" (Claude
Code v2.1.295 or later): Claude Code refuses the call when the hook does not start, stops
on an error it does not catch or runs past its 60 seconds (the hooks page, "Block the
action when a hook fails").
"""
import functools
import io
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True

# --- reading a Bash command -----------------------------------------------------------------

HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*\\?(['\"]?)([A-Za-z_][A-Za-z0-9_.-]*)\2")
WORD_START = " \t;&|()<>"   # a "#" after one of these, or at a line's start, opens a comment
SEPARATORS = ("&&", "||", ";;", "|&", ";", "&", "|")
REDIRECTS = ("<<<", "<<-", "<<", "<>", "<&", ">>", ">&", ">|", "&>>", "&>", "<", ">")
VARIABLE_START = re.compile(r"[A-Za-z0-9_{@*#?$!-]")
KNOWN_VARIABLES = ("HOME", "CLAUDE_PROJECT_DIR")
SHELLS = {"bash", "sh", "zsh", "dash"}
LEADING_WORDS = {"{", "}", "!", "if", "then", "elif", "else", "do", "while", "until", "time", "command",
                 "builtin", "exec", "nohup"}
DEPTH = 3


class Unparsable(ValueError):
    pass


class GitUnavailable(RuntimeError):
    """git gave no answer: it could not start, ran past GIT_SECONDS, or failed in a way that is not
    "not a git repository". A hook that meets it cannot read the repository, so it refuses, or
    reports its own fault after a command."""


class Word(str):
    """One word of a command, its quotes and escapes removed. "dynamic" is True when it holds a
    shell expansion ($NAME, $( ), backquotes) whose value the hook cannot know; "inner" holds the
    text of each "$( )" in it."""
    dynamic = False
    inner = ()


def make_word(text, dynamic=False, inner=()):
    w = Word(text)
    w.dynamic, w.inner = dynamic, tuple(inner)
    return w


def heredocs_opened(line, stack):
    """The here-documents that one line of a command opens, [(delimiter, tabs)]. A "<<" counts in code only:
    inside quotes or a comment it is text, and inside $( ), <( ), >( ) or backquotes it is code again, also
    within double quotes. `stack` is the reading state at the line's start, carried from the line before and
    left for the next: "code", then "'", '"', "$'", "$(", "(", "`" or "$((" (arithmetic, where "<<" is a
    shift) for each part opened and not yet closed."""
    found, i, n = [], 0, len(line)
    while i < n:
        top, c = stack[-1], line[i]
        if top == "'":
            if c == "'":
                stack.pop()
            i += 1
            continue
        if top in ("$'", '"') and c == "\\":
            i += 2
            continue
        if top == "$'":
            if c == "'":
                stack.pop()
            i += 1
            continue
        if top == '"':
            if c == '"':
                stack.pop()
            elif line.startswith("$((", i):
                stack.append("$((")
                i += 2
            elif line.startswith("$(", i):
                stack.append("$(")
                i += 1
            elif c == "`":
                stack.append("`")
            i += 1
            continue
        # code: the line itself, or inside $( ), <( ), >( ), backquotes or $(( ))
        if c == "\\":
            i += 2
            continue
        if c == "#" and top != "$((" and (i == 0 or line[i - 1] in WORD_START):
            break   # a comment runs to the end of the line
        if line.startswith("$'", i):
            stack.append("$'")
            i += 2
            continue
        if c in "'\"":
            stack.append(c)
            i += 1
            continue
        if line.startswith("$((", i):
            stack.append("$((")
            i += 3
            continue
        if line.startswith(("$(", "<(", ">("), i):
            stack.append("$(")
            i += 2
            continue
        if c == "`":
            if top == "`":
                stack.pop()
            else:
                stack.append("`")
            i += 1
            continue
        if c == "(" and top in ("$(", "$((", "("):
            stack.append("(")
            i += 1
            continue
        if c == ")" and top in ("$(", "("):
            stack.pop()
            i += 1
            continue
        if top == "$((" and line.startswith("))", i):
            stack.pop()
            i += 2
            continue
        m = HEREDOC.match(line, i) if top != "$((" and line.startswith("<<", i) else None
        if m and (i == 0 or line[i - 1] != "<"):
            found.append((m.group(3), m.group(1) == "-"))
            i = m.end()
            continue
        i += 1
    return found


def split_heredocs(command):
    """(the command with each here-document's text and its closing line taken out, [the text of each
    here-document, in order]). A here-document left open runs to the end of the command. Only a "<<" in
    code opens one (heredocs_opened()); its text starts on the next line, whatever is open there."""
    kept, bodies, pending, body = [], [], [], []
    stack = ["code"]
    for line in command.split("\n"):
        if pending:
            delimiter, tabs = pending[0]
            if (line.lstrip("\t") if tabs else line).strip() == delimiter:
                pending.pop(0)
                bodies.append("\n".join(body))
                body = []
            else:
                body.append(line)
            continue
        kept.append(line)
        pending += heredocs_opened(line, stack)
    if pending:
        bodies.append("\n".join(body))
    return "\n".join(kept), bodies


def strip_heredocs(command):
    """The command with each here-document's text and its closing line taken out."""
    return split_heredocs(command)[0]


ANSI_C = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v",
          "\\": "\\", "'": "'", '"': '"', "?": "?"}
ANSI_C_NUMBER = {"x": (16, 2), "u": (16, 4), "U": (16, 8)}


def _quoted_ansi_c(text, i):
    """Read a $'...' part from just after its opening quote, as bash decodes its escapes: (index after
    it, text). An escape bash does not know keeps its backslash."""
    out = []
    while i < len(text):
        c = text[i]
        if c == "'":
            return i + 1, "".join(out)
        if c == "\\" and i + 1 < len(text):
            e = text[i + 1]
            digits = re.match(r"[0-7]{1,3}", text[i + 1:]) if e in "01234567" else None
            if e in ANSI_C:
                out.append(ANSI_C[e])
                i += 2
            elif digits:
                out.append(chr(int(digits.group(), 8) & 0xFF))
                i += 1 + len(digits.group())
            elif e in ANSI_C_NUMBER:
                base, most = ANSI_C_NUMBER[e]
                found = re.match(r"[0-9A-Fa-f]{1,%d}" % most, text[i + 2:])
                try:
                    out.append(chr(int(found.group(), base)) if found else "\\" + e)
                except ValueError:   # past the last code point: kept as written
                    out.append(text[i:i + 2 + len(found.group())])
                i += 2 + (len(found.group()) if found else 0)
            elif e == "c" and i + 2 < len(text):
                out.append(chr(ord(text[i + 2]) & 0x1F))
                i += 3
            else:
                out.append("\\" + e)
                i += 2
            continue
        out.append(c)
        i += 1
    raise Unparsable("unclosed $' quote")


def _quoted_double(text, i):
    """Read a double-quoted part from just after its opening quote: (index after it, text, dynamic, inner)."""
    out, dynamic, inner = [], False, []
    while i < len(text):
        c = text[i]
        if c == '"':
            return i + 1, "".join(out), dynamic, inner
        if c == "\\" and i + 1 < len(text):
            if text[i + 1] == "\n":
                i += 2
                continue
            if text[i + 1] in '"\\$`':
                out.append(text[i + 1])
                i += 2
                continue
        if c == "$" and text.startswith("$(", i):
            end = _substitution_end(text, i + 2)
            inner.append(text[i + 2:end - 1])
            out.append(text[i:end])
            dynamic, i = True, end
            continue
        if c == "`":
            end = text.find("`", i + 1)
            if end < 0:
                raise Unparsable("unclosed backquote")
            inner.append(text[i + 1:end])
            out.append(text[i:end + 1])
            dynamic, i = True, end + 1
            continue
        if c == "$" and i + 1 < len(text) and VARIABLE_START.match(text[i + 1]):
            dynamic = True
        out.append(c)
        i += 1
    raise Unparsable("unclosed double quote")


def _substitution_end(text, i):
    """The index just after the ")" that closes a "$(" whose text starts at i."""
    depth = 1
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if text.startswith("$'", i):
            i = _quoted_ansi_c(text, i + 2)[0]
            continue
        if c == "'":
            end = text.find("'", i + 1)
            if end < 0:
                raise Unparsable("unclosed quote")
            i = end + 1
            continue
        if c == '"':
            i = _quoted_double(text, i + 1)[0]
            continue
        if c == "`":
            end = text.find("`", i + 1)
            if end < 0:
                raise Unparsable("unclosed backquote")
            i = end + 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise Unparsable("unclosed $(")


def tokens(text):
    """The command's tokens: ("word", Word), ("sep", op), ("open",), ("close",) or ("redirect", op)."""
    out, buf, inner = [], [], []
    state = {"in_word": False, "dynamic": False}

    def flush():
        if state["in_word"]:
            out.append(("word", make_word("".join(buf), state["dynamic"], inner)))
        buf.clear()
        inner.clear()
        state.update(in_word=False, dynamic=False)

    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "\\":
            if i + 1 < n and text[i + 1] != "\n":
                buf.append(text[i + 1])
                state["in_word"] = True
            i += 2
            continue
        if text.startswith("$'", i):
            i, part = _quoted_ansi_c(text, i + 2)
            buf.append(part)
            state["in_word"] = True
            continue
        if text.startswith('$"', i):
            i += 1   # $"..." is a double-quoted text that a locale may translate: read as "..."
            continue
        if c == "'":
            end = text.find("'", i + 1)
            if end < 0:
                raise Unparsable("unclosed quote")
            buf.append(text[i + 1:end])
            state["in_word"], i = True, end + 1
            continue
        if c == '"':
            i, part, dynamic, found = _quoted_double(text, i + 1)
            buf.append(part)
            inner.extend(found)
            state["in_word"] = True
            state["dynamic"] = state["dynamic"] or dynamic
            continue
        if c == "$" and text.startswith("$(", i):
            end = _substitution_end(text, i + 2)
            inner.append(text[i + 2:end - 1])
            buf.append(text[i:end])
            state.update(in_word=True, dynamic=True)
            i = end
            continue
        if c == "`":
            end = text.find("`", i + 1)
            if end < 0:
                raise Unparsable("unclosed backquote")
            inner.append(text[i + 1:end])
            buf.append(text[i:end + 1])
            state.update(in_word=True, dynamic=True)
            i = end + 1
            continue
        if c == "$" and i + 1 < n and VARIABLE_START.match(text[i + 1]):
            state["dynamic"] = True
        if c in " \t\r":
            flush()
            i += 1
            continue
        if c == "\n":
            flush()
            out.append(("sep", "\n"))
            i += 1
            continue
        if c == "#" and not state["in_word"]:
            end = text.find("\n", i)
            i = n if end < 0 else end
            continue
        if c in "<>" and text.startswith(("<(", ">("), i):
            end = _substitution_end(text, i + 2)
            inner.append(text[i + 2:end - 1])
            buf.append(text[i:end])
            state.update(in_word=True, dynamic=True)
            i = end
            continue
        if c in "<>" or text.startswith("&>", i):
            if state["in_word"] and not state["dynamic"] and "".join(buf).isdigit():
                buf.clear()
                state["in_word"] = False   # a file descriptor's number, e.g., the 2 of 2>&1
            flush()
            op = next(r for r in REDIRECTS if text.startswith(r, i))
            out.append(("redirect", op))
            i += len(op)
            continue
        if c in ";&|":
            flush()
            op = next(s for s in SEPARATORS if text.startswith(s, i))
            out.append(("sep", op))
            i += len(op)
            continue
        if c == "(":
            flush()
            out.append(("open",))
            i += 1
            continue
        if c == ")":
            flush()
            out.append(("close",))
            i += 1
            continue
        buf.append(c)
        state["in_word"] = True
        i += 1
    flush()
    return out


class Call:
    """One simple command: its words, and the folder it runs in (an absolute path, or None when unknown).
    `ending` is what ends it in its command line: a separator ("|", "&&", ";", "\n" ...), ")" at the end of a
    group, or None at the end of the line. `later` is True when another command of the same line follows
    it. `captured` is True inside a command substitution, $( ) or backticks, whose output another command
    takes. `parent` is the command it runs inside (bash -c, eval, a substitution), or None. `redirects`
    holds its redirections, [(operator, Word)], e.g., (">", "out.txt"), ("<<", the here-document's
    delimiter) or ("<<<", the here-string); a redirection after a group's ")" goes to the group's last
    command."""

    def __init__(self, words, folder, ending=None, captured=False, parent=None):
        self.words, self.folder, self.ending, self.captured, self.parent = words, folder, ending, captured, parent
        self.later = False
        self.redirects = []


def expand(word):
    """The word with ~, $HOME and $CLAUDE_PROJECT_DIR read; None when another expansion remains."""
    text = str(word)
    if word.dynamic:
        for name in KNOWN_VARIABLES:
            value = os.environ.get(name)
            if value:
                text = text.replace("${%s}" % name, value)
                text = re.sub(r"\$%s(?![A-Za-z0-9_])" % name, lambda m: value, text)
        if "$" in text or "`" in text:
            return None
    if text == "~" or text.startswith("~/"):
        text = os.path.expanduser(text)
    return text


def folder_of(base, word):
    """The absolute folder that `word` names from `base`; None when unknown."""
    text = expand(word)
    if text is None:
        return None
    if os.path.isabs(text):
        return os.path.normpath(text)
    return None if base is None else os.path.normpath(os.path.join(base, text))


def _after_cd(words, folder):
    """The folder after a cd, pushd or popd, or `folder` itself when the words are none of these."""
    k = 0
    while k < len(words) and (words[k] in LEADING_WORDS or re.match(r"[A-Za-z_][A-Za-z0-9_]*=", words[k])):
        k += 1
    if k >= len(words):
        return folder
    if words[k] == "popd":
        return None
    if words[k] not in ("cd", "pushd"):
        return folder
    args = [w for w in words[k + 1:] if w not in ("-L", "-P", "-e", "-@", "--")]
    if not args:
        return os.path.expanduser("~")
    if args[0] == "-":
        return None
    return folder_of(folder, args[0])


def calls(command, cwd, depth=0, parent=None, captured=False):
    """Every simple command of `command`, with the folder it runs in. Raises Unparsable, also for shells
    nested deeper than DEPTH, which the hook does not read."""
    if depth > DEPTH:
        raise Unparsable(f"shells nested deeper than {DEPTH}")
    found, words, stack, redirects = [], [], [], []
    folder = os.path.normpath(cwd) if cwd and os.path.isabs(cwd) else None
    redirect = None   # the operator whose word comes next

    own = []   # the commands of this line itself, in order

    def end_call(ending=None):
        nonlocal folder
        if not words:
            if redirects and own:   # e.g., "( ... ) > file": the group's last command takes it
                own[-1].redirects.extend(redirects)
            redirects.clear()
            return
        call = Call(list(words), folder, ending, captured, parent)
        call.redirects = list(redirects)
        own.append(call)
        found.append(call)
        for w in words:
            for text in w.inner:
                found.extend(calls(text, folder, depth + 1, call, True))
        found.extend(nested(words, folder, depth, call))
        folder = _after_cd(words, folder)
        words.clear()
        redirects.clear()

    for tok in tokens(strip_heredocs(command)):
        kind = tok[0]
        if kind == "word":
            if redirect:
                redirects.append((redirect, tok[1]))
                redirect = None
                for text in tok[1].inner:
                    found.extend(calls(text, folder, depth + 1, parent, True))
            else:
                words.append(tok[1])
            continue
        redirect = tok[1] if kind == "redirect" else None
        if kind == "redirect":
            continue
        end_call(tok[1] if kind == "sep" else ")" if kind == "close" else None)
        if kind == "open":
            stack.append(folder)
        elif kind == "close" and stack:
            folder = stack.pop()
    end_call()
    for call in own[:-1]:
        call.later = True
    return found


def nested(words, folder, depth, parent=None):
    """The commands inside "bash -c '...'" (or sh, zsh, dash) and after "eval"."""
    out = []
    for k, w in enumerate(words):
        name = os.path.basename(w)
        if name in SHELLS:
            for j in range(k + 1, len(words) - 1):
                opt = words[j]
                if not opt.startswith("-"):
                    break
                if not opt.startswith("--") and "c" in opt[1:]:
                    out.extend(calls(words[j + 1], folder, depth + 1, parent))
                    break
        elif w == "eval" and k + 1 < len(words):
            out.extend(calls(" ".join(words[k + 1:]), folder, depth + 1, parent))
            break
    return out


def find(call, names):
    """The index of the first word of the call that is one of the programs `names` (by base name), or None."""
    for k, w in enumerate(call.words):
        if not w.dynamic and os.path.basename(w) in names:
            return k
    return None


# --- reading a repository --------------------------------------------------------------------

GIT_ENV_SKIP = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
                "GIT_NAMESPACE", "GIT_PREFIX"}


GIT_SECONDS = 10


def run_git(folder, *args):
    """git run in the folder `folder`, which exists: its CompletedProcess. Raises GitUnavailable when
    git cannot start or gives no answer within GIT_SECONDS."""
    env = {k: v for k, v in os.environ.items() if k not in GIT_ENV_SKIP}
    what = " ".join(["git", *args[:2]])
    try:
        return subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True, env=env,
                              timeout=GIT_SECONDS, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        raise GitUnavailable(f"{what} in {folder} gave no answer within {GIT_SECONDS} seconds") from None
    except (OSError, subprocess.SubprocessError) as e:
        raise GitUnavailable(f"{what} could not run in {folder} ({type(e).__name__}: {e})") from None


def git(folder, *args):
    """(exit code, stdout) of git run in `folder`; (None, "") when the folder does not exist. Raises
    GitUnavailable when git cannot start or gives no answer in time: no answer is not "nothing found"."""
    if not folder or not os.path.isdir(folder):
        return None, ""
    r = run_git(folder, *args)
    return r.returncode, r.stdout


def git_read(folder, *args, ok=(0,)):
    """(exit code, stdout) of a git read in `folder` that must succeed: raises GitUnavailable, with git's own
    error, when its exit code is not in `ok`, or when the folder does not exist."""
    if not folder or not os.path.isdir(folder):
        raise GitUnavailable(f"git {' '.join(args[:2])}: the folder {folder} does not exist")
    r = run_git(folder, *args)
    if r.returncode not in ok:
        error = (r.stderr.strip().splitlines() or [f"exit {r.returncode}"])[-1]
        raise GitUnavailable(f"git {' '.join(args[:2])} failed in {folder} ({error})")
    return r.returncode, r.stdout


class Repo:
    """The repository a folder lies in: its top folder, its shared git folder (one for all its
    worktrees), and its branch (None when detached)."""

    def __init__(self, top, common, branch):
        self.top, self.common, self.branch = top, common, branch


@functools.lru_cache(maxsize=None)
def repo(folder):
    """The Repo of `folder` (read once per hook run), or None when the folder does not exist or git
    answers that it lies in no repository. A bare repository, which has no working tree, is its own top
    folder. Raises GitUnavailable when git gives no answer, or another error: such a folder is not read as
    one outside every repository."""
    if not folder or not os.path.isdir(folder):
        return None
    r = run_git(folder, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir")
    if r.returncode != 0 and "must be run in a work tree" in r.stderr:   # a bare repository, or inside .git
        r = run_git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir")
        r.stdout = os.path.normpath(folder) + "\n" + r.stdout
    lines = r.stdout.splitlines()
    if r.returncode != 0 or len(lines) < 2:
        if "not a git repository" in r.stderr.lower():
            return None
        error = (r.stderr.strip().splitlines() or [f"exit {r.returncode}"])[-1]
        raise GitUnavailable(f"git rev-parse failed in {folder} ({error})")
    code, branch = git_read(folder, "symbolic-ref", "-q", "--short", "HEAD", ok=(0, 1))   # 1: a detached HEAD
    return Repo(lines[0], os.path.realpath(lines[1]), branch.strip() if code == 0 and branch.strip() else None)


def project_common():
    """The shared git folder of this project's repository, or None."""
    r = repo(str(ROOT))
    return r.common if r else None


def in_project(r):
    """True when the Repo `r` is this project's repository, any of its worktrees included."""
    common = project_common()
    return r is not None and common is not None and r.common == common


def answers(folder):
    """The top-level answers of `folder`'s .copier-answers.yml, as text, or {} when it has none."""
    try:
        text = pathlib.Path(folder, ".copier-answers.yml").read_text(encoding="utf-8")
    except (OSError, TypeError):
        return {}
    return {m.group(1): m.group(2).strip().strip("'\"")
            for m in re.finditer(r"^([A-Za-z_][A-Za-z0-9_]*):[ \t]*(.*?)[ \t]*$", text, re.M)}


def default_branch(*folders):
    """The default branch, from the first of `folders` whose .copier-answers.yml names it, then from
    the remote's HEAD, then main or master if the repository has that branch (as
    tools/make_delivery.py finds it); None when unknown."""
    for f in folders:
        value = answers(f).get("default_branch")
        if value:
            return value
    for f in folders:
        code, out = git(f, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
        if code == 0 and out.strip().startswith("origin/"):
            return out.strip()[len("origin/"):]
    for name in ("main", "master"):
        if any(git(f, "show-ref", "--verify", "-q", f"refs/heads/{name}")[0] == 0 for f in folders):
            return name
    return None


def paths_module():
    """tools/project_paths.py of this project: the tracking files' paths."""
    sys.path.insert(0, str(ROOT / "tools"))
    import project_paths  # noqa: E402  the one home of the live files' paths
    return project_paths


# --- the checks of this hook -----------------------------------------------------------------

BROWSER = re.compile(r"mozilla/", re.I)
ADDRESS = re.compile(r"^https?://", re.I)
# For each fetch program: its short options that take a value, the short option of the
# User-Agent and of a header, and its long options that take the next word as their value.
FETCH = {
    "curl": (set("AbcCdDeEFHKmoPrtTuUwxXyYzQ"), "A", "H", {
        "--user-agent", "--header", "--url", "--referer", "--proxy", "--preproxy", "--doh-url", "--output",
        "--output-dir", "--config", "--data", "--data-raw", "--data-binary", "--data-urlencode", "--data-ascii",
        "--json", "--form", "--form-string", "--user", "--proxy-user", "--write-out", "--request", "--cookie",
        "--cookie-jar", "--dump-header", "--upload-file", "--max-time", "--connect-timeout", "--range", "--cert",
        "--cacert", "--key", "--retry", "--retry-delay", "--retry-max-time", "--max-redirs", "--time-cond",
        "--limit-rate", "--resolve", "--connect-to", "--interface", "--ftp-port", "--continue-at", "--speed-time",
        "--speed-limit", "--telnet-option", "--quote", "--max-filesize", "--variable"}),
    "wget": (set("OoaPtTweiBQlADXIRU"), "U", None, {
        "--user-agent", "--header", "--output-document", "--output-file", "--append-output", "--directory-prefix",
        "--tries", "--timeout", "--wait", "--execute", "--input-file", "--base", "--referer", "--quota", "--level",
        "--accept", "--reject", "--domains", "--exclude-directories", "--include-directories", "--post-data",
        "--post-file", "--body-data", "--body-file", "--method", "--user", "--password", "--load-cookies",
        "--save-cookies", "--http-user", "--http-password", "--limit-rate"}),
}
COPIER_VALUE = {"-a", "--answers-file", "--ask", "-c", "--context-lines", "-d", "--data", "--data-file", "-o",
                "--conflict", "-r", "--vcs-ref", "-s", "--skip", "-x", "--exclude", "--completions"}
COPIER_SHORT_VALUE = set("acdorsx")
UPDATES = {"update", "recopy"}
BASE_UPDATE_BRANCH = "wip/base-update"
STARTED = time.monotonic()
ROBOTS_BUDGET = 50   # seconds for every robots check of one call, inside the hook's 60
ROBOTS_LEAST = 5     # an address left with less time than this is not checked


def fetch_parts(call, k):
    """(a browser's User-Agent is sent, [addresses], an address the hook cannot read) of the curl
    or wget call whose program is word k."""
    tool = os.path.basename(call.words[k])
    short_value, agent_short, header_short, long_value = FETCH[tool]
    args = call.words[k + 1:]
    agents, headers, addresses, unknown = [], [], [], False
    j = 0
    while j < len(args):
        a = args[j]
        j += 1
        if a.startswith("--"):
            name, value = a.split("=", 1) if "=" in a else (a, None)
            if name in long_value and value is None and j < len(args):
                value = args[j]
                j += 1
            if value is None:
                continue
            value = make_word(value, a.dynamic or getattr(value, "dynamic", False))
            if name == "--user-agent":
                agents.append(value)
            elif name == "--header":
                headers.append(value)
            elif name == "--url":
                if ADDRESS.match(value) and not value.dynamic:
                    addresses.append(str(value))
                else:
                    unknown = True
            continue
        if a.startswith("-") and len(a) > 1:
            for n, ch in enumerate(a[1:], start=1):
                if ch in short_value:
                    value = a[n + 1:]
                    if not value and j < len(args):
                        value = args[j]
                        j += 1
                    value = make_word(value, getattr(value, "dynamic", False) or a.dynamic)
                    if ch == agent_short:
                        agents.append(value)
                    elif ch == header_short:
                        headers.append(value)
                    break
            continue
        if ADDRESS.match(a) and not a.dynamic:
            addresses.append(str(a))
        elif a.dynamic:
            unknown = True
    for h in headers:
        if re.match(r"\s*user-agent\s*:", h, re.I):
            agents.append(make_word(h.split(":", 1)[1], h.dynamic))
    browser = any(BROWSER.search(ua) or ua.dynamic for ua in agents)
    return browser, addresses, unknown or not addresses


def robots(address):
    """(exit code, last printed line) of the robots check on one address, within the time the call's
    budget leaves it: exit 3 when no time is left."""
    left = ROBOTS_BUDGET - (time.monotonic() - STARTED)
    if left < ROBOTS_LEAST:
        return 3, "no time left"
    script = ROOT / "tools" / "robots_check.py"
    if not script.is_file():
        return 1, "tools/robots_check.py is missing from this project"
    try:   # the check stops itself within --seconds; the timeout only bounds a check that does not
        r = subprocess.run([sys.executable, str(script), "--seconds", str(max(1, int(left) - 2)), address],
                           capture_output=True, text=True, timeout=left)
    except subprocess.TimeoutExpired:
        return 3, "no answer within the time left"
    lines = (r.stdout.strip() or r.stderr.strip()).splitlines()
    return r.returncode, lines[-1] if lines else f"exit {r.returncode}"


def check_fetch(call):
    """The reason to refuse a fetch with a browser's User-Agent, or None."""
    k = find(call, set(FETCH))
    if k is None:
        return None
    browser, addresses, unknown = fetch_parts(call, k)
    if not browser:
        return None
    if unknown:
        return ("Refused: this curl or wget call sends a browser's User-Agent, and the hook cannot read every web "
                "address it fetches: one is held in a shell variable, or none starts with http:// or https://. "
                "Write each address in full in the command, so that the robots check runs on it first (the skill "
                "web-research, section 3.1).")
    for address in addresses:
        code, line = robots(address)
        if code == 3:
            return (f"Refused: this call's robots checks ran out of the {ROBOTS_BUDGET} seconds the hook gives them "
                    f"in all, before the check of {address} could answer ({line}). Fetch one address per call, so "
                    "that each check has the whole time.")
        if code != 0:
            return (f"Refused: the robots check, python3 tools/robots_check.py '{address}', answered: {line}. "
                    "A retry with browser headers runs only where robots.txt allows it (the skill web-research, "
                    "section 3.1). Do not retry: go to step 3 of the skill's escalation order, and search for the "
                    "primary source.")
    return None


def copier_parts(args):
    """(trust, pretend, {name: value} of each --data, [data files], [positional words]) of copier's words."""
    trust = pretend = False
    data, files, positional = {}, [], []
    j = 0
    while j < len(args):
        a = args[j]
        j += 1
        if not a.startswith("-") or a == "-":
            positional.append(a)
            continue
        if a.startswith("--"):
            name, value = a.split("=", 1) if "=" in a else (a, None)
        else:
            name = value = None
            for n, ch in enumerate(a[1:], start=1):
                if ch == "n":
                    pretend = True
                if ch in COPIER_SHORT_VALUE:
                    name, value = "-" + ch, a[n + 1:] or None
                    break
            if name is None:
                continue
        if name in COPIER_VALUE and value is None:
            value = args[j] if j < len(args) else ""
            j += 1
        if name in ("--trust", "--UNSAFE"):
            trust = True
        elif name == "--pretend":
            pretend = True
        elif name in ("-d", "--data") and value and "=" in value:
            key, val = value.split("=", 1)
            data[key.strip()] = make_word(val.strip(), getattr(value, "dynamic", False) or a.dynamic)
        elif name == "--data-file" and value:
            files.append(value if isinstance(value, Word) else make_word(value, a.dynamic))
    return trust, pretend, data, files, positional


def copier_call(call):
    """(subcommand, the words after it) of the copier program in the call, or None when it has none."""
    k = find(call, {"copier"})
    if k is None:
        return None
    rest = call.words[k + 1:]
    for j, w in enumerate(rest):
        if not w.startswith("-"):
            return str(w), rest[j + 1:]
    return "", []


class Unreadable(ValueError):
    """A value of a copier call that the hook cannot read, e.g., a data file it cannot open."""


def new_tracking(data, files, target):
    """The tracking mode the update sets, or None when it sets none. Raises Unreadable when the value
    is held in a shell variable, or a data file cannot be read."""
    if "tracking" in data:
        if data["tracking"].dynamic:
            raise Unreadable("the value of -d tracking is held in a shell variable")
        return str(data["tracking"])
    for f in files:
        path = folder_of(target, f)
        if path is None:
            raise Unreadable(f"the data file {f} is held in a shell variable")
        try:
            text = pathlib.Path(path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            raise Unreadable(f"the data file {path} cannot be read ({type(e).__name__})") from None
        m = re.search(r"^tracking:\s*['\"]?(\w+)", text, re.M)
        if m:
            return m.group(1)
    return None


def check_copier(call):
    """(the reason to refuse a copier call or None, True when the owner is to be asked)."""
    found = copier_call(call)
    if found is None:
        return None, False
    sub, args = found
    trust, pretend, data, files, positional = copier_parts(args)
    ask = trust and sub in UPDATES     # the owner is asked at an update or a recopy; a copy goes ahead
    if sub not in UPDATES or pretend:
        return None, ask
    target = folder_of(call.folder, positional[-1]) if positional else call.folder
    if target is None:
        return ("Refused: the hook cannot read the folder this copier update runs in, e.g., it is held in a shell "
                "variable. Write the folder as a literal path (cd /path/to/project && copier update ...), so that "
                "the hook can check its branch."), ask
    r = repo(target)
    if r is None:
        return None, ask
    reasons = []
    default = default_branch(target, str(ROOT))
    if r.branch and r.branch == default:
        reasons.append(f"Refused: copier {sub} would run on the branch {r.branch}, the default branch. A base update "
                       f"runs on the branch {BASE_UPDATE_BRANCH}, never on the default branch (the skill base-update, "
                       f"section 2, step 1). Create {BASE_UPDATE_BRANCH} in a worktree, and run the update there.")
    try:
        mode = new_tracking(data, files, target)
    except Unreadable as e:
        reasons.append(f"Refused: the hook cannot read whether this copier {sub} changes the tracking: {e}. Write "
                       "the value in the command, or the data file as a literal path to a file that exists.")
        mode = None
    if mode in ("full", "light") and mode != answers(target).get("tracking"):
        needed = paths_module().todo() if mode == "light" else paths_module().state()
        code, _ = git(r.top, "cat-file", "-e", f"HEAD:{needed}")
        if code != 0:
            reasons.append(f"Refused: this update changes the tracking to {mode}, and {needed}, the file of that "
                           "tracking, is not committed. The update deletes the files of the old tracking. First run "
                           f"python3 tools/switch_tracking.py --to {mode}, commit what it writes, then run the update "
                           "(the skill base-update, section 2, step 11).")
    return (" ".join(reasons) or None), ask


# --- item 4: a run of the whole suite by hand ---------------------------------------------------

TESTS_FOLDER = "tests"   # the folder of the suite's tests, in the base and in each project made from it
# The words that narrow a run of a command of the suite's list to a part of the suite, or make it run no test:
# pytest's selections, a second -m (its marks) among them, and its collection, help and version.
NARROWING = {"-k", "-m", "--deselect", "--ignore", "--ignore-glob", "--lf", "--last-failed", "--collect-only",
             "--co", "-h", "--help", "--version"}
SUITE_ACT = "Bash suite run"
SUITE_RUN = ("Refused: this command runs the project's whole suite by hand. It runs {command}, a command of the "
             "suite's list, tools/suite.json, in {top}. Run the suite through its runner, which tests the last "
             "commit in a copy of its own and records the run for the merge check: python3 tools/run_suite.py, as a "
             "tracked background task of the session (the Bash tool with run_in_background), given a time limit of "
             "{hours} hours; or python3 tools/run_suite.py --background, detached, for a run that may pass that "
             "limit or a tool without tracked tasks. The runner refuses a folder that holds changes no commit "
             "holds, so commit first. A run narrowed to named test files, test names or a -k selection goes ahead, "
             "and so does a run in a folder outside this project's repository, e.g., a clone in a scratch folder.")


@functools.lru_cache(maxsize=None)
def suite_commands():
    """Each command line of the suite's list, tools/suite.json, as a tuple of words split as the runner splits
    it; () when tools/suite_record.py or tools/run_suite.py is missing, or the list is empty, missing or cannot
    be read. The runner and the merge check refuse a list that cannot be read, with its error."""
    tools = ROOT / "tools"
    if not (tools / "suite_record.py").is_file() or not (tools / "run_suite.py").is_file():
        return ()
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import suite_record  # noqa: E402  the list's one reader
    try:
        listed = suite_record.commands(ROOT)
    except ValueError:
        return ()
    found = []
    for line in listed:
        try:
            found.append(tuple(shlex.split(line)))
        except ValueError:   # a line the runner cannot split either: its run fails there, with the error
            continue
    return tuple(found)


def added_words(words, command):
    """The words a call adds to one command of the list, or None when it does not run that command: from its
    program on, read by its base name, the call holds each word of the command in its order."""
    program = os.path.basename(command[0])
    k = next((k for k, w in enumerate(words) if not w.dynamic and os.path.basename(w) == program), None)
    if k is None:
        return None
    rest, added = list(command[1:]), []
    for w in words[k + 1:]:
        if rest and not w.dynamic and w == rest[0]:
            rest.pop(0)
        else:
            added.append(w)
    return None if rest else added


def whole_run(added, folder, top):
    """True when the words a call adds to a command of the list leave it a run of the whole suite (item 4)."""
    folders = []
    for w in added:
        if w.dynamic:
            return False
        if w.startswith("-"):
            if (w.split("=", 1)[0] if w.startswith("--") else w[:2]) in NARROWING:
                return False
            continue
        path = folder_of(folder, w)
        if path is None or "::" in w or w.endswith(".py"):
            return False
        if os.path.isdir(path):
            folders.append(os.path.realpath(path))
        elif os.path.exists(path) or "/" in w:
            return False
    whole = {os.path.realpath(top), os.path.realpath(os.path.join(top, TESTS_FOLDER))}
    return all(f in whole for f in folders or [os.path.realpath(folder)])


def check_suite_run(call):
    """Item 4: (the reason to refuse a run of the whole suite by hand, the top folder of the repository it runs
    in), or (None, None)."""
    if call.folder is None:
        return None, None
    for command in suite_commands():
        added = added_words(call.words, command)
        if added is None:
            continue
        r = repo(call.folder)
        if r is None or not in_project(r):
            return None, None
        if whole_run(added, call.folder, r.top):
            import run_suite  # noqa: E402  beside suite_record.py: the time limit of a tracked start
            return SUITE_RUN.format(command=shlex.join(command), top=r.top,
                                    hours=run_suite.TRACKED_LIMIT // 3600), r.top
    return None, None


UNPARSABLE = ("Refused: the hook cannot parse this command ({error}), so it cannot check the copier, curl or wget "
              "calls in it, nor a run of the suite. The shell refuses only the line that holds such a fault, and "
              "runs the lines before it. Close each quote and bracket, or split the command, then run it again.")
NO_GIT = ("Refused by the Bash guard, .claude/hooks/guard_bash.py: git gave it no answer ({error}), so it cannot "
          "read the repository of this copier call or run of the suite. Run the call again once git answers; if "
          "git is missing or keeps failing, tell the owner.")
FAULT = ("Refused by the Bash guard, .claude/hooks/guard_bash.py: it failed inside its own checks, or its input is "
         "broken ({error}). It refuses each call it cannot check. The guard does not stop the Edit and Write "
         "tools: if it refuses every Bash call, repair .claude/hooks/guard_bash.py with them, and tell the owner "
         "what failed.")
ASK = ("This copier update passes --trust, which lets the base run code of its own (tasks, migrations, extensions). "
       "--trust needs the owner's yes (the skill base-update, section 1): allowing this call gives it.")


def acts_of(call):
    """[(the act, the folder it acts in or None)] of the calls this hook checks in one simple command:
    "Bash copier <subcommand>" with its target folder's repository, "Bash curl" or "Bash wget"."""
    out = []
    found = copier_call(call)
    if found is not None:
        sub, args = found
        positional = copier_parts(args)[4]
        target = folder_of(call.folder, positional[-1]) if positional else call.folder
        r = repo(target) if sub in UPDATES and target else None
        out.append((f"Bash copier {sub}".rstrip(), r.top if r else target))
    k = find(call, set(FETCH))
    if k is not None:
        out.append((f"Bash {os.path.basename(call.words[k])}", None))
    return out


def verdict(data):
    """(the reason to refuse the call or None, True when the owner is to be asked, [(act, folder, its reason
    or None)] for the hooks' log) for one hook input. Every Bash command is read: a program's name may be
    written in a form the reader reads and a look at the raw text misses, e.g., with quotes inside it. A
    fault of its own raises; main()'s caller refuses the call."""
    if data.get("tool_name") != "Bash":
        return None, False, []
    ti = data.get("tool_input")
    command = ti.get("command") if isinstance(ti, dict) else None
    if not isinstance(command, str):
        raise ValueError("the Bash call's input holds no command text")
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else None
    try:
        found = calls(command, cwd)
    except Unparsable as e:   # the shell runs the lines before a broken one: refused, not passed
        reason = UNPARSABLE.format(error=e)
        return reason, False, [(None, None, reason)]
    reasons, ask, acts = [], False, [(None, None, None)]   # the first: the input's own act, for an earlier parse refusal
    for call in found:
        refused, asked = check_copier(call)
        ask = ask or asked
        fetch = check_fetch(call)
        suite, top = check_suite_run(call)
        for reason in (fetch, refused, suite):
            if reason and reason not in reasons:
                reasons.append(reason)
        for act, folder in acts_of(call):
            acts.append((act, folder, fetch if act.startswith(("Bash curl", "Bash wget")) else refused))
        if suite:
            acts.append((SUITE_ACT, top, suite))
    return (" ".join(reasons) or None), ask, acts


def log(data, acts):
    """Write each act's refusal, or its pass after a refusal, to the hooks' log (tools/hook_log.py). An input
    without a session id is not logged. A log that cannot be loaded or written is said on stderr; the
    answer stays as it is."""
    session = data.get("session_id")
    if not isinstance(session, str) or not session:
        return
    try:
        tools = ROOT / "tools"
        if str(tools) not in sys.path:
            sys.path.insert(0, str(tools))
        import hook_log
    except Exception as error:
        print(f"The hooks' log could not be written ({type(error).__name__}: {error}).", file=sys.stderr)
        return
    for act, folder, reason in acts:
        if hook_log.record("guard_bash", data, reason, ROOT, act=act, repo=folder) is not None:
            return   # the failed write is said once


def fault(data, error):
    """Write the hook's own error to the hooks' log as a fault, and return the code to end with."""
    tools = ROOT / "tools"
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import hook_log
    return hook_log.fault("guard_bash", data, error, ROOT, default=2)


def main():
    data = json.load(sys.stdin)
    if not isinstance(data, dict) or not isinstance(data.get("tool_name"), str):
        raise ValueError("the hook's input is not a JSON object with a tool_name")
    try:
        reason, ask, acts = verdict(data)
    except GitUnavailable as error:   # no answer from git is no repository read: refused, and logged as a fault
        print(NO_GIT.format(error=error), file=sys.stderr)
        return fault(data, error)
    log(data, acts)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    if ask:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                                 "permissionDecisionReason": ASK}}))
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
            code = hook_log.fault("guard_bash", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"guard_bash: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
