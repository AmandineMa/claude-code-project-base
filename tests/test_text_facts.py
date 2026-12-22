"""Facts a text copies from a tool or a setting, read against the tool or the setting; and the
remedies the tools' messages give, read against the rules.

Test 4 of work/base-v0.2/reports/VERIFY_testgaps.md, one test per fact:

1. the README's table of the questions Copier asks, against copier.yml;
2. the files a base update never touches, in the skill base-update, against copier.yml's
   _skip_if_exists;
3. the number of checks a text gives the stop hook, against the hook's docstring;
4. the _about of tools/security_allow.json, against the keys the security guard reads;
5. the agent types: their names, descriptions and the coordinator's table, against the agent files;
6. the delivery's size limit in megabytes, against tools/make_delivery.py.

Facts 3 and 6 are read in the template's texts and, as tests of their own, in README.md and
PIPELINE.md. docs/HOW_IT_WAS_BUILT.md is a history, and is not read.

Test 7: no message of a tool or a hook tells its reader to change by hand a file that the rules
say is never edited by hand (.copier-answers.yml, its keys, the to-do table).

Tests 8 to 11, for passages the texts writer's round made wrong (work/base-v0.2/reports/
BUILD_textcorr.md, section 7):

8. a message that quotes the rules file, in quotation marks before its citation "(records/RULES.md,
   section N)", quotes words that section holds; the gate's finding of a shared record name
   quotes its rule so;
9. the state files tools/project_paths.py lists are tracking files of the skill close, section 4,
   item 3;
10. each exit code other than 0 that a tool or a hook exits with by a literal is named in its
    docstring (tests/test_tool_contracts.py reads the other way: a code named, a test of it);
11. tools/robots_check.py's docstring names each User-Agent it reads robots.txt with.
"""
import ast
import json
import re

import jinja2
import pytest
import yaml

from test_tool_contracts import ROOT, TEMPLATE, code_files, docstring, exit_codes_named, label, message_strings, tree

NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
           "ten": 10, "eleven": 11, "twelve": 12}
NUMBER = r"(\d+|" + "|".join(NUMBERS) + r")"


def number(word):
    return int(word) if word.isdigit() else NUMBERS[word.lower()]


def template_texts():
    """The template's Markdown texts but PIPELINE.md, by their label."""
    return {label(p): p.read_text(encoding="utf-8") for p in sorted(TEMPLATE.rglob("*"))
            if p.is_file() and not label(p).startswith("tests/")
            and (label(p).endswith(".md") or label(p) == "TODO.md") and label(p) != "PIPELINE.md"}


def texts_of(part):
    """The texts a part of a test reads: the template's, or one of phase 2's two documents."""
    if part == "template texts":
        return template_texts()
    path = TEMPLATE / "PIPELINE.md.jinja" if part == "PIPELINE.md" else ROOT / part
    return {part: path.read_text(encoding="utf-8")}


PARTS = ["template texts", "PIPELINE.md", "README.md"]


def sentences(text):
    """The text's sentences, wrapped lines joined; a list item or a table row ends one."""
    text = re.sub(r"\n(?!\s*(?:[-*|]|\d+\.|#|\n))", " ", text)
    return [s for line in text.splitlines() for s in re.split(r"(?<=[.!?:;])\s+", line) if s.strip()]


# --- fact 1: the README's table of questions ------------------------------------------------------

def copier_questions():
    """The questions copier.yml asks, each with its default as the README shows one; a default that
    Jinja computes, as a new project gets it."""
    asked = {}
    for name, spec in yaml.safe_load((ROOT / "copier.yml").read_text(encoding="utf-8")).items():
        if name.startswith("_") or spec.get("when") is False:
            continue
        default = spec.get("default", None)
        if isinstance(default, str) and "{{" in default:
            default = jinja2.Environment().from_string(default).render()
        asked[name] = ("none" if default is None else "empty" if default == "" else
                       ("on" if default else "off") if isinstance(default, bool) else str(default))
    return asked


