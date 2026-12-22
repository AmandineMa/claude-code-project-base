"""Tests of the table of what holds each rule, .claude/skills/coordinator/rule_holders.md: one row
for each item of records/RULES.md, for each item moved out of it into a skill, and for each
checklist item of the skills, and each hook or tool a row names is a file of this project.

A moved item's row reads "<skill> <place>: Rules N.M": its place is a section of the skill
("2"), an item of a section ("11.9"), a subsection ("5.1"), or an item of a subsection ("5.1.1").
The rules file no longer holds the item, and a line of its section, which begins "Item" and names
"the skill `", names the item's number ("Items 2 to 4, 6 and 8 are in the skill `close` ...").

A row may also name a step of a skill: "<skill> <place>", e.g., "coordinator 7.7", whose place
takes the forms of a moved item's place. A row whose step is not in its skill is a row whose item
is not there.

A row may also name one of three places that are no step of a skill:
- "CLAUDE.md start N": the numbered step N of the section "At the start of a session" of CLAUDE.md;
- "standing block N": the numbered item N of .claude/skills/coordinator/standing_block.md;
- "Rules head": the text of records/RULES.md above its first section, its title left out.
The fenced lines of CLAUDE.md and of the standing block are left out. A row whose place is not in
its file is a row whose item is not there. Such a row is not required: a start step, an item of the
standing block or the head may have none, as a step of a skill may.

No two rows name one item: of two such rows, only the last would be read."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
TABLE = ROOT / ".claude" / "skills" / "coordinator" / "rule_holders.md"
HOLDER = re.compile(r"`((?:\.claude/hooks|tools)/[\w.-]+\.py)`")
MOVED_ROW = re.compile(r"^([\w-]+) (\d+(?:\.\d+)*): (Rules \d+\.\d+)$")
STEP_ROW = re.compile(r"^([a-z][\w-]*) (\d+(?:\.\d+)*)$")
OTHER_ROW = re.compile(r"^(?:CLAUDE\.md start (\d+)|standing block (\d+)|Rules head)$")
POINTER = re.compile(r"\b[Ii]tems? (\d+(?:(?:, | and | to )\d+)*)")


def rule_items(text):
    """"Rules N.M" for each numbered item of a section of the rules file; "Rules N" for a section
    that has none."""
    found, section, items = [], None, []
    for line in text.splitlines() + ["## 0. end"]:
        m = re.match(r"^## (\d+)\. ", line)
        if m:
            if section is not None:
                found += items or [f"Rules {section}"]
            section, items = m.group(1), []
            continue
        m = re.match(r"^(\d+)\. ", line)
        if m and section is not None:
            items.append(f"Rules {section}.{m.group(1)}")
    return found


def checklist_items(root):
    """"<skill> N: <title>" for each checklist item ("- [ ] **Title.**") of a section of a skill."""
    found = []
    for path in sorted((root / ".claude" / "skills").glob("*/SKILL.md")):
        section = None
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^## (\d+)\. ", line)
            if m:
                section = m.group(1)
            m = re.match(r"^- \[ \] \*\*(.+?)\*\*", line)
            if m and section:
                found.append(f"{path.parent.name} {section}: {m.group(1).rstrip('.,: ')}")
    return found


def numbers(spec):
    """"2 to 4, 6 and 8" -> ["2", "3", "4", "6", "8"]."""
    out = []
    for part in re.split(r", | and ", spec):
        first, _, last = part.partition(" to ")
        out += [str(n) for n in range(int(first), int(last or first) + 1)]
    return out


def moved_items(text):
    """"Rules N.M" for each item that a line of section N of the rules file names as moved: a line
    that begins "Item" and names "the skill `"."""
    found, section = [], None
    for line in text.splitlines():
        m = re.match(r"^## (\d+)\. ", line)
        if m:
            section = m.group(1)
        elif section and line.startswith("Item") and "the skill `" in line:
            found += [f"Rules {section}.{n}" for m in POINTER.finditer(line) for n in numbers(m.group(1))]
    return found


def unfenced(text):
    """The text's lines, fenced lines left out."""
    lines, fenced = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced:
            lines.append(line)
    return lines


