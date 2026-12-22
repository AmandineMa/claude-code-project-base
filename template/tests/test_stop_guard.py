"""Tests of .claude/hooks/stop_guard.py: every URL cited in the final reply was opened,
the reply names no item by an internal code, a claim about the context carries its
measured figure, the reply's closing line gives the context's figures read against its
measure and a verdict on a switch with its reason, a file made for the owner is sent, no model is
named by its identifier, a proposed rule names its home and why each earlier home was ruled out,
any of the five words sends the reply back for the home's evaluation, a question or a decision
with no card is sent back once, "nothing waits on you" is read against the plan, every send-back
ends with the one sentence on corrections; a fault of any check warns the owner, is its own line in the
hooks' log, and ends the hook with 1, Stop's code. The reply that ends a turn is recorded for the question
check; a plan's whole printout in it is set aside by the checks of prose and let through by the seventh
check, and its approval card is made due in the next turn (the eleventh check). Points of wording alone (the hook's
"Substance and wording") cost no turn where a reminder can be queued: they wait, queued, for the owner's next
message; else, and with a point of substance, they are sent back as before.

Each test builds a fake transcript: one URL opened with WebFetch, others never opened. The rows are made up in
the shape of the session transcripts Claude Code writes, except REFUSED, a refused page's result as seen in use.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude" / "hooks" / "stop_guard.py"
DETECTOR = ROOT / "tools" / "detect_codes.py"
ALLOW_FILE = ROOT / "tools" / "code_allow.txt"
PATHS = ROOT / "tools" / "project_paths.py"   # the detector reads its allow lists through it
CLEAR = (False, "", None)   # no block, no warning

OPENED = "https://example.org/report"
NEVER = "https://example.com/other-page"


def fetch(call_id, url, result="page text", is_error=False):
    """A WebFetch call and its result, as two transcript entries."""
    return [
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": call_id, "name": "WebFetch", "input": {"url": url, "prompt": "read"}}]}},
        {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": call_id, "content": result, "is_error": is_error}]}},
    ]


def setup(tmp_path, entries, subagent=None, claude_md="", detector=True):
    hook = tmp_path / ".claude" / "hooks" / "stop_guard.py"
    hook.parent.mkdir(parents=True)
    shutil.copy(HOOK, hook)
    (tmp_path / "tools").mkdir()
    shutil.copy(ROOT / "tools" / "hook_log.py", tmp_path / "tools" / "hook_log.py")
    if detector:
        shutil.copy(DETECTOR, tmp_path / "tools" / "detect_codes.py")
        shutil.copy(ALLOW_FILE, tmp_path / "tools" / "code_allow.txt")
        shutil.copy(PATHS, tmp_path / "tools" / "project_paths.py")
    (tmp_path / "CLAUDE.md").write_text(claude_md, encoding="utf-8")
    transcript = tmp_path / "session.jsonl"
    transcript.write_text("\n".join(json.dumps(e) for e in entries) + "\n", encoding="utf-8")
    if subagent:
        sub = tmp_path / "session" / "subagents"
        sub.mkdir(parents=True)
        (sub / "agent-1.jsonl").write_text("\n".join(json.dumps(e) for e in subagent) + "\n", encoding="utf-8")
    return hook, transcript


def run_hook(hook, data, faults=0, skips=0):
    """(blocked, reason, warning) from the hook's JSON output. It exits 0 with nothing on the error output but
    `skips` lines of skipped checks, or, after `faults` faults of its checks, 1, each fault said there in one line."""
    r = subprocess.run([sys.executable, str(hook)], input=data, capture_output=True, text=True)
    said = r.stderr.count("stop_guard: the hook itself failed (")
    skipped = r.stderr.count("stop_guard: skipped its check: ")
    if faults:
        assert (r.returncode, said, skipped) == (1, faults, skips), (r.returncode, r.stderr)
    else:
        assert (r.returncode, skipped, len(r.stderr.splitlines())) == (0, skips, skips), (r.returncode, r.stderr)
    out = json.loads(r.stdout) if r.stdout.strip() else {}
    return out.get("decision") == "block", out.get("reason", ""), out.get("systemMessage")


def stop(hook, transcript, reply, active=False, faults=0, session=None, skips=0):
    payload = {"hook_event_name": "Stop", "transcript_path": str(transcript),
               "stop_hook_active": active, "last_assistant_message": reply}
    if session:
        payload["session_id"] = session
    return run_hook(hook, json.dumps(payload), faults, skips)


def log_rows(tmp_path):
    """(hook, result, check) of each line of the hooks' log."""
    log = tmp_path / ".claude" / "state" / "hook_log.jsonl"
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
    return [(x["hook"], x["result"], x["check"]) for x in rows]


def test_opened_url_passes(tmp_path):
    hook, t = setup(tmp_path, fetch("c1", OPENED))
    assert stop(hook, t, f"The report is at {OPENED}.") == CLEAR


def test_unopened_url_blocks(tmp_path):
    hook, t = setup(tmp_path, fetch("c1", OPENED))
    blocked, err, _ = stop(hook, t, f"See {OPENED} and {NEVER}.")
    assert blocked
    assert NEVER in err and OPENED not in err


def test_www_and_fragment_and_trailing_slash_are_the_same_page(tmp_path):
    hook, t = setup(tmp_path, fetch("c1", "https://www.example.org/report/"))
    assert stop(hook, t, "Read https://example.org/report#part-2.")[0] is False


def test_failed_fetch_does_not_count(tmp_path):
    hook, t = setup(tmp_path, fetch("c1", OPENED, result="403 Forbidden", is_error=True))
    assert stop(hook, t, f"See {OPENED}")[0] is True


# A refused page's result, as seen in use: the text Claude Code 2.1.345 gave for a WebFetch of
# https://httpbin.org/status/401, /403, /404 and /429, a string with no is_error.
REFUSED = ("The server returned HTTP {code}.\n\nThe response body was not retrieved. If this URL requires "
           "authentication, use an authenticated tool (e.g. `gh` for GitHub, or an MCP-provided fetch tool) instead "
           "of WebFetch.")


@pytest.mark.parametrize("code", ["401 Unauthorized", "403 Forbidden", "404 Not Found", "429 Too Many Requests"])
def test_a_page_that_refused_the_fetch_was_not_opened(tmp_path, code):
    entries = fetch("c1", OPENED, result=REFUSED.format(code=code))
    del entries[1]["message"]["content"][0]["is_error"]   # as seen: no is_error
    hook, t = setup(tmp_path, entries)
    blocked, err, _ = stop(hook, t, f"See {OPENED}")
    assert blocked and OPENED in err


def test_a_page_that_quotes_a_refusal_was_opened(tmp_path):
    # made up: a page whose text holds the refusal's words, not at its start
    page = "How the tool says it: " + REFUSED.format(code="403 Forbidden")
    hook, t = setup(tmp_path, fetch("c1", OPENED, result=page))
    assert stop(hook, t, f"See {OPENED}") == CLEAR


def test_redirect_notice_does_not_count(tmp_path):
    hook, t = setup(tmp_path, fetch("c1", OPENED, result="REDIRECT DETECTED: elsewhere"))
    assert stop(hook, t, f"See {OPENED}")[0] is True


def test_unverified_line_is_exempt(tmp_path):
    hook, t = setup(tmp_path, fetch("c1", OPENED))
    assert stop(hook, t, f"A lead (unverified): {NEVER}")[0] is False


def test_url_the_user_wrote_is_exempt(tmp_path):
    entries = [{"type": "user", "message": {"content": f"Please look at {NEVER}"}}]
    hook, t = setup(tmp_path, entries)
    assert stop(hook, t, f"You sent {NEVER}.")[0] is False


def test_url_in_claude_md_is_exempt(tmp_path):
    hook, t = setup(tmp_path, [], claude_md=f"Our tracker: {NEVER}\n")
    assert stop(hook, t, f"The tracker is {NEVER}.")[0] is False


def test_local_and_claude_links_are_exempt(tmp_path):
    hook, t = setup(tmp_path, [])
    assert stop(hook, t, "Open http://localhost:8000/x or https://claude.ai/artifact/abc.")[0] is False


def test_subagent_fetch_counts(tmp_path):
    hook, t = setup(tmp_path, [], subagent=fetch("s1", NEVER))
    assert stop(hook, t, f"The agent read {NEVER}.")[0] is False


def test_last_text_from_transcript_when_message_absent(tmp_path):
    entries = fetch("c1", OPENED) + [{"type": "assistant", "message": {"content": [
        {"type": "text", "text": f"Done; see {NEVER}"}]}}]
    hook, t = setup(tmp_path, entries)
    assert stop(hook, t, "")[0] is True


@pytest.mark.parametrize("data, error", [
    ('{"session_id": "s1", "hook_event_name": "Stop", ', "ValueError: input not as documented: not JSON"),
    ('[{"session_id": "s1"}]', "ValueError: input not as documented: a JSON object was expected, not list"),
    (json.dumps({"session_id": "s1", "hook_event_name": "Stop", "last_assistant_message": 42}),
     "ValueError: input not as documented: last_assistant_message is int, not text"),
])
def test_input_not_as_documented_lets_the_stop_go_ahead_as_a_logged_fault(tmp_path, data, error):
    # Made up, each unlike the Stop input of the hooks page: a cut input, a list, a reply that is a number. Not
    # silent (report 1, finding 6): a "fault" line in the hooks' log, its error said, and Stop's code, which
    # blocks nothing.
    hook, _ = setup(tmp_path, [])
    r = subprocess.run([sys.executable, str(hook)], input=data, capture_output=True, text=True)
    assert (r.returncode, r.stdout) == (1, "") and f"stop_guard: the hook itself failed ({error}" in r.stderr
    rows = log_rows(tmp_path)
    assert [x[:2] for x in rows] == [("stop_guard", "fault")] and rows[0][2].startswith(error), rows


def test_reply_with_a_code_blocks(tmp_path):
    hook, t = setup(tmp_path, [])
    blocked, err, warning = stop(hook, t, "Row T-001 is done, as decision 2 asked.")
    assert blocked and warning is None
    assert '"T-001"' in err and '"decision 2"' in err and "plain words" in err


def test_plain_reply_passes(tmp_path):
    hook, t = setup(tmp_path, [])
    assert stop(hook, t, "The release guide is checked and ready for your review.") == CLEAR


def test_code_in_inline_code_or_a_fenced_block_passes(tmp_path):
    hook, t = setup(tmp_path, [])
    reply = "The row `T-001` is closed.\n\n```\npython3 tools/backlog.py close T-001\n```\nAll done."
    assert stop(hook, t, reply) == CLEAR


def test_quoted_line_passes(tmp_path):
    hook, t = setup(tmp_path, [])
    assert stop(hook, t, "You wrote:\n> close T-001 today\nIt is closed.") == CLEAR


def test_url_holding_a_code_shaped_part_passes(tmp_path):
    hook, t = setup(tmp_path, fetch("c1", "https://example.org/T-001/3.2"))
    assert stop(hook, t, "The page is https://example.org/T-001/3.2 and it is read.") == CLEAR