def readme_rows():
    """{question: default} from the README's table under "The questions Copier asks"."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    section = text.split("## The questions Copier asks", 1)[1].split("\n## ", 1)[0]
    rows = {}
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        names = re.findall(r"`(\w+)`", cells[0]) if len(cells) > 2 else []
        if not names:
            continue
        defaults = [d.strip().strip("`") for d in cells[1].split(";")]
        for i, name in enumerate(names):
            rows[name] = defaults[i] if len(defaults) == len(names) else defaults[0]
    return rows


def test_the_readme_table_of_questions_is_copier_yml():
    """Phase 2's file: the README. One row per question, each default as copier.yml gives it."""
    asked, rows = copier_questions(), readme_rows()
    wrong = [f"MISSING row: {q}" for q in asked if q not in rows]
    wrong += [f"EXTRA row: {q}, which copier.yml does not ask" for q in rows if q not in asked]
    wrong += [f"DEFAULT {q}: README {rows[q]!r}, copier.yml {asked[q]!r}"
              for q in asked if q in rows and rows[q] != asked[q]]
    assert wrong == [], "\n".join(wrong)


# --- fact 2: the files a base update never touches ------------------------------------------------

def test_base_update_lists_no_skipped_file_that_copier_yml_does_not():
    """The skill points to copier.yml's _skip_if_exists. A path it names in that item, if any, is one
    of copier.yml's, and then it names them all."""
    text = (TEMPLATE / ".claude/skills/base-update/SKILL.md").read_text(encoding="utf-8")
    block = re.search(r"^_skip_if_exists:\n((?:  - .*\n)+)", (ROOT / "copier.yml").read_text(encoding="utf-8"), re.M)
    skipped = {re.sub(r"\{\{ ?private_prefix ?\}\}", "", l.strip()[2:].strip("\"'")) for l in block.group(1).splitlines()}
    items = [i for i in re.split(r"\n(?=\d+\. )", text) if "_skip_if_exists" in i]
    assert items, "the skill base-update no longer names _skip_if_exists"
    for item in items:
        named = {p for p in re.findall(r"`([^`\s]+)`", item)
                 if ("/" in p or re.search(r"\.\w+$", p)) and p not in ("copier.yml", ".copier-answers.yml")}
        assert named <= skipped, f"named but not skipped: {sorted(named - skipped)}"
        assert not named or named == skipped, f"skipped but not named: {sorted(skipped - named)}"


# --- fact 3: how many checks the stop hook makes -------------------------------------------------

def stop_hook_checks():
    first = docstring(TEMPLATE / ".claude/hooks/stop_guard.py").splitlines()[0]
    m = re.search(NUMBER + r"\s+checks\b", first, re.I)
    assert m, f"the stop hook's docstring no longer counts its checks in its first line: {first}"
    return number(m.group(1))


@pytest.mark.parametrize("part", PARTS)
def test_a_text_that_counts_the_stop_hooks_checks_gives_the_hooks_count(part):
    """A number right before "checks" or "faults", in a sentence that names the stop hook or in the
    next one when it starts with "It". A text that names some of the checks on purpose says "two of
    them", which this does not read."""
    count, wrong = stop_hook_checks(), []
    for name, text in texts_of(part).items():
        said = sentences(text)
        for i, s in enumerate(said):
            if re.search(r"stop hook|stop_guard\.py", s, re.I):
                if i + 1 < len(said) and said[i + 1].startswith("It "):
                    s = s + " " + said[i + 1]
                for m in re.finditer(NUMBER + r"\s+(?:checks|faults)\b", s, re.I):
                    if number(m.group(1)) != count:
                        wrong.append(f"{name}: '{m.group(0)}', the hook's docstring says {count}: {s.strip()[:160]}")
    assert wrong == [], "\n".join(wrong)


# --- fact 4: the form of an entry of the project's allow list -------------------------------------

def keys_the_guard_reads():
    """The keys tools/security_guards.py reads from each entry of tools/security_allow.json: the
    `item.get("<key>")` calls of its project_allow()."""
    module = tree(TEMPLATE / "tools/security_guards.py.jinja")
    func = next(n for n in module.body if getattr(n, "name", "") == "project_allow")
    return {c.args[0].value for c in ast.walk(func)
            if isinstance(c, ast.Call) and getattr(c.func, "attr", "") == "get"
            and getattr(c.func.value, "id", "") == "item" and c.args}


def test_the_allow_list_about_gives_the_form_of_an_entry():
    """The _about tells the project how to write an entry: each key the guard reads, by its name."""
    about = json.loads((TEMPLATE / "tools/security_allow.json").read_text(encoding="utf-8"))["_about"]
    keys = keys_the_guard_reads()
    assert keys, "the guard no longer reads keys of an entry by item.get(...)"
    missing = sorted(k for k in keys if f'"{k}"' not in about)
    assert missing == [], f"tools/security_allow.json's _about does not name the keys {missing} of an entry: {about}"