def place_fault(root, skill, place):
    """Why a place ("4", "4.3", "5.1", "5.1.1") is not a section, a subsection or an item of the skill,
    or None. Fenced lines are left out."""
    path = root / ".claude" / "skills" / skill / "SKILL.md"
    if not path.is_file():
        return f"the skill {skill} is not a file of this project"
    lines = unfenced(path.read_text(encoding="utf-8"))
    parts = place.split(".")

    def region(head, stop):
        """The lines after the first heading that matches head, up to the next that matches stop."""
        at = next((i for i, line in enumerate(lines) if re.match(head, line)), None)
        if at is None:
            return None
        end = next((i for i in range(at + 1, len(lines)) if re.match(stop, lines[i])), len(lines))
        return lines[at + 1:end]

    part = region(rf"^## {parts[0]}\. ", r"^## ")
    if part is None:
        return f"the skill {skill} has no section {parts[0]}"
    rest = parts[1:]
    if rest:
        sub = region(rf"^### {parts[0]}\.{rest[0]}\b", r"^##")
        if sub is not None:
            part, rest = sub, rest[1:]
    if rest and (len(rest) > 1 or not any(re.match(rf"^{rest[0]}\. ", line) for line in part)):
        return f"the skill {skill} has no item {place}"
    return None


def other_place_fault(root, item, rules):
    """Why the place that a row names outside the steps of the skills is not in this project, or None:
    a start step ("CLAUDE.md start 3"), an item of the standing block ("standing block 10"), or the head
    of the rules file, whose text is given ("Rules head")."""
    if item == "Rules head":
        lines = rules.splitlines()
        first = next((i for i, line in enumerate(lines) if line.startswith("## ")), len(lines))
        if any(line.strip() and not line.startswith("# ") for line in lines[:first]):
            return None
        return "the rules file has no text above its first section"
    start, number = OTHER_ROW.match(item).groups()
    if start:
        name, path, place = "CLAUDE.md", root / "CLAUDE.md", f"start step {start}"
    else:
        name, place = "the standing block", f"item {number}"
        path = root / ".claude" / "skills" / "coordinator" / "standing_block.md"
    if not path.is_file():
        return f"{name} is not a file of this project"
    lines = unfenced(path.read_text(encoding="utf-8"))
    if start:
        at = next((i for i, line in enumerate(lines) if line.rstrip() == "## At the start of a session"), None)
        if at is None:
            return 'CLAUDE.md has no section "At the start of a session"'
        end = next((i for i in range(at + 1, len(lines)) if re.match(r"#{1,2} ", lines[i])), len(lines))
        lines = lines[at + 1:end]
    if not any(line.startswith(f"{start or number}. ") for line in lines):
        return f"{name} has no {place}"
    return None


def row_cells(table):
    """(item, its "Held by" cell) of each row of the table, in order."""
    out = []
    for line in table.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("| ") and len(cells) == 3 and not set(cells[0]) <= set("-") and cells[0] != "Item":
            out.append((cells[0], cells[2]))
    return out


def rows(table):
    """{item: its "Held by" cell} of each row of the table."""
    return dict(row_cells(table))


def faults(root, table, rules=None):
    rules = (root / "records" / "RULES.md").read_text(encoding="utf-8") if rules is None else rules
    items = rule_items(rules) + checklist_items(root)
    held = rows(table)
    moved = {i: MOVED_ROW.match(i).groups() for i in held if MOVED_ROW.match(i)}
    steps = {i: STEP_ROW.match(i).groups() for i in held if STEP_ROW.match(i)}
    others = [i for i in held if OTHER_ROW.match(i)]
    out = [f"an item with no row: {i}" for i in items if i not in held]
    out += [f"a row whose item is not there: {i}" for i in held
            if i not in items and i not in moved and i not in steps and i not in others]
    for item, (skill, place) in steps.items():
        fault = place_fault(root, skill, place)
        if fault:
            out.append(f"a row whose item is not there: {item} ({fault})")
    for item in others:
        fault = other_place_fault(root, item, rules)
        if fault:
            out.append(f"a row whose item is not there: {item} ({fault})")
    listed = [item for item, _ in row_cells(table)]
    out += [f"two rows for one item: {i}" for i in dict.fromkeys(listed) if listed.count(i) > 1]
    named = moved_items(rules)
    old = [number for _, _, number in moved.values()]
    for item, (skill, place, number) in moved.items():
        if number in items:
            out.append(f"a moved item the rules file still holds: {number}")
        if number not in named:
            out.append(f"a moved item that no line of its section names: {number}")
        fault = place_fault(root, skill, place)
        if fault:
            out.append(f"a moved item whose place is not in its skill: {item} ({fault})")
    out += [f"a moved item with no row: {n}" for n in dict.fromkeys(named) if n not in old]
    out += [f"two rows for one moved item: {n}" for n in dict.fromkeys(old) if old.count(n) > 1]
    for item, cell in held.items():
        names = HOLDER.findall(cell)
        if not names and cell != "text only":
            out.append(f"{item}: neither a hook or tool in code marks nor \"text only\": {cell!r}")
        out += [f"{item}: a holder this project does not have: {n}" for n in names if not (root / n).is_file()]
    return out