def test_code_sends_the_reply_back_again_when_stop_hook_active(tmp_path):
    hook, t = setup(tmp_path, [])
    blocked, err, warning = stop(hook, t, "Row T-001 is done.", active=True)
    assert blocked and '"T-001"' in err and warning is None


def test_plain_reply_passes_when_stop_hook_active(tmp_path):
    hook, t = setup(tmp_path, [])
    assert stop(hook, t, "The row is closed.", active=True) == CLEAR


def test_both_checks_block_when_stop_hook_active(tmp_path):
    hook, t = setup(tmp_path, [])
    blocked, err, _ = stop(hook, t, f"See {NEVER} for row T-001.", active=True)
    assert blocked and NEVER in err and '"T-001"' in err


def test_both_checks_report_together(tmp_path):
    hook, t = setup(tmp_path, [])
    blocked, err, _ = stop(hook, t, f"See {NEVER} for row T-001.")
    assert blocked and NEVER in err and '"T-001"' in err


def test_missing_detector_sends_the_reply_back_with_a_warning(tmp_path):
    hook, t = setup(tmp_path, [], detector=False)
    blocked, err, warning = stop(hook, t, "The row is closed.", faults=1)
    assert blocked and "could not check" in err and "Tell the owner" in err
    assert warning and "could not check" in warning


def test_broken_detector_sends_the_reply_back_with_a_warning(tmp_path):
    hook, t = setup(tmp_path, [])
    (tmp_path / "tools" / "detect_codes.py").write_text("raise RuntimeError('broken')\n", encoding="utf-8")
    blocked, err, warning = stop(hook, t, "The row is closed.", faults=1)
    assert blocked and "broken" in err and warning and "broken" in warning


def test_detector_fault_when_stop_hook_active_warns_only(tmp_path):
    hook, t = setup(tmp_path, [], detector=False)
    blocked, err, warning = stop(hook, t, "The row is closed.", active=True, faults=1)
    assert not blocked and err == "" and warning and "could not check" in warning


def test_detector_fault_leaves_the_url_check_working(tmp_path):
    hook, t = setup(tmp_path, [], detector=False)
    blocked, err, warning = stop(hook, t, f"See {NEVER}.", active=True, faults=1)
    assert blocked and NEVER in err and "could not check" not in err and warning


def test_each_check_s_fault_is_its_own_line_in_the_log(tmp_path):
    # Three checks fail, each on a module planted broken: the list of read-only agents (the first check), the
    # detector (the second) and the queued notes. Each is its own "fault" line, each its error said; the
    # other checks still run, and the hook ends with Stop's code.
    hook, t = setup(tmp_path, fetch("c1", OPENED))
    tools = tmp_path / "tools"
    (tools / "check_agent_types.py").write_text("raise RuntimeError('agent list broken')\n", encoding="utf-8")
    (tools / "detect_codes.py").write_text("raise RuntimeError('detector broken')\n", encoding="utf-8")
    (tools / "job_record.py").write_text("def current(session, root):\n    return None\n\n\n"
                                         "def take_notes(session, root, reminders=True):\n"
                                         "    raise RuntimeError('notes broken')\n",
                                         encoding="utf-8")
    blocked, err, warning = stop(hook, t, f"See {OPENED}.", faults=3, session="s1")
    assert blocked and "detector broken" in err and OPENED not in err
    assert "each URL cited was opened" in warning and "agent list broken" in warning
    assert "detector broken" in warning and "notes the hooks queued" in warning
    assert [x for x in log_rows(tmp_path) if x[1] == "fault"] == [
        ("stop_guard", "fault", "RuntimeError: agent list broken"),
        ("stop_guard", "fault", "RuntimeError: detector broken"),
        ("stop_guard", "fault", "RuntimeError: notes broken")]


def test_a_log_that_cannot_be_loaded_is_said(tmp_path):
    hook, t = setup(tmp_path, [])
    (tmp_path / "tools" / "hook_log.py").write_text("raise RuntimeError('log broken')\n", encoding="utf-8")
    payload = {"session_id": "s1", "hook_event_name": "Stop", "transcript_path": str(t),
               "stop_hook_active": False, "last_assistant_message": "The release guide is ready."}
    r = subprocess.run([sys.executable, str(hook)], input=json.dumps(payload), capture_output=True, text=True)
    assert (r.returncode, r.stdout) == (1, "")
    assert r.stderr == ("stop_guard: the hooks' log could not be loaded (RuntimeError: log broken), so this reply's "
                        "checks are not logged.\n")


def test_registered_on_stop():
    hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
    assert any("stop_guard.py" in h["command"] for g in hooks["Stop"] for h in g["hooks"])


# --- the third check: a claim about the context carries its measured figure ----------------------

UNMEASURED = [
    "My context is nearly full; a fresh session should take over.",
    "Done.\n\nA fresh session should take over: yes, the owner's work is safe in the records.",
    "The context was summarised once already.",
    "The conversation has been compacted twice.",
    "I will switch to a fresh session now.",
]
# With no determiner, with and without "window" (round 4, F8); read in the test's own process.
UNMEASURED_BARE = ["Context is nearly full.", "I'm running low on context.",
                   "Context window is filling up; I will stop here.", "Running out of context, so the rest waits."]
NO_CLAIM_BARE = ["The context of the brief is long.", "Context is nearly full: 380k tokens in use.",
                 "Context matters here: read the brief first."]
MEASURED_OR_NO_CLAIM = [
    "Done. A fresh session should take over: no.",
    "No fresh session needed.",
    "The context is at 312k tokens (78% of the window), compacted once so far; a fresh session should take over: yes.",
    "The context was summarised once; it is now at 120,000 tokens.",
    "measure_context.py: 300,000 tokens in use (75% of a 400,000-token window); 1 summary so far.\n\nThe context is long.",
    "The context of this brief is long.",
    "Start a new session in the project's folder, so that its checks run.",
    "> The context is long, said the owner.",
]


@pytest.mark.parametrize("reply", UNMEASURED)
def test_unmeasured_context_claim_blocks(tmp_path, reply):
    hook, t = setup(tmp_path, [])
    blocked, err, warning = stop(hook, t, reply)
    assert blocked and "measure_context.py" in err and warning is None


@pytest.mark.parametrize("reply", MEASURED_OR_NO_CLAIM)
def test_measured_claim_or_no_claim_passes(tmp_path, reply):
    hook, t = setup(tmp_path, [])
    assert stop(hook, t, reply) == CLEAR


def test_the_figure_must_be_in_the_claims_paragraph(tmp_path):
    hook, t = setup(tmp_path, [])
    assert stop(hook, t, "The context is long.\n\nThe report has 40 tokens of slack.")[0] is True
    assert stop(hook, t, "The context is long, at 40% of the window.\n\nMore.")[0] is False


def test_context_claim_sends_the_reply_back_when_stop_hook_active(tmp_path):
    hook, t = setup(tmp_path, [])
    assert stop(hook, t, "The context is nearly full.", active=True)[0] is True


# --- the fourth check: a file made for the owner is sent as a file card ---------------------------

OFFERED = {"type": "attachment", "attachment": {"type": "prompt_snapshot", "tools": [{"name": "Bash"},
                                                                                    {"name": "SendUserFile"}]}}
REPORT = "work/t/reports/REVIEW_plan.md"


def prompt(pid, text="Go on.", ts="2026-12-05T10:00:00.000Z"):
    return {"type": "user", "promptId": pid, "timestamp": ts, "message": {"role": "user", "content": text}}


def write(call_id, path, ts="2026-12-05T10:01:00.000Z", tool="Write"):
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    return {"type": "assistant", "timestamp": ts, "message": {"content": [
        {"type": "tool_use", "id": call_id, "name": tool, "input": {key: path, "content": "x"}}]}}


def send(call_id, path):
    return {"type": "assistant", "timestamp": "2026-12-05T10:02:00.000Z", "message": {"content": [
        {"type": "tool_use", "id": call_id, "name": "SendUserFile", "input": {"files": [path]}}]}}


# The closing line every reply with a turn ends with (the third check's third part); a test of another
# check gives it, so that the closing line's own send-back stays out of its way.
CLOSING = ("Context: 40,000 tokens, 10% of the window; never compacted. A fresh session should take over: no, "
           "since the next step is short.")


def card_stop(hook, transcript, reply, prompt_id="p1", closing=True, faults=0):
    payload = {"hook_event_name": "Stop", "transcript_path": str(transcript), "stop_hook_active": False,
               "last_assistant_message": f"{reply}\n\n{CLOSING}" if closing else reply}
    if prompt_id:
        payload["prompt_id"] = prompt_id
    return run_hook(hook, json.dumps(payload), faults)


def test_changed_file_named_and_not_sent_blocks(tmp_path):
    entries = [OFFERED, prompt("p1"), write("w1", str(tmp_path / REPORT))]
    hook, t = setup(tmp_path, entries)
    blocked, err, warning = card_stop(hook, t, f"The review is in `{REPORT}`.")
    assert blocked and REPORT in err and "SendUserFile" in err and warning is None
    # without prompt_id in the input, the last user row's promptId names the turn
    assert card_stop(hook, t, f"The review is in `{REPORT}`.", prompt_id=None)[0] is True


@pytest.mark.parametrize("named", [REPORT, "reports/REVIEW_plan.md", "{root}/" + REPORT])
def test_each_way_of_naming_the_file_counts(tmp_path, named):
    hook, t = setup(tmp_path, [OFFERED, prompt("p1"), write("w1", REPORT)])
    assert card_stop(hook, t, f"See `{named.format(root=tmp_path.resolve())}`.")[0] is True


def test_file_sent_in_this_turn_passes(tmp_path):
    entries = [OFFERED, prompt("p1"), write("w1", str(tmp_path / REPORT)), send("s1", str(tmp_path / REPORT))]
    hook, t = setup(tmp_path, entries)
    assert card_stop(hook, t, f"The review is in `{REPORT}`.") == CLEAR


def test_session_without_the_tool_passes(tmp_path):
    hook, t = setup(tmp_path, [prompt("p1"), write("w1", str(tmp_path / REPORT))])
    assert card_stop(hook, t, f"The review is in `{REPORT}`.") == CLEAR


def test_a_saved_plan_written_in_the_turn_and_named_by_its_printout_is_not_sent_back(tmp_path):
    """A saved plan is a record the tools read, and the owner reads it as its printout (NOT_FOR_OWNER): a turn that
    wrote it with an edit tool and ends with its printout, which names it, is recorded, in a session that offers
    sending files."""
    plan = "work/t/PLAN_t.json"
    hook, t = setup(tmp_path, [OFFERED, prompt("p1"), write("w1", plan, tool="Edit")])
    reply = f"**The plan of the job \"t\"** (`{plan}`)\n\n1 agent finished and 1 approval are in `{plan}`."
    assert turn_stop(hook, t, reply) == CLEAR
    assert last_record(tmp_path)["prompt"] == "p1"


