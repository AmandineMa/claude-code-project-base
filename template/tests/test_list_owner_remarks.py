"""Tests of tools/list_owner_remarks.py: the owner's recorded words in one list.

Each test builds a fake project with the script copied in, writes job records and a
CLAUDE.md, runs the script as the coordinator would, and reads the list it writes.
"""
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = "tools/list_owner_remarks.py"

ALPHA = """# Job: alpha

## The owner's words

2026-01-02, in chat: "write the parser first".

> keep it short

### A later remark

"no new folder"

## Plan

The owner said "use tabs" in chat, verbatim.

- The owner's ruling:
  > do not rename the files
  > anywhere

```
> a line of a log, not a quote
## not a heading
```

## The owner's words in the plan are above
"""

ALPHA_2 = """# Job: alpha, continued from JOB_alpha.md

## The owner’s words

"and the tests"
"""

BETA = """# Job: beta

The owner agreed, verbatim: "fine".
"""

CLAUDE = """# demo

## The owner's standing preferences

- Answers in short sentences.

## The rules in force

@records/RULES.md
"""

PRINCIPLES = """# Principles

1. "Plain words first."
"""

EXPECTED = """Only words inside quotation marks or block quotes can be the owner's; a block quote from outside a record's section "The owner's words" may quote another source; the text around them is the coordinator's.

# The owner's remarks, as recorded

Made by tools/list_owner_remarks.py from 3 job records and the files named: in each record, the section "The owner's words" and each block quote elsewhere, which may quote another source; then each file or section named. Each item keeps its file and lines, and its text stands between code fences as in its file. Nothing is selected or reworded.

## 1. work/alpha/JOB_alpha.md, lines 5 to 11: the section "The owner's words"

```
2026-01-02, in chat: "write the parser first".

> keep it short

### A later remark

"no new folder"
```

## 2. work/alpha/JOB_alpha.md, lines 18 to 19: a block quote outside the section "The owner's words", which may quote another source

```
  > do not rename the files
  > anywhere
```

## 3. work/alpha/JOB_alpha_2.md, line 5: the section "The owner's words"

```
"and the tests"
```

## 4. CLAUDE.md, line 5: the section "The owner's standing preferences"

```
- Answers in short sentences.
```

## 5. records/PRINCIPLES.md, whole

```
# Principles

1. "Plain words first."
```
"""


class Project:
    def __init__(self, tmp_path):
        self.root = tmp_path / "proj"
        (self.root / "tools").mkdir(parents=True)
        shutil.copy(ROOT / SCRIPT, self.root / SCRIPT)
        shutil.copy(ROOT / "tools" / "project_paths.py", self.root / "tools" / "project_paths.py")
        self.write("CLAUDE.md", CLAUDE)
        self.write("records/PRINCIPLES.md", PRINCIPLES)
        # Written in this order on purpose: the list's order must not follow the disk's.
        self.write("work/beta/JOB_beta.md", BETA)
        self.write("work/alpha/JOB_alpha_2.md", ALPHA_2)
        self.write("work/alpha/JOB_alpha.md", ALPHA)

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def run(self, *args):
        r = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, cwd=self.root)
        return r.returncode, r.stdout, r.stderr

    def out(self, rel="out.md"):
        return (self.root / rel).read_text(encoding="utf-8")


def test_the_list_holds_exactly_the_owner_s_words_in_order(tmp_path):
    p = Project(tmp_path)
    code, out, err = p.run("out.md", "--preferences", "--whole", "records/PRINCIPLES.md")
    assert code == 0, err
    assert p.out() == EXPECTED
    chars = len(EXPECTED)
    assert out == ('- work/beta/JOB_beta.md: no section "## The owner\'s words"\n'
                   f"list_owner_remarks.py: 5 items, about {(chars + 3) // 4:,} tokens ({chars:,} characters / 4), "
                   "written to out.md\n")


