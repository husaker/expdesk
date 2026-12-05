"""Stage 0: the skeleton of expdesk.

These tests read the project's files and its installed environment; they are the stage's
specification. Run them from the project's root with `uv run pytest`.
"""

import json
import re
import subprocess
import sys
import tomllib
from importlib import metadata
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
PROJECT = PYPROJECT["project"]
TOOLS = PYPROJECT.get("tool", {})
DEV_TOOLS = {"pytest", "ruff", "mypy"}


def requirement_names(requirements):
    """The package names in a list of requirement strings such as "pytest>=9.2.0"."""
    return {
        re.match(r"[A-Za-z0-9_.-]+", requirement).group(0).lower()
        for requirement in requirements
    }


def run(*command):
    return subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True, check=False
    )


def git_ignores(path):
    """True if git would ignore the path, False if it would track it."""
    result = run("git", "check-ignore", "-q", path)
    assert result.returncode in (0, 1), (
        f"git could not answer; is this a git repository? {result.stderr}"
    )
    return result.returncode == 0


# ---------------------------------------------------------------- the layout


def test_the_package_lives_under_src():
    assert (ROOT / "src" / "expdesk" / "__init__.py").is_file()
    assert not (ROOT / "expdesk").exists(), (
        "a second expdesk folder in the root would shadow the installed one"
    )


def test_the_package_is_marked_as_typed():
    assert (ROOT / "src" / "expdesk" / "py.typed").is_file()


def test_import_finds_the_code_in_src():
    import expdesk

    assert (
        Path(expdesk.__file__).resolve()
        == (ROOT / "src" / "expdesk" / "__init__.py").resolve()
    )


def test_the_sample_function_of_uv_init_is_gone():
    import expdesk

    assert not hasattr(expdesk, "hello")


# ---------------------------------------------------------------- the project's metadata


def test_the_project_has_its_name_and_a_description_of_its_own():
    assert PROJECT["name"] == "expdesk"
    assert PROJECT["description"].strip()
    assert PROJECT["description"] != "Add your description here"


def test_python_is_the_one_abkit_uses():
    assert PROJECT["requires-python"] == ">=3.12"
    assert (ROOT / ".python-version").read_text(encoding="utf-8").strip() == "3.12"
    assert sys.version_info[:2] == (3, 12)


def test_the_version_is_written_in_one_place():
    import expdesk

    declared = PROJECT["version"]
    assert metadata.version("expdesk") == declared
    assert expdesk.__version__ == declared
    source = (ROOT / "src" / "expdesk" / "__init__.py").read_text(encoding="utf-8")
    assert declared not in source, (
        "read the version from the installed metadata; don't type it a second time"
    )


# ---------------------------------------------------------------- dependencies


def test_abkit_is_a_dependency_with_an_editable_path_source():
    assert "abkit" in requirement_names(PROJECT["dependencies"])
    assert TOOLS["uv"]["sources"]["abkit"] == {"path": "../abkit", "editable": True}


def test_abkit_is_installed_in_editable_mode_from_the_sibling_folder():
    import abkit

    direct_url = json.loads(metadata.distribution("abkit").read_text("direct_url.json"))
    assert direct_url["dir_info"]["editable"] is True
    assert (
        Path(abkit.__file__)
        .resolve()
        .is_relative_to((ROOT.parent / "abkit" / "src").resolve())
    )


def test_abkit_works_inside_expdesk():
    from abkit.srm import srm_test

    assert srm_test((500, 500)).p_value == 1.0


def test_the_tools_are_a_development_group_not_dependencies_of_the_project():
    assert requirement_names(PYPROJECT["dependency-groups"]["dev"]) >= DEV_TOOLS
    assert not requirement_names(PROJECT["dependencies"]) & DEV_TOOLS


def test_the_lockfile_exists():
    assert (ROOT / "uv.lock").is_file()


# ---------------------------------------------------------------- the tools' configuration


def test_pytest_is_configured_as_in_abkit():
    options = TOOLS["pytest"]["ini_options"]
    assert options["testpaths"] == ["tests"]
    assert "--import-mode=importlib" in options["addopts"]


def test_mypy_is_strict_and_knows_what_to_check():
    options = TOOLS["mypy"]
    assert options["strict"] is True
    assert options["files"] in ("src", ["src"])


def test_mypy_finds_no_errors():
    result = run(sys.executable, "-m", "mypy")
    assert result.returncode == 0, result.stdout + result.stderr


def test_ruff_finds_nothing_to_fix():
    result = run(sys.executable, "-m", "ruff", "check", ".")
    assert result.returncode == 0, result.stdout + result.stderr


def test_ruff_would_not_reformat_anything():
    result = run(sys.executable, "-m", "ruff", "format", "--check", ".")
    assert result.returncode == 0, result.stdout + result.stderr


# ---------------------------------------------------------------- git


@pytest.mark.parametrize(
    "path",
    ["data/2019-Oct.csv", "user_months.parquet", "expdesk.db", "results.sqlite3"],
)
def test_git_ignores_data_files_and_databases(path):
    assert git_ignores(path)


@pytest.mark.parametrize(
    "path",
    [
        ".venv/pyvenv.cfg",
        "src/expdesk/__pycache__/__init__.cpython-312.pyc",
        "dist/expdesk-0.1.0-py3-none-any.whl",
    ],
)
def test_git_ignores_what_the_tools_generate(path):
    assert git_ignores(path)


@pytest.mark.parametrize("path", ["uv.lock", ".python-version", "pyproject.toml"])
def test_git_keeps_the_files_that_make_the_environment_reproducible(path):
    assert not git_ignores(path)


# ---------------------------------------------------------------- the README


def test_the_readme_says_what_the_project_is_and_how_to_check_it():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    lines = [line for line in readme.splitlines() if line.strip()]
    assert lines[0] == "# expdesk"
    assert "abkit" in readme
    for command in ("uv sync", "uv run pytest", "uv run ruff check", "uv run mypy"):
        assert command in readme, f"the README should show `{command}`"
