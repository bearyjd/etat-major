# Changelog

All notable changes to État-major are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) as described under
[Versioning policy](#versioning-policy). Dates are GitHub publication dates in UTC.

## [Unreleased]

## [0.10.0] - 2026-12-27

No breaking changes: no command, flag, exit code or JSON key of 0.9.0 is removed or changed. The
Discover export gains optional keys only. A client that validates strictly needs the schemas from
this release.

Compatibility:

- Paseo plugin: exporter 0.10.0 needs plugin v0.14.0 or later. Plugin v0.12.0 and v0.13.0 accept
  exporters below 0.10.0 and refuse this one, so install plugin v0.14.0 before you switch.
- Rollback: exporter 0.9.0 and earlier refuse a Decision that has an `advice` or `decided_name` key.
  Remove those keys before you roll back. If they stay, `workspace validate` exits 1 and the Discover
  export leaves the decision out without an error. Removing `advice` also removes the label that an
  AI agent wrote the reasons, so note that in the decision's text.

### Added

- Advice on a feature, so that deciding no longer means filling in a form. `advice prompt` prints a
  prompt that asks for a recommendation and a check of every cited source, then one that asks for the
  strongest case against that recommendation and a way ahead that survives it. `advice check` tells
  whether a person could decide on the answer. `advice decide` turns the person's answer (agree,
  postpone or reject) into a patch with the Decision. The advice stays labelled
  `ai-generated`, a source an agent opened is recorded as checked by AI and never as reviewed, and a
  source nobody opened cannot back an approval. État-major calls no model. See the
  [advice contract](docs/contracts/advice.md).
- A cited page without a recorded date can back an advised decision when the person opens it and
  confirms the claim. The decision stores the day (`checked_on`); the finding stays `unsourced`.
- The Discover page and export show that advice and who checked each source, in the optional keys
  `advice` and `decided_name`. The page, the export and `task context` packs say when an AI agent
  wrote the choice and reasons a person agreed to.

## [0.9.0] - 2026-12-24

No breaking changes: no command, flag, exit code or JSON key of 0.8.0 is removed or changed. The
JSON exports gain optional keys only, and `trace` returns new `data` shapes only for the new kinds
of reference. A client that validates strictly needs the schemas from this release.

Compatibility:

- Paseo plugin: exporter 0.9.0 needs plugin v0.12.0 or later. Plugin releases up to v0.11.13
  accept exporters below 0.9.0 and refuse this one, so hold the switch to 0.9.0 until plugin
  v0.12.0 is published and installed.
- Rollback: exporter 0.8.0 and earlier refuse a research finding that has a `capability` or
  `request` key, and a `human` research record without sources. Before rolling back, remove those
  keys, delete the `human` records without sources, and remove links to the deleted records from
  the `research` list of each feature.

### Added

- Feature request intake. `research import --requests` turns a pasted list or a local CSV or JSON
  export into a patch of `unreviewed` findings that keep their source and date (without both they
  are `unsourced`), with email addresses, handles, phone numbers and IPv4 addresses redacted (best
  effort; the proposal contract lists what is not recognised). `research requests propose` prints
  a patch that groups the duplicates a person names and links requests to a feature. Discover
  lists each feature's requests; the count is context only. The Discover export adds the optional keys `request` and `requests_by_feature`.
- `research brief project:<id> --type comparison` writes a feature-comparison brief (products
  against capabilities) and `--type market` writes a market brief (users and jobs, segments,
  pricing and positioning). Both ask for a source and one label per claim: Shipped, Publicly
  announced, User requested or Inferred. The default brief is unchanged, and the handoff stays
  manual.
- Research findings accept an optional `capability` of at most 80 characters, through an optional
  last `Capability:` line in the answer format. The import refuses oversized or sensitive values.
  The Discover page shows it. The Discover JSON export and the revision of records without the
  field are unchanged.
- `trace` also accepts a code reference (`component:<project>/<id>`, `fp:f:<path>` or
  `trail:<path>#<symbol>`) and lists the features whose architecture links reference that code,
  with their decisions, rejected and postponed included, and research. Links to the same file
  but not the exact reference are labelled `same_file`. With `--components`, matches made only
  through component ownership are labelled `derived`. Code no feature links reads
  `no feature references this`. `etat-major/trace@1` gains a second `data` shape, returned only for
  code references; output for `feature:` references is unchanged.