def test_coordinator_text_naming_the_owner_is_not_taken(tmp_path):
    p = Project(tmp_path)
    assert p.run("out.md")[0] == 0
    text = p.out()
    for line in ('use tabs', 'agreed, verbatim', '"fine"', "not a quote", "not a heading", "in the plan are above"):
        assert line not in text, line
    assert text.count("\n## ") == 3


def test_records_glob_and_a_record_without_the_section(tmp_path):
    p = Project(tmp_path)
    code, out, _ = p.run("out.md", "--records", "work/beta/JOB_*.md")
    assert code == 0
    assert "from 1 job record:" in p.out() and "No item found." in p.out()
    assert "0 items" in out and "JOB_beta.md: no section" in out
    code, out, _ = p.run("out.md", "--records", "work/none/JOB_*.md")
    assert code == 0 and "no job record matches work/none/JOB_*.md" in out


def test_a_continued_record_follows_its_first_by_number(tmp_path):
    p = Project(tmp_path)
    p.write("work/alpha/JOB_alpha_10.md", "## The owner's words\n\nten\n")
    p.write("work/alpha/JOB_alpha_3.md", "## The owner's words\n\nthree\n")
    assert p.run("out.md")[0] == 0
    titles = [ln for ln in p.out().splitlines() if ln.startswith("## ")]
    assert [t.split(",")[0] for t in titles] == [
        "## 1. work/alpha/JOB_alpha.md", "## 2. work/alpha/JOB_alpha.md", "## 3. work/alpha/JOB_alpha_2.md",
        "## 4. work/alpha/JOB_alpha_3.md", "## 5. work/alpha/JOB_alpha_10.md"]


def test_a_fence_in_an_item_is_kept_whole(tmp_path):
    p = Project(tmp_path)
    p.write("work/gamma/JOB_gamma.md", "## The owner's words\n\n````\nkept\n````\n")
    assert p.run("out.md", "--records", "work/gamma/JOB_*.md")[0] == 0
    assert "`````\n````\nkept\n````\n`````" in p.out()


def test_the_output_is_refused_in_claude_folders_and_over_other_files(tmp_path):
    p = Project(tmp_path)
    (p.root / ".claude").mkdir()
    code, _, err = p.run(".claude/remarks.md")
    assert code == 2 and "inside a folder .claude/" in err
    assert not (p.root / ".claude/remarks.md").exists()
    code, _, err = p.run("records/PRINCIPLES.md")
    assert code == 2 and "not written by this script" in err
    assert p.out("records/PRINCIPLES.md") == PRINCIPLES
    code, _, err = p.run("work/alpha/JOB_alpha.md")
    assert code == 2 and "one of the files it reads" in err
    assert p.run("out.md")[0] == 0 and p.run("out.md")[0] == 0, "its own list is replaced"
    p.write("old.md", "Only words inside quotation marks or block quotes are the owner's; "
                      "the text around them is the coordinator's.\n\n# The owner's remarks, as recorded\n")
    assert p.run("old.md")[0] == 0, "a list of the script's earlier form is replaced"
    assert p.out("old.md").startswith("Only words inside quotation marks or block quotes can be the owner's;")
    p.write("near.md", "Only words inside quotation marks or block quotes are the owner's.\n")
    code, _, err = p.run("near.md")
    assert code == 2 and "not written by this script" in err


def test_usage_errors_and_missing_inputs_exit_2(tmp_path):
    p = Project(tmp_path)
    for args in ((), ("out.md", "extra.md"), ("--preferences",), ("out.txt",), ("out.md", "--whole"),
                 ("out.md", "--whole", "records/NONE.md"), ("none/out.md",)):
        code, _, err = p.run(*args)
        assert code == 2 and "refused" in err, args
    p.write("CLAUDE.md", "# demo\n")
    code, _, err = p.run("out.md", "--preferences")
    assert code == 2 and "holds no section" in err
    assert not (p.root / "out.md").exists()
