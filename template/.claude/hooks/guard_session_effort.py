#!/usr/bin/env python3
"""PreToolUse hook on the tool that opens a fresh Claude Code session: the call opens it on this session's model
and effort level, or on a model or level that the owner chose for it.

The rule it holds is records/RULES.md, section 5, item 5, on the model and the effort level of a fresh session.
A call that sets no effort leaves the new session on the tool's default level, not on this session's.

The tool. Claude Code names each tool of an MCP server mcp__<server>__<tool> (Claude Code's hooks page,
"Match MCP tools"). In a cloud session, the tool that opens a session is
mcp__claude-code-remote__create_session. Its input may set "model" and "effort". The model is a family name,
one of FAMILIES, or an exact model ID; left out, the new session takes the model of the session that calls
(the tool's own description). The effort is one of LEVELS (tools/next_session.py), lowest first. The hook
checks every tool whose whole name SESSION_TOOL matches, whatever the server is called. Its settings entry
has the matcher ^mcp__.+__create_session$. Claude Code reads a matcher as a regular expression when it holds
a character other than a letter, a digit, "_", "-", a space, "," or "|" (the hooks page, "Matcher
patterns"). A call of any other tool goes through, unread.

What it checks. A call goes through when both hold:
  - its "effort" is the target level: the one the owner named, else this session's;
  - its "model" fits the target model: the one the owner named, else this session's. A family name fits each
    ID of that family, e.g., "opus" fits "claude-opus-5-5"; an ID fits only itself; case is set aside. A
    call that sets no model keeps this session's model, so it fits unless the owner named another.
The owner's choice is the record of tools/next_session.py for this session (the input's "session_id"). The
hook checks that record again on each call, against the transcript, with the command's own check
(next_session.problem()). A record that fails the check is not used, and the refusal says why.

Where it reads this session's model and effort. The level is the "level" of the "effort" object in the hook's
input (the hooks page, "Common input fields"). Where the input has none, the level is the top-level "effort"
of the newest main-thread reply in the transcript that carries a known level. The model is the "model" of
the newest main-thread reply whose usage gives a size (tools/transcript.py, reply_tokens()), read from its
"message", else from the row itself. A main-thread reply is a row whose "type" is "assistant" and whose
"isSidechain" is not true. The hook reads the input's "transcript_path" through tools/transcript.py, and only
when a check needs it. Claude Code documents neither field of the transcript. The hook relies on the form
this project's transcripts show, and finds no level or no model once that form changes. Where a target
cannot be read:
  - a call that sets no effort is still refused, and a call that sets a level goes through;
  - a call that names a model goes through;
  - a call that sets no model, while the owner named one, is refused unless this session's model is read and
    fits the owner's;
  - the hook writes a skip into the hooks' log, saying what it could not compare (tools/hook_log.py,
    skipped()).

Exit 0: the call goes through. Exit 2: the call is refused, and Claude reads the reason from stderr (the
hooks page, "Exit code 2"). A refusal, and a pass that follows one, go into the hooks' log. An input it
cannot read, or an error in this code, also exits 2. Its settings entry sets "onFailure": "block", so the
call is refused as well when the hook cannot start or runs out of time.

Limits. The level in the input is the one in force as the hook runs. It may be a skill's, an agent's or an
ultrathink turn's level, and the hook then asks for that level. Two IDs of one model, e.g., one with a suffix
and one without, do not fit each other. A record of the owner's choice holds for every call of its session,
until a new record replaces it, and shows only that the owner's words name its model or level
(tools/next_session.py, its limits). A tool of another MCP server that is also named create_session is checked in
the same way. A session with no tool that opens sessions gives the hook nothing to match; the rules file's
sentence for that case stands. Where the project's hooks do not run (tools/check_hooks.py), set the model and
the effort by hand in each call that opens a session, as this docstring's checks say.
"""
import io
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
NAME = "guard_session_effort"
SESSION_TOOL = re.compile(r"mcp__.+__create_session")     # the whole tool name, whatever the server's
FAMILIES = ("opus", "sonnet", "haiku")                    # the family names the session tool's "model" takes
RULE = "records/RULES.md, section 5, item 5"
HOW_TO_RECORD = ("If the owner named another model or effort level for the next session, record their words first: "
                 "python3 tools/next_session.py --model <model> --effort <level> --words \"<the whole of their "
                 "message or card answer>\", with only what they named")


