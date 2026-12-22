"""The public copy of this repository holds no line of its private records, no email address, no key,
no scratch-folder path, no home path, no phone-like number and no id of a commit of the repository.

The copy leaves out the paths that scripts/public_copy.json names. They are named there once, and
read by the export and by this test both:

    python3 tools/export_public.py PUBLIC --settings scripts/public_copy.json

The test runs tools/privacy_check.py, rendered into the root from template/tools/ by
scripts/sync_base_pipeline.py, on the root's working tree with those settings. A finding names the
public file, its line, the private file and the line's start, never the whole line, since the log of
a public repository's checks shows it. A path, a number or a commit id it shows by its kind alone.
The owner rules on each finding. The line is reworded, or its file left out, or its private file
set aside as not private. Else the finding is allowed in scripts/public_copy.json with its reason.

A commit id is found when it names a commit of the repository the test runs in. In this repository,
that is an id of the base's own history. A clone that holds only part of the history finds the ids
of that part alone. The public copy holds none of that history, so the ids of
the private history name nothing there. In the public copy, which holds this test but none of the
left-out paths, the check reads the public files alone.
"""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "privacy_check.py"
SETTINGS = "scripts/public_copy.json"


def privacy_check():
    spec = importlib.util.spec_from_file_location("privacy_check_of_the_root", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_public_copy_holds_nothing_the_check_finds(capsys):
    code = privacy_check().main(["--root", str(ROOT), "--settings", SETTINGS])
    out = capsys.readouterr().out
    assert code == 0, out

