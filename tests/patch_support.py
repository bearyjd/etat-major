"""Apply a printed patch to a disposable workspace with `git apply`, as a person would."""

import subprocess
from pathlib import Path


def apply_patch(workspace: Path, patch_text: str, *, check: bool = False) -> None:
    subprocess.run(["git", "init", "-q", str(workspace)], check=True)  # noqa: S603, S607
    patch = workspace.parent / f"{workspace.name}.patch"
    patch.write_text(patch_text)
    command = ["git", "-C", str(workspace), "apply", *(["--check"] if check else []), str(patch)]
    subprocess.run(command, check=True)  # noqa: S603
