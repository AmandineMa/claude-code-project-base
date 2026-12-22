"""Shared test settings. The tests build small projects in the public layout (work/, TODO.md,
records/STATE.md), so they pin it: PROJECT_PATHS_PRIVATE empty overrides the private folder
of tools/project_paths.py, in this process and in every script it starts. A test of the
private folder sets the variable itself; a test of this project as rendered removes it."""
import pytest


@pytest.fixture(autouse=True)
def public_layout(monkeypatch):
    monkeypatch.setenv("PROJECT_PATHS_PRIVATE", "")
