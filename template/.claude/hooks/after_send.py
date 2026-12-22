#!/usr/bin/env python3
"""PostToolUse hook on SendUserFile, the tool that sends the owner a file: what was sent,
recorded, and what to tell the owner about it.

1. The record. For each file of the project sent, the hook writes its digest and its version
   into .claude/state/sent_files.json (one entry per path, the last sending kept). The version
   is read as the index of documents reads it (tools/doc_index.py, version()). The stop hook
   reads the record (changed_unversioned() below): while a file sent changed and its version
   did not, the coordinator's reply is sent back, to raise the version or send it again.
2. Its last check. For a document of a task folder (tools/doc_index.py, is_document()) whose
   last check is "not checked since its last change" (doc_index's last_check()), the note says
   to tell the owner that the file sent has not been checked in this version, before they
   rule on it.
3. An archive (.zip, .tar, .tar.gz, .tgz, .tar.bz2, .tar.xz): the hook lists the names it holds
   (at most SHOWN), without unpacking it, and asks the coordinator to check it against its
   message (the skill coordinator, section 11, item 9).
4. A plan's printout: a file sent whose text holds "The plan's fingerprint:" (PRINTED), the
   last line of the printout that tools/check_plan.py gives with --plain. The note: the
   printout goes in the chat, as the last message of a turn, and the approval card in the
   next turn; the question hook refuses an approval card after a turn whose last message
   does not hold the whole printout (the skill coordinator, section 2.1, item 3).

What it reads. Claude Code's hooks page documents no input for this tool. The hook reads the
paths it finds in tool_input under "files", "paths", "file_path", "path" or "file" (a text
or a list of texts), from cwd when relative. Where it finds none, its note says the hook
cannot see which file was sent, and asks the coordinator to check the last check and the
archive's contents itself and to tell the owner so. A path where no file is gets a note of
its own. Both leave the sending unchecked, and each is logged as a skip
by skipped() in tools/hook_log.py. A restart of the container loses .claude/state/, and with it
the record. Its output goes back as "hookSpecificOutput.additionalContext"; it never blocks.
When the record cannot be kept, Claude reads that error after the call, and a fault row is
written (tools/hook_log.py, fault()). A record that cannot be read is set aside with
".damaged" added to its name (tools/job_record.py, set_aside()), never written over, and a new
record starts. The input must be a JSON object, and so must its tool_input; any other input is a
fault too.
"""
import datetime
import hashlib
import io
import json
import pathlib
import sys
import tarfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
KEYS = ("files", "paths", "file_path", "path", "file")
ARCHIVES = (".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tar.xz")
SHOWN = 40
PRINTED = "The plan's fingerprint:"
MAX_READ = 2_000_000   # a file larger than this is not read for a printout


def record_path(root=ROOT):
    return pathlib.Path(root) / ".claude" / "state" / "sent_files.json"


class Damaged(Exception):
    """The record of the files sent exists and cannot be read as one."""


def load(root=ROOT):
    """The record of the files sent: {} when there is none yet; raises Damaged when it cannot be read."""
    path = record_path(root)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Damaged(f"the record of files sent, .claude/state/{path.name}, could not be read "
                      f"({type(error).__name__}: {error})")
    if not isinstance(data, dict):
        raise Damaged(f"the record of files sent, .claude/state/{path.name}, is not an object")
    return data