- `trace` also accepts `research:<id>` and `decision:<id>` and lists what the record led to: the
  decisions citing the research (rejected and postponed included) or the research behind the
  decision, then the linked features with their code links, tasks and stated outcome. Outcomes
  always read `unverified`. `etat-major/trace@1` gains another `data` shape, returned only for
  these references; output for `feature:` references is unchanged.
- The loopback Planning page shows task dependencies: what each task depends on, what needs it,
  the derived board state of each, and the unmet dependencies that block it, plus a project list
  in dependency order. It is read-only, and the Planning JSON export is unchanged.
- The loopback Planning page draws the Mermaid diagrams listed in the vision file
  (`diagrams/*.mmd`) and always includes their escaped source. Unusable files are named. Mermaid
  13.0.0 (MIT) is bundled in the package, which makes the wheel larger, and runs in strict mode.
  Only a page with a diagram to draw allows scripts, and only from the loopback server. A diagram
  that passes Mermaid's 50,000 characters once tabs, escapes and redactions are written out is
  named with that reason. The browser may cache the Mermaid script under its version-named
  address; every page and data response keeps `no-store`. The Planning JSON export is unchanged.
- The loopback Planning page lists milestones without checkpoints and checkpoints that no task
  links to, with what would have to be recorded for each. The list is derived, stores nothing
  and is not a status or a score. The Planning JSON export is unchanged.
- The loopback Planning and Understand pages show a notice when the Floorplan or Trail recording was
  made at a revision other than the `HEAD` of `--repo`. It names the recording, both revisions, the
  facts that may be out of date and the documented step a person runs to refresh it. A recording
  without a known revision, or a missing repository, is listed as not compared. No Git command is
  added and the JSON exports are unchanged.
- The loopback server has a read-only portfolio page, `GET /portfolio`. It lists every project of
  the workspace with its vision, Now, Next and Later milestones, checkpoint states, blocked tasks
  and record errors, within project, row and page limits. Evidence is configured for one project,
  so checkpoints of the others that need it read `unverified`. It has no ranking, score or total,
  and the CLI and JSON exports are unchanged.
- `export snapshot --milestone ID` prints the milestones a person picks, with their features and
  tasks, as one HTML file to share. The file has no script and loads nothing. It shows the source
  revision and its date, the export date and whether the workspace records had uncommitted
  changes; what is not known reads `unverified`. Research, decisions, reviewer
  and owner names, paths and evidence details are never included. `--out` creates a new file and
  refuses an existing file or a symlink. The JSON exports are unchanged.
- `progress`, `serve` and `export planning` accept `--junit FILE`, a recorded JUnit XML file whose
  tests name acceptance items through the property `etat-major.acceptance`
  (`feature:<project>/<id>#<item>`). They show the tests, results and revision per item. The
  revision comes from `--junit-revision` or the property `etat-major.revision`, never from a guess,
  and a result from another revision is never shown as current. A pass is not human acceptance and
  changes no state. With the flag, the Planning export and `progress` JSON gain the optional key
  `acceptance_tests`; without it their output is unchanged. A strict client needs the updated
  schemas. Contract: [acceptance test evidence](docs/contracts/acceptance-tests.md).
- `milestone closeout <id>` shows a milestone's wording as approved beside the wording now, for
  the milestone, its features and its tasks, and what recorded evidence says was delivered.
  A feature's approved wording comes from the newest commit that recorded an approved Decision for
  it. The milestone's and its tasks' comes from the first such commit for a feature that was in the
  milestone, also when that feature or link is gone today. Without such a commit, or when approvals
  on parallel branches have no known order, the command gives the reason and does not compare that
  wording. A file that cannot be read, then or now, never reads as added, dropped or deleted. Only
  recorded evidence reads `delivered`, only a postponed Decision reads `deferred`, and the rest is
  `unverified`. With `--wording FILE` it prints a patch that changes wording only. It writes
  nothing, and skipping it blocks nothing. With `--junit`, tests count for every feature the
  comparison lists, also one that has left the milestone. Reading the Git history stops after 60
  seconds or 128 MiB of record versions and folder listings; then the command gives the reason and
  compares nothing. See [limits](docs/LIMITS.md). JSON output is the new
  `etat-major/milestone-closeout@1`. The loopback Planning page notes under a milestone with every
  checkpoint proven that closeout is not recorded. Contract: [milestone
  closeout](docs/contracts/milestone-closeout.md).
