#!/usr/bin/env python3
"""PostToolUse and PostToolUseFailure hook on WebFetch: after a page refuses the fetch, the robots check is run.

When a page refuses a WebFetch (401, 403 or 429), the hook runs the skill web-research's robots
check itself, python3 tools/robots_check.py <url> (its docstring gives the rules), and adds what it
found: the site's robots.txt allows the retry with a browser's headers (the check's code 0;
the skill web-research, section 3), or permission is not confirmed (its code 1): no retry,
go to the skill's next step. Both come before giving up on the page. Any other result (a page
read, a timeout, a page not found) gets no note.

A refusal reaches the hook in two ways:
- A refused page is not a failed call. Claude Code gives Claude a text as the fetch's result,
  e.g., "The server returned HTTP 403 Forbidden.", and runs PostToolUse. The hook reads that
  text at the start of a text in tool_response (SHOWN). Texts of this form were seen in use
  for 401, 403 and 429, on Claude Code 2.1.345.
- A fetch that throws runs PostToolUseFailure. The hook reads its error (REFUSED: "403",
  "401", "429" or "forbidden").

Its input (Claude Code's hooks page, "PostToolUseFailure input" and "PostToolUse input"):
tool_input.url, and tool_response or error. Its output goes back as
"hookSpecificOutput.additionalContext". It never blocks. An input of another shape than the
page documents is a fault of the hook: Claude sees its error next to the fetch's result, and
the log keeps it (tools/hook_log.py, fault()). A result with no text to read lets the fetch go
unchecked; the log keeps that as a skip (skipped()).
"""
import io
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
REFUSED = re.compile(r"\b(403|401|429)\b|forbidden", re.I)   # in the error of a fetch that threw
SHOWN = re.compile(r"The server returned HTTP (401|403|429)\b")   # a refused page's result, as seen in use
SECONDS = 45


def texts(value, depth=0):
    """Every text in a tool's result: the result itself when it is a text, else the texts in its
    object or list, three levels down at most."""
    if isinstance(value, str):
        return [value]
    if depth >= 3:
        return []
    if isinstance(value, dict):
        value = list(value.values())
    return [t for v in value for t in texts(v, depth + 1)] if isinstance(value, list) else []


def refused(data):
    """True when the page refused the fetch, False when not, None when the result holds no text to read."""
    if data.get("hook_event_name") == "PostToolUseFailure":
        error = data.get("error")
        if not isinstance(error, str):
            raise ValueError(f"input not as documented: error is {type(error).__name__}, not text")
        return bool(REFUSED.search(error))
    found = texts(data.get("tool_response"))
    if not found:
        return None
    return any(SHOWN.match(t.lstrip()) for t in found)


def note(url, root=ROOT):
    if not re.match(r"https?://", url):
        return None
    script = pathlib.Path(root) / "tools" / "robots_check.py"
    try:
        r = subprocess.run([sys.executable, str(script), url], capture_output=True, text=True, timeout=SECONDS)
        code, said = r.returncode, (r.stdout + r.stderr).strip()[-400:]
    except (OSError, subprocess.SubprocessError) as e:
        code, said = None, type(e).__name__
    head = f"The page refused the fetch. The hook ran the robots check, python3 tools/robots_check.py '{url}': "
    if code == 0:
        return head + (f"exit 0, robots.txt allows the retry. Retry with a browser's headers, as the skill web-research, "
                       f"section 3, says, before giving up on the page. It said: {said}")
    if code == 1:
        return head + (f"exit 1, permission is not confirmed. Do not retry: go to the skill web-research's next step "
                       f"(section 3). It said: {said}")
    return head + f"it could not decide ({said or 'no output'}). Run it yourself before any retry."


def main():
    data = json.load(sys.stdin)   # not JSON: a fault, said by the handler below
    if not isinstance(data, dict):
        raise ValueError(f"input not as documented: a JSON object was expected, not {type(data).__name__}")
    event = data.get("hook_event_name")
    if data.get("tool_name") != "WebFetch" or event not in ("PostToolUse", "PostToolUseFailure"):
        return
    given = data.get("tool_input")
    url = given.get("url") if isinstance(given, dict) else None
    if not isinstance(url, str):
        raise ValueError("input not as documented: tool_input.url is not text")
    was = refused(data)
    if was is None:
        sys.path.insert(0, str(ROOT / "tools"))
        import hook_log
        hook_log.skipped("after_fetch", data, "the fetch's result holds no text, so a refusal could not be read", ROOT)
        return
    text = note(url) if was else None
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        main()
        code = 0
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("after_fetch", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"after_fetch: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