def test_each_rule_and_checklist_item_has_its_row_and_each_holder_exists():
    assert faults(ROOT, TABLE.read_text(encoding="utf-8")) == []


def test_a_missing_row_a_stray_row_and_a_missing_holder_fail():
    table = TABLE.read_text(encoding="utf-8")
    first = next(line for line in table.splitlines() if line.startswith("| Rules 1.1 |"))
    assert "an item with no row: Rules 1.1" in faults(ROOT, table.replace(first + "\n", ""))
    assert "a row whose item is not there: Rules 1.99" in faults(ROOT, table + "| Rules 1.99 | x | text only |\n")
    broken = table.replace(first, "| Rules 1.1 | x | `.claude/hooks/no_such_hook.py` |")
    assert "Rules 1.1: a holder this project does not have: .claude/hooks/no_such_hook.py" in faults(ROOT, broken)
    assert any("neither a hook or tool" in f for f in faults(ROOT, table.replace(first, "| Rules 1.1 | x | soon |")))


def test_a_row_for_a_skill_s_step_passes_and_one_for_a_step_not_there_fails():
    table = TABLE.read_text(encoding="utf-8")
    steps = "".join(f"| coordinator {p} | A step | text only |\n" for p in ("3", "11.9", "5.1", "5.1.1"))
    assert faults(ROOT, table + steps) == [], "a section, an item, a subsection and an item of a subsection"
    for step, fault in (("coordinator 99", "the skill coordinator has no section 99"),
                        ("coordinator 11.99", "the skill coordinator has no item 11.99"),
                        ("no-such-skill 1", "the skill no-such-skill is not a file of this project")):
        assert faults(ROOT, table + f"| {step} | A step | text only |\n") == \
            [f"a row whose item is not there: {step} ({fault})"]
    assert faults(ROOT, table + "| coordinator 3 | A step | `tools/no_such_tool.py` |\n") == \
        ["coordinator 3: a holder this project does not have: tools/no_such_tool.py"]
    assert faults(ROOT, table + "| coordinator 3 | A step | text only |\n" * 2) == \
        ["two rows for one item: coordinator 3"], "the first row's holders would not be read"


def test_a_moved_item_s_faults_fail():
    table, rules = TABLE.read_text(encoding="utf-8"), (ROOT / "records" / "RULES.md").read_text(encoding="utf-8")
    row = next(line for line in table.splitlines() if line.startswith("| close 4: Rules 9.3 |"))
    assert "a moved item with no row: Rules 9.3" in faults(ROOT, table.replace(row + "\n", ""))
    twice = table.replace(row, row + "\n" + row.replace("close 4:", "close 4.3:"))
    assert "two rows for one moved item: Rules 9.3" in faults(ROOT, twice)
    astray = table.replace(row, row.replace("close 4:", "close 4.99:"))
    assert "a moved item whose place is not in its skill: close 4.99: Rules 9.3 (the skill close has no item " \
           "4.99)" in faults(ROOT, astray)
    held = rules.replace("## 9. Git\n", "## 9. Git\n\n3. Fast-forward only.\n", 1)
    assert "a moved item the rules file still holds: Rules 9.3" in faults(ROOT, table, held)
    unnamed = rules.replace("Items 2 to 4,", "Items 2, 4,", 1)
    assert unnamed != rules
    assert "a moved item that no line of its section names: Rules 9.3" in faults(ROOT, table, unnamed)


def test_the_scan_reads_the_lines_that_name_moved_items_and_their_places():
    text = ("# R\n\n## 1. One\n\n1. A.\n\nItems 2 to 4 and 6 are in the skill `x`, section 2. Item 5 is in "
            "the skill `y`, section 1.\n\n## 2. Two\n\n1. B.\nItems on a list are named here.\n")
    assert moved_items(text) == ["Rules 1.2", "Rules 1.3", "Rules 1.4", "Rules 1.6", "Rules 1.5"]
    assert rule_items(text) == ["Rules 1.1", "Rules 2.1"]
    assert [place_fault(ROOT, "coordinator", p) for p in ("3", "11.9", "5.1", "5.1.1")] == [None] * 4
    assert place_fault(ROOT, "coordinator", "99") == "the skill coordinator has no section 99"
    assert place_fault(ROOT, "coordinator", "11.99") == "the skill coordinator has no item 11.99"
    assert place_fault(ROOT, "no-such-skill", "1") == "the skill no-such-skill is not a file of this project"


