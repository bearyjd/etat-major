# Proposal: publish État-major to PyPI from the release workflow

**Status: proposal for maintainer review. Nothing in this document is built.** It changes no code, no workflow and no rule. The maintainer decides the questions in section 8 before any implementation starts.

## 1. Goal

Today a person installs État-major from a source checkout of a tag, into a per-version `uv` virtualenv, and points the Paseo plugin settings at its `bin/etat-major`. That is how the live host was moved to 0.6.2 and 0.7.0. The goal is `uv tool install etat-major` and `pipx install etat-major`, with a rollback of `==<previous version>`, published only from a verified release tag. The primary channel is PyPI. Homebrew and npm are out of scope: the product is a Python CLI, the plugin has its own channel, and a brew formula would need its own tap and per-dependency hashes.

## 2. What exists today

Checked on 2026-12-16 against this repository.

| Fact | Where |
| --- | --- |
| Distribution name `etat-major`, version from `etat_major.__version__`, setuptools backend, Python 3.12 or newer, license `AGPL-3.0-only`, console script `etat-major`, extra `web`. | `pyproject.toml` |
| The package ships Python modules only. `src/etat_major` holds no data files, and nothing loads a schema or template from the installed package. | `src/` |
| The names `etat-major` and `etat_major` return 404 on pypi.org (unclaimed). | checked 2026-12-16 |
| A `v*` tag runs `verify` (tag, version and changelog agree, commit on `main`, lint and tests) and then `release`, the only job with write access, which creates the GitHub release from the tag. | `.github/workflows/release.yml` |
| Every action is pinned to a commit hash, checkouts keep no credential, and a test pins the exact shape of the workflow. | `tests/test_release_workflow.py` |
| The maintainer creates and pushes the tag. No script, workflow or agent creates one. | `docs/RELEASING.md` |

## 3. Design

Publish with PyPI trusted publishing (OIDC). No PyPI token exists anywhere: not in the repository, not in a secret, not on the host. This keeps hard constraint 1's spirit and `AGENTS.md`'s no-credentials stance, and `src/` gains no network call, because publishing is a workflow step and not product code.

1. **Build once, in `verify`'s trusted checkout.** Build the sdist and wheel with `python -m build`, check them with `twine check --strict`, and check that the wheel and sdist versions equal the tag. Upload them as one workflow artifact. Nothing is rebuilt later, so what is published is what was verified.
2. **A new `publish` job.**
   - `needs: [verify, release]`, so a version is never burned on PyPI before the GitHub release exists. A GitHub release that is missing from PyPI can be re-run. A PyPI version cannot be re-uploaded or reused.
   - Its only permission beyond read is `id-token: write`. It has no `contents: write`.
   - It runs in a GitHub environment named `pypi` that requires a human reviewer, so a tag alone never publishes. That is the human gate.
   - It downloads the artifact, then runs the PyPA publish action, pinned to a commit hash looked up in that action's repository. It runs no other step and no shell with an interpolated expression.
3. **Attestations.** Publish with the action's default attestations (PEP 740), so each file carries a signed link to the workflow run.
4. **Rehearse first.** One tag-less rehearsal publishes a development version to TestPyPI, installs it with `uv tool install`, and runs `etat-major --version` and `etat-major workspace validate` on the seeded demo workspace. A pre-release suffix is not allowed by the versioning policy, so the rehearsal uses a TestPyPI-only version that is never a tag.
5. **Document.** `docs/RELEASING.md` gains the one-time PyPI setup, the `pypi` environment, the rollback command and the "if `publish` fails" cases. The README install section gains `uv tool install etat-major` with the `web` extra.

## 4. Rules the change must keep

| # | Rule |
| --- | --- |
| 1 | No PyPI token or password anywhere. Trusted publishing only, with the environment and workflow named in the publisher record. |
| 2 | No agent creates a tag, registers a PyPI project or approves the `pypi` environment. Those are maintainer actions. |
| 3 | `src/` and the CLI still make no network call. The source guard (`tests/test_src_guard.py`) stays unchanged. |
| 4 | `publish` never runs for a commit that is not on `main`, a tag that moved, or a version that differs from the changelog. It reuses the existing checks and adds none that can be skipped or forgiven. |
| 5 | Every new action is pinned to a commit with its version in a comment, and `tests/test_release_workflow.py` pins the new job: its needs, its permissions, its environment and its exact steps. |
| 6 | Nothing is published on a failure of any earlier job. |
| 7 | The release notes and the PyPI long description both come from files already in the tagged commit. |

## 5. Tests first

1. The workflow test fails first for each point of section 4: `publish` exists, needs both jobs, holds only `id-token: write`, names the `pypi` environment, downloads one artifact, has no other write permission and no secret reference.
2. A packaging test builds the sdist and wheel in a temporary directory and checks the name, version, console script, the `web` extra, the license and that no test, secret or `docs/` file is inside.
3. A clean-environment test installs the built wheel and runs `etat-major --version` and `workspace validate` on the seeded demo workspace.
4. `release_check.py` gains no network or process use. If it learns to check the artifact versions, the check is a pure function with its own tests.

## 6. Exit evidence

- A reviewer reads the workflow diff and confirms the section 4 rules without trusting the author.
- The TestPyPI rehearsal installs and runs in a clean environment.
- The first real publish is made by the maintainer's own tag and `pypi` environment approval. An agent cannot record it.
- After it, `uv tool install etat-major==<version>` on the deployment host gives the same `--version` as the tag, and the settings pointer moves to it with the usual backup.

## 7. Out of scope

- Homebrew and npm.
- Publishing the Paseo plugin (it keeps its own git and registry channel).
- Publishing the past tags. The first publish is the next tag, because versions on PyPI cannot be edited.
- Any change to the product, its contracts or its exporter.

## 8. Questions for the maintainer

1. **Name.** `etat-major` is free on PyPI as of today, but the project name is a working title (see `CLAUDE.md`, open questions). A published name is hard to give up. Is `etat-major` final?
2. **Publisher.** May the maintainer register a pending trusted publisher for this repository, workflow `release.yml` and environment `pypi`? This is a one-time manual step on pypi.org.
3. **Reviewer.** Who approves the `pypi` environment: the maintainer alone? A required reviewer makes every release a two-step action, which is the point.
4. **Which version first?** The next tag after 0.7.0, or wait until the name decision and a clean TestPyPI rehearsal?
5. **Yank policy.** A bad release on PyPI is yanked and a new patch is published, never replaced. Is that the policy?
6. **Extras.** Should `web` be the documented install (`etat-major[web]`) or an explicit second step?
