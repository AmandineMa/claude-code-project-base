"""Tests of .claude/hooks/web_search_notice.py: a search result is a lead, not a source.

The input is the hooks page's "PostToolUse input" for WebSearch (tests/hook_input.py); the search
result's text and the broken inputs are made up: a text that is not JSON, a list, and an object cut
short."""
import json
import pathlib
import shutil
import subprocess
import sys

import hook_input

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude" / "hooks" / "web_search_notice.py"


def run(data, hook=HOOK):
    return subprocess.run([sys.executable, str(hook)], input=data, capture_output=True, text=True)


def test_adds_the_notice_next_to_the_result():
    r = run(json.dumps(hook_input.post_tool_use("WebSearch", response="Links: ...")))
    out = json.loads(r.stdout)
    assert (r.returncode, r.stderr) == (0, "")
    assert out["hookSpecificOutput"]["hookEventName"] == "PostToolUse"
    assert "not the pages" in out["hookSpecificOutput"]["additionalContext"]


def test_bad_input_gets_the_notice_and_is_a_logged_fault(tmp_path):
    """Input that is not a JSON object is a fault, said to Claude with the notice (exit 2 after a tool);
    the log keeps it when the text still gives a session id."""
    (tmp_path / ".claude" / "hooks").mkdir(parents=True)
    (tmp_path / "tools").mkdir()
    hook = tmp_path / ".claude" / "hooks" / "web_search_notice.py"
    shutil.copy(HOOK, hook)
    shutil.copy(ROOT / "tools" / "hook_log.py", tmp_path / "tools" / "hook_log.py")
    cut = json.dumps(hook_input.post_tool_use("WebSearch", response="Links: ..."))[:120]
    for data, said in (("not json", "not JSON"), ("[1]", "a JSON object was expected, not list"), (cut, "not JSON")):
        r = run(data, hook)
        assert r.returncode == 2, data
        assert "not the pages" in json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
        assert f"web_search_notice: the hook itself failed (ValueError: input not as documented: {said}" in r.stderr
    rows = [json.loads(x) for x in (tmp_path / ".claude/state/hook_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(x["session"], x["hook"], x["result"]) for x in rows] == [(hook_input.SESSION, "web_search_notice", "fault")]
    assert rows[0]["check"].startswith("ValueError: input not as documented: not JSON")


def test_registered_on_websearch():
    hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
    groups = [g for g in hooks["PostToolUse"] if g.get("matcher") == "WebSearch"]
    assert any("web_search_notice.py" in h["command"] for g in groups for h in g["hooks"])
