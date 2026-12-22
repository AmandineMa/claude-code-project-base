"""The diagram of PIPELINE.md, drawn from this project's answers.

PIPELINE.md, section 1, holds a text diagram in its first code block marked "text": one box
per step of a job, each row of a box a lane (owner, hooks, coordinator, agents, records) and
what happens there. The template draws it, and the table of answers above it, from the
answers that Copier recorded in .copier-answers.yml.

The tests fail when:
1. the diagram does not render as boxes: a border or a row out of line, a row wider than its
   box, a lane the guide does not name, a step out of order, a missing arrow between two
   boxes, or template syntax left in the text;
2. the diagram or the table does not match the answers: a part of an option that is off, a
   missing part of an option that is on, another check level than the answer (box 4), a live path without the private folder, a place of
   the default branch (BRANCH_PLACES: box 5, and twice in box 7) that is missing or names
   another branch, a hook of the project left out, or a file named that the project does not
   have. The parts of an option that is off are looked for in the diagram's words less the names of the
   project's own hooks: after_card.py, a hook of every project, holds the word "card" of the question
   check full. A hook the project does not have, e.g., check_card_hook.py with the light check, is
   still caught.

Three tests plant a fault in a copy of the diagram, or in a copy of the answers, and show that
each check fails on it. The answers file is read line by line, with the standard library only.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANES = ("owner", "hooks", "coordinator", "agents", "records")
LANE_WIDTH = 12                       # the lane's column of a row, its trailing space included
TEMPLATE_SYNTAX = re.compile("{" + "[{%#]")
KINDS = re.compile(r"\.(py|md|json)$|/$")
BRANCH_PLACES = (                     # (box, the words before the branch): each place the diagram names it
    (5, r"copier update off (\S+?)[.,;]?(?=\s|$)"),
    (7, r"merges the checked work into (\S+?)[.,;]?(?=\s|$)"),
    (7, r", on (\S+?);"),
)


def answers():
    """The answers of .copier-answers.yml, each as written: "true", "false", a name or ""."""
    found = {}
    for line in (ROOT / ".copier-answers.yml").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(\w+):\s*(.*?)\s*$", line)
        if m:
            found[m.group(1)] = m.group(2).strip("'\"")
    return found


def on(given, key):
    return given.get(key, "").lower() == "true"


def guide():
    return (ROOT / "PIPELINE.md").read_text(encoding="utf-8")


def diagram_lines(text):
    """The lines of the guide's first code block marked "text"."""
    m = re.search(r"^```text\n(.*?)^```$", text, re.M | re.S)
    assert m, "PIPELINE.md holds no code block marked text: the diagram is missing"
    return m.group(1).splitlines()


