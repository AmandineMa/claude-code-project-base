#!/usr/bin/env python3
"""PostToolUse hook for WebSearch: a search result is a lead, not a source.

WebSearch returns a summary written by a model from search snippets, not the pages
themselves. A statement taken from such a summary can be wrong about the very page it
cites. This hook puts the rule next to every search result, where it applies.
The hook never blocks. If it fails, the search result comes without the notice but with
the hook's error, which the log counts (tools/hook_log.py, fault()). When its input is not a
JSON object, unlike the hooks page's "PostToolUse input", the notice comes with the error.
"""
import io
import json
import pathlib
import sys

NOTICE = (
    "This WebSearch result is a model-written summary of search snippets, not the pages. "
    "None of its statements is verified. A fact from it may be stated to the owner, or put "
    "in a document, only after the page itself has been opened (WebFetch, the browser, Claude Code's "
    "agent web-fetch, or curl) "
    "and the passage read; otherwise it is labelled unverified. Every URL cited in a reply "
    "must be one that was opened. The Stop hook checks this."
)


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError as error:
        data = error
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PostToolUse",
        "additionalContext": NOTICE,
    }}))
    if isinstance(data, ValueError):
        raise ValueError(f"input not as documented: not JSON ({data}); the notice was given")
    if not isinstance(data, dict):
        raise ValueError(f"input not as documented: a JSON object was expected, not {type(data).__name__}; "
                         "the notice was given")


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
            code = hook_log.fault("web_search_notice", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"web_search_notice: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