def digest(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def version_of(path):
    import doc_index
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        text = None
    return doc_index.version(text)


def changed_unversioned(root=ROOT):
    """[(path, version)] of each file sent whose content changed since it was sent while its version did not."""
    out = []
    for rel, entry in sorted(load(root).items()):
        path = pathlib.Path(root) / rel
        if not isinstance(entry, dict) or not path.is_file():
            continue
        try:
            if digest(path) != entry.get("sha256") and version_of(path) == entry.get("version"):
                out.append((rel, entry.get("version")))
        except OSError:
            continue
    return out


def sent_paths(data):
    ti = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    cwd = pathlib.Path(data["cwd"]) if isinstance(data.get("cwd"), str) else ROOT
    out = []
    for key in KEYS:
        value = ti.get(key)
        for v in value if isinstance(value, list) else [value]:
            if isinstance(v, str) and v.strip():
                p = pathlib.Path(v).expanduser()
                out.append(p if p.is_absolute() else cwd / p)
    return out


def archive_names(path):
    name = path.name.lower()
    if not name.endswith(ARCHIVES):
        return None
    try:
        if name.endswith(".zip"):
            with zipfile.ZipFile(path) as z:
                return z.namelist()
        with tarfile.open(path) as t:
            return t.getnames()
    except (OSError, zipfile.BadZipFile, tarfile.TarError):
        return []


def holds_printout(path):
    """Whether a file sent holds a plan's printout (item 4)."""
    try:
        return path.stat().st_size <= MAX_READ and PRINTED in path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False


def skip(data, reason, root=ROOT):
    import hook_log
    hook_log.skipped("after_send", data, reason, root)


def notes(data, root=ROOT):
    """(the notes for Claude, the hook's fault or None): the fault of a damaged record comes after the notes."""
    import doc_index
    root = pathlib.Path(root)
    paths = sent_paths(data)
    if not paths:
        skip(data, "the tool's input shows no path, so no file sent is recorded or checked", root)
        return ["The hook after a file is sent cannot see which file was sent: the tool's input shows no path. Check "
                "yourself whether it changed since its last check (the index of documents), and tell the owner so; for "
                "an archive, list its contents and check that it holds each file your message names."], None
    fault = None
    try:
        record = load(root)
    except Damaged as error:   # set aside, never written over: a new record starts, and the fault is said
        import job_record
        aside = job_record.set_aside(record_path(root), error, "the record of files sent")
        fault = Damaged((f"set aside as {aside.name}, and a new record started: " if aside else
                         "left as it is, since it could not be set aside, and this sending is not recorded: ")
                        + str(error))
        record = {} if aside else None
    out = []
    times = None
    for path in paths:
        if not path.is_file():
            skip(data, f"no file at {path}, so it is not recorded or checked", root)
            out.append(f"The hook after a file is sent found no file at {path}, so it did not record it or read its "
                       "last check: check it yourself, and tell the owner so.")
            continue
        try:
            rel = path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            rel = None
        if rel is not None and record is not None:
            record[rel] = {"sha256": digest(path), "version": version_of(path),
                           "time": datetime.datetime.now().isoformat(timespec="seconds")}
            if doc_index.is_document(rel):
                times = times or doc_index.change_times(root)
                if doc_index.last_check(root, rel, *times) == doc_index.NOT_CHECKED:
                    out.append(f"{rel} was sent, and it has not been checked since its last change (tools/doc_index.py "
                               "reads its last check): tell the owner so in your message, before they rule on it.")
        names = archive_names(path)
        if names is not None:
            shown = "\n".join(f"- {n}" for n in names[:SHOWN]) + \
                (f"\n- (and {len(names) - SHOWN} more)" if len(names) > SHOWN else "")
            out.append(f"The archive {rel or path} holds {len(names)} name(s):\n{shown or '- (none could be read)'}\n"
                       "Check that it holds each file your message names, and nothing stale (the skill coordinator, "
                       "section 11, item 9).")
        if holds_printout(path):
            out.append(f"{rel or path} holds a plan's printout (\"{PRINTED}\"). The owner reads the printout in the "
                       "chat, before the approval card: end your turn with it, pasted as plain text, never in a code "
                       "block, and put the card in the next turn. The question hook refuses an approval card "
                       "after a turn whose last "
                       "message does not hold the whole printout (the skill coordinator, section 2.1, item 3).")
    if record is not None:
        target = record_path(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(record, indent=1, sort_keys=True), encoding="utf-8")
    return out, fault


def main():
    data = json.load(sys.stdin)   # not JSON: a fault, said by the handler below
    if not isinstance(data, dict):
        raise ValueError(f"input not as documented: a JSON object was expected, not {type(data).__name__}")
    if data.get("agent_id"):
        return
    if not isinstance(data.get("tool_input"), dict):
        raise ValueError(f"input not as documented: tool_input is {type(data.get('tool_input')).__name__}, not an object")
    said, fault = notes(data)
    if said:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "\n\n".join(said)}}))
    if fault:
        raise fault   # after the notes: the handler below says it and logs it


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        main()
        code = 0
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("after_send", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"after_send: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
