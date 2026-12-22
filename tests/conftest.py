"""The base's suite records its own passing run, and prints the failure note after a failing one.

At the start of a run, the digest of the working folder's content is taken; at the end of a
run of the whole suite (python3 -m pytest tests: no -k, no -m, no other path) that passed,
with the same digest at its end, the run is recorded, provided a test ran: a run that ran none,
as one that only lists the tests (--collect-only) or only sets them up (--setup-only), passes
and still collected every test, so it is told by its count of tests run, the reports of a
test's call (pytest_runtest_logreport()), and writes no record. The runner, tools/run_suite.py, writes the
same record, which the git guard's merge check reads (.claude/hooks/guard_git.py); this file is
its second writer. In a run of the runner, this file writes its record inside the runner's own
copy of the last commit, which the runner removes at the run's end. A bare python3 -m pytest -q
tests writes it in the folder it runs in, where it may run: in this repository's folder and its
worktrees, .claude/hooks/guard_bash.py refuses it while the hooks are on (its item 4), and in a
clone outside them, e.g., an agent's scratch folder, it runs. tools/suite_record.py,
rendered into the root by scripts/sync_base_pipeline.py, holds the digest and the record;
without it nothing is written.

At the end of a run of the whole suite with one or more failures (failed tests and errors), the
note asks the coordinator for each cause and its proposal (the owner's ruling "Note at the run's
end", the job record's AFK-10). Its text has one home, NOTE in tools/suite_record.py, which the
runner prints too: a run through the runner here shows it twice, this file's with the count of
the tests that failed, the runner's with the count of the commands. A run of part of the suite
prints no note.
"""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "suite_record.py"
_start = {}
_ran = []   # the tests run: one entry for each report of a test's call


def _tool():
    spec = importlib.util.spec_from_file_location("suite_record_for_tests", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pytest_sessionstart(session):
    if TOOL.is_file():
        _start["digest"] = _tool().content_digest(ROOT)


def pytest_runtest_logreport(report):
    if report.when == "call":
        _ran.append(report.nodeid)


def pytest_sessionfinish(session, exitstatus):
    if not TOOL.is_file() or exitstatus != 0 or not _start.get("digest") or session.testscollected == 0 or not _ran:
        return
    tool, opt = _tool(), session.config.option
    if not tool.full_run(session.config.args, opt.keyword, opt.markexpr, ROOT / "tests", session.config.invocation_params.dir):
        return
    if tool.content_digest(ROOT) == _start["digest"]:
        tool.write_record(ROOT, _start["digest"], session.testscollected)


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    failed = sum(len(terminalreporter.stats.get(kind, [])) for kind in ("failed", "error"))
    if not failed or not TOOL.is_file():
        return
    tool, opt = _tool(), config.option
    if tool.full_run(config.args, opt.keyword, opt.markexpr, ROOT / "tests", config.invocation_params.dir):
        terminalreporter.write_line(tool.NOTE.format(n=failed))
