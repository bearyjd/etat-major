"""The built sdist and wheel: what they are named, what they ship, and that the wheel runs."""

import email
import importlib.util
import os
import shutil
import subprocess
import sys
import tarfile
import venv
import zipfile
from pathlib import Path

import pytest

import etat_major

ROOT = Path(__file__).resolve().parents[1]
VERSION = etat_major.__version__
WHEEL = f"etat_major-{VERSION}-py3-none-any.whl"
SDIST = f"etat_major-{VERSION}.tar.gz"
# Only these may sit at the top of the sdist. No tests, docs, workflows, scripts or agent files.
SDIST_TOP = {
    "src",
    "pyproject.toml",
    "README.md",
    "LICENSE",
    "PKG-INFO",
    "setup.cfg",
    "MANIFEST.in",
}
# The one approved bundled library, with its license, and the script that calls it.
PACKAGE_DATA = {
    "etat_major/assets/diagrams.js",
    "etat_major/vendor/mermaid/LICENSE",
    "etat_major/vendor/mermaid/SOURCE.toml",
    "etat_major/vendor/mermaid/THIRD_PARTY_NOTICES",
    "etat_major/vendor/mermaid/mermaid.min.js",
}
NETWORK_HINTS = ("connection", "network", "resolution", "could not find a version", "timed out")
FORBIDDEN = (".env", ".claude", ".trail", ".github", "tests", "docs", "scripts", "secret", "graft")


def run(command: list[str], cwd: Path, env: dict[str, str] | None = None, timeout: int = 600):
    return subprocess.run(  # noqa: S603
        command, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout
    )


def skip_if_offline(done: subprocess.CompletedProcess, what: str) -> None:
    if done.returncode and any(hint in done.stderr.lower() for hint in NETWORK_HINTS):
        pytest.skip(f"{what} needs the package index, which is unreachable here")


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> Path:
    if importlib.util.find_spec("build") is None:
        pytest.skip("the 'build' package is not installed (CI installs it through the dev extra)")
    work = tmp_path_factory.mktemp("package")
    tracked = run(["git", "ls-files", "-z"], ROOT).stdout.split("\0")
    # Tracked files only: a stray local file cannot ship and the checkout is not written to.
    for name in filter(None, tracked):
        source = ROOT / name
        if source.is_file() and not source.is_symlink():
            (work / "src-tree" / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, work / "src-tree" / name)
    dist = work / "dist"
    done = run([sys.executable, "-m", "build", "--outdir", str(dist), str(work / "src-tree")], work)
    skip_if_offline(done, "an isolated build")
    assert done.returncode == 0, done.stderr[-2000:]
    return dist


def test_exactly_one_wheel_and_one_sdist_named_for_the_version(built):
    assert sorted(path.name for path in built.iterdir()) == sorted([WHEEL, SDIST])


def metadata(built: Path):
    with zipfile.ZipFile(built / WHEEL) as wheel:
        name = next(n for n in wheel.namelist() if n.endswith(".dist-info/METADATA"))
        return email.message_from_string(wheel.read(name).decode("utf-8")), wheel.namelist()


def test_the_metadata_names_the_project_version_license_and_extras(built):
    meta, _ = metadata(built)
    assert meta["Name"] == "etat-major"
    assert meta["Version"] == VERSION
    assert meta["Requires-Python"] == ">=3.12"
    assert "AGPL-3.0" in (meta["License"] or meta["License-Expression"] or "")
    assert {"web", "dev"} <= set(meta.get_all("Provides-Extra"))
    requires = [r.replace('"', "'") for r in meta.get_all("Requires-Dist")]
    assert any(r.startswith("fastapi") and "extra == 'web'" in r for r in requires)
    assert not any("fastapi" in r and "extra" not in r for r in meta.get_all("Requires-Dist"))
    assert "État-major" in meta.get_payload()  # the README is the long description


def test_the_console_script_points_at_the_cli(built):
    with zipfile.ZipFile(built / WHEEL) as wheel:
        name = next(n for n in wheel.namelist() if n.endswith("entry_points.txt"))
        assert "etat-major = etat_major.cli:main" in wheel.read(name).decode("utf-8")


def test_the_wheel_holds_only_the_package_and_its_metadata(built):
    _, names = metadata(built)
    package = [n for n in names if n.startswith("etat_major/")]
    assert {n for n in package if not n.endswith(".py")} == PACKAGE_DATA
    others = [n for n in names if not n.startswith("etat_major/")]
    assert all(".dist-info/" in n for n in others), others
    assert not [n for n in names if any(part in n.lower().split("/") for part in FORBIDDEN)]


def test_the_sdist_holds_only_the_source_and_its_metadata(built):
    with tarfile.open(built / SDIST) as sdist:
        names = sdist.getnames()
    root = f"etat_major-{VERSION}"
    tops = {n.split("/")[1] for n in names if "/" in n}
    assert {n.split("/")[0] for n in names} == {root}
    assert tops <= SDIST_TOP, sorted(tops - SDIST_TOP)
    assert "LICENSE" in tops and "README.md" in tops
    assert not [n for n in names if any(part in n.lower().split("/") for part in FORBIDDEN)]
    assert not [n for n in names if n.endswith((".env", ".pem", ".key"))]


def test_twine_accepts_the_files_when_it_is_installed(built):
    if importlib.util.find_spec("twine") is None:
        pytest.skip("twine is not installed (CI installs it through the dev extra)")
    done = run(
        [sys.executable, "-m", "twine", "check", "--strict", *map(str, built.iterdir())], built
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_wheel_installs_in_a_clean_environment_and_validates_the_demo(built, tmp_path):
    env_dir = tmp_path / "env"
    venv.create(env_dir, with_pip=True)
    bin_dir = env_dir / ("Scripts" if os.name == "nt" else "bin")
    clean = {"PATH": os.defpath, "HOME": str(tmp_path), "PIP_DISABLE_PIP_VERSION_CHECK": "1"}
    install = run(
        [str(bin_dir / "python"), "-m", "pip", "install", "--quiet", str(built / WHEEL)],
        tmp_path,
        clean,
    )
    skip_if_offline(install, "installing the wheel")
    assert install.returncode == 0, install.stderr[-2000:]
    version = run([str(bin_dir / "etat-major"), "--version"], tmp_path, clean)
    assert version.stdout.strip() == f"etat-major {VERSION}", version.stderr
    where = run(
        [str(bin_dir / "python"), "-I", "-c", "import etat_major; print(etat_major.__file__)"],
        tmp_path,
        clean,
    )
    assert str(env_dir) in where.stdout
    demo = ROOT / "tests/fixtures/demo-workspace"
    done = run(
        [str(bin_dir / "etat-major"), "workspace", "validate", "--workspace", str(demo)],
        tmp_path,
        clean,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.strip() == "ok"
