"""What the template's tools and hooks promise, read against their tests and the pipeline's texts.

Three scans of the template's code, with no render:

- an option that takes several values keeps each use of it, so that a second `--allow` does
  not drop the first (test 3 (c) of work/base-v0.2/reports/VERIFY_testgaps.md);
- each exit code a docstring names is asserted in the tool's own test file (test 9);
- each hook and tool is named in at least one pipeline text. The table of rule holders,
  .claude/skills/coordinator/rule_holders.md, is where a hook or a tool is named: the scan reads
  it with every other file under .claude/skills/ (card 4 of
  work/base-v0.2/reports/WEIGH_r3_shorten.md, as the owner ruled it; the home audit's row 3,
  work/base-v0.2/reports/VERIFY_homes.md, part 2).

The helpers below read the template's code; tests/test_render.py, tests/test_text_facts.py and
tests/test_one_home.py use them too, so each lives here once.
"""
import ast
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "template"
CODE_FOLDERS = ("tools", ".claude/hooks")          # under template/
JINJA_TAG = re.compile(r"\{%.*?%\}")


# --- helpers -------------------------------------------------------------------------------------

def label(path):
    """A template file's path as a project holds it: no template/, no Jinja tag, no .jinja."""
    rel = path.relative_to(TEMPLATE) if TEMPLATE in path.parents else path.relative_to(ROOT)
    rel = JINJA_TAG.sub("", rel.as_posix()).replace("{{ private_prefix }}", "")
    return rel[:-len(".jinja")] if rel.endswith(".jinja") else rel


def code_files(scripts=False):
    """The template's tools and hooks, every option's file included; with scripts, also the root's
    scripts/. Each is (label, path)."""
    found = [(label(p), p) for folder in CODE_FOLDERS for p in sorted((TEMPLATE / folder).iterdir())
             if p.is_file() and label(p).endswith(".py")]
    if scripts:
        found += [(f"scripts/{p.name}", p) for p in sorted((ROOT / "scripts").glob("*.py"))]
    return found


def python_source(path):
    """The file's Python. A .jinja file loses its tag lines and its {{ }} values, so that it parses;
    every option's branch stays in."""
    text = path.read_text(encoding="utf-8")
    if path.name.endswith(".jinja"):
        text = re.sub(r"^[ \t]*\{%-?.*?-?%\}[ \t]*\n", "", text, flags=re.M)
        text = re.sub(r"\{\{.*?\}\}", "x", text)
    return text


def tree(path):
    return ast.parse(python_source(path), filename=str(path))


def docstring(path):
    return ast.get_docstring(tree(path), clean=True) or ""


def docstring_nodes(module):
    """The string nodes that are docstrings: of the module, each class and each function."""
    found = set()
    for node in ast.walk(module):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                found.add(id(first.value))
    return found


def message_strings(path):
    """Each string of the code outside its docstrings, as (line, text). An f-string is one string,
    each value it holds written as {its code}, e.g. "{paths.backlog()}"."""
    module = tree(path)
    docs, parts = docstring_nodes(module), set()
    found = []
    for node in ast.walk(module):
        if isinstance(node, ast.JoinedStr):
            parts.update(id(v) for v in node.values)
            text = "".join(v.value if isinstance(v, ast.Constant) else "{" + ast.unparse(v.value) + "}"
                           for v in node.values)
            found.append((node.lineno, text))
    for node in ast.walk(module):
        if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in docs and id(node) not in parts):
            found.append((node.lineno, node.value))
    return sorted(found)


EXIT = re.compile(r"\bexits?\s+(\d+)\b", re.I)
MORE_CODES = re.compile(r",\s*(\d+)\s+(?:when|with|on|if|for)\b")


