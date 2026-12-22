"""Tests of the close-out gate's check BR (tools/closeout.py): a brief says which part of each
record it names its agent reads. Planted briefs show each case the check catches (a record named
with no part, a record named as the source of what the brief quotes, a part named and then the
record read whole) and each form it lets through (a section, a heading, an entry, a field, lines,
a locator, "read it whole", "not to be read", a record the agent writes). Then the gate around it:
a file check, its exemptions and their reasons, and brief_findings(), which the launch guard
calls (tests/test_guard_launch.py)."""
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import closeout  # noqa: E402

JOB = "work/task/JOB_task.md"
REPORT = "work/task/reports/VERIFY_a.md"
SESSION = "records/sessions/SESSION_2026-01-02.md"
PLAN = "work/task/PLAN_task.json"
BRIEF = "work/task/briefs/BRIEF_a.md"


def verdicts(text):
    return [(token, verdict) for _, token, _, verdict in closeout.named_records(text)]


CAUGHT = [
    ("Read `{JOB}`.", [(JOB, "none")]),
    ("Your sources:\n\n- `{REPORT}`;\n- `{SESSION}`;\n- `{PLAN}`.", [(REPORT, "none"), (SESSION, "none"), (PLAN, "none")]),
    ("The owner's ruling, word for word from the job record (`{JOB}`, section \"Session 4\"):", [(JOB, "source")]),
    ("Quoted from `{REPORT}`: \"the gate fails\".", [(REPORT, "source")]),
    ("The rulings below are cited from `{JOB}`.", [(JOB, "source")]),
    ("Read `{REPORT}`, sections 2 and 4. Read it whole.", [(REPORT, "whole")]),
    ("Read sections 2 and 4 of `{REPORT}`, then the rest of it in full.", [(REPORT, "whole")]),
]

PASSING = [
    ("Read `{REPORT}`, section 3.", "a section by its number"),
    ("Read `{REPORT}`, \"## Checks\".", "a heading, quoted"),
    ("Read the section \"The answer\" of `{REPORT}`.", "a section by its heading"),
    ("Read the entry of session 4 in `{JOB}`.", "an entry"),
    ("Read `{JOB}`, lines 10 to 40.", "a line range"),
    ("Read `{JOB}:10-40`.", "a locator"),
    ("Read `{REPORT}#checks`.", "a locator by its heading"),
    ("Read your agent's entry of `{PLAN}`.", "the agent's entry of a plan"),
    ("Read the field `writes` of `{PLAN}`.", "a field"),
    ("Read `{REPORT}`, finding F-2.", "an entry by its id"),
    ("Read `{REPORT}`. Its findings 2 and 3 bear on this file.", "the part named in a later sentence"),
    ("Read `{REPORT}` whole.", "read it whole"),
    ("Read `{JOB}` in full.", "read it in full"),
    ("The ruling, word for word from `{JOB}` (quoted here, not to be read).", "quoted, not to be read"),
    ("The job record `{JOB}` holds the plan; do not read it.", "not to be read"),
    ("Read `{REPORT}` and `{JOB}`, sections 1 of each.", "two records sharing one clause"),
    ("Read `{REPORT}`, section 2. You fix all of it.", "\"all of it\" with no word of reading"),
]

NOT_READ = [
    ("Your report: `work/task/reports/BUILD_x.md`.", "after \"Your report:\""),
    ("Write your findings to `work/task/reports/BUILD_x.md`.", "a record to write"),
    ("`work/task/reports/BUILD_x.md` (to be written) holds your report.", "to be written"),
    ("## Your report\n\n`work/task/reports/BUILD_x.md`, with its sections.", "under the heading \"Your report\""),
    ("## What you write\n\n- `work/task/reports/BUILD_x.md`.", "under the heading \"What you write\""),
    ("```\npython3 tools/x.py {JOB}\n```", "a fenced block"),
    ("> Read `{JOB}`.", "a quoted block"),
]


def form(text):
    return text.format(JOB=JOB, REPORT=REPORT, SESSION=SESSION, PLAN=PLAN)


@pytest.mark.parametrize("text, expected", CAUGHT)
def test_each_case_is_caught(text, expected):
    assert verdicts(form(text)) == expected


@pytest.mark.parametrize("text, what", PASSING)
def test_each_passing_form_goes_through(text, what):
    found = verdicts(form(text))
    assert found and all(v == "pass" for _, v in found), (what, found)


