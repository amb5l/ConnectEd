"""An installed copy has everything the app reads (review §8)."""

from __future__ import annotations

import re
import tomllib

from pathlib import Path

_REPO    = Path(__file__).resolve().parents[2]
_PACKAGE = _REPO / "ConnectEd"

# Not Python, and not needed to run: notes and grammars for developers.
_NOT_SHIPPED = {".g4", ".interp", ".tokens", ".pyc"}
_NOT_SHIPPED_NAMES = {"README.md"}


def _pyproject() -> dict:
    with open(_REPO / "pyproject.toml", "rb") as file:
        return tomllib.load(file)


def _shipped() -> set[Path]:
    """The data files that the package-data patterns take in."""
    shipped : set[Path] = set()
    package_data = _pyproject()["tool"]["setuptools"]["package-data"]
    for package, patterns in package_data.items():
        base = _REPO.joinpath(*package.split("."))
        assert base.is_dir(), f"package-data names {package}, which is not there"
        for pattern in patterns:
            found = [path for path in base.glob(pattern) if path.is_file()]
            assert found, f"{package}: {pattern} matches nothing"
            shipped.update(found)
    return shipped


def test_every_data_file_is_in_the_wheel() -> None:
    shipped = _shipped()
    left_out = sorted(
        str(path.relative_to(_REPO))
        for path in _PACKAGE.rglob("*")
        if path.is_file()
        and "__pycache__" not in path.parts
        and path.suffix != ".py"
        and path.suffix not in _NOT_SHIPPED
        and path.name not in _NOT_SHIPPED_NAMES
        and path not in shipped
    )
    assert left_out == [], "add these to [tool.setuptools.package-data]"


def test_the_app_has_an_entry_point() -> None:
    scripts = _pyproject()["project"]["scripts"]
    assert scripts["connected"] == "ConnectEd.main:main"
    from ConnectEd.main import main
    assert callable(main)


def _version(text : str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def test_the_pinned_versions_meet_the_declared_floors() -> None:
    """requirements.txt and pyproject.toml list the same packages, and each
    pin is at or above its floor."""
    floors : dict[str, tuple[int, ...]] = {}
    for dependency in _pyproject()["project"]["dependencies"]:
        match = re.fullmatch(r"([A-Za-z0-9_.-]+)>=([0-9.]+)", dependency)
        assert match, f"expected name>=version, got {dependency!r}"
        floors[match[1].lower()] = _version(match[2])
    pins : dict[str, tuple[int, ...]] = {}
    for line in (_REPO / "requirements.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"([A-Za-z0-9_.-]+)==([0-9.]+)", line)
        assert match, f"expected name==version, got {line!r}"
        pins[match[1].lower()] = _version(match[2])
    assert sorted(pins) == sorted(floors)
    below = [name for name in pins if pins[name] < floors[name]]
    assert below == [], "pinned below the floor in pyproject.toml"
