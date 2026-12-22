"""Tests of .claude/hooks/guard_session_effort.py: a call of the tool that opens a fresh session sets this
session's effort level, neither lower nor higher, and names no model but this session's; or it opens the
session on the model and effort that a record of the owner's words names (tools/next_session.py). The
session's level comes from the hook input's "effort" object, else from the session's transcript, and its
model from the transcript; where neither gives a level, only a call that sets no effort is refused, and
where none gives a model, a named model goes through; each such skip goes into the hooks' log. Any other
tool goes through.

Each test copies the hook, tools/transcript.py, tools/next_session.py, tools/relaunch.py and the hooks' log,
tools/hook_log.py, into a fake project and feeds the hook the page's PreToolUse input (tests/hook_input.py),
with the session tool's fields that the hook's docstring names and, where a test gives one, the page's common
input field "effort". The transcript's rows are made up in the form the hook's docstring describes.
"""
import importlib.util
import json
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import hook_input  # noqa: E402
from test_relaunch import card, said  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOOK = ".claude/hooks/guard_session_effort.py"
TOOL = "mcp__claude-code-remote__create_session"
UNSET = object()


def project(tmp_path):
    root = tmp_path / "proj"
    for rel in (HOOK, "tools/transcript.py", "tools/hook_log.py", "tools/next_session.py", "tools/relaunch.py"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, root / rel)
    return root


def reply(effort, sidechain=False, model="claude-opus-5-5", tokens=1000):
    """A main-thread reply of a transcript, as this project's transcripts show it (the hook's docstring): its
    "effort" at the top, its "model" and its usage in its message."""
    return {"type": "assistant", "isSidechain": sidechain, "effort": effort,
            "message": {"role": "assistant", "model": model, "usage": {"input_tokens": tokens},
                        "content": [{"type": "text", "text": "Done."}]}}