- `task context task:<project>/<id>` prints one Markdown context pack for a task: goal, acceptance
  items, linked decisions with the options not chosen, cited research, constraints, evidence so far
  and open questions. The Planning page shows the same text per task to copy. Each statement names
  its record, record text is always quoted, and missing or cut parts are stated. It accepts
  `--junit` too. When records share an ID, the pack says so and never joins them. It is only text
  for a person to copy: nothing is sent, started or queued. An unknown task exits 2. The JSON
  exports are unchanged. Contract: [`task
  context`](docs/contracts/cli-json.md#task-context-markdown).
- `plan propose DIR` reads a local Spec Kit or OpenSpec project folder and prints a patch of new
  records. It writes nothing. Features are always `proposed` and tasks always `draft`, even when the
  source ticks them. Each record names its source path. Everything not carried over is listed on
  stderr. Draft tasks need `--owner` and `--initiative`. A title that would stop the project's
  research brief is replaced and listed. Text that reads as a credential, a host or an absolute path
  is listed without its value, not imported. This check is a best effort: the
  [contract](docs/contracts/plan-import.md#the-redaction-check) lists known examples of credentials
  it does not catch, and that list is not complete, so read the patch before you apply it.
- The loopback Discover and Planning pages show what changed in a reviewed research record, a
  decided Decision, or an accepted feature or task since the commit that recorded the review: a
  short diff, "Unchanged", or `unverified` with a reason when Git cannot tell. Redaction in the
  diff is best effort (links, paths and some well-known token formats); other secrets are shown. The
  Discover and Planning JSON exports gain an optional `review_changes` key on those records only.
  Existing keys, types and exit codes are unchanged. Both commands now read the local Git
  history of the workspace, read-only and within a fixed limit that the two pages share equally,
  and store nothing. Records that Discover does not list are not compared.

### Changed

- The Discover page groups UX findings by the features whose records cite them, down to the cited
  finding, with their source, review status and provenance. The rest are under "Not linked to a
  feature", or "Linked only to features of other projects". The page says when the groups are left
  out for size. The Discover JSON export is unchanged.
- The Planning page groups each feature's architecture links into planned (`new`) and existing
  code (`modifies`, `uses`), explains the states `trace` computes and says that they are not
  progress. It shows at most 20 links per feature, counts the rest by state, and counts links to
  other projects without naming them. The Planning JSON export is unchanged.

### Fixed

- `research review propose` accepts the recorded source date for a finding that has no date of its
  own, when the same record already dates its URL. It compared the date with the quoted text that
  the importers store, so it refused every such confirmation. A different or missing date is still
  refused, and so is a date for a finding that is already dated.

## [0.8.0] - 2026-12-18

No breaking changes: no command, flag, exit code or JSON key of 0.7.0 is removed or changed. The
new commands print patches, take JSON input with their own `schema` markers
(`etat-major/research-review-proposal@1`, `etat-major/decision-proposal@1`) and add no output
envelope. Research records gain two optional keys.

Compatibility:

- Paseo plugin: exporter 0.8.0 needs a plugin release newer than v0.11.8. Plugin releases up to
  v0.11.8 accept exporters below 0.8.0 and refuse this one, so hold the switch to 0.8.0 until that
  plugin release is published. The plugin features that call `research import --preview`,
  `research review propose` and `decision propose` need exporter 0.8.0.
- Rollback: a research record that carries `reviewed_by` and `reviewed_on` is not guaranteed to
  load under 0.7.0, which may reject unknown keys. Remove the two keys before rolling back.
- `research import --id` is optional only together with `--preview`.

### Added

- `research import --preview` prints the patch that creates `research/NNNN-chatgpt-research.md`
  and writes nothing. It takes the next free ID when `--id` is omitted, and the added lines equal
  what a real import writes.
- `research review propose` prints a patch that records a person's source review of one research
  record (reviewer, date, evidence classes and found source dates, all supplied by the person),
  and `research review revision` prints the revision a proposal sends as `base`. A stale base
  exits 1. The patch never sets `status: reviewed` and cannot make an unsourced finding sourced.
  Research records accept optional `reviewed_by` and `reviewed_on`, valid only together.
- `decision propose` prints a patch that creates a `proposed` Decision from a person's fields,
  with the next free ID, refusing a used ID and any evidence link that does not resolve to a
  finding in a reviewed research record. It never writes `decided_by` or `decided_on`.
  Contract: [research and decision proposals](docs/contracts/research-decision-proposals.md). (#117)
- The release workflow builds the sdist and wheel once in `verify` (`twine check --strict`, names
  and versions must equal the tag) and has a `publish` job for PyPI trusted publishing. It is
  off until the maintainer sets the repository variable `PYPI_PUBLISH` to `true`, so nothing is
  published or fails until the one-time setup in `docs/RELEASING.md` is done.
- `scripts/release_check.py --dist DIR` checks the built file names against the tag.
- Packaging tests build the sdist and wheel, check what ships and install the wheel in a clean
  environment. A `MANIFEST.in` keeps tests and docs out of the sdist. `build` and `twine` join the
  `dev` extra, pinned. (#111)

### Documentation

- Proposals and the playbook: PyPI publishing scope and decisions (#109, #110); a one-click
  brief handoff to an existing agent session, proposed (#113) and then allowed by amending hard
  constraints 4 and 5c in `CLAUDE.md` (#116); a playbook for running the research-to-roadmap loop
  on another repository (#114, linked from the README and the handoff in #115).
- The live switch to exporter 0.7.0 and plugin v0.11.6 is recorded in `docs/NEXT.md` (#112). It
  is a deployment result, not a change in this release.

## [0.7.0] - 2026-12-16

### Added

- `research roadmap-preview` accepts a top-level `"schema": "etat-major/roadmap-proposal@1"` in
  the proposal JSON, like the milestone proposal. A different value or type is refused with an
  error naming `schema`. A proposal without the key is the legacy shape (Paseo plugin v0.10.4
  and earlier) and still works. The patch is identical either way.
- A task may carry `checkpoint: <id>` (valid only with a `milestone` that lists that checkpoint;
  a dangling link is a blocking workspace issue). The Planning export now derives each
  checkpoint's `state` (`unverified` or `proven`) and `proofs` from the linked tasks' recorded
  evidence: default-branch commits, merged PRs, recorded passing PR checks, release tags and
  human acceptance. Nothing is stored and there is no percentage. The Planning page lists the
  checkpoints with their proof refs. An unlinked task's `revision` is unchanged.
- The planning JSON Schema widens `roadmap.milestones[].checkpoints[].state` from the constant
  `unverified` to `unverified` or `proven` and adds `proofs`. **Compatibility note for strict
  consumers:** one that pins the constant must update before it reads an exporter with linked
  tasks (Paseo plugin v0.11.3 and newer do). The marker stays `etat-major/planning@1` because the
  change only widens the set of values of an existing key and adds an optional key, which the
  versioning policy allows without a new marker, and a milestone with no linked task still
  exports `unverified`. The Paseo plugin accepts a 0.7.x exporter from v0.11.4.

## [0.6.2] - 2026-12-15

### Changed

- The feature research brief now also asks for two or three approaches, at most five clarifying
  questions (to be kept out of the imported findings) and the UI, UX and workflow checklist, matching the project brief.
  The checklist text is single-sourced in `brief_sections.py`; the project brief is unchanged.
  The Discover page's 8 KiB cap on a feature brief is unchanged, so a feature can now hold
  about 5.4k characters of its own text (about 7.2k before) before it is refused for size.
- The planning JSON Schema now requires `revision` on roadmap milestones, `task_details` and
  `feature_details` rows. This tightens the schema to match the output since 0.6.0; the
  exporter is unchanged and the marker stays `etat-major/planning@1`.

### Fixed

- `record propose` and `milestone propose` read the record once, so the revision check
  and the patch rest on the same text.
- `record propose` refuses a repeated `depends_on` ID and a repeated acceptance entry
  (exit 2). Existing records that repeat an entry stay valid.
- `record propose` refuses to replace an `acceptance` or `depends_on` list that the export
  does not show in full: more than 20 entries, a dependency ID the export leaves out, or
  an acceptance entry the export cuts, redacts or escapes. `milestone propose` does the
  same for `checkpoints`. Such a proposal used to drop or shorten entries nobody chose to
  change. Edit these lists in Git.
- `record propose`, `milestone propose` and `research roadmap-preview` write accented text
  as readable Unicode instead of `\xE9` escapes. Characters that may not show as
  themselves (no-break spaces, combining marks, variation selectors, blank fillers,
  right-to-left letters) keep their escapes, and the stored values are unchanged. No text
  that was accepted before is refused.

## [0.6.1] - 2026-12-14

### Fixed

- `record propose` and `milestone propose` refuse a non-string `kind` or dependency as a
  usage error (exit 2) instead of failing with a traceback and exit 1, keep a column-zero
  comment that follows a replaced block, refuse file names outside `[A-Za-z0-9._-]`
  before building a patch header, and no longer let one malformed sibling task block a
  task proposal. (#89)

## [0.6.0] - 2026-12-13

### Added

- `milestone propose` turns a bounded `etat-major/milestone-proposal@1` file into a
  Git patch for one existing milestone (horizon, outcome, target date, checkpoints).
  It writes nothing and refuses a stale `base` with exit 1.
- `record propose` does the same for one task or feature: a task's acceptance items,
  dependencies (its blockers) and a stored status of draft, ready or blocked, and a
  feature's acceptance items. It refuses a done task and an accepted feature, never sets
  `done` or acceptance fields, and patches only the changed keys so other lines and
  comments stay as written.
- Task details in the Planning export carry `revision` and `depends_on`, and feature details carry `revision`; `revision` is sent back as `base`.
- Planning export milestones carry `revision`, a digest clients send back as `base`.
  Clients that gate on exporter versions must accept 0.6.x.
- Milestones carry optional `checkpoints`: a step and the kind of proof that would close it
  (commit, pr, check, release or acceptance), never a status. Records, `research
  roadmap-preview` and the Planning export (`roadmap.milestones[].checkpoints`, always
  `unverified`) accept them. The `planning` schema requires the key. (#77, #79)
- Research sources may have kind `ux`. The Discover export carries each finding's `kind`
  (required, or null) and the Discover page shows a "UI and UX findings" group. (#76, #79)

### Changed

- The project research brief asks for two or three approaches, at most five clarifying
  questions kept out of the importable findings, a prioritization rationale, and a UI, UX
  and workflow checklist with optional milestone checkpoints. (#76, #77, #82)

### Documentation

- Record the brainstorming and roadmap north star and the practices adopted from existing
  planning tools. (#80, #81, #83, #84)

## [0.5.1] - 2026-12-07

### Fixed

- Research briefs check long credential labels promptly, refuse private paths
  and remotes, and omit ambiguous features and decisions scoped to other projects. (#67)
- Browser and CLI briefs omit ambiguous feature IDs consistently and use the same
  project inventory. (#67)
- Roadmap preview rejects ambiguous research findings and milestones, and checks
  the project collections and record directories against their entry limits. (#67)

### Documentation

- Use Paseo as the session host for the NetLens rollout, with pinned exporter and
  rollback steps. (#66, #67)

## [0.5.0] - 2026-12-06

### Added

- Discover and the CLI can prepare a project-wide competitor research brief with
  prompts for feature proposals and a draft Now, Next, and Later roadmap. (#64)
- `research roadmap-preview` validates pasted proposals and prints a patch for
  review. It creates proposed feature and milestone files in the patch and leaves
  the workspace untouched. (#64)

## [0.4.0] - 2026-12-06

### Added

- The Discover page shows a research brief per feature of the served project, the import
  command and a review checklist for unreviewed research. Planning links to
  Discover when there are features to brief, even before research is imported.
  The page stays read-only. (#60)

### Fixed

- The `research brief` redaction check no longer takes quadratic time on long runs of text. (#60)

### Documentation

- Document the 50,000-entry cap and record synthetic Understand load and export
  measurements near the recorded input limits. (#62)

### Maintenance

- Configure Renovate and update the GitHub Actions pins to v7. (#2, #57)

## [0.3.0] - 2026-12-06

### Added

- The optional Planning roadmap section exports milestone horizons, linked tasks and features,
  blocked dependencies, and authored acceptance checklists. (#54)

### Changed

- Redaction now covers `~user/` paths, `user@host/path` remotes, paths after an underscore and
  well-known token prefixes (best effort, not secret scanning). An absolute or home path is
  redacted through its closing quote or the end of its line, so some prose after it is lost. (#55)

## [0.2.0] - 2026-11-27

### Added

- `etat-major --version` prints the version on one line. (#39)
- Establish the SemVer policy and tag-triggered GitHub release workflow. (#50, #53)
- `export planning --json` prints the Planning payload without the web extra. It is the same
  document that `serve` returns at `/project.json`. (#41)
- The Planning payload, `/project.json` included, carries `"schema": "etat-major/planning@1"`,
  described by a closed JSON Schema. (#42)
- `export discover --json` prints research and decisions as `etat-major/discover@1`, with its
  JSON Schema. (#43)
- `export understand --json` prints components, artifact coverage and a symbol summary as
  `etat-major/understand@1`, with its JSON Schema. File paths are included only with
  `--include-files`, and a document over 4 MiB is refused. Some answers in its contract are
  still provisional. (#44, #47)

### Changed

- `CLAUDE.md` and `README.md` are host-neutral: they speak of a session host, with Codeman as
  the legacy one. No other file changed. (#40)
- Planning, Discover and Understand pages and payloads follow one line-break rule: prose keeps
  real line feeds, other free text is one line, and other control and formatting characters stay
  visible as `\uXXXX`. Research briefs write each value on one line. (#49)
  This changes the content of string values: before it, line breaks arrived as the literal text
  `\u000a`. The schema markers stay `@1` because all three first ship in this release, so no
  release produced the old form. Anything built against an earlier commit of `main` sees the
  difference. After 0.2.0, such a change to how a value is encoded needs a new marker.

### Fixed

- Overlapping or touching location matches are redacted once, as a single
  `[redacted location]`. (#46)
- Multi-line text no longer shows escaped line breaks in view and export payloads. (#49)

### Security

- Git subprocesses take a scrubbed environment and settings that switch off programs named by a
  repository's configuration under fixed keys, such as fsmonitor, hooks and signature verifiers.
  Drivers whose names a repository chooses cannot be disabled this way; each runner follows a
  further rule documented in `git_hardening.py`. (#45)

## [0.1.0] - never tagged

The version set by the first project scaffold. It was never tagged or released; this entry is
the baseline, covering what had been merged up to #38.

- Command line over local and recorded data: `trace`, `decisions list`, `index`,
  `research brief` and `research import`, `gradle deps` and `gradle drift`, `components`,
  `floorplan`, `progress`, `workspace validate` and `serve`.
- Versioned JSON output (`--format json`) with JSON Schemas.
- Recorded Floorplan and Trail readers, and wrappers that run their deterministic steps in a
  disposable copy.
- Read-only Planning, Fleet, Understand and Discover web views on loopback,
  with recorded Meute and manual review evidence and snapshot refresh. (#16, #19, #23, #35)
- Reviewed component ownership, real-data smoke checks and measurement tooling.
  (#15, #24, #27)
- A GitHub evidence capture script, not verified against a real run.

## Versioning policy

Versions are `MAJOR.MINOR.PATCH` and tags are `vMAJOR.MINOR.PATCH`, with no pre-release or
build suffix. The package version is `__version__` in `src/etat_major/__init__.py`.

The versioned interface is:

- the command line: command names, flags and the meaning of exit codes;
- the JSON documents that carry a `schema` marker `etat-major/<name>@N`, both the
  `--format json` envelopes and the `export` payloads, with their JSON Schemas.

Web page markup, human-readable text output and Python modules are not part of it.

A change is **breaking** when it removes or renames a command or flag, makes a flag required,
changes what a flag or exit code means, or removes, renames, retypes or redefines a key of a
JSON document. Changing how a string value is encoded redefines its key. A breaking change to a
JSON document also takes a new marker (`@2` after `@1`). A new key that comes with its schema
update may keep the marker. These rules compare a release with the one before it; commits
between releases carry no compatibility promise.

While the major version is 0, breaking changes and new features raise the minor version and
releases with fixes only raise the patch version. A breaking change is named as such in its
changelog entry. From 1.0.0, breaking changes raise the major version, compatible additions the
minor version and fixes the patch version.

Clients must gate on `schema` and reject a value they do not know. The package version does not
say which payload shape a document has, and the payload's own `version` field is not the package
version. The schemas are closed, so a client that validates strictly needs the schema from the
release that produced the document.
