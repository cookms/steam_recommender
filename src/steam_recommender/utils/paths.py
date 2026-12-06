"""Project path helpers."""

from __future__ import annotations

from pathlib import Path


def find_project_root(start: str | Path | None = None) -> Path:
    """Find the repository root by locating ``pyproject.toml``.

    Parameters
    ----------
    start:
        File or directory from which to begin searching. Defaults to this module.
    """
    path = Path(start).resolve() if start is not None else Path(__file__).resolve()
    if path.is_file():
        path = path.parent

    for candidate in (path, *path.parents):
        if (candidate / "pyproject.toml").is_file():
            return candidate

    raise FileNotFoundError("Could not locate project root containing pyproject.toml")


def project_path(*parts: str | Path, root: str | Path | None = None) -> Path:
    """Return a path relative to the project root."""
    base = Path(root).resolve() if root is not None else find_project_root()
    return base.joinpath(*parts)