class Refused(Exception):
    pass


class Session:
    """What the hook reads of this session, each read once and only when a check needs it."""

    def __init__(self, data):
        self.data, self.found = data, {}

    def path(self):
        """The hook input's "transcript_path", or None when it names none."""
        path = self.data.get("transcript_path")
        return path if isinstance(path, str) and path else None

    def rows(self):
        """(the transcript's rows, None), or (None, why they cannot be read)."""
        if "rows" not in self.found:
            path = self.path()
            if path is None:
                self.found["rows"] = None, "the hook input names no transcript"
            else:
                import transcript   # tools/transcript.py, the one reader of a session's transcript
                try:
                    self.found["rows"] = transcript.read_rows(path), None
                except OSError as error:
                    self.found["rows"] = None, f"the transcript {path} cannot be read ({type(error).__name__}: {error})"
        return self.found["rows"]

    def newest(self, take, what):
        """(the first value `take` gives, newest main-thread reply first, None), or (None, why there is none)."""
        rows, why = self.rows()
        if rows is None:
            return None, why
        for row in reversed(rows):
            value = take(row) if row.get("type") == "assistant" and not row.get("isSidechain") else None
            if value is not None:
                return value, None
        return None, f"no reply of the main thread in the transcript {self.path()} carries {what}"

    def level(self, levels):
        """(this session's effort level, None), or (None, why it cannot be read): the hook input's, else the
        transcript's. Undocumented by Claude Code in the transcript: see the module's docstring."""
        effort = self.data.get("effort")
        if isinstance(effort, dict) and effort.get("level") in levels:
            return effort["level"], None
        if self.path() is None:
            return None, "the hook input gives no effort level and no transcript"
        return self.newest(lambda row: row["effort"] if row.get("effort") in levels else None, "a known effort level")

    def model(self):
        """(this session's model, None), or (None, why it cannot be read): the transcript's. Undocumented by Claude
        Code: see the module's docstring."""
        import transcript

        def take(row):
            message = row.get("message") if isinstance(row.get("message"), dict) else {}
            value = message.get("model") if isinstance(message.get("model"), str) else row.get("model")
            return value.strip() if transcript.reply_tokens(row) and isinstance(value, str) and value.strip() else None
        return self.newest(take, "a model with its size")


def family(name):
    """The family of a model's name: the name itself when it is one of FAMILIES, else the one family whose name stands
    in it as a word, e.g., "opus" in "claude-opus-5-5"; None when none or several do."""
    name = name.strip().casefold()
    if name in FAMILIES:
        return name
    found = [f for f in FAMILIES if re.search(rf"(?<![a-z]){f}(?![a-z])", name)]
    return found[0] if len(found) == 1 else None


def fits(asked, target):
    """True when the model `asked` is the model `target`: the same name, case set aside, or a family name and an ID
    of that family."""
    a, t = asked.strip().casefold(), target.strip().casefold()
    if a == t:
        return True
    if a in FAMILIES:
        return family(t) == a
    return t in FAMILIES and family(a) == t


def owner_choice(session, ns):
    """(the owner's choice for the next session, None); (None, why the record of it is not used); or (None, None)
    when this session has none. `ns` is tools/next_session.py."""
    entry, why = ns.read(ROOT, session.data.get("session_id"))
    if entry is None:
        return None, why and f"the record of the owner's choice is not used: {why}"
    rows, why = session.rows()
    why = ns.problem(entry, rows) if rows is not None else f"the transcript gives no words to check it against: {why}"
    return (entry, None) if why is None else (None, f"the record of the owner's choice is not used: {why}")


def tail(unused):
    """The end of a refusal that names another target than the call: why a record was not used, how to record the
    owner's choice, and the rule."""
    return f"{' ' + unused[0].upper() + unused[1:] + '.' if unused else ''} {HOW_TO_RECORD} ({RULE})."