# --- fact 5: the agent types ---------------------------------------------------------------------

EFFORT_WORDS = {"low": "low", "medium": "medium", "high": "high", "extra-high": "xhigh", "max": "max"}


def agent_files():
    found = {}
    for path in sorted((TEMPLATE / ".claude/agents").iterdir()):
        head = path.read_text(encoding="utf-8").split("---")[1]
        found[label(path)] = dict(re.findall(r"^(\w+):\s*(.*?)\s*$", head, re.M))
    return found


def test_an_agent_types_name_and_description_give_its_model_and_effort():
    """A type named <model>-<effort> runs on that model and effort, and its description says so."""
    wrong = []
    for rel, front in agent_files().items():
        m = re.fullmatch(r"(opus|sonnet|haiku)-(low|medium|high|xhigh|max)", front["name"])
        if m and (front.get("model"), front.get("effort")) != m.groups():
            wrong.append(f"{rel}: named {front['name']}, set to model {front.get('model')}, effort {front.get('effort')}")
        d = re.search(r"(\w+) agent at ([\w-]+) reasoning effort", front.get("description", ""))
        if d and (d.group(1).lower(), EFFORT_WORDS.get(d.group(2))) != (front.get("model"), front.get("effort")):
            wrong.append(f"{rel}: its description says '{d.group(0)}', its front matter "
                         f"model {front.get('model')}, effort {front.get('effort')}")
    assert wrong == [], "\n".join(wrong)


def test_the_coordinators_agent_types_are_the_agent_files():
    """Each type the skill coordinator names in section 3 has its file; a Model or Effort column, if
    the table has one, gives the file's value."""
    types = {front["name"]: front for front in agent_files().values()}
    text = (TEMPLATE / ".claude/skills/coordinator/SKILL.md").read_text(encoding="utf-8")
    section = text.split("## 3. Choosing the agent type", 1)[1].split("\n## ", 1)[0]
    named = set(re.findall(r"`((?:opus|sonnet|haiku)-[a-z]+|verifier)`", section))
    assert named and named <= set(types), f"named in section 3, with no agent file: {sorted(named - set(types))}"
    rows = [[c.strip() for c in l.strip().strip("|").split("|")] for l in section.splitlines() if l.startswith("|")]
    head = rows[0] if rows else []
    wrong = []
    for row in rows[2:]:
        for column, key in (("Model", "model"), ("Effort", "effort")):
            if column in head:
                for t in re.findall(r"`([\w-]+)`", " ".join(row)):
                    if t in types and row[head.index(column)].strip("`").lower() != types[t].get(key):
                        wrong.append(f"{t}: {column} {row[head.index(column)]!r}, its file {types[t].get(key)!r}")
    assert wrong == [], "\n".join(wrong)


# --- fact 6: the delivery's size limit -----------------------------------------------------------

def delivery_limit():
    """make_delivery.py's default limit, in bytes: MAX_MB megabytes of MB bytes each."""
    names = {}
    for node in tree(TEMPLATE / "tools/make_delivery.py").body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and getattr(node.targets[0], "id", "") in ("MAX_MB", "MB"):
            names[node.targets[0].id] = eval(compile(ast.Expression(node.value), "make_delivery.py", "eval"),
                                             {"__builtins__": {}})
    return int(names["MAX_MB"] * names["MB"])


@pytest.mark.parametrize("part", PARTS)
def test_a_text_that_gives_the_delivery_limit_gives_the_tools(part):
    """A size in megabytes, read as 1,000,000 bytes each (the close skill's "25 megabytes"); a size
    given in mebibytes or MiB is 1,048,576 bytes each."""
    limit, wrong = delivery_limit(), []
    units = {"megabytes": 1000 * 1000, "mb": 1000 * 1000, "mebibytes": 1024 * 1024, "mib": 1024 * 1024}
    for name, text in texts_of(part).items():
        for m in re.finditer(NUMBER + r"\s*(megabytes|MB|mebibytes|MiB)\b", text):
            if number(m.group(1)) * units[m.group(2).lower()] != limit:
                wrong.append(f"{name}: '{m.group(0)}', make_delivery.py's limit is {limit} bytes")
    assert wrong == [], "\n".join(wrong)


# --- test 7: a tool's message gives no remedy the rules forbid ------------------------------------

