"""Tests of tools/privacy_check.py: first on this project's own tree, so that the check runs with the
suite; then on a repository of the test's own, in a temporary folder, with a private folder data/
and a fault planted in a public file each time.

The planted addresses, keys, paths and numbers are put together when the test runs: written whole
in this file, they would be findings of the first test."""
import hashlib
import json
import pathlib
import random
import shutil
import string
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import privacy_check as pc  # noqa: E402

GIT = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test", "-c", "init.defaultBranch=main"]
SECRET = "The owner's letter to the bank names the sum they still owe and the day it falls due."
ADDRESS = "@".join(["jo.sample", "mailbox.fr"])     # an address of no allow list
TOKEN = "gh" + "p_" + "".join(random.Random(3).choice(string.ascii_letters + string.digits) for _ in range(36))
SESSION = "1029" + "38475610"                       # an invented session folder number, of 12 digits
SCRATCH = "/".join(["", "tmp", "claude-0", "s", SESSION, "scratchpad", "notes.md"])
HOME = "/".join(["", "home", "jo.sample"])          # a home folder of no allow list
PHONE = " ".join(["+33", "6", "12", "34", "56", "78"])


def git(root, *args):
    return subprocess.run([*GIT, *args], cwd=root, check=True, capture_output=True, text=True).stdout