def check_effort(asked, choice, unused, session, levels):
    """Raises Refused when the call's effort is not the target level; returns why the target could not be read
    (a skip), or None."""
    named = choice.get("effort") if choice else None
    target, why = (named, None) if named else session.level(levels)
    whose = "the level the owner named for the next session" if named else "the level of this session"
    again = (f"Call it again with \"effort\" set to \"{target}\", {whose}" if target else
             "Call it again with \"effort\" set to the level this session runs on")
    if asked is None or asked == "":
        raise Refused(f"this call opens a fresh session and sets no effort, so the new session would run on the "
                      f"tool's default level. {again} ({RULE}).")
    if asked not in levels:
        raise Refused(f"the effort {json.dumps(asked)} is none of {', '.join(levels)}. {again} ({RULE}).")
    if target is not None and asked != target:
        side = "lower" if levels.index(asked) < levels.index(target) else "higher"
        raise Refused(f"this call opens a fresh session on the effort \"{asked}\", {side} than \"{target}\", {whose}. "
                      + (f"{again} ({RULE})." if named else f"{again}.{tail(unused)}"))
    return None if target is not None else f"could not compare the effort levels: {why}"


def check_model(asked, choice, unused, session):
    """Raises Refused when the call's model does not fit the target model; returns why the target could not be
    read (a skip), or None."""
    named = choice.get("model") if choice else None
    if asked is None:
        if named is None:
            return None   # the new session keeps this session's model
        own, _ = session.model()
        if own is not None and fits(own, named):
            return None
        raise Refused(f"this call sets no model, so the new session would keep the model of this session"
                      f"{f' ({own})' if own else ''}, and the owner named \"{named}\" for it. Call it again with "
                      f"\"model\" set to \"{named}\" ({RULE}).")
    if not isinstance(asked, str) or not asked.strip():
        raise Refused(f"the model {json.dumps(asked)} is no model's name. Call it again with no \"model\", so that the "
                      f"new session keeps the model of this session ({RULE}).")
    if named is not None:
        if fits(asked, named):
            return None
        raise Refused(f"this call opens a fresh session on the model \"{asked}\", and the owner named \"{named}\" for "
                      f"it. Call it again with \"model\" set to \"{named}\" ({RULE}).")
    own, why = session.model()
    if own is None:
        return f"could not compare the models: {why}"
    if fits(asked, own):
        return None
    raise Refused(f"this call opens a fresh session on the model \"{asked}\", not on \"{own}\", the model of this "
                  f"session. Call it again with no \"model\", so that the new session keeps the model of this "
                  f"session.{tail(unused)}")


def check(data):
    """Raises Refused when the call breaks the rule, ValueError when its input cannot be read. Returns why it
    could not compare a model or a level (a skip), or None."""
    asked = data.get("tool_input")
    if not isinstance(asked, dict):
        raise ValueError("the hook's input has no tool_input object")
    import next_session   # tools/next_session.py: the levels and the record of the owner's choice
    session = Session(data)
    choice, unused = owner_choice(session, next_session)
    skips = [check_effort(asked.get("effort"), choice, unused, session, next_session.LEVELS),
             check_model(asked.get("model"), choice, unused, session)]
    return "; ".join(s for s in skips if s) or None


def log(data, reason, skip=None):
    """The refusal, a pass after one, or a skip, in the hooks' log (tools/hook_log.py). A log that cannot be
    loaded is said on the error output; the hook's answer stays."""
    try:
        import hook_log
    except Exception as error:   # said, never swallowed
        print(f"{NAME}: the hooks' log could not be loaded ({type(error).__name__}: {error}).", file=sys.stderr)
        return
    if skip:
        hook_log.skipped(NAME, data, skip, ROOT)
    hook_log.record(NAME, data, reason, ROOT)


DATA = {}


def main():
    """The reason of a skip, or None; raises Refused or another error (see check())."""
    data = json.loads(sys.stdin.read())
    if not isinstance(data, dict) or not isinstance(data.get("tool_name"), str):
        raise ValueError("the hook's input is not a JSON object with a tool_name")
    DATA.update(data)
    return check(data) if SESSION_TOOL.fullmatch(data["tool_name"]) else None


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        SKIP = main()
    except Refused as refusal:
        log(DATA, str(refusal))
        print(f"Refused by the guard on a fresh session's model and effort: {refusal}", file=sys.stderr)
        sys.exit(2)
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        print(f"Refused by the guard on a fresh session's model and effort: the hook itself failed, or its input is broken "
              f"({type(error).__name__}: {error}).", file=sys.stderr)
        try:
            import hook_log
            code = hook_log.fault(NAME, RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"{NAME}: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' log "
                  f"({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
        sys.exit(code)
    if DATA and SESSION_TOOL.fullmatch(DATA["tool_name"]):
        log(DATA, None, SKIP)
    sys.exit(0)