def exit_codes_named(doc):
    """The exit codes a docstring names: each "Exit N", "(exit N)" or "exits N", and the codes a
    sentence lists after one, as in "Exit 0 when clean, 1 with the findings, 2 on a usage error"."""
    codes = set()
    for sentence in re.split(r"(?<=[.;])\s+", " ".join(doc.split())):
        first = EXIT.search(sentence)
        if first:
            codes.update(int(n) for n in EXIT.findall(sentence))
            codes.update(int(n) for n in MORE_CODES.findall(sentence[first.end():]))
    return codes


# --- test 3 (c): an option given twice keeps both uses --------------------------------------------

# An option that takes several values and is meant to be given once, each with its reason.
ONE_USE_OPTIONS = {}


def several_value_options(path):
    """Each option (a name that starts with "-") whose nargs takes several values, with its action."""
    found = []
    for node in ast.walk(tree(path)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument":
            names = [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
            kw = {k.arg: k.value for k in node.keywords}
            nargs = kw["nargs"].value if isinstance(kw.get("nargs"), ast.Constant) else None
            several = nargs in ("+", "*") or (isinstance(nargs, int) and nargs > 1)
            if several and names and names[0].startswith("-"):
                action = kw["action"].value if isinstance(kw.get("action"), ast.Constant) else None
                found.append((names[0], action, node.lineno))
    return found


def test_an_option_that_takes_several_values_keeps_each_use():
    """argparse's default action stores the last use only: `--allow a --allow b` would keep b alone.
    A positional takes its values once, so only options are read."""
    dropped = [f"{name} ({rel}:{line}): nargs takes several values and action is {action!r}, so a second "
               f"{name} drops the first; add action=\"extend\" or \"append\", or list it in ONE_USE_OPTIONS "
               "with its reason"
               for rel, path in code_files(scripts=True)
               for name, action, line in several_value_options(path)
               if action not in ("extend", "append") and (rel, name) not in ONE_USE_OPTIONS]
    assert dropped == [], "\n".join(dropped)


# --- test 9: each exit code a docstring names is asserted in the tool's own tests -----------------

# The tool's test file where its name does not give it (test_<name>.py in template/tests/).
OWN_TESTS = {
    "tools/check_relaunch.py": "template/tests/test_relaunch.py",
    "tools/relaunch.py": "template/tests/test_relaunch.py",
    ".claude/hooks/check_relaunch_hook.py": "template/tests/test_relaunch.py",
    ".claude/hooks/check_card_hook.py": "template/tests/test_check_card.py",
    ".claude/hooks/check_plan_hook.py": "template/tests/test_check_plan.py",
    "tools/backlog_core.py": "template/tests/test_backlog.py",
    "scripts/sync_base_pipeline.py": "tests/test_base_pipeline.py",
}
# A code that a test cannot bring about, each with its reason.
UNTESTABLE_CODES = {}


def own_tests(rel):
    """The text of the tool's own test file, or None. A test file of an option carries its Jinja tag."""
    target = OWN_TESTS.get(rel, f"template/tests/test_{pathlib.PurePosixPath(rel).name}")
    folder, name = (ROOT / target).parent, pathlib.PurePosixPath(target).name
    for path in sorted(folder.iterdir()):
        if JINJA_TAG.sub("", path.name) == name:
            return path.read_text(encoding="utf-8")
    return None


def asserts_code(test_text, code):
    """True when a test compares an exit code with `code`: `code == 1`, `r.returncode == 1`,
    `run(...)[0] == 1`, `== (1, ...)` or `main([...]) == 1`."""
    return any(re.search(p, test_text) for p in (
        rf"\b(?:code|rc|returncode|status|exit_code)\s*==\s*{code}\b",
        rf"[)\]]\s*\[0\]\s*==\s*{code}\b",
        rf"==\s*\(\s*{code}\s*,",
        rf"\bmain\([^\n]*\)\s*==\s*{code}\b",
    ))


def test_each_exit_code_a_docstring_names_is_asserted_in_the_tools_tests():
    """A promise in the docstring with no test held F02 and F35 of VERIFY_testgaps.md: a failed
    delivery that left its files, a missing copier that exited 1 where the docstring says 2."""
    missing = []
    for rel, path in code_files(scripts=True):
        codes = exit_codes_named(docstring(path)) - set(UNTESTABLE_CODES.get(rel, {}))
        if not codes:
            continue
        text = own_tests(rel)
        if text is None:
            missing.append(f"{rel}: its docstring names exit {sorted(codes)}, and it has no test file "
                           f"(name one in OWN_TESTS)")
            continue
        untested = sorted(c for c in codes if not asserts_code(text, c))
        if untested:
            missing.append(f"{rel}: its docstring names exit {untested}, which no test of it asserts")
    assert missing == [], "\n".join(missing)


def test_the_scan_reads_each_form_of_an_exit_code():
    assert exit_codes_named("Exit 0 when clean, 1 with the findings, 2 on a usage error (a bad argument).") == {0, 1, 2}
    assert exit_codes_named('Prints "GATE: CLEAN" (exit 0) or "GATE: 3 FINDINGS" (exit 1). Exit 2 on a bad input.') == {0, 1, 2}
    assert exit_codes_named("Exit 0 = go on. Exit 1 = stop; go to step 3 of the order.") == {0, 1}
    assert exit_codes_named("A fault in this code exits 2 and refuses the launch.") == {2}
    assert exit_codes_named("It reads 3 files in 2 folders.") == set()


# --- the home audit's row 3: each hook and tool is named in a pipeline text -----------------------

# The pipeline texts: the rules file, CLAUDE.md, the skills with the standing block and the table of
# rule holders, and the agent files (VERIFY_homes.md, part 2, row 3).
def pipeline_texts():
    folders = [TEMPLATE / ".claude/skills", TEMPLATE / ".claude/agents"]
    files = [TEMPLATE / "CLAUDE.md.jinja", TEMPLATE / "records/RULES.md.jinja"]
    files += [p for folder in folders for p in sorted(folder.rglob("*")) if p.is_file() and ".md" in p.name]
    return {label(p): p.read_text(encoding="utf-8") for p in files}


# A hook or a tool that no text needs to name, each with its reason.
UNNAMED = {
    "tools/backlog_core.py": "a module: tools/backlog.py and tools/switch_tracking.py load it (its docstring); "
                             "the texts name tools/backlog.py",
    "tools/transcript.py": "a module: the one reader of a session's transcript, which other tools load "
                           "(its docstring); it enforces no rule",
    "tools/job_record.py": "a module: the hooks that write into a job record load it (its docstring); the texts "
                           "name those hooks",
    "tools/owner_notes.py": "a module: the hook on a typed message and the hook after a card load it (its "
                            "docstring); the table of rule holders names those two hooks, "
                            ".claude/hooks/owner_message.py and .claude/hooks/after_card.py",
    "tools/changed_files.py": "a module with no command line: the checker's write guard, the skill guard and the "
                              "write hook load it (its docstring); the texts name those three hooks",
}


def test_each_hook_and_tool_is_named_in_a_pipeline_text():
    """The table of rule holders is where a hook or a tool is named (the module's docstring). The test reads
    the file name as a whole word, in any pipeline text, the table among them."""
    texts = pipeline_texts()
    unnamed = []
    for rel, _ in code_files():
        name = pathlib.PurePosixPath(rel).name
        word = re.compile(rf"(?<![\w.-]){re.escape(name)}\b")
        if rel not in UNNAMED and not any(word.search(t) for t in texts.values()):
            unnamed.append(f"{rel}: no pipeline text names {name}; name it in the table of rule holders, "
                           ".claude/skills/coordinator/rule_holders.md, or list it in UNNAMED with its reason")
    assert unnamed == [], "\n".join(unnamed)
    assert all(reason.strip() for reason in UNNAMED.values())