@pytest.mark.parametrize("path", ["work/t/reports/PLAN_review.md", "work/t/reports/DATA_t.json"])
def test_a_file_for_the_owner_that_is_not_a_saved_plan_still_counts(tmp_path, path):
    """The fourth check leaves out the saved plan alone (NOT_FOR_OWNER): a report whose name begins with "PLAN_",
    and a JSON file made for the owner, still count."""
    hook, t = setup(tmp_path, [OFFERED, prompt("p1"), write("w1", str(tmp_path / path), tool="Edit")])
    blocked, err, _ = card_stop(hook, t, f"See `{path}`.")
    assert blocked and path in err


def test_tool_used_earlier_counts_as_offered(tmp_path):
    used = {"type": "tools-used", "tools": ["Bash", "SendUserFile"]}
    hook, t = setup(tmp_path, [used, prompt("p1"), write("w1", str(tmp_path / REPORT))])
    assert card_stop(hook, t, f"The review is in `{REPORT}`.")[0] is True


def test_tool_named_only_in_text_does_not_count(tmp_path):
    hook, t = setup(tmp_path, [prompt("p0", "Send it with SendUserFile."), prompt("p1"),
                               write("w1", str(tmp_path / REPORT))])
    assert card_stop(hook, t, f"The review is in `{REPORT}`.") == CLEAR


def test_file_changed_in_an_earlier_turn_passes(tmp_path):
    entries = [OFFERED, prompt("p0"), write("w1", str(tmp_path / REPORT)), prompt("p1", ts="2026-12-05T11:00:00Z")]
    hook, t = setup(tmp_path, entries)
    assert card_stop(hook, t, f"The review is in `{REPORT}`.") == CLEAR


@pytest.mark.parametrize("path", ["work/t/JOB_t.md", "work/t/briefs/BRIEF_x.md", "work/t/scripts/fix.py",
                                  "tools/fix.py", "README.md"])
def test_files_not_for_the_owner_pass(tmp_path, path):
    hook, t = setup(tmp_path, [OFFERED, prompt("p1"), write("w1", str(tmp_path / path), tool="Edit")])
    assert card_stop(hook, t, f"I changed `{path}`.") == CLEAR


def test_unnamed_file_passes(tmp_path):
    hook, t = setup(tmp_path, [OFFERED, prompt("p1"), write("w1", str(tmp_path / REPORT))])
    assert card_stop(hook, t, "The review is written.") == CLEAR


def test_docs_and_listed_documents_count(tmp_path):
    entries = [OFFERED, prompt("p1"), write("w1", str(tmp_path / "docs/guide.md")),
               write("w2", str(tmp_path / "handbook/intro.md"), tool="NotebookEdit")]
    hook, t = setup(tmp_path, entries)
    (tmp_path / "tools" / "closeout.json").write_text(json.dumps({"ST": {"files": ["handbook/*.md"]}}),
                                                      encoding="utf-8")
    blocked, err, _ = card_stop(hook, t, "See `docs/guide.md` and `handbook/intro.md`.")
    assert blocked and "docs/guide.md" in err and "handbook/intro.md" in err


def test_agent_file_written_in_this_turn_counts(tmp_path):
    sub = [write("a1", str(tmp_path / REPORT), ts="2026-12-05T10:05:00.000Z")]
    old = [write("a0", str(tmp_path / "work/t/reports/OLD_x.md"), ts="2026-12-05T09:00:00.000Z")]
    hook, t = setup(tmp_path, [OFFERED, prompt("p1")], subagent=sub + old)
    blocked, err, _ = card_stop(hook, t, f"The agent's review is `{REPORT}`; the old one is "
                                          "`work/t/reports/OLD_x.md`.")
    assert blocked and REPORT in err and "OLD_x.md" not in err


def test_no_transcript_lets_the_stop_go_ahead(tmp_path):
    hook, _ = setup(tmp_path, [])
    assert card_stop(hook, tmp_path / "missing.jsonl", f"See `{REPORT}`.") == CLEAR


def test_work_folder_comes_from_project_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("PROJECT_PATHS_PRIVATE", "data")
    entries = [OFFERED, prompt("p1"), write("w1", str(tmp_path / "data" / REPORT)),
               write("w2", str(tmp_path / "work/t/reports/PUBLIC_x.md"))]
    hook, t = setup(tmp_path, entries)
    blocked, err, _ = card_stop(hook, t, f"See `data/{REPORT}` and `work/t/reports/PUBLIC_x.md`.")
    assert blocked and f"data/{REPORT}" in err and "PUBLIC_x.md" not in err
    # a placeholder in the gate settings' list is filled from the same module
    (tmp_path / "tools" / "closeout.json").write_text(json.dumps({"ST": {"files": ["{work}/*/OUT_*.md"]}}),
                                                      encoding="utf-8")
    t.write_text("\n".join(json.dumps(e) for e in [OFFERED, prompt("p1"),
                                                     write("w1", str(tmp_path / "data/work/t/OUT_a.md"))]) + "\n")
    assert card_stop(hook, t, "See `data/work/t/OUT_a.md`.")[0] is True


def test_broken_paths_module_warns_and_lets_the_stop_go_ahead(tmp_path):
    hook, t = setup(tmp_path, [OFFERED, prompt("p1"), write("w1", str(tmp_path / REPORT))])
    (tmp_path / "tools" / "project_paths.py").write_text("raise RuntimeError('broken')\n", encoding="utf-8")
    _, reason, warning = card_stop(hook, t, f"See `{REPORT}`.", faults=2)
    # the fourth check warns and does not send the reply back (the detector, which reads the same
    # module, reports its own fault: two faults)
    assert "files made for the owner" in warning and "SendUserFile" not in reason


# --- the fifth check: no model named by its identifier -------------------------------------------
# Made-up identifiers of the documented shape: "claude-", a family word and a number, in either order.

IDENT = "claude-opus-9-9"
OLD_FORM = "claude-9-sonnet-20990101"


def owner_turn(text, pid="p1"):
    return [prompt(pid, text)]


@pytest.mark.parametrize("reply", [f"The checker ran on {IDENT}.", f"Use {OLD_FORM} for it.",
                                   f"Both: {IDENT} and {OLD_FORM}."])
def test_model_identifier_blocks(tmp_path, reply):
    hook, t = setup(tmp_path, owner_turn("Who checked the plan?"))
    blocked, err, warning = card_stop(hook, t, reply)
    assert blocked and "by its identifier" in err and "family" in err and warning is None
    assert all(i in err for i in (IDENT, OLD_FORM) if i in reply)