# A file the rules say is never edited by hand, or one of its keys (records/RULES.md, section 8; the skill
# base-update, section 1).
HAND_EDIT_FORBIDDEN = re.compile(r"\.copier-answers\.yml|_src_path|\b_commit\b|BACKLOG\.json|paths\.backlog\(\)|"
                                 r"\banswers file\b|\bto-do table\b|\ban answer\b", re.I)
# A verb of change. A word joined to another by a hyphen is none: the "update" of the skill base-update.
CHANGE = re.compile(r"(?<![\w-])(?:set|edit|edited|change|changed|write|modify|update|replace|put|add|remove|delete|fix|"
                    r"correct|rewrite|adjust)(?![\w-])", re.I)
# A change it allows: one made by the tool that keeps the file, or one the sentence forbids (negated()).
BY_TOOL = re.compile(r"\b(?:through|by|with|via)\s+(?:\S+\s+){0,3}?`?(?:python3\s+)?(?:tools/)?"
                     r"(?:backlog\.py|copier|an?\s+update)", re.I)
NEGATION = re.compile(r"^(?:never|not|no|nor|cannot)$|n't$", re.I)


def negated(sentence, verb):
    """True when a negation governs the verb of change: it stands among the three words before the
    verb, in the verb's clause (no comma, semicolon, colon or parenthesis between them), e.g. "never
    edited", "must not be changed". A negation of another clause ("if it is not known, set ...")
    does not."""
    clause = re.split(r"[,;:()]", sentence[:verb.start()])[-1].split()
    return any(NEGATION.search(w.strip("\"'`")) for w in clause[-3:])


def remedies(text):
    """Each sentence of a message that tells its reader to change such a file by hand."""
    return [s for s in re.split(r"(?<=[.;:!?])\s+", " ".join(text.split()))
            if HAND_EDIT_FORBIDDEN.search(s) and not BY_TOOL.search(s)
            and any(not negated(s, verb) for verb in CHANGE.finditer(s))]


def test_no_message_tells_its_reader_to_change_by_hand_a_file_the_rules_keep_from_hand_edits():
    """The messages of the template's tools and hooks, their docstrings left out: a docstring
    describes, a message tells the reader what to do."""
    found = [f"{rel}:{line}: {s}" for rel, path in code_files() for line, text in message_strings(path)
             for s in remedies(text)]
    assert found == [], "\n".join(found)


def test_the_remedy_check_reads_the_sentence():
    assert remedies("Make projects from the base's address (gh:owner/name), or set _src_path to it")
    assert remedies("Edit records/BACKLOG.json to add the row.")
    assert remedies("If the base's address is not known, set _src_path to it")   # finding 3's probe
    assert remedies("Never guess the address: set _src_path to it.")
    assert not remedies("_src_path must not be changed by hand; tell the owner.")
    assert not remedies("Don't edit .copier-answers.yml.")
    assert not remedies("the answers file is never edited by hand (the skill base-update, section 1), so tell the "
                        "owner")
    assert not remedies("the to-do table, {rel}, changes only through tools/backlog.py")
    assert not remedies("Change an answer by an update, as the skill base-update says.")
    assert not remedies("The answers file is never edited by hand, as the skill base-update says.")
    assert remedies("Edit the answers file, then run the skill base-update.")


# --- test 8: a message that quotes the rules file ------------------------------------------------

QUOTE_CITED = re.compile(r'"([^"]+)"\s*\(records/RULES\.md,\s*section\s+(\d+)\)')
JINJA = re.compile(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}", re.S)


def rules_sections():
    """{number: text} of the template's rules file, its Jinja tags dropped and its lines joined."""
    text = JINJA.sub(" ", (TEMPLATE / "records/RULES.md.jinja").read_text(encoding="utf-8"))
    parts = re.split(r"^## (\d+)\.", text, flags=re.M)
    return {parts[i]: " ".join(parts[i + 1].split()) for i in range(1, len(parts) - 1, 2)}


def misquotes(messages, sections):
    """Each quotation that is not in the section it cites, as "<where>: <quote>"."""
    return [f"{where}: \"{quote}\" is not in records/RULES.md, section {n}"
            for where, text in messages for quote, n in QUOTE_CITED.findall(text)
            if " ".join(quote.split()) not in sections.get(n, "")]