def transcript(root, *rows):
    path = root / "transcript.jsonl"
    path.write_text("".join(r if isinstance(r, str) else json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def record(root, entry, session="s1"):
    """The record of the owner's choice, as tools/next_session.py writes it."""
    path = root / ".claude/state/next_session.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({session: entry}) if isinstance(entry, dict) else entry, encoding="utf-8")


def call(root, effort=UNSET, level="high", tool=TOOL, path=None, raw=None, drop=(), model=UNSET):
    """(exit code, stderr) of the hook on one call. `effort` is the call's ("high" when not given, None for no
    field); `model` the call's (no field when not given); `level` is this session's, the input's "effort"
    object (None: no such object); `path` the transcript (by default one that does not exist); `drop` the
    input fields left out."""
    given = {"prompt": "Resume from the records.", "title": "Fresh session"}
    if effort is not None:
        given["effort"] = "high" if effort is UNSET else effort
    if model is not UNSET:
        given["model"] = model
    data = hook_input.pre_tool_use(tool, given, session="s1", cwd=root, transcript=path or root / "none.jsonl")
    if level is not None:
        data["effort"] = {"level": level}   # the hooks page, "Common input fields"
    for field in drop:
        data.pop(field)
    r = subprocess.run([sys.executable, str(root / HOOK)], input=raw if raw is not None else json.dumps(data),
                       capture_output=True, text=True)
    assert r.stdout == ""
    return r.returncode, r.stderr


def log_rows(root):
    path = root / ".claude/state/hook_log.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


@pytest.mark.parametrize("effort", [None, ""])
def test_a_call_that_sets_no_effort_is_refused(tmp_path, effort):
    code, err = call(project(tmp_path), effort)
    assert code == 2 and "Refused by the guard on a fresh session's model and effort: this call opens a fresh " \
                         "session and sets no effort" in err
    assert 'set to "high", the level of this session (records/RULES.md, section 5, item 5).' in err


@pytest.mark.parametrize("effort, level, side", [("medium", "high", "lower"), ("low", "high", "lower"),
                                                 ("high", "xhigh", "lower"), ("xhigh", "max", "lower"),
                                                 ("low", "medium", "lower"), ("xhigh", "high", "higher"),
                                                 ("max", "high", "higher"), ("medium", "low", "higher")])
def test_a_call_below_or_above_this_session_s_level_is_refused(tmp_path, effort, level, side):
    code, err = call(project(tmp_path), effort, level)
    assert code == 2 and f'on the effort "{effort}", {side} than "{level}", the level of this session. ' \
                         f'Call it again with "effort" set to "{level}", the level of this session. If the owner ' \
                         'named another model or effort level for the next session, record their words first: ' \
                         'python3 tools/next_session.py' in err


@pytest.mark.parametrize("level", ["low", "medium", "high", "xhigh", "max"])
def test_a_call_at_this_session_s_level_passes(tmp_path, level):
    root = project(tmp_path)
    assert call(root, level, level) == (0, "")
    assert log_rows(root) == [], "a pass with no refusal before it is not logged"


@pytest.mark.parametrize("effort", ["High", "ultra", 5])
def test_an_effort_that_is_no_level_is_refused(tmp_path, effort):
    code, err = call(project(tmp_path), effort)
    assert code == 2 and f"the effort {json.dumps(effort)} is none of low, medium, high, xhigh, max" in err


def test_without_the_input_s_level_the_transcript_gives_it(tmp_path):
    """The newest main-thread reply that carries a known level; an agent's reply, a row of another type, a
    half-written line and an unknown level are passed over. The input's level, where it has one, comes first."""
    root = project(tmp_path)
    path = transcript(root, reply("medium"), reply("xhigh"), reply("max", sidechain=True), reply("ultra"),
                      {"type": "user", "effort": "max"}, '{"type": "assistant", "effo\n')
    code, err = call(root, "high", None, path=path)
    assert code == 2 and 'lower than "xhigh", the level of this session' in err
    code, err = call(root, "max", None, path=path)
    assert code == 2 and 'higher than "xhigh", the level of this session' in err
    assert call(root, "xhigh", None, path=path) == (0, "")
    assert call(root, "low", "low", path=path) == (0, ""), "the input's level comes first"


@pytest.mark.parametrize("case", ["no file", "no level in it", "no transcript named", "an unknown level"])
def test_where_no_level_can_be_read_only_a_call_with_no_effort_is_refused_and_the_skip_is_logged(tmp_path, case):
    root = project(tmp_path)
    path = transcript(root, reply(None), {"type": "user"}) if case == "no level in it" else None
    level = {"level": "ultra"} if case == "an unknown level" else None
    drop = ("transcript_path",) if case in ("no transcript named", "an unknown level") else ()
    args = dict(path=path, drop=drop)

    def run(effort):
        if level is None:
            return call(root, effort, None, **args)
        data = hook_input.pre_tool_use(TOOL, {"effort": effort} if effort else {}, session="s1", cwd=root)
        data["effort"] = level
        for field in drop:
            data.pop(field)
        return call(root, raw=json.dumps(data))

    code, err = run(None)
    assert code == 2 and 'set to the level this session runs on (records/RULES.md' in err
    code, err = run("low")
    why = {"no file": f"the transcript {root / 'none.jsonl'} cannot be read (FileNotFoundError",
           "no level in it": f"no reply of the main thread in the transcript {path} carries a known effort level",
           "no transcript named": "the hook input gives no effort level and no transcript",
           "an unknown level": "the hook input gives no effort level and no transcript"}[case]
    assert code == 0 and err.startswith("guard_session_effort: skipped its check: could not compare the effort "
                                        f"levels: {why}"), err
    rows = log_rows(root)
    assert [r["result"] for r in rows] == ["refused", "skipped", "passed"]
    assert rows[1]["check"].startswith(f"could not compare the effort levels: {why[:60]}")


@pytest.mark.parametrize("model, passes", [("sonnet", False), ("claude-sonnet-4-5", False), ("haiku", False),
                                           ("claude-opus-4-1", False), (" ", False), (5, False),
                                           ("opus", True), ("Opus", True), ("claude-opus-5-5", True),
                                           ("CLAUDE-OPUS-5-5", True), (UNSET, True)])
def test_a_named_model_of_another_family_or_id_is_refused_and_the_same_one_or_none_passes(tmp_path, model, passes):
    """This session's model is the newest main-thread reply's that gives its size: an agent's reply and an error
    notice with no usage are passed over. A family name fits each ID of its family; an ID fits only itself."""
    root = project(tmp_path)
    path = transcript(root, reply("high", model="claude-haiku-4-5"), reply("high"),
                      reply("high", sidechain=True, model="claude-sonnet-4-5"),
                      reply("high", model="<synthetic>", tokens=0))
    code, err = call(root, "high", path=path, model=model)
    if passes:
        assert (code, err) == (0, ""), err
    elif isinstance(model, str) and model.strip():
        assert code == 2 and (f'on the model "{model}", not on "claude-opus-5-5", the model of this session. Call it '
                              'again with no "model", so that the new session keeps the model of this session. If the '
                              'owner named another model') in err
    else:
        assert code == 2 and f"the model {json.dumps(model)} is no model's name" in err


def test_the_model_is_read_from_the_reply_itself_where_its_message_has_none(tmp_path):
    root = project(tmp_path)
    row = reply("high", model=None)
    row["model"] = "claude-sonnet-4-5"
    path = transcript(root, row)
    assert call(root, "high", path=path, model="sonnet") == (0, "")
    assert call(root, "high", path=path, model="opus")[0] == 2


@pytest.mark.parametrize("case", ["no file", "no model in it"])
def test_where_no_model_can_be_read_a_named_model_passes_and_the_skip_is_logged(tmp_path, case):
    root = project(tmp_path)
    path = transcript(root, reply("high", model=None), reply("high", tokens=0)) if case == "no model in it" else None
    assert call(root, "high", path=path) == (0, ""), "no model: the new session keeps this session's"
    code, err = call(root, "high", path=path, model="sonnet")
    why = {"no file": f"the transcript {root / 'none.jsonl'} cannot be read (FileNotFoundError",
           "no model in it": f"no reply of the main thread in the transcript {path} carries a model with its size"}[case]
    assert code == 0 and err.startswith(f"guard_session_effort: skipped its check: could not compare the models: {why}")
    assert [r["result"] for r in log_rows(root)] == ["skipped"]


# The owner's choice: a message that names a model and a level other than this session's, which runs on opus, high.
CHOICE = "Open the next session on Sonnet, effort max."


def chosen(root, entry, *rows):
    record(root, {"recorded": "2026-01-01T10:00:00Z", **entry})
    return transcript(root, said("Go on."), said(CHOICE), *rows, reply("high"))


@pytest.mark.parametrize("effort, model, passes", [("max", "sonnet", True), ("max", "claude-sonnet-4-5", True),
                                                   ("high", "sonnet", False), ("xhigh", "sonnet", False),
                                                   ("max", "opus", False), ("max", UNSET, False)])
def test_a_record_of_the_owner_s_words_lets_exactly_what_they_named_through(tmp_path, effort, model, passes):
    root = project(tmp_path)
    path = chosen(root, {"model": "sonnet", "effort": "max", "words": CHOICE})
    code, err = call(root, effort, path=path, model=model)
    if passes:
        assert (code, err) == (0, ""), err
    elif effort != "max":
        assert code == 2 and (f'on the effort "{effort}", lower than "max", the level the owner named for the next '
                              'session. Call it again with "effort" set to "max", the level the owner named for the '
                              'next session (records/RULES.md') in err
    elif model is UNSET:
        assert code == 2 and ('this call sets no model, so the new session would keep the model of this session '
                              '(claude-opus-5-5), and the owner named "sonnet" for it') in err
    else:
        assert code == 2 and 'on the model "opus", and the owner named "sonnet" for it' in err


def test_a_record_that_names_the_level_alone_keeps_this_session_s_model(tmp_path):
    root = project(tmp_path)
    words = "Run the next one on MAX please"
    record(root, {"model": None, "effort": "max", "words": words})
    path = transcript(root, said(words), reply("high"))
    assert call(root, "max", path=path) == (0, "")
    assert call(root, "max", path=path, model="opus") == (0, "")
    assert call(root, "max", path=path, model="sonnet")[0] == 2
    assert call(root, "high", path=path)[0] == 2, "the owner named max"


@pytest.mark.parametrize("case", ["a part of a message", "a card's question", "words that do not name the level",
                                  "another session's", "no words", "an unknown level", "a broken record"])
def test_a_record_that_does_not_hold_is_not_used_and_the_refusal_says_why(tmp_path, case):
    root = project(tmp_path)
    question = "Open the next session on sonnet, effort max?"
    entry = {"model": "sonnet", "effort": "max", "words": {
        "a part of a message": "on Sonnet, effort max", "a card's question": question,
        "words that do not name the level": "Yes"}.get(case, CHOICE)}
    path = chosen(root, entry, *card(question, "Yes"))
    if case == "another session's":
        record(root, entry, session="s0")
    elif case == "no words":
        record(root, {**entry, "words": " "})
    elif case == "an unknown level":
        record(root, {**entry, "effort": "ultra"})
    elif case == "a broken record":
        record(root, "{not json")
    code, err = call(root, "max", path=path, model="sonnet")
    assert code == 2 and 'on the effort "max", higher than "high", the level of this session' in err
    why = {"a part of a message": 'the words "on Sonnet, effort max" are not the whole of any message the owner sent',
           "a card's question": f'the words "{question}" are not the whole of any message the owner sent',
           "words that do not name the level": 'the owner\'s words do not name the model "sonnet" or the effort level '
                                               '"max"',
           "another session's": "If the owner named another model",
           "no words": "it quotes no words of the owner",
           "an unknown level": 'the effort "ultra" is none of low, medium, high, xhigh, max',
           "a broken record": "cannot be read (JSONDecodeError"}[case]
    assert why in err, err
    assert ("The record of the owner's choice is not used" in err) is (case != "another session's")
    assert call(root, "high", path=path) == (0, ""), "this session's level and model still pass"


@pytest.mark.parametrize("tool", ["Agent", "Bash", "mcp__claude-code-remote__list_sessions", "create_session",
                                  "mcp__claude-code-remote__create_sessions", "xmcp__a__create_session"])
def test_any_other_tool_goes_through(tmp_path, tool):
    root = project(tmp_path)
    assert call(root, None, tool=tool) == (0, "")
    assert log_rows(root) == []


@pytest.mark.parametrize("raw", ["", "not json", "[]", json.dumps({"tool_name": TOOL}),
                                 json.dumps({"tool_name": TOOL, "tool_input": 5}), json.dumps({"tool_name": 5})])
def test_a_broken_input_is_refused(tmp_path, raw):
    code, err = call(project(tmp_path), raw=raw)
    assert code == 2 and "the hook itself failed, or its input is broken" in err


def test_its_own_error_is_a_logged_fault_and_the_input_s_level_needs_no_transcript(tmp_path):
    """A planted error in tools/transcript.py: the hook loads it only where a check needs the transcript, i.e., where
    the input gives no level, where the call names a model, or where a record of the owner's choice is there."""
    root = project(tmp_path)
    (root / "tools/transcript.py").write_text("raise RuntimeError('planted')\n", encoding="utf-8")
    assert call(root, "high", "high") == (0, "")
    code, err = call(root, "high", "high", model="opus")
    assert code == 2 and "guard_session_effort: the hook itself failed (RuntimeError: planted)" in err
    (root / ".claude/state/hook_log.jsonl").unlink()
    code, err = call(root, "high", None)
    assert code == 2 and "guard_session_effort: the hook itself failed (RuntimeError: planted)" in err
    assert [(r["result"], r["session"]) for r in log_rows(root)] == [("fault", "s1")]


def test_a_refusal_and_the_pass_after_it_are_logged(tmp_path):
    root = project(tmp_path)
    assert call(root, None)[0] == 2
    assert call(root, "high") == (0, "")
    assert [(r["hook"], r["result"], r["act"]) for r in log_rows(root)] == [
        ("guard_session_effort", "refused", TOOL), ("guard_session_effort", "passed", TOOL)]


def test_a_log_it_cannot_load_is_said_and_the_refusal_stands(tmp_path):
    root = project(tmp_path)
    (root / "tools/hook_log.py").unlink()
    code, err = call(root, "low")
    assert code == 2 and "guard_session_effort: the hooks' log could not be loaded (ModuleNotFoundError" in err


def hook_module():
    spec = importlib.util.spec_from_file_location("guard_session_effort", ROOT / HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_wired_before_the_session_tool_whatever_the_server_and_blocks_on_failure():
    """The matcher, a regular expression to Claude Code (the hooks page, "Matcher patterns"), takes the names the
    hook's own pattern takes, and no other."""
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    entries = [e for e in settings["hooks"]["PreToolUse"]
               if any("guard_session_effort.py" in h.get("command", "") for h in e["hooks"])]
    assert len(entries) == 1 and entries[0]["matcher"] == "^mcp__.+__create_session$"
    assert all(h.get("onFailure") == "block" for h in entries[0]["hooks"])
    assert not any("guard_session_effort.py" in h.get("command", "") for event, groups in settings["hooks"].items()
                   if event != "PreToolUse" for g in groups for h in g["hooks"])
    pattern = hook_module().SESSION_TOOL
    for name, taken in [(TOOL, True), ("mcp__plugin_cc_remote__create_session", True), ("mcp__a__create_session", True),
                        ("create_session", False), ("mcp__a__create_sessions", False), ("xmcp__a__create_session", False),
                        ("mcp__a__list_sessions", False), ("Agent", False)]:
        assert bool(re.search(entries[0]["matcher"], name)) == taken == bool(pattern.fullmatch(name)), name


def test_the_levels_are_the_session_tool_s_lowest_first_and_the_families_its_model_s():
    spec = importlib.util.spec_from_file_location("next_session_levels", ROOT / "tools/next_session.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.LEVELS == ("low", "medium", "high", "xhigh", "max")
    hook = hook_module()
    assert hook.FAMILIES == ("opus", "sonnet", "haiku")
    assert [hook.family(n) for n in ("Opus", "claude-sonnet-4-5", "claude-3-5-haiku", "opus-sonnet", "gpt", "opusx")] \
        == ["opus", "sonnet", "haiku", None, None, None]