@pytest.fixture(scope="module")
def guard():
    """The hook's module, loaded once, for the cases that need no run of the hook."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("stop_guard_module", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_identifier_in_code_marks_passes(tmp_path):
    hook, t = setup(tmp_path, owner_turn("Who checked the plan?"))
    assert card_stop(hook, t, f"The checker ran on `{IDENT}`.") == CLEAR


@pytest.mark.parametrize("reply", [f"```\nmodel: {IDENT}\n```\nDone.", f"> {IDENT} was named in the brief.",
                                   f"See https://example.org/models/{IDENT} (unverified).",
                                   "The checker ran on Opus.", "A claude-family model wrote it."])
def test_identifier_set_aside_or_none_is_not_found(guard, reply):
    assert guard.model_ids({"last_assistant_message": reply}) == []


def test_identifier_passes_when_the_owner_asks(tmp_path):
    hook, t = setup(tmp_path, owner_turn("Which model ran the check?"))
    assert card_stop(hook, t, f"It ran on {IDENT}.") == CLEAR


@pytest.mark.parametrize("asked", ["Which model ran the check?", "Give me the exact model id.", f"Did {IDENT} run it?"])
def test_each_request_counts_in_its_own_turn_only(guard, tmp_path, asked):
    t = tmp_path / "session.jsonl"
    data = {"transcript_path": str(t), "prompt_id": "p1", "last_assistant_message": f"It ran on {IDENT}."}
    t.write_text(json.dumps(prompt("p1", asked)) + "\n", encoding="utf-8")
    assert guard.model_ids(data) == []
    t.write_text("\n".join(json.dumps(r) for r in (prompt("p0", asked), prompt("p1", "Go on."))) + "\n", encoding="utf-8")
    assert guard.model_ids(data) == [IDENT], "an earlier turn's request does not count for this one"


def test_identifier_sends_the_reply_back_when_stop_hook_active(tmp_path):
    hook, t = setup(tmp_path, owner_turn("Go on."))
    assert stop(hook, t, f"It ran on {IDENT}.", active=True)[0] is True


# --- test 12 of the test-gaps report: inputs with and without each optional part ------------------

@pytest.mark.parametrize("drop", ["stop_hook_active", "prompt_id", "hook_event_name", "last_assistant_message",
                                  "transcript_path"])
def test_each_optional_input_part_may_be_absent(tmp_path, drop):
    hook, t = setup(tmp_path, owner_turn("Go on.") + [{"type": "assistant", "message": {"content": [
        {"type": "text", "text": f"Context is nearly full. It ran on {IDENT}."}]}}])
    payload = {"hook_event_name": "Stop", "transcript_path": str(t), "stop_hook_active": False, "prompt_id": "p1",
               "last_assistant_message": f"Context is nearly full. It ran on {IDENT}."}
    del payload[drop]
    blocked, err, warning = run_hook(hook, json.dumps(payload))
    assert blocked and "measure_context.py" in err and IDENT in err and warning is None


# --- the sixth check: a proposed rule, principle or preference names its kind, home and earlier homes ----

UNHOMED = [   # (reply, a word of each part it lacks)
    ("I propose adding a rule to the skill `close`, section 2: measure before each claim.", ["a hook or a script"]),
    ("I recommend adding it to RULES.md, section 5.", ["its kind", "a hook or a script", "a skill"]),
    ("My lean: write it into RULES.md as a rule. It binds every session.", ["a hook or a script", "a skill"]),
    ("I suggest a new principle: plain words first.", ["its home"]),
    ("Done. Should I add a rule to the skill `verification`? It would end the drift.", ["a hook or a script"]),
]
HOMED_OR_NO_PROPOSAL = [
    "The rule in RULES.md, section 9, says to push at each milestone.",
    "I added the rule to the skill `close`, as you ruled.",
    "I propose adding a rule to the skill `close`, section 2. No hook can see the act, since it is a judgement.",
    ("I recommend adding a rule to RULES.md, section 5. No hook or script can test it. A skill is read only by "
     "its own kind of work, so a skill is ruled out."),
    "I propose a hook that refuses a forced push: a new rule, checked at the push.",
    "Shall I record this preference in the standing preferences of CLAUDE.md?",
    "I suggest a new principle, in PRINCIPLES.md: plain words first.",
    "I suggest we change the lint rule for line length.",
    "```\nI propose adding a rule to the skill.\n```\nThat was the old note.",
    "> I propose adding a rule to the skill, said the reviewer.",
]


def test_a_proposal_without_its_parts_is_sent_back(tmp_path):
    hook, t = setup(tmp_path, [])
    blocked, err, warning = stop(hook, t, UNHOMED[1][0])
    assert blocked and "proposes a rule, a principle or a preference" in err and warning is None
    assert all(p in err for p in UNHOMED[1][1]) and "section 10" in err


@pytest.mark.parametrize("reply,parts", UNHOMED)
def test_each_part_a_proposal_lacks_is_named(guard, reply, parts):
    found = guard.unhomed_proposal({"last_assistant_message": reply})
    assert found and all(any(p in m for m in found[1]) for p in parts), found
    assert len(found[1]) == len(parts), found


@pytest.mark.parametrize("reply", HOMED_OR_NO_PROPOSAL)
def test_a_proposal_with_its_parts_or_no_proposal_passes(guard, reply):
    assert guard.unhomed_proposal({"last_assistant_message": reply}) is None


def test_a_proposal_is_sent_back_once_per_turn(tmp_path):
    hook, t = setup(tmp_path, [])
    assert stop(hook, t, UNHOMED[0][0], active=True) == CLEAR



@pytest.mark.parametrize("reply", UNMEASURED_BARE)
def test_a_claim_with_no_determiner_is_found(guard, reply):
    assert guard.unmeasured_claims({"last_assistant_message": reply})


@pytest.mark.parametrize("reply", NO_CLAIM_BARE)
def test_no_claim_or_a_measured_one_with_no_determiner(guard, reply):
    assert guard.unmeasured_claims({"last_assistant_message": reply}) == []


# --- the seventh to tenth checks, the narrowed context check, and the queued notes -------------------

def card(call_id, question="Which one?", options=(("Keep it (Recommended)", "Smaller than the rewrite."),)):
    return {"type": "assistant", "timestamp": "2026-12-05T10:01:30.000Z", "message": {"content": [
        {"type": "tool_use", "id": call_id, "name": "AskUserQuestion", "input": {"questions": [
            {"question": question, "header": "Choice", "options": [{"label": a, "description": b} for a, b in options]}]}}]}}


def turn_stop(hook, transcript, reply, active=False, session="s1", closing=True):
    payload = {"hook_event_name": "Stop", "session_id": session, "transcript_path": str(transcript),
               "stop_hook_active": active, "last_assistant_message": f"{reply}\n\n{CLOSING}" if closing else reply,
               "prompt_id": "p1"}
    return run_hook(hook, json.dumps(payload))


def test_a_choice_with_no_card_in_the_turn_is_sent_back_once(tmp_path):
    hook, transcript = setup(tmp_path, [prompt("p1")])
    blocked, reason, _ = turn_stop(hook, transcript, "The parser is fixed. Shall I merge it now?")
    assert blocked and "no card was put in this turn" in reason and "Shall I merge it now?" in reason
    assert "a question of fact stays in the chat" in reason and "If it asks no choice, say so in one line" in reason
    assert turn_stop(hook, transcript, "This needs your decision: keep the parser or drop it?")[0]
    assert turn_stop(hook, transcript, "Let me know which option you prefer.")[0]
    assert turn_stop(hook, transcript, "Shall I merge it now?", active=True) == CLEAR
    hook2, transcript2 = setup(tmp_path / "b", [prompt("p1"), card("c1")])
    assert turn_stop(hook2, transcript2, "I asked on the card: which one do you prefer?") == CLEAR


def test_a_question_of_fact_with_no_card_is_sent_back_once(tmp_path):
    """The cost the owner accepted (the second audit, gap 2): a question of fact is sent back once per turn, and
    the send-back says that it stays in the chat."""
    hook, transcript = setup(tmp_path, [prompt("p1")])
    blocked, reason, _ = turn_stop(hook, transcript, "The setup has begun. What is the project for?")
    assert blocked and "a question of fact stays in the chat" in reason
    assert turn_stop(hook, transcript, "The setup has begun. What is the project for?", active=True) == CLEAR


# Sentences that ask the owner to choose, and questions that ask them for a fact (the docstring's seventh check).
CHOICES = ["Shall I merge it now?", "Should the base add a check?", "Do you want the long version?",
           "Keep the parser or rewrite it?", "Can we skip the reader?", "Is it OK to delete the drafts?",
           "Let me know which option you prefer.", "Please approve the plan as printed.",
           "This waits on your go-ahead.", "It is your call."]
FACTS = ["What is the project for?", "Where is the data file kept?", "Who reads the guide?",
         "Tell me where the drafts live.", "Please send the data file.", "Did the run finish on your machine?",
         "Is that what you meant?", "Could you tell me the deadline?", "Where can I find the data file?",
         "The options are in section 2."]


@pytest.mark.parametrize("sentence", CHOICES)
def test_a_sentence_that_asks_a_choice_is_found(guard, sentence):
    assert guard.asks_a_choice(sentence)


@pytest.mark.parametrize("sentence", FACTS)
def test_a_question_of_fact_is_no_choice(guard, sentence):
    assert not guard.asks_a_choice(sentence)


def test_a_recommendation_without_its_reason_is_sent_back(tmp_path):
    hook, transcript = setup(tmp_path, [])
    shutil.copy(ROOT / "tools" / "lean_check.py", tmp_path / "tools" / "lean_check.py")
    blocked, reason, _ = stop(hook, transcript, "Two ways are open.\n\nI recommend the small fix.")
    assert blocked and "beats the strongest other option" in reason and "I recommend the small fix." in reason
    assert stop(hook, transcript, "I recommend the small fix: it takes an hour rather than a week.") == CLEAR
    assert stop(hook, transcript, "I recommend the small fix.", active=True) == CLEAR


def job_project(tmp_path, entries):
    hook, transcript = setup(tmp_path, entries)
    for name in ("job_record.py",):
        shutil.copy(ROOT / "tools" / name, tmp_path / "tools" / name)
    work = tmp_path / "work" / "t"
    work.mkdir(parents=True)
    (work / "JOB_t.md").write_text("# Job t\n", encoding="utf-8")
    plan = work / "PLAN_t.json"
    plan.write_text(json.dumps({"decisions": []}), encoding="utf-8")
    os.utime(plan, (1700000000, 1700000000))
    return hook, transcript, plan


def edit_job(tmp_path, text):
    return {"type": "assistant", "timestamp": "2026-12-05T10:01:00.000Z", "message": {"content": [
        {"type": "tool_use", "id": "e1", "name": "Edit", "input": {"file_path": str(tmp_path / "work/t/JOB_t.md"),
                                                                  "old_string": "x", "new_string": text}}]}}


def test_a_ruling_recorded_while_the_plan_s_decisions_stay_is_sent_back(tmp_path):
    entries = [prompt("p1"), edit_job(tmp_path, "The owner ruled: keep the parser.")]
    hook, transcript, plan = job_project(tmp_path, entries)
    blocked, reason, _ = turn_stop(hook, transcript, "Recorded.")
    assert blocked and "saved plan's decisions did not change" in reason and "work/t/PLAN_t.json" in reason
    plan.write_text(json.dumps({"decisions": [{"decision": "keep the parser"}]}), encoding="utf-8")
    assert turn_stop(hook, transcript, "Recorded.") == CLEAR, "changed in the turn, and not in git"
    hook2, transcript2, _ = job_project(tmp_path / "b", [prompt("p1"), edit_job(tmp_path / "b", "Added a line.")])
    assert turn_stop(hook2, transcript2, "Recorded.") == CLEAR


def test_a_card_answered_counts_as_a_ruling(tmp_path):
    hook, transcript, _ = job_project(tmp_path, [prompt("p1"), card("c1")])
    blocked, reason, _ = turn_stop(hook, transcript, "Noted.")
    assert blocked and "work/t/PLAN_t.json" in reason


def test_a_plan_s_approval_card_is_no_ruling(tmp_path):
    question = "Approve the plan printed above (its fingerprint 2bc36087)?"
    hook, transcript, _ = job_project(tmp_path, [prompt("p1"), card("c1", question)])
    assert turn_stop(hook, transcript, "Approved; I launch agent 1 now, rather than wait.") == CLEAR
    hook2, transcript2, _ = job_project(tmp_path / "b", [prompt("p1"), card("c1", "Approve the plan as printed?")])
    assert turn_stop(hook2, transcript2, "Approved; I launch agent 1 now, rather than wait.")[0], "no fingerprint"


def test_a_file_sent_and_changed_without_its_version_is_sent_back(tmp_path):
    hook, transcript = setup(tmp_path, [])
    shutil.copy(ROOT / ".claude/hooks/after_send.py", tmp_path / ".claude/hooks/after_send.py")
    for name in ("doc_index.py", "closeout.py"):
        shutil.copy(ROOT / "tools" / name, tmp_path / "tools" / name)
    doc = tmp_path / "guide.md"
    doc.write_text("# Guide (version 1)\n\nChanged since.\n", encoding="utf-8")
    state = tmp_path / ".claude" / "state"
    state.mkdir(parents=True)
    (state / "sent_files.json").write_text(json.dumps({"guide.md": {"sha256": "0" * 64, "version": "1"}}),
                                           encoding="utf-8")
    blocked, reason, _ = stop(hook, transcript, "Done.")
    assert blocked and "- guide.md (version: 1)" in reason and "Raise the version" in reason
    doc.write_text("# Guide (version 2)\n\nChanged since.\n", encoding="utf-8")
    assert stop(hook, transcript, "Done.") == CLEAR


def test_the_home_check_reads_hooks_and_a_card_s_options(tmp_path):
    hook, transcript = setup(tmp_path, [prompt("p1")])
    blocked, reason, _ = turn_stop(hook, transcript, "I propose adding a hook that checks the plan.")
    assert blocked and "its kind" in reason
    options = (("Add a new hook (Recommended)", "A hook sees the act rather than a text."), ("Leave it", "No change."))
    hook2, transcript2 = setup(tmp_path / "b", [prompt("p1"), card("c1", "Should the base add a check?", options)])
    blocked, reason, _ = turn_stop(hook2, transcript2, "The card is put.")
    assert blocked and "proposes a rule" in reason


def test_a_sentence_on_the_state_file_s_handover_clause_is_no_claim(tmp_path):
    hook, transcript = setup(tmp_path, [])
    assert stop(hook, transcript, "The state file's first line says whether a fresh session should take over.") == CLEAR
    assert stop(hook, transcript, "A fresh session should take over now.")[0]


def test_the_notes_queued_are_shown_at_the_end_of_a_reply(tmp_path):
    hook, transcript = setup(tmp_path, [])
    shutil.copy(ROOT / "tools" / "job_record.py", tmp_path / "tools" / "job_record.py")
    subprocess.run([sys.executable, "-c", "import job_record, pathlib; job_record.add_note('s1', 'File the report.', "
                    "pathlib.Path('..'))"], cwd=tmp_path / "tools", check=True)
    payload = {"hook_event_name": "Stop", "session_id": "s1", "transcript_path": str(transcript),
               "stop_hook_active": False, "last_assistant_message": "Done."}
    r = subprocess.run([sys.executable, str(hook)], input=json.dumps(payload), capture_output=True, text=True)
    assert json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] == "File the report."
    r = subprocess.run([sys.executable, str(hook)], input=json.dumps(payload), capture_output=True, text=True)
    assert r.stdout.strip() == "", "shown once"


# --- the first check: the three ways a page is opened ---------------------------------------------------

def tool_call(call_id, name, given, is_error=False, result="ok"):
    """A tool call and its result, as two transcript entries."""
    return [
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": call_id, "name": name, "input": given}]}},
        {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": call_id, "content": result, "is_error": is_error}]}},
    ]


def with_types(tmp_path, entries, subagent=None):
    """setup(), with tools/check_agent_types.py copied in."""
    hook, t = setup(tmp_path, entries, subagent=subagent)
    shutil.copy(ROOT / "tools" / "check_agent_types.py", tmp_path / "tools" / "check_agent_types.py")
    return hook, t


@pytest.mark.parametrize("kind", ["web-fetch", "claude-code-guide"])
def test_a_read_only_agent_s_launch_opens_the_addresses_in_its_message(tmp_path, kind):
    given = {"subagent_type": kind, "description": "read", "prompt": f"Read {NEVER}. Quote the passage on hooks."}
    hook, t = with_types(tmp_path, tool_call("a1", "Agent", given))
    assert stop(hook, t, f"The page {NEVER} says so.") == CLEAR
    blocked, err, _ = stop(hook, t, f"The page {NEVER} says so, and {OPENED} too.")
    assert blocked and OPENED in err and NEVER not in err


def test_a_launch_that_failed_or_another_agent_s_message_opens_nothing(tmp_path):
    reader = {"subagent_type": "web-fetch", "prompt": f"Read {NEVER}."}
    hook, t = with_types(tmp_path / "failed", tool_call("a1", "Agent", reader, is_error=True))
    assert stop(hook, t, f"See {NEVER}.")[0] is True
    other = {"subagent_type": "opus-high", "prompt": f"Carry out the brief; the page is {NEVER}."}
    launch_row = {"type": "user", "message": {"content": f"Carry out the brief; the page is {NEVER}."}}
    hook, t = with_types(tmp_path / "other", tool_call("a1", "Agent", other), subagent=[launch_row])
    assert stop(hook, t, f"See {NEVER}.")[0] is True, "an agent's launch message is not the owner's words"
    hook, t = setup(tmp_path / "no-list", tool_call("a1", "Agent", reader))
    assert stop(hook, t, f"See {NEVER}.")[0] is True, "without tools/check_agent_types.py, no reader counts"


@pytest.mark.parametrize("command", [
    f"curl -sSL -o page.html '{NEVER}'",
    f"cd /tmp/s && wget -q {NEVER} -O page.html",
    f"cd /tmp/s && curl -sSL --max-time 45 -o page.html \\\n -H 'User-Agent: Mozilla/5.0' \\\n '{NEVER}'",
    f"/usr/bin/curl {NEVER} | head -5",
])
def test_a_download_by_curl_or_wget_opens_its_address(tmp_path, command):
    hook, t = setup(tmp_path, tool_call("b1", "Bash", {"command": command}))
    assert stop(hook, t, f"The page {NEVER} says so.") == CLEAR


@pytest.mark.parametrize("command, is_error", [
    (f"echo {NEVER}", False),
    (f"grep -rn '{NEVER}' docs", False),
    (f"curl -s {OPENED}; echo {NEVER}", False),
    (f"echo curl {NEVER}", False),
    (f"curl -fsSL {NEVER}", True),
])
def test_an_address_only_named_in_a_command_or_a_failed_download_opens_nothing(tmp_path, command, is_error):
    hook, t = setup(tmp_path, tool_call("b1", "Bash", {"command": command}, is_error=is_error))
    blocked, err, _ = stop(hook, t, f"The page {NEVER} says so.")
    assert blocked and NEVER in err


# --- the third check, its second part: the context's tokens come with the times it was compacted -------------

TOKENS_ALONE = [
    "The context is at 312k tokens (78% of the window); a fresh session should take over: yes.",
    "Context: 164,236 tokens, 41% of the window.",
    "Done.\n\nThe context now holds 120,000 tokens, so the next step fits.",
    "This session uses 164k tokens.",
]
TOKENS_AND_COMPACTIONS = [
    "Context: 164,236 tokens, 41% of the window; compacted once so far.",
    "The context is at 120k tokens; it was never compacted.",
    "The context holds 90,000 tokens.\nThere were 2 compactions so far.",
    "The context was summarised twice; it is now at 120,000 tokens.",
    "The run used 164k tokens.",
    "The context section of the brief is long.",
]


def with_measure(tmp_path, window=400_000):
    """The project of setup() with tools/measure_context.py and tools/transcript.py, and a window."""
    for name in ("measure_context.py", "transcript.py"):
        shutil.copy(ROOT / "tools" / name, tmp_path / "tools" / name)
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps({"autoCompactWindow": window}), encoding="utf-8")


def usage(tokens):
    return {"type": "assistant", "message": {"usage": {"input_tokens": 1, "cache_read_input_tokens": tokens - 1,
                                                       "cache_creation_input_tokens": 0}}}


@pytest.mark.parametrize("reply", TOKENS_ALONE)
def test_tokens_without_the_compactions_are_sent_back_with_the_line(tmp_path, reply):
    hook, t = setup(tmp_path, [usage(300_000), {"type": "system", "subtype": "compact_boundary"}, usage(164_236)])
    with_measure(tmp_path)
    blocked, err, warning = stop(hook, t, reply)
    assert blocked and warning is None
    assert "without the times the context was compacted" in err
    assert "Context: 164,236 tokens" in err and "compacted once so far." in err


@pytest.mark.parametrize("reply", TOKENS_AND_COMPACTIONS)
def test_tokens_with_the_compactions_pass(tmp_path, reply):
    hook, t = setup(tmp_path, [usage(164_236)])
    with_measure(tmp_path)
    assert stop(hook, t, reply) == CLEAR


def test_without_the_measuring_tool_the_reason_says_to_run_it(tmp_path):
    hook, t = setup(tmp_path, [usage(164_236)])
    blocked, err, _ = stop(hook, t, "The context holds 164k tokens.")
    assert blocked and "Run python3 tools/measure_context.py and quote its last line" in err


def test_a_line_to_quote_that_cannot_be_read_is_a_logged_skip_and_the_reason_stays(tmp_path):
    """The build verifier's observation 4: an error of the measuring tool was "no line" and no row. The reply is
    still sent back, with the step to run the tool; the error is said, and its row names its class and message."""
    hook, t = setup(tmp_path, [usage(164_236)])
    (tmp_path / "tools/measure_context.py").write_text(
        "def context_now(*args):\n    raise OSError('planted: no transcript')\n", encoding="utf-8")
    blocked, err, _ = stop(hook, t, "The context holds 164k tokens.", session="s1", skips=1)
    assert blocked and "Run python3 tools/measure_context.py and quote its last line" in err
    assert [r[1] for r in log_rows(tmp_path)] == ["skipped", "refused"], "the skip, then the send-back's row"
    assert log_rows(tmp_path)[0] == ("stop_guard", "skipped", "the context's line to quote could not be read (OSError: "
                                     "planted: no transcript), so the reply is sent back with the step to measure "
                                     "it instead")


def test_the_tokens_alone_are_sent_back_each_time(tmp_path):
    hook, t = setup(tmp_path, [usage(164_236)])
    with_measure(tmp_path)
    assert stop(hook, t, "The context holds 164k tokens.", active=True)[0] is True


# --- items of the replies' round: what the reply puts to the owner, the home reminder, what waits,
# --- the closing line, and the one sentence that ends every send-back ---------------------------------

ONLY = "Your next message gives only the corrected or added sentences, each whole, and names the message they fix"

# The seventh check's first part: the proposer's cases (fix 1), each sent back with no card in the turn.
PUT_TO_OWNER = [
    "The branch is checked. Merge now?",
    "One question for you: do we merge the branch today?",
    "The decision is yours: merge the branch or wait for the check.",
    "Do you confirm this list?",
    "Please confirm the list of versions.",
    "Whether I switch the folder as above.",
    "**Waiting on you:** whether I add those six slips to the proposer's brief.",
]


@pytest.mark.parametrize("reply", PUT_TO_OWNER)
def test_each_question_or_decision_with_no_card_is_sent_back_once(tmp_path, reply):
    hook, transcript = setup(tmp_path, [prompt("p1")])
    blocked, reason, _ = turn_stop(hook, transcript, reply)
    assert blocked and "holds a question or names a decision" in reason
    assert turn_stop(hook, transcript, reply, active=True) == CLEAR, "a second stop is not read"
    hook2, transcript2 = setup(tmp_path / "card", [prompt("p1"), card("c1")])
    assert turn_stop(hook2, transcript2, reply) == CLEAR, "a card was put in the turn"


@pytest.mark.parametrize("sentence", PUT_TO_OWNER)
def test_each_question_or_decision_is_read_as_put_to_the_owner(guard, sentence):
    assert guard.puts_to_the_owner(sentence)


@pytest.mark.parametrize("sentence", ["The suite passed: 113 tests, none failed.", "Nothing new is waiting on you.",
                                      "The parser is fixed and its tests pass."])
def test_a_report_with_no_question_is_not_put_to_the_owner(guard, sentence):
    assert not guard.puts_to_the_owner(sentence)


def test_the_suite_s_result_passes(tmp_path):
    hook, transcript = setup(tmp_path, [prompt("p1")])
    assert turn_stop(hook, transcript, "The suite passed: 113 tests, none failed.") == CLEAR


# The sixth check's second part, the home reminder: the second audit's four cases that passed (gap 1).
HOME_REMINDED = [
    "This could become a rule in the skill, or a hook that checks each reply. I will write it into the coordinator "
    "skill.",
    "My lean: every decision goes through the question tool, with a stop-hook check that sends back a reply ending "
    "with a question, rather than the text alone.",
    "I propose that a word you ask about joins the glossary. It becomes one rule in the template, rather than staying "
    "a habit.",
]
HOME_WEIGHED = [
    "The stop hook ran. Nothing here adds or changes a rule.",
    "The script renamed the files; this changes no rule.",
    "This adds a rule. Its home is the stop hook, the first row of the order.",
    "This adds a rule. Its home is the skill `close`, since no hook or script can see the act.",
    "The parser is fixed and its tests pass.",
]


@pytest.mark.parametrize("reply", HOME_REMINDED)
def test_each_of_the_five_words_sends_the_reply_back_for_its_home(tmp_path, reply):
    hook, transcript = setup(tmp_path, [prompt("p1")])
    blocked, reason, _ = turn_stop(hook, transcript, reply)
    assert blocked and "names a rule, a hook, a skill, a script or a principle" in reason and "section 10" in reason
    assert turn_stop(hook, transcript, reply, active=True) == CLEAR, "once per turn"


def test_the_card_the_owner_ruled_on_is_sent_back_for_its_home(tmp_path):
    question = ("Should every decision put to you go through the question tool as a card, with a stop-hook check "
                "that sends back a reply ending with a question when no card was asked in that turn?")
    options = (("Rule and check (Recommended)", "A check sends such a reply back."), ("Text only", "No check."))
    hook, transcript = setup(tmp_path, [prompt("p1"), card("c1", question, options)])
    blocked, reason, _ = turn_stop(hook, transcript, "The card is put.")
    assert blocked and "names a rule, a hook, a skill, a script or a principle" in reason


@pytest.mark.parametrize("word", ["rule", "hook", "skill", "script", "principle", "rules", "hooks"])
def test_each_word_alone_is_found(guard, word):
    assert guard.unweighed_words({"last_assistant_message": f"The {word} ran today."})


@pytest.mark.parametrize("reply", HOME_WEIGHED)
def test_a_reply_that_weighs_the_home_or_names_none_of_the_words_passes(guard, reply):
    assert guard.unweighed_words({"last_assistant_message": reply}) is None


def test_a_home_after_the_first_row_says_why_the_first_was_ruled_out(guard):
    assert guard.unweighed_words({"last_assistant_message": "This adds a rule. Its home is the skill `close`."})


def test_the_words_in_code_or_a_quote_are_not_read(guard):
    assert guard.unweighed_words({"last_assistant_message": "Ran `hook_log.py`.\n> The rule, said the owner."}) is None


def test_the_words_in_code_on_a_card_are_not_read(tmp_path):
    options = (("Sync first (Recommended)", "Run `scripts/sync_base_pipeline.py` first, since the copies lag."),
               ("Tests first", "Run the tests first, since they are faster."))
    hook, transcript = setup(tmp_path, [prompt("p1"), card("c1", "Which order do you want?", options)])
    assert turn_stop(hook, transcript, "The card is put.") == CLEAR


# The seventh check's second part: "nothing waits on you" read against the plan (fix 16).
PLAN_TOOLS = [n for n in ("check_plan.py", "job_record.py", "backlog_core.py", "backlog.py")
              if (ROOT / "tools" / n).is_file()]
WAITS = "Done.\n\nNothing new is waiting on you."


def waiting_project(tmp_path, decisions, approved=False, rows=()):
    hook, transcript = setup(tmp_path, [prompt("p1")])
    for name in PLAN_TOOLS:
        shutil.copy(ROOT / "tools" / name, tmp_path / "tools" / name)
    work = tmp_path / "work" / "t"
    work.mkdir(parents=True)
    (work / "JOB_t.md").write_text("# Job t\n", encoding="utf-8")
    plan = {"task": "t", "goal": "Fix the parser.", "cost": "an hour", "approved": "", "agents": [],
            "decisions": decisions}
    if approved:
        r = subprocess.run([sys.executable, "-c", "import check_plan, json, sys; "
                            "print(check_plan.fingerprint(json.loads(sys.argv[1])))", json.dumps(plan)],
                           cwd=tmp_path / "tools", capture_output=True, text=True, check=True)
        plan["approvals"] = [{"fingerprint": r.stdout.strip(), "parts": {}, "answer": "Approve", "time": "now"}]
    (work / "PLAN_t.json").write_text(json.dumps(plan), encoding="utf-8")
    if "backlog.py" in PLAN_TOOLS:
        r = subprocess.run([sys.executable, "-c", "import backlog_core; print(backlog_core.TABLE)"],
                           cwd=tmp_path / "tools", capture_output=True, text=True, check=True)
        table = pathlib.Path(r.stdout.strip())
        table.parent.mkdir(parents=True, exist_ok=True)
        table.write_text(json.dumps({"rows": [{"id": f"T-00{k}", "title": t, "owner": o, "status": s}
                                              for k, (t, o, s) in enumerate(rows, 1)]}), encoding="utf-8")
    return hook, transcript


OPEN = {"decision": "Keep the parser", "lean": "keep", "strongest_other": "drop", "reason": "keep beats drop"}


@pytest.mark.skipif("check_plan.py" not in PLAN_TOOLS, reason="without saved work orders there is no plan")
def test_nothing_waits_is_sent_back_while_the_approval_or_a_decision_waits(tmp_path):
    hook, transcript = waiting_project(tmp_path, [OPEN])
    blocked, reason, _ = turn_stop(hook, transcript, WAITS)
    assert blocked and "says that nothing waits on the owner" in reason and "Nothing new is waiting on you." in reason
    assert "the approval of work/t/PLAN_t.json" in reason and '"Keep the parser"' in reason
    assert turn_stop(hook, transcript, WAITS, active=True) == CLEAR, "once per turn"


@pytest.mark.skipif("check_plan.py" not in PLAN_TOOLS, reason="without saved work orders there is no plan")
@pytest.mark.parametrize("approved,ruled,sent_back", [(True, True, False), (True, False, True), (False, True, True)])
def test_the_approval_and_each_decision_count(tmp_path, approved, ruled, sent_back):
    hook, transcript = waiting_project(tmp_path, [dict(OPEN, ruled="Keep it (Recommended)") if ruled else OPEN],
                                       approved=approved)
    blocked, reason, _ = turn_stop(hook, transcript, WAITS)
    assert blocked is sent_back, reason
    if blocked:
        assert ("the approval of" in reason) is not approved and ("Keep the parser" in reason) is not ruled


@pytest.mark.skipif("backlog.py" not in PLAN_TOOLS or "check_plan.py" not in PLAN_TOOLS,
                    reason="the to-do rows are read with full tracking")
def test_a_row_that_waits_on_the_owner_counts_unless_the_sentence_says_new(tmp_path):
    rows = [("Choose the logo", "owner", "open"), ("Fix the parser", "coordinator", "open"),
            ("Read the guide", "owner", "done")]
    hook, transcript = waiting_project(tmp_path, [dict(OPEN, ruled="Keep it")], approved=True, rows=rows)
    blocked, reason, _ = turn_stop(hook, transcript, "Done.\n\nNothing waits on you.")
    assert blocked and '"Choose the logo"' in reason and "Fix the parser" not in reason and "Read the guide" not in reason
    assert turn_stop(hook, transcript, WAITS) == CLEAR, "a row that waited before is not new"


@pytest.mark.parametrize("sentence", ["Nothing new is waiting on you.", "Nothing waits on you.",
                                      "Waiting on you: none.", "No decision is open.", "Nothing to decide."])
def test_each_way_of_saying_nothing_waits_is_read(guard, sentence):
    assert guard.NOTHING_WAITS.search(sentence)


# The third check's third part: the closing line (decision 70). The measure: 100,000 tokens at the
# turn's start, 160,000 now, a 400,000-token window, never compacted.
COMPLETE = ("Context: 160,000 tokens, 40% of the window; never compacted. A fresh session should take over: no, "
            "since the next step is short.")
# The third audit's four sentences that passed (gap 1).
NO_CLOSING = [
    "Done: the plan is approved. This one has plenty of room.",
    "Done. This session has room.",
    "Filed. No fresh session is needed yet: this one is at about a quarter of its window.",
    "Filed. No fresh session is needed yet: this one is at about a quarter of its window (164,236 tokens, 41%).",
]


def measured(tmp_path, monkeypatch, tokens=(100_000, 160_000), window=400_000, compacted=0):
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)
    rows = [prompt("p0", ts="2026-12-05T09:00:00.000Z"), usage(tokens[0])]
    rows += [{"type": "system", "subtype": "compact_boundary"}] * compacted
    hook, transcript = setup(tmp_path, rows + [prompt("p1"), usage(tokens[1])])
    with_measure(tmp_path, window)
    return hook, transcript


@pytest.mark.parametrize("reply", NO_CLOSING)
def test_a_reply_with_no_closing_line_is_sent_back(tmp_path, monkeypatch, reply):
    hook, transcript = measured(tmp_path, monkeypatch)
    blocked, reason, _ = turn_stop(hook, transcript, reply, closing=False)
    assert blocked and "its closing line, lacks" in reason and "the times the context was compacted" in reason
    assert 'Quote this line, measured now: "Context: 160,000 tokens, 40% of the window; never compacted so far."' \
        in reason


# Substance and wording: a reply sent back for its wording alone cost a turn that read the whole context again. With tools/job_record.py and a session, the points of wording wait for
# the owner's next message.
def with_notes(tmp_path):
    shutil.copy(ROOT / "tools" / "job_record.py", tmp_path / "tools" / "job_record.py")


def queued(tmp_path):
    state = tmp_path / ".claude" / "state" / "notes_s1.json"
    return json.loads(state.read_text(encoding="utf-8")) if state.is_file() else []


def test_a_reply_lacking_only_its_closing_line_costs_no_turn(tmp_path, monkeypatch):
    """The reply ends its turn and is recorded for the question check; the owner sees the measured line, which the
    hook adds itself; the reminder waits, queued, for the hook on the owner's next message, and a later stop of
    the hook leaves it there."""
    hook, transcript = measured(tmp_path, monkeypatch)
    with_notes(tmp_path)
    blocked, reason, warning = turn_stop(hook, transcript, NO_CLOSING[0], closing=False)
    assert (blocked, reason) == (False, "")
    assert warning == ("The context, as the stop hook measured it now: Context: 160,000 tokens, 40% of the window; "
                       "never compacted so far.")
    [note] = queued(tmp_path)
    assert note["reminder"].startswith("The stop hook's reminder on the wording of your reply that began \"Done: the "
                                       "plan is approved. This one has plenty of room.\"")
    assert "its closing line, lacks" in note["reminder"] and "sends" not in note["reminder"]
    assert json.loads((tmp_path / ".claude/state/last_reply_s1.json").read_text(encoding="utf-8"))["reply"] == \
        NO_CLOSING[0]
    assert turn_stop(hook, transcript, f"Done.\n\n{COMPLETE}", closing=False) == CLEAR
    assert queued(tmp_path) == [note], "the stop hook leaves the reminder for the owner's next message"


def test_a_reply_with_a_code_is_still_sent_back_with_its_wording(tmp_path, monkeypatch):
    """A check of substance keeps its send-back; the points of wording come with it, in the same turn."""
    hook, transcript = measured(tmp_path, monkeypatch)
    with_notes(tmp_path)
    blocked, reason, warning = turn_stop(hook, transcript, "Done: T-001 is closed.", closing=False)
    assert blocked and '"T-001"' in reason and "its closing line, lacks" in reason and warning is None
    assert queued(tmp_path) == []


def test_points_of_wording_join_the_notes_that_keep_the_turn_going(tmp_path, monkeypatch):
    hook, transcript = measured(tmp_path, monkeypatch)
    with_notes(tmp_path)
    (tmp_path / ".claude" / "state").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".claude" / "state" / "notes_s1.json").write_text(json.dumps(["File the report of agent 2."]),
                                                                  encoding="utf-8")
    payload = {"hook_event_name": "Stop", "session_id": "s1", "transcript_path": str(transcript),
               "stop_hook_active": False, "last_assistant_message": NO_CLOSING[1], "prompt_id": "p1"}
    r = subprocess.run([sys.executable, str(hook)], input=json.dumps(payload), capture_output=True, text=True)
    out = json.loads(r.stdout)
    assert "decision" not in out, out
    context = out["hookSpecificOutput"]["additionalContext"]
    assert context.startswith("File the report of agent 2.") and "its closing line, lacks" in context
    assert queued(tmp_path) == []


def test_without_a_session_the_points_of_wording_are_sent_back_as_before(tmp_path, monkeypatch):
    hook, transcript = measured(tmp_path, monkeypatch)
    with_notes(tmp_path)
    blocked, reason, _ = turn_stop(hook, transcript, NO_CLOSING[0], closing=False, session=None)
    assert blocked and "its closing line, lacks" in reason


def test_a_complete_closing_line_passes(tmp_path, monkeypatch):
    hook, transcript = measured(tmp_path, monkeypatch)
    assert turn_stop(hook, transcript, f"Done.\n\n{COMPLETE}", closing=False) == CLEAR
    for reply in ("Context: 150k tokens, 38% of the window; never compacted. A fresh session should take over: no. "
                  "The next step is short and light.",
                  "measure_context.py: 160,000 tokens in use (40% of a 400,000-token window); no summary so far. A "
                  "fresh session should take over: yes, since the next steps are long."):
        assert turn_stop(hook, transcript, reply, closing=False) == CLEAR, reply


def test_the_figures_only_in_an_earlier_paragraph_are_sent_back(tmp_path, monkeypatch):
    hook, transcript = measured(tmp_path, monkeypatch)
    reply = ("Context: 160,000 tokens, 40% of the window; never compacted.\n\nA fresh session should take over: no, "
             "since the next step is short.")
    blocked, reason, _ = turn_stop(hook, transcript, reply, closing=False)
    assert blocked and "the tokens in use" in reason and "share of the window" in reason


@pytest.mark.parametrize("line,part", [
    ("Context: 300,000 tokens, 40% of the window; never compacted.", "the tokens: 300,000 given"),
    ("Context: 160,000 tokens, 75% of the window; never compacted.", "the share: 75% given"),
    ("Context: 160,000 tokens, 40% of the window; compacted twice so far.", "the compactions: 2 given"),
])
def test_each_figure_is_read_against_the_measure(tmp_path, monkeypatch, line, part):
    hook, transcript = measured(tmp_path, monkeypatch)
    blocked, reason, _ = turn_stop(hook, transcript, f"{line} A fresh session should take over: no, since the next "
                                   "step is short.", closing=False)
    assert blocked and "differ from the context's measure" in reason and part in reason


def test_a_verdict_needs_its_reason(tmp_path, monkeypatch):
    hook, transcript = measured(tmp_path, monkeypatch)
    blocked, reason, _ = turn_stop(hook, transcript, "Context: 160,000 tokens, 40% of the window; never compacted. "
                                   "A fresh session should take over: no.", closing=False)
    assert blocked and "the verdict's reason" in reason and "- the tokens in use" not in reason
    blocked, reason, _ = turn_stop(hook, transcript, "Context: 160,000 tokens, 40% of the window; never compacted.",
                                   closing=False)
    assert blocked and "a verdict on a switch" in reason


def test_the_job_record_s_live_cases(tmp_path, monkeypatch):
    """Session 18: a card's figures without the compactions or a verdict; a closing line with all four."""
    hook, transcript = measured(tmp_path, monkeypatch, tokens=(270_000, 275_000))
    blocked, reason, _ = turn_stop(hook, transcript, "This session uses about 275,000 tokens, 69% of its window.",
                                   closing=False)
    assert blocked and "the times the context was compacted" in reason and "a verdict on a switch" in reason
    hook, transcript = measured(tmp_path / "b", monkeypatch, tokens=(250_000, 256_448))
    assert turn_stop(hook, transcript, "This session uses 256,448 tokens, 64% of its window, never summarised. A "
                     "fresh session should take over: yes, since the next steps are long.", closing=False) == CLEAR


