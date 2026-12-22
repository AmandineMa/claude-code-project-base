"""Tests of .claude/hooks/after_fetch.py: after a WebFetch refused with a 403, 401 or 429, the
hook runs the robots check and says what it found; any other result gets no note. The robots
check is a stand-in here (no network): exit 0 for a host that allows, 1 otherwise.

The inputs and where each comes from:
- The input's fields are the hooks page's (tests/hook_input.py): "PostToolUse input" and
  "PostToolUseFailure input".
- A refused page's result is the text Claude Code gave as the result of a WebFetch of
  https://httpbin.org/status/403, /401, /429 and /404, seen in use on Claude Code 2.1.345 (SEEN):
  no error flag, so PostToolUse runs. The page leaves the shape of WebFetch's tool_response
  undocumented and the shape was not seen, so each test gives the text both alone and in an object.
- The errors of a fetch that throws (PostToolUseFailure) are made up: no fetch that threw was
  seen in use, and the page documents error only as "String describing what went wrong".
"""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

import hook_input

ROOT = pathlib.Path(__file__).resolve().parents[1]
STAND_IN = ("import sys\nprint('checked', sys.argv[1])\n"
            "sys.exit(0 if sys.argv[1].startswith('https://allows.example') else 1)\n")
TAIL = ("\n\nThe response body was not retrieved. If this URL requires authentication, use an authenticated tool "
        "(e.g. `gh` for GitHub, or an MCP-provided fetch tool) instead of WebFetch.")
SEEN = {code: f"The server returned HTTP {code} {reason}.{TAIL}" for code, reason in
        ((403, "Forbidden"), (401, "Unauthorized"), (429, "Too Many Requests"), (404, "Not Found"))}
SHAPES = [lambda text: text, lambda text: {"result": text}]   # the text alone; in an object (a shape assumed)
LOG = pathlib.Path(".claude/state/hook_log.jsonl")


def project(tmp_path):
    (tmp_path / ".claude" / "hooks").mkdir(parents=True)
    shutil.copy(ROOT / ".claude/hooks/after_fetch.py", tmp_path / ".claude/hooks/after_fetch.py")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "robots_check.py").write_text(STAND_IN, encoding="utf-8")
    shutil.copy(ROOT / "tools" / "hook_log.py", tmp_path / "tools" / "hook_log.py")
    return tmp_path / ".claude/hooks/after_fetch.py"


def run(hook, data):
    """(exit code, the note, error output, the hooks' log rows)."""
    r = subprocess.run([sys.executable, str(hook)], input=data if isinstance(data, str) else json.dumps(data),
                       capture_output=True, text=True)
    log = hook.parents[2] / LOG
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
    note = json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else {}
    return r.returncode, note, r.stderr, rows


def fetched(url, response):
    return hook_input.post_tool_use("WebFetch", given={"url": url, "prompt": "read it"}, response=response)


def failed(url, error):
    return hook_input.post_tool_use_failure("WebFetch", given={"url": url, "prompt": "read it"}, error=error)


@pytest.mark.parametrize("shape", SHAPES, ids=["text", "object"])
@pytest.mark.parametrize("code", [403, 401, 429])
def test_a_refused_page_runs_the_robots_check_and_says_its_answer(tmp_path, code, shape):
    hook = project(tmp_path)
    exit_code, note, err, rows = run(hook, fetched("https://allows.example/page", shape(SEEN[code])))
    assert (exit_code, err, rows) == (0, "", [])
    assert note["hookEventName"] == "PostToolUse"
    assert "exit 0, robots.txt allows the retry" in note["additionalContext"]
    assert "checked https://allows.example/page" in note["additionalContext"]
    _, note, _, _ = run(hook, fetched("https://refuses.example/page", shape(SEEN[code])))
    assert "exit 1, permission is not confirmed. Do not retry" in note["additionalContext"]


@pytest.mark.parametrize("response", [SEEN[404], {"result": SEEN[404]},
                                      "The page lists the API's endpoints.",
                                      {"result": "A page that quotes it: The server returned HTTP 403 Forbidden."}],
                         ids=["404-text", "404-object", "a-page-read", "the-words-inside-a-page"])
def test_another_result_gets_no_note(tmp_path, response):
    assert run(project(tmp_path), fetched("https://allows.example/page", response)) == (0, {}, "", [])


def test_a_fetch_that_throws_runs_the_robots_check_too(tmp_path):
    hook = project(tmp_path)
    _, note, _, _ = run(hook, failed("https://allows.example/page", "Request failed with status code 403"))
    assert note["hookEventName"] == "PostToolUseFailure"
    assert "exit 0, robots.txt allows the retry" in note["additionalContext"]
    _, note, _, _ = run(hook, failed("https://refuses.example/page", "403 Forbidden"))
    assert "exit 1, permission is not confirmed. Do not retry" in note["additionalContext"]


@pytest.mark.parametrize("error", ["Request timed out", "Request failed with status code 404"])
def test_another_failure_gets_no_note(tmp_path, error):
    assert run(project(tmp_path), failed("https://allows.example/page", error)) == (0, {}, "", [])


@pytest.mark.parametrize("data, said", [
    (dict(fetched("https://allows.example/page", SEEN[403]), tool_input="https://allows.example/page"),
     "ValueError: input not as documented: tool_input.url is not text"),
    (dict(failed("https://allows.example/page", "403"), error=403),
     "ValueError: input not as documented: error is int, not text"),
], ids=["tool_input-a-text", "error-a-number"])
def test_input_not_as_documented_is_a_logged_fault(tmp_path, data, said):
    code, note, err, rows = run(project(tmp_path), data)
    assert (code, note) == (2, {}) and f"after_fetch: the hook itself failed ({said})" in err
    assert [(r["hook"], r["result"], r["check"]) for r in rows] == [("after_fetch", "fault", said)]


def test_input_not_json_or_not_an_object_is_a_fault(tmp_path):
    hook = project(tmp_path)
    for data in ("not json", "[1]"):
        code, note, err, rows = run(hook, data)
        assert (code, note, rows) == (2, {}, []) and "after_fetch: the hook itself failed" in err, data
        assert "Not logged: its input gives no session id." in err


def test_a_result_with_no_text_is_a_logged_skip(tmp_path):
    code, note, err, rows = run(project(tmp_path), fetched("https://allows.example/page", {"code": 403}))
    assert (code, note) == (0, {}) and "after_fetch: skipped its check" in err
    assert [(r["hook"], r["result"]) for r in rows] == [("after_fetch", "skipped")]
    assert rows[0]["check"] == "the fetch's result holds no text, so a refusal could not be read"


def test_another_tool_or_event_is_silent(tmp_path):
    hook = project(tmp_path)
    assert run(hook, hook_input.post_tool_use("WebSearch")) == (0, {}, "", [])
    assert run(hook, dict(fetched("https://allows.example/page", SEEN[403]), hook_event_name="PreToolUse")) == \
        (0, {}, "", [])


def test_registered_after_a_fetch_and_after_a_failed_one():
    hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
    for event in ("PostToolUse", "PostToolUseFailure"):
        groups = [g for g in hooks[event] if g.get("matcher") == "WebFetch"]
        assert any("after_fetch.py" in h["command"] for g in groups for h in g["hooks"]), event
