"""Tests of .claude/hooks/owner_message.py and its module tools/owner_notes.py: the notes on a
typed message that holds words of leaving (with the printout of the current job's plan), of being
lost, or a question on a word's meaning (with its glossary entry, or a line that it has none); each
wording the owner used in the job records gives its note; the queued notes of returned agents; and
a note that repeats the last one is not shown again. A long printout is cut with a mark, and a plan check
that cannot print says so; input that is not the hooks page's is a fault, said and logged.

The input has the fields of Claude Code's hooks page, "UserPromptSubmit input"; each message is made up
or, in RECORDED, the owner's own words in a job record. The plan checks are stand-ins (no plan needed)."""
import importlib.util
import json
import pathlib
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_after_agent import project, run  # noqa: E402  the shared project

GLOSSARY = "# Glossary\n\n## Brief\n\nThe instruction an agent works from.\n\n## Job record\n\nThe record of a job.\n"


def say(proj, prompt, session="s1"):
    code, out, err = run(proj, "owner_message.py", {"session_id": session, "hook_event_name": "UserPromptSubmit",
                                                    "prompt": prompt})
    assert code == 0 and err == ""
    return out


@pytest.fixture
def proj(tmp_path):
    p = project(tmp_path, hooks=("owner_message.py",),
                tools=("job_record.py", "project_paths.py", "hook_log.py", "owner_notes.py"))
    (p / "GLOSSARY.md").write_text(GLOSSARY, encoding="utf-8")
    return p


@pytest.mark.parametrize("prompt", ["I'll be back in two hours", "going afk", "run it overnight",
                                    "I'm away until Monday"])
def test_leaving_asks_for_the_plan_and_its_open_points(proj, prompt):
    out = say(proj, prompt)
    assert "This message holds words of leaving. It is the owner's, or an agent's report" in out
    assert "If the owner is leaving, the rule is to show them the plan and ask its open points now" in out


def test_leaving_adds_the_printout_of_the_current_job_s_plan(proj):
    (proj / "tools" / "check_plan.py").write_text("import sys\nprint('**The plan of the job t**', sys.argv[1:])\n",
                                                  encoding="utf-8")
    (proj / "work/t/PLAN_t.json").write_text("{}", encoding="utf-8")
    out = say(proj, "back tomorrow")
    assert "The current job's plan, printed by the hook (python3 tools/check_plan.py work/t/PLAN_t.json --plain):" in out
    assert "**The plan of the job t** ['work/t/PLAN_t.json', '--plain']" in out


# A plan check's printout in the shape of tools/check_plan.py --plain: many agents, then the verdict and the
# fingerprint last; exit 1, as when the plan check fails.
LONG = ("import sys\nprint('**The plan of the job t**')\n"
        "for i in range(1, 121):\n    print(f'{i}. builder, on opus-high: builds part {i} of the work. ' * 2)\n"
        "print('The plan check fails: run it without the plain mode for its reasons.')\n"
        "print('The plan\\'s fingerprint: c6674764. It covers the whole plan.')\nsys.exit(1)\n")


def notes_module(proj):
    spec = importlib.util.spec_from_file_location("owner_notes_under_test", proj / "tools" / "owner_notes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_long_printout_is_cut_with_a_mark_and_keeps_its_verdict(proj):
    (proj / "tools" / "check_plan.py").write_text(LONG, encoding="utf-8")
    (proj / "work/t/PLAN_t.json").write_text("{}", encoding="utf-8")
    whole = subprocess.run([sys.executable, "tools/check_plan.py"], cwd=proj, capture_output=True, text=True).stdout.strip()
    out = say(proj, "I need to leave now")
    note = out[out.index("The current job's plan"):].rstrip("\n")   # print() ends the hook's text with a new line
    assert note.startswith("The current job's plan, printed by the hook (python3 tools/check_plan.py "
                           "work/t/PLAN_t.json --plain; the plan check ended with exit 1):\n**The plan of the job t**")
    m = notes_module(proj)
    printout = note.split(":\n", 1)[1]
    assert len(printout) <= m.MAX_PLAN + 200 < len(whole)
    left = len(whole) - len(printout.split("\n\n[The hook cut")[0]) - len(printout.split("--plain]\n\n")[1])
    assert (f"[The hook cut the printout here: {left:,} of its {len(whole):,} characters are left out. The whole "
            "printout: python3 tools/check_plan.py work/t/PLAN_t.json --plain]") in printout
    assert printout.endswith("The plan check fails: run it without the plain mode for its reasons.\n"
                             "The plan's fingerprint: c6674764. It covers the whole plan.")
    assert whole.startswith(printout.split("\n\n[The hook cut")[0]) and whole.endswith(printout.split("--plain]\n\n")[1])


@pytest.mark.parametrize("script, said", [
    ("import sys\nprint('no plan here', file=sys.stderr)\nsys.exit(2)\n",
     "ended with exit 2 and printed nothing (no plan here)."),
    ("import time\ntime.sleep(5)\n", "did not end within 1 seconds."),
], ids=["prints-nothing", "times-out"])
def test_a_plan_check_that_cannot_print_is_said(proj, monkeypatch, script, said):
    (proj / "tools" / "check_plan.py").write_text(script, encoding="utf-8")
    (proj / "work/t/PLAN_t.json").write_text("{}", encoding="utf-8")
    m = notes_module(proj)
    monkeypatch.setattr(m, "PLAN_SECONDS", 1)
    text = m.plan_printout("s1", proj)
    assert text == ("The hook could not print the current job's plan: the plan check (python3 tools/check_plan.py "
                    f"work/t/PLAN_t.json --plain) {said} Run it yourself, and show the owner the plan.")


def test_a_plan_check_that_cannot_run_is_said(proj, monkeypatch):
    (proj / "tools" / "check_plan.py").write_text("print('plan')\n", encoding="utf-8")
    (proj / "work/t/PLAN_t.json").write_text("{}", encoding="utf-8")
    m = notes_module(proj)

    def refuse(*args, **kwargs):
        raise OSError("planted: no interpreter")
    monkeypatch.setattr(m.subprocess, "run", refuse)
    assert "could not run (OSError: planted: no interpreter). Run it yourself" in m.plan_printout("s1", proj)


@pytest.mark.parametrize("data, said", [
    ("[1]", "a JSON object was expected, not list"),
    ({"session_id": "s1", "hook_event_name": "UserPromptSubmit", "prompt": 5}, "prompt is int, not text"),
], ids=["a-list", "prompt-a-number"])
def test_input_not_as_documented_is_a_logged_fault(proj, data, said):
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/owner_message.py")],
                       input=data if isinstance(data, str) else json.dumps(data), capture_output=True, text=True)
    assert (r.returncode, r.stdout) == (1, "")
    assert f"owner_message: the hook itself failed (ValueError: input not as documented: {said})" in r.stderr
    log = proj / ".claude/state/hook_log.jsonl"
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
    assert [(x["hook"], x["result"]) for x in rows] == ([("owner_message", "fault")] if isinstance(data, dict) else [])


