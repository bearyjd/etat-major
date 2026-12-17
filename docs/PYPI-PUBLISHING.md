# Proposal: publish État-major to PyPI from the release workflow

**Status: implemented, not yet used.** The maintainer accepted the answers in section 8 on 2026-12-16. The workflow job, the build checks and the packaging tests are in the repository, and the `publish` job is off until the maintainer sets the repository variable `PYPI_PUBLISH` to `true` (section 9). Nothing is registered on PyPI, and publishing stays blocked until the name is settled (decision 1). Sections 1 to 7 are the proposal text.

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

## 8. Decisions

The maintainer accepted these answers on 2026-12-16.

| # | Question | Decision |
| --- | --- | --- |
| 1 | Is `etat-major` the final name? | **Open, and a gate.** Do not publish until the name is settled. PyPI names are effectively permanent, `CLAUDE.md` still calls the name a working title, and the CLI and project folders use it, so a late rename is costly. If the name stays, drop "working title" from `CLAUDE.md`. If it changes, rename before the first upload. Waiting costs little, because the source install on the deployment host keeps working. |
| 2 | May the maintainer register a pending trusted publisher? | Yes, before the first tag. A pending publisher reserves the name without an upload. The record names this repository, the workflow `release.yml` and the environment `pypi`, and the workflow test pins those names. Only the maintainer does this on pypi.org. No agent holds PyPI credentials. |
| 3 | Who approves the `pypi` environment? | The maintainer alone, as the required reviewer, with self-approval by administrators disallowed if GitHub lets the setting be made. A tag alone never publishes. Keep the tag ruleset from `RELEASING.md`. Add a second reviewer only if a second person ever releases. |
| 4 | Which version first? | Not 0.7.0. Wait for decision 1 and a clean TestPyPI rehearsal, then publish the next tag after that. A first public upload cannot be edited, and an old tag was cut before the workflow existed. 0.7.0 stays installable from source. |
| 5 | Yank policy | Yank and publish a new patch, never replace. A yank hides the version from new resolves and keeps `==` pins working, which suits rollback by pinning. `RELEASING.md` says a yank needs a changelog note naming the problem. |
| 6 | Documented install | `uv tool install "etat-major[web]"` is the main install, and the bare package is the CLI-only option. The core stays useful without the `web` extra. The Paseo plugin needs only the CLI, so the deployment host installs without the extra. |

### Order of work

1. Maintainer: settle the name (decision 1).
2. Maintainer: register the pending trusted publisher and create the `pypi` environment with its required reviewer (decisions 2 and 3).
3. Tests first, then the `publish` job and packaging checks, with an independent adversarial review (sections 3 to 5). No agent tags, registers a project or approves the environment.
4. TestPyPI rehearsal in a clean environment (section 6).
5. Maintainer: tag the next release and approve the `pypi` environment. That first publish is human acceptance.

Sections 1 to 7 stay as the reasoning behind these decisions.

## 9. Merge safety: the `PYPI_PUBLISH` switch

No trusted publisher or `pypi` environment exists when this merges, and GitHub creates an
unprotected environment the first time a job names one. So the `publish` job carries
`if: ${{ vars.PYPI_PUBLISH == 'true' }}`. A job skipped by its condition never names its
environment, so nothing is created, the next tag's run shows `publish` as skipped and does not
fail, and a tag alone cannot publish. Only the maintainer sets the variable, after the one-time
setup in [RELEASING.md](RELEASING.md#before-the-first-publish-to-pypi). `verify` still builds and
checks the files on every tag, so a packaging mistake is found before the switch is ever set. The
workflow test pins the condition, the environment name, the permissions and the exact steps.
