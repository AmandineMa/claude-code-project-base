"""Offline tests of tools/robots_check.py: no network, literal robots.txt bodies only.

Cases marked fail-open are those Python's own urllib.robotparser gets wrong; getting them
wrong would let the browser-header retry run against a site that said no.
"""
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import robots_check  # noqa: E402
from robots_check import allowed, has_undecodable_rule, is_robots_body  # noqa: E402

BLANKS = "User-agent: *\n\n\nAllow: /\n\nDisallow: /private/\n\nSitemap: https://x/sitemap.xml\n"
API = "User-agent: *\nDisallow: /api/\n"


@pytest.fixture
def fetched(monkeypatch):
    """Make gate() read the given (body, status) pairs, in order, instead of the network."""
    def install(*answers):
        calls = []

        def fake(url, ua, seconds=None):
            calls.append((url, ua) if seconds is None else (url, ua, seconds))
            return answers[min(len(calls), len(answers)) - 1]
        monkeypatch.setattr(robots_check, "_fetch", fake)
        return calls
    return install


def test_blank_lines_inside_a_record_do_not_end_it():   # fail-open
    assert not allowed(BLANKS, "*", "/private/")
    assert allowed(BLANKS, "*", "/public/")


def test_longest_match_wins_over_rule_order():   # fail-open
    assert not allowed("User-agent: *\nAllow: /\nDisallow: /cs/\n", "*", "/cs/deep/page")


def test_longest_match_can_unblock():
    body = "User-agent: *\nDisallow: /\nAllow: /docs/\n"
    assert allowed(body, "*", "/docs/x")
    assert not allowed(body, "*", "/other")


@pytest.mark.parametrize("body", ["User-agent: *\nDisallow: /a\nAllow: /a\n",
                                  "User-agent: *\nAllow: /a\nDisallow: /a\n"])
def test_equal_specificity_goes_to_disallow(body):
    assert not allowed(body, "*", "/a")


def test_wildcard_and_end_anchor():
    body = "User-agent: *\nDisallow: /*.pdf$\n"
    assert not allowed(body, "*", "/files/report.pdf")
    assert allowed(body, "*", "/files/report.pdf.html")


def test_dollar_mid_pattern_is_literal():
    body = "User-agent: *\nDisallow: /tag/$var\n"
    assert not allowed(body, "*", "/tag/$var/sub")


def test_empty_disallow_and_empty_file_allow():
    assert allowed("User-agent: *\nDisallow:\n", "*", "/anything")
    assert allowed("", "*", "/x")


def test_comments_are_stripped():
    assert not allowed("User-agent: *\nDisallow: /x  # no\n", "*", "/x")


def test_named_agent_opt_out_is_honoured():
    body = "User-agent: Claude-User\nDisallow: /\n\nUser-agent: *\nAllow: /\n"
    assert not allowed(body, "claude-user", "/a")
    assert allowed(body, "*", "/a")


def test_falls_back_to_star():
    assert not allowed(API, "Claude-User", "/api/v1")


def test_percent_encoded_rule_matches():   # fail-open
    assert not allowed("User-agent: *\nDisallow: /foo%20bar\n", "*", "/foo bar")


def test_byte_order_mark_does_not_hide_the_first_group():   # fail-open
    assert not allowed("﻿User-agent: *\nDisallow: /\n", "*", "/x")


def test_soft_200_is_not_a_robots_file():
    assert not is_robots_body("<html><body>Not found</body></html>")
    assert is_robots_body("   \n")
    assert is_robots_body("Sitemap: https://x/s.xml\n")


def test_undecodable_rule_is_detected():
    assert has_undecodable_rule("User-agent: *\nDisallow: /caf�\n")
    assert not has_undecodable_rule("User-agent: *\n# caf�\nDisallow: /x\n")


def test_gate_404_means_allowed(fetched):
    fetched(("", 404))
    rc, msg = robots_check.gate("https://example.com/page")
    assert rc == 0 and "no robots.txt" in msg


def test_gate_disallowed(fetched):
    fetched((API, 200))
    rc, msg = robots_check.gate("https://example.com/api/x?q=1")
    assert rc == 1 and "DISALLOWED" in msg


def test_gate_soft_200_is_unconfirmed(fetched):
    fetched(("<html>oops</html>", 200))
    rc, msg = robots_check.gate("https://example.com/page")
    assert rc == 1 and "UNCONFIRMED" in msg


def test_gate_reads_as_browser_when_refused(fetched):
    calls = fetched(("", 403), ("User-agent: *\nAllow: /\n", 200))
    rc, _ = robots_check.gate("https://example.com/page")
    assert rc == 0 and len(calls) == 2 and calls[1][1] == robots_check.BROWSER


def test_gate_asks_only_for_robots_txt(fetched):
    calls = fetched(("", 404))
    robots_check.gate("https://example.com/a/b?c=d")
    assert calls[0][0] == "https://example.com/robots.txt"


def test_gate_network_failure_is_unconfirmed(monkeypatch):
    def boom(url, ua):
        raise RuntimeError("curl exit 6")
    monkeypatch.setattr(robots_check, "_fetch", boom)
    rc, msg = robots_check.gate("https://example.com/")
    assert rc == 1 and "UNCONFIRMED" in msg


def test_cli_without_url_fails():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "robots_check.py")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 2


def test_with_seconds_each_read_gets_half_the_time_left_at_most_twelve(fetched):
    """The Bash guard passes --seconds: the time its own limit leaves the check (report 2, finding 9)."""
    calls = fetched(("", 403), ("User-agent: *\nAllow: /\n", 200))
    rc, _ = robots_check.gate("https://example.com/page", seconds=10)
    assert rc == 0 and len(calls) == 2
    assert 4 < calls[0][2] <= 5 and 0 < calls[1][2] <= 5
    calls = fetched(("", 404))
    robots_check.gate("https://example.com/page", seconds=100)
    assert calls[0][2] == 12, "never more than a read's usual 12 seconds"


def test_with_seconds_a_check_that_runs_out_of_time_exits_3(fetched, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(robots_check.time, "monotonic", lambda: clock[0])
    answers = iter([("", 403)])

    def slow(url, ua, seconds=None):
        clock[0] += 9.5   # the first read took nearly all of the 10 seconds
        return next(answers)
    monkeypatch.setattr(robots_check, "_fetch", slow)
    rc, msg = robots_check.gate("https://example.com/page", seconds=10)
    assert rc == 3 and "no time left within 10 seconds" in msg and "HTTP 403" in msg


@pytest.mark.parametrize("argv, expected", [(["https://x/"], ("https://x/", None)),
                                            (["--seconds", "20", "https://x/"], ("https://x/", 20.0)),
                                            (["--seconds", "0", "https://x/"], None),
                                            (["--seconds", "x", "https://x/"], None),
                                            (["--seconds", "5"], None), ([], None)])
def test_the_command_line(argv, expected):
    assert robots_check.arguments(argv) == expected
    if expected is None:
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "robots_check.py"), *argv],
                           capture_output=True, text=True, timeout=30)
        assert r.returncode == 2 and "--seconds S" in r.stderr