@pytest.mark.parametrize("prompt", ["I'm lost", "I don't understand what you did", "what is going on?"])
def test_lost_asks_for_five_lines(proj, prompt):
    assert "If the owner is lost, the rule is to stop and say where things stand in five lines" in say(proj, prompt)


def test_a_word_asked_about_gets_its_glossary_entry(proj):
    out = say(proj, "What does 'job record' mean?")
    assert 'This message asks what "job record" means' in out and "## Job record\nThe record of a job." in out
    out = say(proj, "what do you mean by briefs?")
    assert "## Brief\nThe instruction an agent works from." in out
    out = say(proj, "What is a fingerprint?")
    assert 'GLOSSARY.md has no entry "fingerprint".' in out


# The owner's own wordings, each with its place in the job records (the second audit, gap 4).
RECORDED = [
    ("Show me the plan before the card. I need to leave", "JOB_base-v0.2_3.md:47", "holds words of leaving"),
    ("What is the owner's standing rule", "JOB_base-v0.2_2.md:130", 'asks what "owner\'s standing rule" means'),
    ("Records = the saved chats, right?", "JOB_base-v0.2_2.md:197", 'asks what "Records" means'),
    ("Sorry, I don't follow you", "JOB_base-v0.2_2.md:811", "holds words of being lost"),
    ("I lack context. Why are these rows on a card?", "JOB_base-v0.2_2.md:820", "holds words of being lost"),
    ("Is this about today or always? I'm lost.", "JOB_base-v0.2_2.md:769", "holds words of being lost"),
]


@pytest.mark.parametrize("prompt,place,note", RECORDED)
def test_each_recorded_wording_gives_its_note(proj, prompt, place, note):
    assert f"This message {note}" in say(proj, prompt), place


@pytest.mark.parametrize("prompt", ["I have to go", "I must go now", "back in 2 hours", "Back in an hour", "I need to go"])
def test_the_wider_words_of_leaving(proj, prompt):
    assert "holds words of leaving" in say(proj, prompt)


@pytest.mark.parametrize("prompt", ["Not following you here", "I\u2019m lost"])
def test_the_wider_words_of_being_lost(proj, prompt):
    assert "holds words of being lost" in say(proj, prompt)


def test_a_question_on_what_it_means_names_the_words_after_it(proj):
    assert 'asks what "one page every agent reads" means' in say(proj, "What does it mean one page every agent reads?")
    assert say(proj, "What does it mean?") == "", "no word is named"


@pytest.mark.parametrize("prompt", ["Leave them out (Recommended)", "Leave it out (Recommended)",
                                    "I have to go through the list first", "I need to leave a note",
                                    "I need to go back to the plan"])
def test_leave_and_go_in_another_sense_give_no_note(proj, prompt):
    assert say(proj, prompt) == ""


def test_another_message_gets_no_note(proj):
    assert say(proj, "Go on with the next step.") == ""


def test_a_note_that_repeats_the_last_one_is_not_shown_again(proj):
    assert say(proj, "I'm lost") != ""
    assert say(proj, "I'm lost") == ""
    assert say(proj, "I'm lost", session="s2") != ""


def test_the_queued_notes_of_returned_agents_are_shown(proj):
    sys.path.insert(0, str(proj / "tools"))
    try:
        import job_record
        job_record.add_note("s1", "Agent a1 returned: file its report.", proj)
    finally:
        sys.path.pop(0)
    assert "Agent a1 returned: file its report." in say(proj, "ok")
    assert say(proj, "ok") == ""