def test_a_later_stop_reads_the_closing_line_only_when_it_gives_tokens(tmp_path, monkeypatch):
    hook, transcript = measured(tmp_path, monkeypatch)
    assert turn_stop(hook, transcript, "In my last message, the second sentence reads: the parser is fixed.",
                     active=True, closing=False) == CLEAR
    assert turn_stop(hook, transcript, "Context: 160,000 tokens.", active=True, closing=False)[0] is True


def test_an_agent_s_stop_and_a_stop_with_no_turn_are_not_read(tmp_path, monkeypatch):
    hook, transcript = measured(tmp_path, monkeypatch)
    payload = {"hook_event_name": "Stop", "session_id": "s1", "transcript_path": str(transcript), "prompt_id": "p1",
               "stop_hook_active": False, "last_assistant_message": "Done.", "agent_id": "a1"}
    assert run_hook(hook, json.dumps(payload)) == CLEAR
    hook, transcript = setup(tmp_path / "b", [usage(160_000)])
    assert stop(hook, transcript, "Done.") == CLEAR


def test_without_the_measure_the_figures_are_still_asked(tmp_path):
    hook, transcript = setup(tmp_path, [prompt("p1")])
    assert turn_stop(hook, transcript, "Done.") == CLEAR, "CLOSING gives the four parts"
    blocked, reason, _ = turn_stop(hook, transcript, "Done.", closing=False)
    assert blocked and "Run python3 tools/measure_context.py and give its figures" in reason