@pytest.mark.parametrize("text, what", NOT_READ)
def test_a_record_the_agent_writes_and_a_quoted_or_fenced_one_are_not_read(text, what):
    assert verdicts(form(text)) == [], what


def test_the_kind_and_the_line_of_each_record():
    text = form("# Brief\n\nRead `{JOB}`.\n\nThen `{SESSION}` and\n`{PLAN}`.\n")
    assert [(line, kind) for line, _, kind, _ in closeout.named_records(text)] == [
        (3, "job record"), (5, "session record"), (6, "plan")]


def test_the_findings_say_what_to_add():
    found = dict(((token, verdict), (line, closeout.BR_FIXES[verdict])) for line, token, _, verdict in
                 closeout.named_records(form("Read `{JOB}`.\n\nVerbatim from `{REPORT}`:")))
    assert "name the section (its number or heading), the entry, the field or the lines to read" in found[(JOB, "none")][1]
    assert "say it is not to be read" in found[(REPORT, "source")][1]
    assert "then says to read it whole: say one of the two" in closeout.BR_FIXES["whole"]


# --- the gate around the check ---------------------------------------------------------------------------

def project(tmp_path, briefs, exempt=(), enabled=("BR",)):
    for rel, text in briefs.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(form(text), encoding="utf-8")
    cfg = {"enabled_checks": list(enabled),
           "BR": {"files": ["work/*/briefs/*.md"], "exempt": list(exempt)},
           "SF": {"files": ["work/*/briefs/*.md"], "exempt": [], "removed": []}}
    (tmp_path / "tools").mkdir(exist_ok=True)
    (tmp_path / "tools/closeout.json").write_text(json.dumps(cfg), encoding="utf-8")
    return tmp_path


def test_br_reports_each_brief_and_record_and_skips_an_exempted_brief(tmp_path):
    root = project(tmp_path, {BRIEF: "# Brief\n\nRead `{JOB}`.\n", "work/task/briefs/BRIEF_b.md": "Read `{JOB}` whole.\n",
                              "work/task/briefs/BRIEF_old.md": "Read `{REPORT}`.\n"},
                   exempt=[{"file": "work/task/briefs/BRIEF_old.md", "reason": "Launched before the check."}])
    findings, read = closeout.run(root)
    assert [f[:3] for f in findings] == [("BR", BRIEF, 3)]
    assert findings[0][3].startswith(f"names the job record `{JOB}` without the part its agent reads: ")
    assert read["BR"] == "2 briefs, 2 records named in them, 1 briefs exempted"


def test_br_is_a_file_check_and_runs_when_a_brief_is_written(tmp_path):
    assert "BR" in closeout.FILE_CHECKS and "BR" not in closeout.EVERY_COMMIT
    assert "BR" in closeout.load_settings(ROOT)["enabled_checks"]
    root = project(tmp_path, {BRIEF: "Read `{JOB}`.\n", JOB: "# Job\n"}, enabled=("SF", "BR"))
    assert closeout.findings_naming(BRIEF, root) == [
        f"BR {BRIEF}:1 " + closeout.BR_FIXES["none"].format(kind="job record", token=JOB)]


def test_brief_findings_follow_the_settings(tmp_path):
    root = project(tmp_path, {BRIEF: "Read `{JOB}`.\n", "work/task/briefs/BRIEF_old.md": "Read `{JOB}`.\n",
                              "work/task/notes/BRIEF_n.md": "Read `{JOB}`.\n"},
                   exempt=[{"file": "work/task/briefs/BRIEF_old.md", "reason": "Launched before the check."}])
    assert closeout.brief_findings(BRIEF, root) == [
        f"BR {BRIEF}:1 " + closeout.BR_FIXES["none"].format(kind="job record", token=JOB)]
    assert closeout.brief_findings("work/task/briefs/BRIEF_old.md", root) == [], "an exempted brief"
    assert closeout.brief_findings("work/task/notes/BRIEF_n.md", root) == [], "a file BR's files do not hold"
    project(tmp_path, {}, enabled=("SF",))
    assert closeout.brief_findings(BRIEF, root) == [], "BR not enabled"
    project(tmp_path, {}, exempt=[{"file": "work/task/briefs/BRIEF_old.md"}])
    with pytest.raises(closeout.SettingsError, match="BR: each exempt entry needs a file and its reason"):
        closeout.brief_findings(BRIEF, root)