def read_boxes(lines):
    """(boxes, faults): each box as (title, [(lane, text)]), a wrapped row joined to its lane;
    each fault as a line of the diagram and what is wrong there."""
    faults = []
    if not lines or not re.fullmatch(r"\+-+\+", lines[0]):
        return [], ["the diagram does not open with a box's top border"]
    border, width = lines[0], len(lines[0])
    arrow = [" " * (width // 2) + "|", " " * (width // 2) + "v"]
    boxes, rows, state, n = [], None, "border", 0
    while n < len(lines):
        line = lines[n]
        if TEMPLATE_SYNTAX.search(line) or "\t" in line or line != line.rstrip():
            faults.append(f"line {n + 1}: template syntax, a tab or a trailing space: {line!r}")
        if state == "border":
            if line != border:
                faults.append(f"line {n + 1}: a box's top border expected: {line!r}")
                return boxes, faults
            rows, state = [], "rows"
        elif state == "rows":
            if line == border:
                boxes.append(rows)
                state = "between"
            elif len(line) == width and line.startswith("| ") and line.endswith(" |"):
                rows.append(line[2:-2])
            else:
                faults.append(f"line {n + 1}: a row out of line with its box: {line!r}")
        else:
            if lines[n:n + 2] != arrow:
                faults.append(f"line {n + 1}: the arrow between two boxes expected: {line!r}")
                return boxes, faults
            n += 1
            state = "border"
        n += 1
    if state != "between":
        faults.append("the diagram ends inside a box")
    read = []
    for k, rows in enumerate(boxes, 1):
        title = rows[0].strip() if rows else ""
        if not title.startswith(f"{k}. "):
            faults.append(f"box {k}: its title does not start with its number: {title!r}")
        lanes = []
        for row in rows[1:]:
            lane, text = row[:LANE_WIDTH].strip(), row[LANE_WIDTH:].strip()
            if row[LANE_WIDTH - 1] != " " or not text:
                faults.append(f"box {k}: a row out of its columns: {row!r}")
            elif lane:
                if lane not in LANES:
                    faults.append(f"box {k}: a lane the guide does not name: {lane!r}")
                lanes.append((lane, text))
            elif lanes:
                lanes[-1] = (lanes[-1][0], lanes[-1][1] + " " + text)
            else:
                faults.append(f"box {k}: a row with no lane before it: {row!r}")
        read.append((title, lanes))
    return read, faults


def words_of(boxes):
    """The words of the boxes' rows, each stripped of the marks that end a clause."""
    return [w.strip(".,;:()") for _, lanes in boxes for _, text in lanes for w in text.split()]


def branch_faults(boxes, branch):
    """Each place of BRANCH_PLACES that the diagram no longer holds, or that names another branch."""
    faults = []
    for k, pattern in BRANCH_PLACES:
        texts = [text for _, text in boxes[k - 1][1]] if len(boxes) >= k else []
        found = [m.group(1) for text in texts for m in re.finditer(pattern, text)]
        if not found:
            faults.append(f"box {k} no longer names the default branch where the test reads it: {pattern}")
        faults += [f"box {k} names the branch {w!r}, the answer: {branch}" for w in found if w != branch]
    return faults


def answer_faults(boxes, given, root):
    """Each place where the diagram does not match the answers or the project's files."""
    faults = []
    prefix = given.get("private_folder", "")
    prefix = prefix + "/" if prefix else ""
    words = words_of(boxes)
    hooks = {p.name for p in (root / ".claude/hooks").glob("*.py")}
    text = " ".join(w for w in words if w not in hooks)   # a hook's own name is no part of an option
    parts = {   # an answer: (what the diagram names when it is set, what it never names when not)
        "tracking": ([f"{prefix}records/STATE.md", f"{prefix}records/STATE_HISTORY.md",
                      f"{prefix}records/BACKLOG.json", f"{prefix}records/sessions/", "tools/backlog.py"],
                     ["TODO.md"]),
        "use_work_orders": (["check_plan_hook.py", "tools/check_plan.py", f"{prefix}work/<task>/PLAN_<task>.json"],
                            ["check_plan", "PLAN_", "work order"]),
        "question_check": (["check_card_hook.py", "tools/check_card.py", f"{prefix}work/<task>/cards/CARD_<name>.json"],
                      ["card"]),
        "use_principles": ([f"{prefix}records/PRINCIPLES.md"], ["principle"]),
    }
    for key, (named, absent) in parts.items():
        if key == "tracking":
            full = given.get("tracking") == "full"
            if not full:
                named, absent = [f"{prefix}TODO.md"], ["STATE.md", "BACKLOG", "backlog.py", "sessions/"]
        elif key == "question_check" and given.get(key) != "full" or key != "question_check" and not on(given, key):
            named, absent = [], absent
        else:
            absent = []
        faults += [f"{key}: the diagram does not name {w}" for w in named if w not in words]
        faults += [f"{key}: the diagram names {w!r}, a part of an option this project does not set"
                   for w in absent if w.lower() in text.lower()]
    for w in words:
        bare = w[len(prefix):] if prefix and w.startswith(prefix) else None
        if prefix and bare is None and (w.startswith(("records/", "work/")) or w == "TODO.md") \
                and w != "records/RULES.md":
            faults.append(f"a live path without the private folder {prefix}: {w}")
    faults += branch_faults(boxes, given.get("default_branch", ""))
    level = given.get("check_level", "")
    agents = [text for lane, text in boxes[3][1] if lane == "agents"] if len(boxes) >= 4 else []
    if level and not any(text.startswith(f"Check level {level}:") for text in agents):
        faults.append(f"box 4 does not give the check level {level} in its agents row")
    named_code = {w for w in words if w.endswith(".py") and "/" not in w}
    faults += [f"a hook of the project left out of the diagram: {h}" for h in sorted(hooks - named_code)]
    for w in sorted(set(words)):
        if not KINDS.search(w):
            continue
        if "/" not in w and w.endswith(".py"):
            found = (root / ".claude/hooks" / w).is_file() or (root / "tools" / w).is_file()
        else:
            path = w.split("<", 1)[0]
            path = path.rsplit("/", 1)[0] if "<" in w else path
            found = (root / path).exists()
        if not found:
            faults.append(f"a file named that the project does not have: {w}")
    return faults


def table_faults(text, given):
    """Each row of the guide's table of answers that does not give this project's answer."""
    want = {
        "Tracking": given.get("tracking", ""),
        "Check level": given.get("check_level", ""),
        "Saved work orders": "on" if on(given, "use_work_orders") else "off",
        "Question check": given.get("question_check", ""),
        "The principles register": "on" if on(given, "use_principles") else "off",
        "A private folder": f"`{given['private_folder']}/`" if given.get("private_folder") else "none",
        "The frontend part": "on" if on(given, "use_frontend") else "off",
    }
    faults = []
    for name, value in want.items():
        m = re.search(r"^\| \[?" + re.escape(name) + r"(?:\]\([^)]*\))? \| (.*?) \|", text, re.M)
        if not m or m.group(1) != value:
            faults.append(f"the table's row {name!r}: {m.group(1) if m else 'missing'}, the answer: {value}")
    return faults


def test_the_diagram_renders_as_boxes():
    boxes, faults = read_boxes(diagram_lines(guide()))
    assert faults == [], "\n".join(faults)
    assert len(boxes) >= 5, f"only {len(boxes)} boxes read"


def test_the_diagram_and_the_table_match_the_answers():
    text, given = guide(), answers()
    boxes, faults = read_boxes(diagram_lines(text))
    faults += answer_faults(boxes, given, ROOT) + table_faults(text, given)
    assert faults == [], "\n".join(faults)


def test_a_broken_box_fails_the_render_check():
    lines = diagram_lines(guide())
    row = next(i for i, line in enumerate(lines) if line.startswith("| owner "))
    arrow = next(i for i, line in enumerate(lines) if line.strip() == "v")
    planted = {
        "a row one character short": lines[:row] + [lines[row][:-3] + " |"] + lines[row + 1:],
        "the arrow's head left out": lines[:arrow] + lines[arrow + 1:],
        "a lane the guide does not name": lines[:row] + [lines[row].replace("| owner ", "| boss  ", 1)] + lines[row + 1:],
        "template syntax left in": lines[:row] + [lines[row][:-6] + "{" + "{ |"] + lines[row + 1:],
    }
    passed = [name for name, broken in planted.items() if not read_boxes(broken)[1]]
    assert passed == [], f"planted faults that passed the render check: {passed}"


def test_a_wrong_branch_in_each_place_fails_the_answer_check():
    given = answers()
    boxes, _ = read_boxes(diagram_lines(guide()))
    for k, pattern in BRANCH_PLACES:
        planted = [list(b) for b in boxes]
        lanes = planted[k - 1][1]
        hit = next(i for i, (_, text) in enumerate(lanes) if re.search(pattern, text))
        lane, text = lanes[hit]
        m = re.search(pattern, text)
        lanes = lanes[:hit] + [(lane, text[:m.start(1)] + "elsewhere" + text[m.end(1):])] + lanes[hit + 1:]
        planted[k - 1] = (planted[k - 1][0], lanes)
        assert branch_faults(planted, given.get("default_branch", "")), f"a wrong branch in box {k} passed: {pattern}"


def test_each_answer_turned_over_fails_the_answer_check():
    given = answers()
    boxes, _ = read_boxes(diagram_lines(guide()))
    turned = {"tracking": "light" if given.get("tracking") == "full" else "full",
              "private_folder": "" if given.get("private_folder") else "elsewhere",
              "default_branch": given.get("default_branch", "") + "-other",
              "check_level": "maker" if given.get("check_level") != "maker" else "full",
              "question_check": "light" if given.get("question_check") == "full" else "full"}
    for key in ("use_principles", "use_work_orders"):
        turned[key] = "false" if on(given, key) else "true"
    for key, value in turned.items():
        assert answer_faults(boxes, {**given, key: value}, ROOT), f"the answer {key}={value} passed"