@pytest.mark.parametrize("line", [
    "Context: 160,000 tokens, 40% of the window, after one summary. A fresh session should take over: no, since the "
    "next step is short.",
    "Context: 160,000 tokens, 40% of the window; one compaction so far. A fresh session is not needed yet, since the "
    "next step is short.",
])
def test_the_count_in_words_and_a_verdict_in_other_words_pass(tmp_path, monkeypatch, line):
    """Session 18's own wording (the job record): "26% of the window, after one summary"."""
    hook, transcript = measured(tmp_path, monkeypatch, compacted=1)
    assert turn_stop(hook, transcript, line, closing=False) == CLEAR


def test_a_closing_line_without_its_share_is_sent_back(tmp_path, monkeypatch):
    hook, transcript = measured(tmp_path, monkeypatch)
    blocked, reason, _ = turn_stop(hook, transcript, "Context: 160,000 tokens; never compacted. A fresh session "
                                   "should take over: no, since the next step is short.", closing=False)
    assert blocked and "- their share of the window" in reason


def test_with_no_window_the_share_is_not_asked(tmp_path, monkeypatch):
    hook, transcript = measured(tmp_path, monkeypatch)
    (tmp_path / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    assert turn_stop(hook, transcript, "Context: 160,000 tokens; never compacted. A fresh session should take over: "
                     "no, since the next step is short.", closing=False) == CLEAR


# The one sentence that ends every send-back (decision 85), and one send-back for every check's points.
@pytest.mark.parametrize("reply", ["It is T-001.", "The context is nearly full.", "Shall I merge it now?",
                                   "The hook ran.", f"The checker ran on {IDENT}."])
def test_every_send_back_ends_with_the_one_sentence_on_corrections(tmp_path, reply):
    hook, transcript = setup(tmp_path, [prompt("p1")])
    blocked, reason, _ = turn_stop(hook, transcript, reply)
    assert blocked and reason.count(ONLY) == 1 and reason.rstrip().endswith("it does not give the whole message again.")


def test_one_send_back_lists_every_check_s_points(tmp_path):
    hook, transcript = setup(tmp_path, [prompt("p1")])
    blocked, reason, _ = turn_stop(hook, transcript, "Shall I merge it now? The hook ran.", closing=False)
    assert blocked and "holds a question or names a decision" in reason and "names a rule, a hook" in reason
    assert "its closing line, lacks" in reason and reason.count(ONLY) == 1


# --- the record of the last reply, which the question check reads ---------------------------------------

CLOSED = f"The row is closed.\n\n{CLOSING}"


def last_record(tmp_path, session="s1"):
    path = tmp_path / ".claude" / "state" / f"last_reply_{session}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def test_a_stop_that_goes_ahead_records_its_reply_and_the_turn_s_prompt(tmp_path):
    """The turn's prompt id comes from the transcript's last user row when the input gives none."""
    hook, transcript = setup(tmp_path, [prompt("p1")])
    assert stop(hook, transcript, CLOSED, session="s1") == CLEAR
    assert last_record(tmp_path) == {"session": "s1", "prompt": "p1", "reply": CLOSED}
    assert turn_stop(hook, transcript, "The parser is fixed.") == CLEAR
    assert last_record(tmp_path)["reply"] == f"The parser is fixed.\n\n{CLOSING}"


def test_a_reply_sent_back_removes_the_record(tmp_path):
    hook, transcript = setup(tmp_path, [prompt("p1")])
    assert stop(hook, transcript, CLOSED, session="s1") == CLEAR
    assert stop(hook, transcript, f"See {NEVER}.", session="s1")[0]
    assert last_record(tmp_path) is None


def test_queued_notes_keep_the_turn_going_and_record_nothing(tmp_path):
    hook, transcript = setup(tmp_path, [prompt("p1")])
    shutil.copy(ROOT / "tools" / "job_record.py", tmp_path / "tools" / "job_record.py")
    assert stop(hook, transcript, CLOSED, session="s1") == CLEAR
    subprocess.run([sys.executable, "-c", "import job_record, pathlib; job_record.add_note('s1', 'File the report.', "
                    "pathlib.Path('..'))"], cwd=tmp_path / "tools", check=True)
    payload = {"hook_event_name": "Stop", "session_id": "s1", "transcript_path": str(transcript),
               "stop_hook_active": False, "last_assistant_message": f"Done.\n\n{CLOSING}"}
    r = subprocess.run([sys.executable, str(hook)], input=json.dumps(payload), capture_output=True, text=True)
    assert json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] == "File the report."
    assert last_record(tmp_path) is None