def test_the_scan_reads_a_section_without_items_and_a_checklist_title():
    text = "# R\n\n## 1. One\n\n1. A.\n2. B.\n\n## 2. Two\n\nA paragraph.\n\n## 3. Three\n\n1. C.\n"
    assert rule_items(text) == ["Rules 1.1", "Rules 1.2", "Rules 2", "Rules 3.1"]


def test_a_row_for_a_start_step_a_standing_block_item_or_the_rules_head_passes_and_one_not_there_fails():
    rules = (ROOT / "records" / "RULES.md").read_text(encoding="utf-8")
    # The table's own rows of the three forms are left out, so that each row added here is its item's only row.
    table = "".join(line for line in TABLE.read_text(encoding="utf-8").splitlines(keepends=True)
                    if not any(OTHER_ROW.match(item) for item, _ in row_cells(line)))
    places = "".join(f"| {p} | A place | text only |\n"
                     for p in ("CLAUDE.md start 4", "standing block 10", "Rules head"))
    assert faults(ROOT, table + places) == [], "a start step, an item of the standing block and the rules file's head"
    for place, fault in (("CLAUDE.md start 99", "CLAUDE.md has no start step 99"),
                         ("standing block 99", "the standing block has no item 99")):
        assert faults(ROOT, table + f"| {place} | A place | text only |\n") == \
            [f"a row whose item is not there: {place} ({fault})"]
    headless = rules.splitlines(keepends=True)[0] + rules[rules.index("\n## "):]
    assert faults(ROOT, table + "| Rules head | A place | text only |\n", headless) == \
        ["a row whose item is not there: Rules head (the rules file has no text above its first section)"]
    for stray in ("`CLAUDE.md` start 3", "standing block 3.1"):
        assert faults(ROOT, table + f"| {stray} | A place | text only |\n") == \
            [f"a row whose item is not there: {stray}"], "one spelling for each place"
    assert faults(ROOT, table + "| standing block 3 | A place | text only |\n" * 2) == \
        ["two rows for one item: standing block 3"], "the first row's holders would not be read"
    assert faults(ROOT, table + "| Rules head | A place | `tools/no_such_tool.py` |\n") == \
        ["Rules head: a holder this project does not have: tools/no_such_tool.py"]


def test_the_scan_reads_a_start_step_in_its_section_and_an_item_of_the_standing_block_outside_fences(tmp_path):
    assert other_place_fault(tmp_path, "CLAUDE.md start 1", "") == "CLAUDE.md is not a file of this project"
    assert other_place_fault(tmp_path, "standing block 1", "") == "the standing block is not a file of this project"
    claude = tmp_path / "CLAUDE.md"
    claude.write_text("# P\n\n## At the start of a session\n\n1. A.\n2. B.\n\n## Other\n\n3. C.\n", encoding="utf-8")
    assert [other_place_fault(tmp_path, f"CLAUDE.md start {n}", "") for n in (1, 2, 3)] == \
        [None, None, "CLAUDE.md has no start step 3"]
    claude.write_text("# P\n\n## Other\n\n1. A.\n", encoding="utf-8")
    assert other_place_fault(tmp_path, "CLAUDE.md start 1", "") == \
        'CLAUDE.md has no section "At the start of a session"'
    block = tmp_path / ".claude" / "skills" / "coordinator" / "standing_block.md"
    block.parent.mkdir(parents=True)
    block.write_text("# B\n\n1. A.\n\n```\n2. Not an item.\n```\n", encoding="utf-8")
    assert [other_place_fault(tmp_path, f"standing block {n}", "") for n in (1, 2)] == \
        [None, "the standing block has no item 2"]
    assert other_place_fault(tmp_path, "Rules head", "# R\n\nThe head.\n\n## 1. One\n\n1. A.\n") is None
    assert other_place_fault(tmp_path, "Rules head", "# R\n\n## 1. One\n\nThe head is not here.\n") == \
        "the rules file has no text above its first section"
