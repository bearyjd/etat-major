# Releasing

A release is a `vX.Y.Z` tag on a commit of `main`, plus a GitHub release made from that tag.
The maintainer creates and pushes the tag. No script, workflow or agent creates one.
The [versioning policy](../CHANGELOG.md#versioning-policy) says which number to raise.

## Before the first tag

Do this once, before any `v*` tag is pushed. The `Release` workflow and its check script are read
from the tagged commit, so whoever can push a tag can tag a side commit with an edited workflow
that skips every check and still has write access to releases. Only a repository setting stops
that.

In the repository's **Settings**, under **Rulesets**, create a **New tag ruleset**:

- enforcement status **Active** (a new ruleset starts disabled);
- target tags matching `v*`;
- the rules **Restrict creations**, **Restrict updates** and **Restrict deletions**;
- a bypass list holding only the people who release. Everyone else is then unable to create,
  move or delete a `v*` tag.

Optionally add a branch ruleset for `main` too: require a pull request and the CI status check,
and block force pushes, so that "the commit is on `main`" also means it was reviewed.

## Before the first publish to PyPI

The `publish` job exists but is off. It runs only when the repository variable `PYPI_PUBLISH` is
`true`, so merging it, or tagging, publishes nothing and fails nothing. Nothing is registered on
PyPI until you do the steps below, once, in this order. No agent does them and no token is ever
created: publishing uses PyPI trusted publishing (OIDC).

1. Settle the project name. A PyPI name is effectively permanent
   ([decision 1](PYPI-PUBLISHING.md#8-decisions)). If it changes, rename before anything else.
2. On pypi.org, add a **pending trusted publisher** for the project: owner and repository of this
   repository, workflow `release.yml`, environment `pypi`. These three values must match the
   workflow exactly. A pending publisher reserves the name without an upload.
3. In the repository's **Settings**, under **Environments**, create `pypi` before setting the
   variable. Add yourself as **Required reviewer** and, if the setting is offered, disallow
   self-approval by administrators or restrict deployment to `v*` tags. A tag alone then never
   publishes.
4. Rehearse on TestPyPI once, outside this workflow, with a development version that is never a
   tag, and check `uv tool install` plus `etat-major --version` in a clean environment.
5. Only now set the repository variable (Settings, Secrets and variables, Actions, Variables):
   `PYPI_PUBLISH` = `true`. Do not create it earlier. Without the variable the job is skipped
   before it names its environment, so GitHub never creates an unprotected `pypi` environment on
   its own.

To stop publishing, delete the variable or set it to anything but `true`.

## Steps

1. Open a pull request that:
   - sets `__version__` in `src/etat_major/__init__.py`, the only place the version is written
     (`pyproject.toml` reads it from there);
   - makes the top release section of [CHANGELOG.md](../CHANGELOG.md) read
     `## [X.Y.Z] - YYYY-MM-DD`, with the release date in place of `unreleased`, and lists what
     changed. The text of that section becomes the release notes. Compare against the
     previous published tag so shipped features, fixes and compatibility changes are
     attributed to the release that first includes them. Link follow-on deployment
     and pilot results from [NEXT.md](NEXT.md) rather than dating them as release changes.
2. Check the result in that branch. This reads files and prints one line:

   ```sh
   RELEASE_TAG=vX.Y.Z python3 scripts/release_check.py
   ```

3. Record an independent adversarial review, reconcile its findings, and verify CI on the reviewed current head. Merge only with maintainer authorization.
4. Tag the merge commit and push that one tag:

   ```sh
   git fetch origin
   git tag -a vX.Y.Z -m "vX.Y.Z" <merge commit>
   git push origin vX.Y.Z
   ```

5. Watch the `Release` workflow and read the release it creates.

## What the workflow checks

[`release.yml`](../.github/workflows/release.yml) runs only when a `v*` tag is pushed.

- `verify`, with read-only access: the tag is exactly `v` followed by the version in every
  source; the top release section of the changelog is that version, dated and not empty; the
  tagged commit is an ancestor of `origin/main`; and the CI gates pass.
- `verify` also builds the sdist and the wheel once (`python -m build`), runs
  `twine check --strict`, requires exactly one wheel and one sdist named for the tag version, and
  keeps them as the workflow artifact `dist`. Nothing is rebuilt later.
- `release`, the only job that may write contents: it builds the notes from the verified commit, stops if
  the tag no longer points to that commit, stops if a release for the tag already exists, and
  creates the GitHub release. It does not create a missing tag.

- `publish`, off unless `PYPI_PUBLISH` is `true`: it needs `verify` and `release`, so a version is
  never burned on PyPI before the GitHub release exists. It runs in the `pypi` environment, whose
  reviewer approves it, holds only `id-token: write` (plus read), downloads the `dist` artifact and
  runs only the pinned PyPA publish action with attestations. It has no shell step and no secret.

Runs for the same tag do not overlap. A newer run never cancels the one that is running, but a
run that is still waiting can be cancelled and replaced by a newer one for the same tag; re-run
it from the Actions page if it is still wanted.

The actions are pinned to commit hashes; change a pin only after looking up the commit of the new
version tag in the action's repository, and update `tests/test_release_workflow.py` with it.

## If `verify` fails

Nothing is published. Fix the cause through a pull request, then delete the tag locally
(`git tag -d vX.Y.Z`) and on GitHub (`git push origin :refs/tags/vX.Y.Z`, which needs bypass
permission under the tag ruleset) and tag the new merge commit.

## If the `release` job fails

1. Read the failed step, then look for a release, drafts included: `gh release view vX.Y.Z`,
   or the repository's Releases page.
2. If the step says the tag no longer points to the verified commit, someone moved or deleted
   it. Find out who and why before doing anything else.
3. No release exists and the cause was temporary (network or GitHub API): choose **Re-run failed
   jobs** on the run. It uses the same commit and checks the tag again.
4. A draft was left behind: delete it (`gh release delete vX.Y.Z`, without `--cleanup-tag`) and
   re-run the failed jobs.
5. No release exists and the cause is in the workflow or the files: re-running repeats the same
   commit, so fix it through a pull request, then delete the tag and tag the new merge commit as
   above.
6. A release was published: the workflow will not overwrite it. Correct its notes by hand if
   that is all that is wrong; otherwise release a new patch version.

Never move or reuse a tag that has a published release.

## If `publish` fails or is skipped

Skipped: the variable is not `true`, or `verify` or `release` failed. Nothing reached PyPI.
When `publish` was skipped only because the variable was off, set the variable and choose
**Re-run failed jobs** on the run, never **Re-run all jobs**: a full re-run repeats `release`, which
refuses because the GitHub release for the tag already exists, so `publish` would be skipped again.
GitHub may not start a skipped job from **Re-run failed jobs**; if it does not, publish a new patch
release with the variable already set. Or install from source as before.

Failed before upload (the reviewer rejected, the trusted publisher record does not match the
repository, workflow or environment, a temporary outage): fix the setting and choose **Re-run
failed jobs**. It downloads the same verified files. The `dist` artifact is kept for 7 days; after
that the download fails, nothing is rebuilt or uploaded, and a new patch release is the way forward.
A version already on PyPI cannot be uploaded again; a re-run then fails on the existing file, which
is safe. If only part of the files landed (for example the sdist but not the wheel), that version is
half-published and cannot be completed: yank it and publish a new patch release.

Uploaded but wrong: never replace it. Yank it on pypi.org (a yank hides it from new resolves and
keeps `==` pins working), add a changelog note naming the problem, and publish a new patch.

## Installing and rolling back

After the first publish, `uv tool install "etat-major[web]"` installs the CLI with the browser
views, and `uv tool install etat-major` the CLI alone (all the Paseo plugin needs). Roll back by
pinning the previous version: `uv tool install --force "etat-major==X.Y.Z"` (or
`pipx install --force "etat-major==X.Y.Z"`). The pinned version keeps working after a yank.

## Limits

These checks catch mistakes. They are not a defense against someone allowed to push `v*` tags;
the tag ruleset above decides who that is. The tag can also move in the moment between the last
check and the creation of the release, which the ruleset's update restriction covers.