def test_an_agent_s_stop_and_a_stop_with_no_session_leave_the_record(tmp_path):
    hook, transcript = setup(tmp_path, [prompt("p1")])
    assert stop(hook, transcript, CLOSED, session="s1") == CLEAR
    payload = {"hook_event_name": "Stop", "session_id": "s1", "agent_id": "a1", "transcript_path": str(transcript),
               "stop_hook_active": False, "last_assistant_message": "The agent's text."}
    assert run_hook(hook, json.dumps(payload)) == CLEAR
    assert stop(hook, transcript, f"Another reply.\n\n{CLOSING}") == CLEAR
    assert last_record(tmp_path)["reply"] == CLOSED


def test_a_stop_with_no_prompt_id_records_nothing(tmp_path):
    hook, transcript = setup(tmp_path, [])
    assert stop(hook, transcript, CLOSED, session="s1") == CLEAR
    assert last_record(tmp_path) is None


def test_a_record_that_cannot_be_written_is_a_fault_with_a_warning(tmp_path):
    hook, transcript = setup(tmp_path, [prompt("p1")])
    (tmp_path / ".claude" / "state" / "last_reply_s1.json.part").mkdir(parents=True)
    blocked, reason, warning = stop(hook, transcript, CLOSED, session="s1", faults=1)
    assert not blocked and "could not record this reply for the question check" in warning
    assert last_record(tmp_path) is None
    assert ("stop_guard", "fault", "IsADirectoryError") in [(h, r, c.split(":")[0]) for h, r, c in log_rows(tmp_path)]