def put(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def random_string(seed, n=40):
    """A string as random as a key, with capitals, small letters and digits."""
    rng = random.Random(seed)
    while True:
        s = "".join(rng.choice(string.ascii_letters + string.digits) for _ in range(n))
        if pc.random_looking(s):
            return s


@pytest.fixture
def project(tmp_path):
    """A repository with a private folder data/ that holds SECRET, and public files that hold none of it."""
    root = tmp_path / "project"
    put(root, "tools/project_paths.py", 'PRIVATE = "data"\n')
    put(root, "README.md", "# The method\n\nA project that keeps its records in data/.\n")
    put(root, "data/records/letter.md", f"# The letter\n\n{SECRET}\n\nShort answer: yes.\n")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    return root


def check(root, *args):
    return pc.main(["--root", str(root), *args])


def longest_shared_run(out, text):
    """The length of the longest run of `text`'s characters that the output prints."""
    best = 0
    for i in range(len(text)):
        while i + best < len(text) and text[i:i + best + 1] in out:
            best += 1
    return best


# --- this project's own tree -------------------------------------------------------------------------

def tracked_copy(root, dest):
    """A copy of the project in a repository of its own, for a project folder that is not one (e.g., a fresh
    render): the check reads the files Git would track."""
    shutil.copytree(root, dest, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
    git(dest, "init", "-q")
    return dest


def is_top(root):
    r = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return r.returncode == 0 and pathlib.Path(r.stdout.strip()).resolve() == root.resolve()


def test_this_project_publishes_nothing_the_check_finds(tmp_path, capsys):
    """The check on this project's working tree, as tools/export_public.py would run it on a commit: a finding
    fails the suite until the line is reworded, the file left out, or the finding allowed in the settings with
    its reason."""
    root = ROOT if is_top(ROOT) else tracked_copy(ROOT, tmp_path / "copy")
    code = check(root)
    out = capsys.readouterr().out
    assert code == 0, out


# --- a line of a private record ----------------------------------------------------------------------

def test_a_public_file_that_repeats_a_private_line_fails_and_does_not_print_it(project, capsys):
    put(project, "docs/notes.py", f'TEXT = "{SECRET.upper()}"  # put back\n')
    code = check(project)
    out = capsys.readouterr().out
    assert code == 1, out
    finding = next(line for line in out.splitlines() if line.startswith("PL "))
    assert finding.startswith("PL docs/notes.py:1 repeats a line of data/records/letter.md:3: "), finding
    assert longest_shared_run(out.casefold(), SECRET.casefold()) <= pc.SHOWN_CHARS, out
    assert "PRIVACY: 1 FINDINGS" in out


def test_marks_case_and_spacing_do_not_hide_a_repeated_line(project, capsys):
    put(project, "notes.md", "> - " + "  ".join(SECRET.replace("'", "\u2019").split()).lower() + "\n")
    assert check(project) == 1, capsys.readouterr().out


def test_short_lines_headings_table_heads_and_fenced_code_are_not_compared(project, capsys):
    head = "| The client | The sum they owe | The day it falls due | Paid |"
    put(project, "data/records/plan.md", "# The letter to the bank, the sum and the day it falls due\n\n```\n"
                                         "for each row of the table print its name and its sum\n```\nOK, go on.\n\n"
                                         f"{head}\n|---|---|---|---|\n| A | 1 | 2 | no |\n")
    put(project, "README.md", "# The letter to the bank, the sum and the day it falls due\n\nOK, go on.\n"
                              f"for each row of the table print its name and its sum\n{head}\n")
    code = check(project)
    out = capsys.readouterr().out
    assert code == 0, out
    put(project, "data/records/plan.md", f"{head}\n")
    assert check(project) == 1, "a line like a table's head, with no rule under it, is compared"


def test_a_part_of_a_private_line_is_let_through(project, capsys):
    """What the check lets through, as its docstring says: a few words of a longer line."""
    put(project, "README.md", "the sum they still owe and the day\n")
    assert check(project) == 0, capsys.readouterr().out


def test_a_text_value_of_a_private_json_record_is_compared(project, capsys):
    put(project, "data/records/answers.json", json.dumps({"q1": {"answer": "We keep the second offer and "
                                                                           "refuse the first one politely."}}))
    put(project, "docs/page.md", "Then: we keep the second offer and refuse the first one politely, they said.\n")
    code = check(project)
    out = capsys.readouterr().out
    assert code == 1 and "of data/records/answers.json:1:" in out, out


def test_an_allowed_line_passes_and_is_listed_with_its_reason(project, capsys):
    put(project, "docs/notes.md", SECRET + "\n")
    check(project)
    key = capsys.readouterr().out.split('"lines", "')[1].split('"')[0]
    put(project, "tools/privacy_check.json", json.dumps({"allow": {"lines": {key: "a sample the owner wrote to be "
                                                                                 "published"}}}))
    code = check(project)
    out = capsys.readouterr().out
    assert code == 0, out
    assert f"line {key} (docs/notes.md:1): a sample the owner wrote to be published" in out


def test_the_base_s_own_lines_in_the_private_folder_are_allowed_with_their_reason(project, capsys):
    """The base writes them into files of the private folder and repeats them in its public files."""
    line = next(iter(pc.BASE_LINES))
    put(project, "data/records/STATE_HISTORY.md", f"# State history\n\n{line}\n")
    put(project, "tools/switch_tracking.py", f'TEXT = "{line}"\n')
    code = check(project)
    out = capsys.readouterr().out
    assert code == 0, out
    key = pc.digest(" ".join(pc.words(line)))
    assert f"  - line {key} (tools/switch_tracking.py:1): {pc.BASE_LINES[line]}" in out


def test_the_reports_and_the_scripts_of_a_job_are_set_aside_with_their_reason(project, capsys):
    put(project, "data/work/apply/reports/CHECK_letter.md", "The page reads: for each row of the table print its "
                                                            "name and its sum\n")
    put(project, "data/work/apply/scripts/edit.py", 'NEW = "for each row of the table print its name and its sum"\n')
    put(project, "README.md", "for each row of the table print its name and its sum\n")
    code = check(project)
    out = capsys.readouterr().out
    assert code == 0, out
    assert "  - data/work/*/reports/ (1 file): the agents' reports" in out
    assert "  - data/work/*/scripts/ (1 file): the scripts of a job" in out


def test_a_set_aside_of_the_settings_is_listed_with_its_reason(project, capsys):
    put(project, "data/drafts/page.md", "for each row of the table print its name and its sum\n")
    put(project, "README.md", "for each row of the table print its name and its sum\n")
    assert check(project) == 1, capsys.readouterr().out
    put(project, "tools/privacy_check.json", json.dumps({"not_private": {"data/drafts/": "drafts of public pages"}}))
    code = check(project)
    out = capsys.readouterr().out
    assert code == 0, out
    assert "  - data/drafts/ (1 file): drafts of public pages" in out


def test_paths_left_out_by_the_command_or_the_settings_are_private(project, capsys):
    put(project, "notes/mine.md", "Our landlord agreed to wait until the end of March for the rent.\n")
    put(project, "README.md", "Our landlord agreed to wait until the end of March for the rent.\n")
    assert check(project) == 0, capsys.readouterr().out
    assert check(project, "--exclude", "notes") == 1, capsys.readouterr().out
    put(project, "privacy.json", json.dumps({"exclude": ["notes"]}))
    code = check(project, "--settings", "privacy.json")
    out = capsys.readouterr().out
    assert code == 1 and "left out: data, notes; settings: privacy.json." in out, out


def test_a_commit_is_read_as_git_stores_it(project, capsys):
    put(project, "README.md", SECRET + "\n")
    assert check(project, "--commit", "HEAD") == 0, capsys.readouterr().out
    assert check(project) == 1, capsys.readouterr().out


# --- an email address ----------------------------------------------------------------------------------

def test_an_address_of_no_allow_list_fails_and_is_shown_short(project, capsys):
    put(project, "docs/contacts.md", f"Write to {ADDRESS} for the keys.\n")
    code = check(project)
    out = capsys.readouterr().out
    assert code == 1, out
    assert f"EM docs/contacts.md:1 holds an email address, j...@{ADDRESS.split('@')[1]}" in out
    assert ADDRESS not in out


def test_the_addresses_every_project_may_publish_are_listed_with_their_reasons(project, capsys):
    put(project, "docs/commits.md", "Co-Authored-By: Claude <noreply@anthropic.com>\n"
                                    "git -c user.email=test@example.invalid\nuses: actions/checkout@v4 and pkg@1.2.3\n")
    code = check(project)
    out = capsys.readouterr().out
    assert code == 0, out
    assert "email noreply@anthropic.com (docs/commits.md:1): Claude's address" in out
    assert "email @invalid (docs/commits.md:2): a top-level domain kept as never valid" in out


def test_an_address_the_settings_allow_passes(project, capsys):
    put(project, "docs/contacts.md", f"Write to {ADDRESS}.\n")
    put(project, "tools/privacy_check.json", json.dumps({"allow": {"emails": {"@mailbox.fr": "the project's own "
                                                                                           "address for issues"}}}))
    code = check(project)
    out = capsys.readouterr().out
    assert code == 0, out
    assert "email @mailbox.fr (docs/contacts.md:1): the project's own address for issues" in out


# --- a key or a token ------------------------------------------------------------------------------------

def test_a_token_of_a_known_form_fails_and_is_shown_short(project, capsys):
    put(project, "deploy.sh", f"export TOKEN={TOKEN}\n")
    code = check(project)
    out = capsys.readouterr().out
    assert code == 1, out
    assert 'KY deploy.sh:1 holds what looks like a GitHub token, "ghp_..."' in out
    assert TOKEN not in out


def test_a_long_random_string_fails_and_can_be_allowed(project, capsys):
    key = random_string(11)
    put(project, "settings.ini", f"secret = {key}\n")
    assert check(project) == 1, capsys.readouterr().out
    put(project, "tools/privacy_check.json", json.dumps({"allow": {"keys": {pc.digest(key): "a test key of no "
                                                                                          "service"}}}))
    code = check(project)
    out = capsys.readouterr().out
    assert code == 0, out
    assert f"key {pc.digest(key)} (settings.ini:1): a test key of no service" in out


def test_digests_paths_and_lock_file_hashes_are_not_keys(project, capsys):
    import base64
    lock = "sha512-" + base64.b64encode(random.Random(5).randbytes(64)).decode()
    put(project, "files.txt", f"{hashlib.sha256(b'x').hexdigest()}\n{lock}\n"
                              "work/apply/scripts/make_the_letter_and_its_tests_2026.py\n")
    assert check(project) == 0, capsys.readouterr().out


def test_a_key_after_an_equals_sign_in_a_query_or_after_a_word_fails(project, capsys):
    lines = [f"API_KEY={random_string(12)}", f"https://h.example.com/a?key={random_string(13)}&b=1",
             "secret_" + random_string(14), "token-" + random_string(15)]
    put(project, "deploy.env", "\n".join(lines) + "\n")
    code = check(project)
    out = capsys.readouterr().out
    assert code == 1, out
    kinds = [f.split()[1] for f in out.splitlines() if f.startswith("KY ")]
    assert kinds == [f"deploy.env:{n}" for n in (1, 2, 3, 4)], out


def test_no_digest_of_a_lock_file_is_a_key(project, capsys):
    import base64
    rng = random.Random(7)
    lines = [f'      "integrity": "sha{a}-{base64.b64encode(rng.randbytes(n)).decode()}",\n'
             for a, n in [(512, 64), (384, 48), (256, 32)] * 20]
    put(project, "package-lock.json", "".join(lines))
    assert check(project) == 0, capsys.readouterr().out


def test_an_address_in_markdown_emphasis_fails(project, capsys):
    put(project, "docs/contacts.md", f"Write to _{ADDRESS}_ or __{ADDRESS}__.\n")
    code = check(project)
    out = capsys.readouterr().out
    assert code == 1, out
    assert out.count("EM docs/contacts.md:1 ") == 2, out


# --- a scratch-folder path, a home path, a phone-like number, a commit id ----------------------------------------

def head(root):
    return git(root, "rev-parse", "HEAD").strip()


@pytest.mark.parametrize("text,finding,hidden", [
    (SCRATCH, 'SP docs/page.md:1 holds a scratch-folder path, "/tmp/..."', SESSION),
    ("/".join(["", "tmp", "claude-0", "-home-x", "f81d4fae-7dec-" + "11d0-a765-00a0c91e6bf6", "tasks"]),
     'SP docs/page.md:1 holds a scratch-folder path, "/tmp/..."', "f81d4fae"),
    ("/".join(["", "var", "folders", "2k", "9q8l7x5n3m1b" + "_0000gn", "T"]),
     'SP docs/page.md:1 holds a scratch-folder path, "/var/folders/..."', "9q8l7x5n3m1b"),
    ("/".join(["", "tmp", "tmp" + "a8x0k2_c", "out.txt"]), 'SP docs/page.md:1 holds a scratch-folder path, "/tmp/..."',
     "a8x0k2_c"),
    (HOME + "/notes.md", 'HM docs/page.md:1 holds a home path, "/home/..."', "jo.sample"),
    ("/".join(["", "Users", "jsample", "Desktop"]), 'HM docs/page.md:1 holds a home path, "/Users/..."', "jsample"),
    ("\\".join(["C:", "Users", "jsample", "Documents"]), 'HM docs/page.md:1 holds a home path, "C:\\Users\\..."',
     "jsample"),
    (PHONE, "PH docs/page.md:1 holds a phone-like number of 11 digits", "12 34 56"),
    ("tel:" + PHONE.replace(" ", ""), "PH docs/page.md:1 holds a phone-like number of 11 digits", "123456"),
    ("+33 (0)" + PHONE[4:], "PH docs/page.md:1 holds a phone-like number of 12 digits", "12 34 56"),
    ("(555) " + "123-4567", "PH docs/page.md:1 holds a phone-like number of 10 digits", "123-4567"),
    (".".join(["06", "12", "34", "56", "78"]), "PH docs/page.md:1 holds a phone-like number of 10 digits", "34.56"),
    (" ".join(["020", "7946", "0958"]), "PH docs/page.md:1 holds a phone-like number of 11 digits", "7946"),
])
def test_each_new_kind_is_found_and_shown_short(project, capsys, text, finding, hidden):
    put(project, "docs/page.md", f"See {text}.\n")
    code = check(project)
    out = capsys.readouterr().out
    assert code == 1, out
    assert finding in out
    assert hidden not in out, "the finding printed more than its kind"


def test_a_commit_id_of_the_repository_is_found_short_or_long(project, capsys):
    commit = head(project)
    other = ("0" if commit[0] != "0" else "1") + commit[1:7]   # 7 hexadecimal digits of no commit
    put(project, "docs/page.md", f"Fixed in {commit[:7]}, that is {commit}, not in {other}.\n")
    code = check(project)
    out = capsys.readouterr().out
    assert code == 1, out
    assert "CI docs/page.md:1 holds the id of a commit of this repository, 7 hexadecimal digits" in out
    assert "CI docs/page.md:1 holds the id of a commit of this repository, 40 hexadecimal digits" in out
    assert out.count("CI docs/page.md:1 ") == 2, "a string of no commit was found"
    assert commit[:7] not in out


def test_the_check_asks_its_port_once_and_finds_what_the_port_names():
    """run_check() with an in-memory stand-in for the commits of a repository: the strings of all the files go in one
    call, and only the strings the stand-in names are findings; with no string, one string, and several."""
    asked = []

    def commits(ids):
        asked.append(set(ids))
        return {"abcdef1"} & set(ids)

    found = pc.run_check({"docs/a.md": b"Fixed in abcdef1, not in fedcba9.\n", "docs/b.md": b"See 0123abc.\n"}, {},
                         commits=commits).findings
    assert asked == [{"abcdef1", "fedcba9", "0123abc"}], "one call for the strings of every file"
    assert [f[:3] for f in found] == [("CI", "docs/a.md", 1)]
    assert pc.run_check({"docs/c.md": b"No id here.\n"}, {}, commits=commits).findings == []
    assert [f[:3] for f in pc.run_check({"docs/d.md": b"See abcdef1.\n"}, {}, commits=commits).findings] == [
        ("CI", "docs/d.md", 1)]


@pytest.mark.parametrize("field,entry,text,kind", [
    ("scratch_paths", "/".join(["", "tmp", "claude-0", "s", SESSION]), SCRATCH, "scratch path"),
    ("home_paths", HOME, HOME + "/notes.md", "home path"),
    ("phones", PHONE.replace(" ", ""), PHONE, "phone"),
    ("commits", None, None, "commit"),
])
def test_each_new_kind_can_be_allowed_by_its_value(project, capsys, field, entry, text, kind):
    """A path by a folder it lies in, a number by its digits, a commit's long id by its short one."""
    if field == "commits":
        entry, text = head(project)[:7], head(project)
    put(project, "docs/page.md", f"See {text}.\n")
    assert check(project) == 1, capsys.readouterr().out
    put(project, "tools/privacy_check.json", json.dumps({"allow": {field: {entry: "published on purpose"}}}))
    code = check(project)
    out = capsys.readouterr().out
    assert code == 0, out
    assert f"  - {kind} {entry} (docs/page.md:1, tools/privacy_check.json:1): published on purpose" in out


def test_dates_versions_digests_and_paths_with_no_id_or_user_are_let_through(project, capsys):
    """What the four kinds let through, as the docstring says."""
    other = ("0" if head(project)[0] != "0" else "1") + head(project)[1:7]   # 7 hexadecimal digits of no commit
    put(project, "docs/page.md", "\n".join([
        "On 2026-12-20, 20.12.2026, 12/20/2026 and 2026/12/20 at 08:00:00 or 12:34:56.",
        "Versions 1.2.3, 10.0.19041.1 and v3.11.4; the address 192.168.100.200; 26 000 000 and 12.345.678.",
        "Lines 19 21 25 26 27; the stamp 1700000000.000200; the digits 0612345678 alone.",
        f"The digests 4a7d1ed414474e40 and {hashlib.sha256(b'x').hexdigest()}, and {other}, name no commit.",
        "/tmp/s/1/scratchpad, /tmp/claude-0/s/1/scratchpad/x.md and /tmp/hooktest/agent-def456.jsonl",
        "/home/<user>/notes, ~/notes, $HOME/notes, /root/notes, C:\\Users\\Public\\notes and "
        "https://example.com/home/jo/notes",
    ]) + "\n")
    code = check(project)
    out = capsys.readouterr().out
    assert code == 0, out


def test_the_base_s_invented_home_folders_are_allowed_with_their_reason(project, capsys):
    put(project, "tests/test_paths.py", 'SRC = "/home/someone/base"\n')
    code = check(project)
    out = capsys.readouterr().out
    assert code == 0, out
    assert f"  - home path /home/someone (tests/test_paths.py:1): {pc.ALLOWED_HOMES['/home/someone']}" in out


def test_git_that_cannot_answer_is_a_usage_error(tmp_path):
    """The commits of a folder that is no repository: git cannot say which strings name one."""
    named = pc.commits_in(tmp_path / "nowhere")
    assert named(set()) == set()
    with pytest.raises(pc.Usage, match="git cat-file failed"):
        named({"abcdef1"})


# --- the check's own faults --------------------------------------------------------------------------------

def test_a_folder_that_is_not_a_repository_is_a_usage_error(tmp_path, capsys):
    assert check(tmp_path) == 2
    assert "is not the top folder of a git repository" in capsys.readouterr().err


@pytest.mark.parametrize("args,said", [
    (["--commit", "nothing-here"], "no commit"),
    (["--exclude", "../outside"], "is not a plain path in the project's folder"),
    (["--settings", "missing.json"], "is not a file of the tree checked"),
])
def test_a_bad_argument_is_a_usage_error(project, capsys, args, said):
    code = check(project, *args)
    assert code == 2 and said in capsys.readouterr().err


@pytest.mark.parametrize("text,said", [
    ("{not json", "is not JSON"),
    ('["a list"]', "is not a JSON object"),
    ('{"exclude": "notes"}', '"exclude" is not a list of paths'),
    ('{"allow": {"lines": {"abc": ""}}}', "is not an object of names and their reasons"),
    ('{"allow": {"words": {}}}', '"allow" is not an object of'),
    ('{"allow": {"commits": {"abc": "a reason"}}}', "'abc' is not a commit id of 7 to 40 hexadecimal digits"),
    ('{"allow": {"home_paths": {"/": "a reason"}}}', "'/' is no path below a folder"),
    ('{"exlude": ["notes"]}', "'exlude' is not a field it can hold"),
])
def test_bad_settings_are_a_usage_error(project, capsys, text, said):
    put(project, "tools/privacy_check.json", text)
    code = check(project)
    assert code == 2 and said in capsys.readouterr().err