def test_a_message_that_quotes_the_rules_file_quotes_its_words():
    """TN's message on a shared record name quoted no rule, in words the rules file no longer held
    (BUILD_textcorr.md, section 7); it now quotes the rule, and each quotation stays the rule's."""
    sections = rules_sections()
    messages = [(f"{rel}:{line}", text) for rel, path in code_files() for line, text in message_strings(path)]
    shared = [text for where, text in messages if where.startswith("tools/closeout.py:")
              and "another record has this name" in text]
    assert len(shared) == 1 and QUOTE_CITED.search(shared[0]), f"TN's message quotes no rule: {shared}"
    wrong = misquotes(messages, sections)
    assert wrong == [], "\n".join(wrong)
    assert misquotes([("probe", '"a short name unique in the repository" (records/RULES.md, section 8)')],
                     sections)


# --- test 9: the state files of tools/project_paths.py ------------------------------------------

SPAN = re.compile(r"`([^`]+)`")


def tracking_files():
    """The paths the skill close, section 4, item 3, gives as the tracking files, both modes, without
    the private folder's prefix."""
    item = next(line for line in (TEMPLATE / ".claude/skills/close/SKILL.md.jinja").read_text(encoding="utf-8")
                .splitlines() if line.startswith("3. **The tracking files**"))
    return {span.replace("{{ private_prefix }}", "") for span in SPAN.findall(item)}


def state_files(doc):
    """The paths the docstring's line on an empty private folder gives as the state files."""
    joined = " ".join(doc.split())
    clause = re.search(r"Empty \(the default\):.*?the state files (.*?);", joined).group(1)
    return {p.rstrip(",.") for p in re.findall(r"records/\S+", clause)}


def test_the_state_files_of_the_paths_module_are_the_rules_tracking_files():
    """The docstring listed the folder records/sessions/, whose README.md is a file of the pipeline,
    among the state files (BUILD_textcorr.md, section 7)."""
    doc = (TEMPLATE / "tools/project_paths.py.jinja").read_text(encoding="utf-8").split('"""')[1]
    found, tracking = state_files(doc), tracking_files()
    assert found and found <= tracking, f"state files not in the skill close, section 4, item 3: {sorted(found - tracking)}"
    assert not state_files("Empty (the default): the state files records/STATE.md and records/sessions/; x") <= tracking


# --- test 10: an exit code a tool exits with is named in its docstring ---------------------------

def literal_exits(module):
    """The int codes of sys.exit(N), exit(N) and SystemExit(N) in the code."""
    codes = set()
    for node in ast.walk(module):
        call = node.exc if isinstance(node, ast.Raise) else node
        if (isinstance(call, ast.Call) and ast.unparse(call.func) in ("sys.exit", "exit", "SystemExit")
                and call.args and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, int)):
            codes.add(call.args[0].value)
    return codes


def test_each_exit_code_a_tool_exits_with_is_named_in_its_docstring():
    """tools/robots_check.py exited 2 on wrong usage, which only the skill web-research gave, until
    the skill left it to the docstring (BUILD_textcorr.md, section 7). Exit 0 is the tool's normal
    end and need not be named. A code the tool returns through a variable is not read."""
    missing = []
    for rel, path in code_files(scripts=True):
        unnamed = sorted(literal_exits(tree(path)) - exit_codes_named(docstring(path)) - {0})
        if unnamed:
            missing.append(f"{rel}: exits {unnamed}, which its docstring does not name")
    assert missing == [], "\n".join(missing)
    assert literal_exits(ast.parse("import sys\nsys.exit(2)\nraise SystemExit(3)\nsys.exit(rc)")) == {2, 3}


# --- test 11: the reads of tools/robots_check.py -------------------------------------------------

def test_the_robots_check_names_each_user_agent_it_reads_robots_txt_with():
    """The skill web-research gave the second read, with a browser's User-Agent, until it left it to
    the docstring (BUILD_textcorr.md, section 7). Each agent of gate()'s loop is named, a constant
    by its name."""
    path = TEMPLATE / "tools/robots_check.py"
    gate = next(n for n in tree(path).body if getattr(n, "name", "") == "gate")
    loop = next(n for n in ast.walk(gate) if isinstance(n, ast.For) and isinstance(n.iter, ast.Tuple))
    agents = [e.value if isinstance(e, ast.Constant) else e.id for e in loop.iter.elts]
    doc = docstring(path)
    assert len(agents) == 2 and all(a in doc for a in agents), f"the docstring does not name {agents}"