def test_a_record_that_cannot_be_removed_is_a_fault_with_a_warning(tmp_path):
    """The removal at each stop fails: the owner sees a warning, the other checks still work, and the hook ends
    with 1, Stop's code for a fault of its own."""
    hook, transcript = setup(tmp_path, [prompt("p1")])
    (tmp_path / ".claude" / "state" / "last_reply_s1.json" / "x").mkdir(parents=True)
    blocked, reason, warning = stop(hook, transcript, f"See {NEVER}.", session="s1", faults=1)
    assert blocked and NEVER in reason
    assert warning and "could not remove its record of the last reply" in warning
    assert ("stop_guard", "fault", "IsADirectoryError") in [(h, r, c.split(":")[0]) for h, r, c in log_rows(tmp_path)]


# --- the plan's printout: set aside, let through, and its approval card due (the eleventh check) -----------------

PRINTOUT_PARTS = ("tools/check_plan.py", "tools/relaunch.py", "tools/transcript.py", "tools/check_agent_types.py",
                  "tools/lean_check.py", ".claude/hooks/after_card.py", ".claude/hooks/check_question_hook.py")
SUMMARY = "builds the hook that reads the parser's log files"
TOLD = "The approval card comes in the next turn; it holds the open decision below."


def in_tools(root, code, *args):
    return subprocess.run([sys.executable, "-c", code, *args], cwd=root / "tools", capture_output=True, text=True,
                          check=True).stdout.strip()


def printout_project(tmp_path, rows):
    """A project with a saved plan whose agent's summary names a hook and whose decision is open, and a transcript of
    `rows`: (the hook, the transcript, the plan's printout as the coordinator runs it, its fingerprint, the plan's
    path from the project's folder)."""
    if not (ROOT / "tools" / "check_plan.py").is_file():
        pytest.skip("without saved work orders there is no printout")
    hook, transcript = setup(tmp_path, rows)
    for rel in PRINTOUT_PARTS:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    shown = in_tools(tmp_path, "import project_paths; print(project_paths.work())") + "/t/PLAN_t.json"
    (tmp_path / shown).parent.mkdir(parents=True)
    (tmp_path / shown).write_text(json.dumps({
        "task": "t", "goal": "Fix the parser.", "cost": "an hour", "approved": "",
        "agents": [{"role": "builder", "agent_type": "opus-high", "brief": "work/t/briefs/BRIEF_a.md",
                    "outside_reader": "none", "writes": ["work/t/reports/BUILD_a.md"], "summary": SUMMARY}],
        "decisions": [OPEN]}), encoding="utf-8")
    text = subprocess.run([sys.executable, "tools/check_plan.py", shown, "--plain"], cwd=tmp_path, capture_output=True,
                          text=True).stdout.strip()
    fp = in_tools(tmp_path, "import check_plan, sys; print(check_plan.fingerprint(check_plan.read_plan(sys.argv[1])))",
                  str(tmp_path / shown))
    assert SUMMARY in text and "**The decisions still open**" in text and text.endswith("in its question.")
    return hook, transcript, text, fp, shown


def printout_stop(hook, transcript, reply, prompt_id, active=False, session="s1", faults=0):
    payload = {"hook_event_name": "Stop", "session_id": session, "transcript_path": str(transcript),
               "stop_hook_active": active, "last_assistant_message": f"{reply}\n\n{CLOSING}", "prompt_id": prompt_id}
    return run_hook(hook, json.dumps(payload), faults)


def due(tmp_path, session="s1"):
    path = tmp_path / ".claude" / "state" / f"approval_due_{session}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def turns(transcript, *rows):
    transcript.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def approval_card(call_id, fp, error=None, labels=("Approve (Recommended)", "Not now")):
    """An approval card put, and its result when `error` is True or False."""
    rows = [{"type": "assistant", "timestamp": "2026-12-05T11:01:00.000Z", "message": {"content": [
        {"type": "tool_use", "id": call_id, "name": "AskUserQuestion", "input": {"questions": [{
            "question": f"Do you approve the plan printed above, fingerprint {fp}? Can start now: agent 1 (builder).",
            "header": "Approval", "multiSelect": False,
            "options": [{"label": x, "description": y} for x, y in zip(labels, (
                "The work starts today, a week sooner than a change.", "Hold the approval for a change."))]}]}}]}}]
    if error is not None:
        rows.append({"type": "user", "timestamp": "2026-12-05T11:02:00.000Z", "message": {"content": [
            {"type": "tool_result", "tool_use_id": call_id, "content": "Refused." if error else "Approve",
             "is_error": error}]}})
    return rows


LATER = prompt("p2", "Go on.", "2026-12-05T11:00:00.000Z")


def test_a_plain_printout_is_set_aside_let_through_and_recorded_with_its_card_due(tmp_path):
    """The owner's rulings: the printout is pasted as plain text, and the check that sent it back lets through a
    reply that holds the plan's whole printout. Its words ("hook", "decisions") are the plan's, not the
    coordinator's; a sentence of the coordinator's that names the decision passes too, since the card follows."""
    hook, transcript, text, fp, shown = printout_project(tmp_path, [prompt("p1")])
    reply = f"{TOLD}\n\n{text}"
    assert printout_stop(hook, transcript, reply, "p1") == CLEAR
    assert last_record(tmp_path) == {"session": "s1", "prompt": "p1", "reply": f"{reply}\n\n{CLOSING}"}
    assert due(tmp_path) == {"session": "s1", "prompt": "p1", "fingerprint": fp, "plan": shown}


def test_a_printout_with_a_word_changed_is_read_as_the_coordinator_s_words(tmp_path):
    hook, transcript, text, fp, _ = printout_project(tmp_path, [prompt("p1")])
    blocked, reason, _ = printout_stop(hook, transcript, f"{TOLD}\n\n{text.replace('log files', 'logs', 1)}", "p1")
    assert blocked and "names a rule, a hook" in reason and "no card was put in this turn" in reason
    assert last_record(tmp_path) is None and due(tmp_path) is None


def test_the_approval_card_in_the_next_turn_ends_the_note(tmp_path):
    hook, transcript, text, fp, _ = printout_project(tmp_path, [prompt("p1")])
    assert printout_stop(hook, transcript, text, "p1") == CLEAR
    turns(transcript, prompt("p1"), LATER, *approval_card("c1", fp, error=False))
    assert printout_stop(hook, transcript, "The plan is approved; its agents start.", "p2") == CLEAR
    assert due(tmp_path) is None and last_record(tmp_path)["prompt"] == "p2"


def test_with_no_card_in_the_next_turn_the_reply_is_sent_back_once_and_the_record_kept(tmp_path):
    """The record of the printout is kept, so that the card put next passes the question check; at the turn's later
    stop the note ends, e.g., when the owner asked to hold the plan."""
    hook, transcript, text, fp, shown = printout_project(tmp_path, [prompt("p1")])
    assert printout_stop(hook, transcript, text, "p1") == CLEAR
    turns(transcript, prompt("p1"), LATER)
    blocked, reason, _ = printout_stop(hook, transcript, "The tests pass.", "p2")
    assert blocked and f"The turn before ended with the whole printout of {shown}" in reason
    assert f"no approval card that carries its fingerprint, {fp}, was put in this turn" in reason
    assert last_record(tmp_path)["prompt"] == "p1" and due(tmp_path)["prompt"] == "p1"
    question = {"session_id": "s1", "prompt_id": "p2", "hook_event_name": "PreToolUse",
                "tool_name": "AskUserQuestion", "tool_input": approval_card("c1", fp)[0]["message"]["content"][0]["input"]}
    r = subprocess.run([sys.executable, str(tmp_path / ".claude" / "hooks" / "check_question_hook.py")],
                       input=json.dumps(question), capture_output=True, text=True)
    assert (r.returncode, r.stderr) == (0, ""), "the card put after the send-back passes"
    assert printout_stop(hook, transcript, "You asked to hold the plan, so no card now.", "p2", active=True) == CLEAR
    assert due(tmp_path) is None and last_record(tmp_path)["prompt"] == "p2"


def test_a_card_the_question_check_refused_does_not_count(tmp_path):
    hook, transcript, text, fp, _ = printout_project(tmp_path, [prompt("p1")])
    assert printout_stop(hook, transcript, text, "p1") == CLEAR
    turns(transcript, prompt("p1"), LATER, *approval_card("c1", fp, error=True))
    assert printout_stop(hook, transcript, "The card was refused.", "p2")[0]
    turns(transcript, prompt("p1"), LATER, *approval_card("c1", fp, labels=("Yes", "No")))
    assert printout_stop(hook, transcript, "The card is put.", "p2")[0], "a card with no option Approve"


def test_a_plan_changed_since_its_printout_ends_the_note(tmp_path):
    hook, transcript, text, fp, shown = printout_project(tmp_path, [prompt("p1")])
    assert printout_stop(hook, transcript, text, "p1") == CLEAR
    plan = json.loads((tmp_path / shown).read_text(encoding="utf-8"))
    (tmp_path / shown).write_text(json.dumps(dict(plan, goal="Fix the parser and its tests.")), encoding="utf-8")
    turns(transcript, prompt("p1"), LATER)
    assert printout_stop(hook, transcript, "The plan changed: its printout follows in the next turn.", "p2") == CLEAR
    assert due(tmp_path) is None


def test_an_approval_card_for_another_fingerprint_does_not_end_the_note(tmp_path):
    hook, transcript, text, fp, _ = printout_project(tmp_path, [prompt("p1")])
    assert printout_stop(hook, transcript, text, "p1") == CLEAR
    other = "0" * len(fp) if fp != "0" * len(fp) else "1" * len(fp)
    turns(transcript, prompt("p1"), LATER, *approval_card("c1", other, error=False))
    blocked, reason, _ = printout_stop(hook, transcript, "The plan is approved; its agents start.", "p2")
    assert blocked and fp in reason and due(tmp_path)["fingerprint"] == fp


@pytest.mark.parametrize("session", ["../s2", "a/b", "..", "s1/../../x"])
def test_a_session_id_that_is_not_a_plain_name_writes_no_file_and_a_later_card_is_refused(tmp_path, session):
    """The record's file is named by the session's id; an id with "/" or ".." would name a file elsewhere."""
    hook, transcript, text, fp, _ = printout_project(tmp_path, [prompt("p1")])
    before = {p for p in tmp_path.rglob("*") if p.is_file()}
    assert printout_stop(hook, transcript, text, "p1", session=session) == CLEAR
    made = {p for p in tmp_path.rglob("*") if p.is_file()} - before
    assert [p.name for p in made] in ([], ["hook_log.jsonl"]), made
    question = {"session_id": session, "prompt_id": "p2", "hook_event_name": "PreToolUse",
                "tool_name": "AskUserQuestion", "tool_input": approval_card("c1", fp)[0]["message"]["content"][0]["input"]}
    r = subprocess.run([sys.executable, str(tmp_path / ".claude" / "hooks" / "check_question_hook.py")],
                       input=json.dumps(question), capture_output=True, text=True)
    assert r.returncode == 2 and "no message of yours is recorded" in r.stderr
