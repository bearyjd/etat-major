# CLI JSON contract

Select `--format json` on any command in the table. The default is text.
JSON mode writes one UTF-8 document to stdout and leaves stderr empty for
command results and errors. Help uses the regular CLI help format.

| Command | Schema | `data` on a completed read |
| --- | --- | --- |
| `trace feature:<project>/<id>` | [`etat-major/trace@1`](schemas/trace.schema.json) | Feature summary, research and findings, linked and related decisions with citations, architecture states, acceptance items, and task and milestone references |
| `trace CODE_REF` | [`etat-major/trace@1`](schemas/trace.schema.json) | For `component:<project>/<id>`, `fp:f:<path>` or `trail:<path>#<symbol>`: the [features that link the code](#trace-on-a-code-reference), with their decisions and research |
| `trace research:<id>`, `trace decision:<id>` | [`etat-major/trace@1`](schemas/trace.schema.json) | [What the record led to](#trace-on-a-research-or-decision-record): research, decisions, and features with their outcome, architecture links and tasks |
| `decisions list` | [`etat-major/decisions-list@1`](schemas/decisions-list.schema.json) | `decisions` sorted by ID, including proposed, approved, rejected, postponed, and superseded decisions |
| `index` | [`etat-major/index@1`](schemas/index.schema.json) | [RepoIndex](repo-index.md) version 1 snapshot |
| `progress` | [`etat-major/progress@1`](schemas/progress.schema.json) | [ProgressEvidence](progress-evidence.md) report and optional evaluation date |
| `milestone closeout <id> --project P --workspace D` | [`etat-major/milestone-closeout@1`](schemas/milestone-closeout.schema.json) | [Closeout comparison](milestone-closeout.md): approved wording beside the wording now, delivery from recorded evidence, and starting `proposals`. With `--wording` it prints a patch, and `--format json` is refused |
| `gradle deps --root DIR` | [`etat-major/gradle-deps@1`](schemas/gradle-deps.schema.json) | [Gradle modules and declarations](gradle-adapter.md) |
| `gradle drift --root DIR --graph FILE` | [`etat-major/gradle-drift@1`](schemas/gradle-drift.schema.json) | [Dependency and module comparisons](gradle-adapter.md) with evidence counts |
| `components validate --workspace DIR` | [`etat-major/components-validate@1`](schemas/components-validate.schema.json) | Empty object. Component model validation results appear in `issues`. |
| `components map --workspace DIR --project P --path FILE` | [`etat-major/components-map@1`](schemas/components-map.schema.json) | The project, queried path, owning component ID or null, ancestor IDs nearest first, and tied IDs sorted by ID |
| `components coverage --workspace DIR --project P --graph FILE` | [`etat-major/components-coverage@1`](schemas/components-coverage.schema.json) | The project, sorted owned and unowned Floorplan file paths, and percentage owned |
| `components seed --root DIR --project P --out FILE` | [`etat-major/components-seed@1`](schemas/components-seed.schema.json) | The project, the created file's basename, and the proposed component IDs in file order. Use `--proposal-for FILE` in place of `--out FILE` to propose additions to an existing model. |
| `workspace validate --workspace D` | [`etat-major/workspace-validate@1`](schemas/workspace-validate.schema.json) | Empty object. Validation results appear in `issues`. |

The propose and preview commands (`research import --preview`, `research import --requests`, `research requests propose`, `research roadmap-preview`, `research review propose`, `decision propose`, `advice decide`, `milestone propose`, `record propose`, `plan propose`) print a patch and are not in this table. `task context` prints [Markdown](#task-context-markdown). `advice prompt` prints a prompt or its own JSON and `advice check` prints `ok` ([advice](advice.md)). See [research and decision proposals](research-decision-proposals.md) and [plan import](plan-import.md).

Each schema uses JSON Schema Draft 2020-12 and can be validated locally.

```json
{
  "data": {},
  "issues": [],
  "ok": true,
  "schema": "etat-major/workspace-validate@1"
}
```

## Exit codes and issues

| Exit | `ok` | `data` | Meaning |
| --- | --- | --- | --- |
| 0 | `true` | Object | Successful read. Warnings and unsourced findings can coexist with success. |
| 1 | `false` | Object | The command returns available data alongside workspace validation errors or missing, stale, or planned-gap trace items. |
| 2 | `false` | `null` | The command could not produce data. Examples include bad arguments, unknown features, and unreadable or invalid required inputs. |

An issue has `path`, `field`, `message`, and `severity` (`error` or
`warning`). The path is workspace-relative, an external input's basename, a
record reference for a cross-record problem, or the command name for an
argument error. Clients should use the exit code and structured fields for
control flow. The message is for display.

`workspace validate` reports every detected error and warning for research,
decisions, features, tasks, milestones, and visions. The workspace walker
applies its directory and file limits. The other workspace commands retain
the first 200 workspace errors and put the remaining count in
`data.omitted_issues`. Trace adds architecture diagnostics for the selected
feature. Progress findings, such as disconnected commits, are available
inside the report.
Gradle includes usable partial results alongside build-file diagnostics.
Candidate drift produces exit 1 and a summary issue, with individual
differences in `data`.

Component validation reports errors with exit 1. Map and coverage can return
data with diagnostics for other workspace component files. An unavailable
selected model, invalid graph, or unavailable seed destination returns exit 2.
Trace returns exit 2 for an invalid `--components` input, including an invalid
model in a supplied component directory. A single file scopes this validation
to that model. Ownership ties are warnings and count as unowned paths. Coverage uses distinct
recorded paths and is 0 percent when the Floorplan file list is empty.

## `trace` on a code reference

`data` has `code`, `result`, `features` and `omitted_issues` in place of the
feature shape. Tell the `trace` shapes apart by the `feature`, `code` or
`subject` key. An error has `data: null` for all of them.

| Key | Meaning |
| --- | --- |
| `code.ref` | The reference asked about |
| `code.state` | `existing` or `missing` in the matching input (`--components`, `--graph` or `--trail`), or `unverified` without that input |
| `code.component_matches` | `checked`, or `unverified` when derived matches may be incomplete: a component's project has no model; no supplied component owns or ties for a file or symbol's path; a feature links a component of a project with no supplied model (file or symbol query); or a model cannot express a path |
| `code.owners` | For a file or symbol, the components that own its path, at most one per supplied project. Empty for a component |
| `code.ties` | Paths that several components claim equally, each with `path` and `components`. A tied path is never matched |
| `result` | `referenced`, or `unreferenced` when no feature references the code. `features` is then empty |
| `features[]` | `ref`, `title`, `status`, `provenance`, `matches`, `decisions` and `research`, sorted by project and ID |
| `features[].matches[]` | The architecture link (`ref`, `relation`, `state`, `provenance`) plus `match` and `via` |

`match` is `direct` when the link is the reference itself, with `via: null`.
It is `same_file`, also with `via: null`, when a file or symbol was asked about
and the link names the same path but not that reference: the file of the symbol,
a symbol in the file, or another symbol in the same file. This needs no optional
input. Read `ref` to see what the feature links.
It is `derived` when only the component model connects them, and `via` names
the component. `provenance` describes the link, not the match. `decisions` and
`research` have the same rows as a feature trace, so a decision with
`relation: related` cites the same research without being linked to the feature.

Exit 1 covers code that is `missing`, a match that is `stale` or `gap`, a missing
decision or research record, and workspace validation errors. Other architecture
links of a matched feature do not count. An `unreferenced` result alone exits 0.
Reference kinds that `trace` does not accept, including `fp:n:`, exit 2.

## `trace` on a research or decision record

`data` has `subject`, `research`, `decisions`, `features` and `omitted_issues`
in place of the feature shape, which is unchanged. The `subject` key identifies
this shape. An error has `data: null`.

| Key | Meaning |
| --- | --- |
| `subject` | The reference asked about |
| `research[]` | The same rows as a feature trace, with `unreviewed` and `unsourced` kept. For `research:<id>`, that record. For `decision:<id>`, each record it cites, with `status: missing` when one does not exist |
| `decisions[]` | For `research:<id>`, every decision citing it, whatever its status, with `relation: cites`. For `decision:<id>`, that decision, with `relation: subject`. The other keys match a feature trace |
| `features[]` | `ref`, `found`, `status`, `provenance`, `title`, `reached_by`, `outcome`, `architecture` and `tasks` |
| `features[].reached_by[]` | Each link that brings the feature in: the decision, or the research the feature cites itself, as `ref` with its `status`. `listed_by` is `both`, `feature` or `decision`, the record that holds the link |
| `features[].outcome` | The feature's stated outcome as `text`, always with `state: unverified`, or `null` when none is stated |
| `features[].architecture[]`, `features[].tasks[]` | The same rows as `architecture` and `links` in a feature trace. Tasks are always `unverified` |

The command reads recorded intent, so it never says that an outcome was met,
even for a feature that a person has accepted. A feature that only a decision
lists and that does not exist has `found: false` and `status: missing`.

A link between a feature and a listed decision that only one side records gives
a warning, as does an approved decision that cites unreviewed research or an
unsourced finding. Exit 1 covers a missing record, a `stale` or `gap`
architecture link of any listed feature, and workspace validation errors. A
record that led to nothing exits 0. An unknown ID, a malformed reference and a
finding reference such as `research:0007#f1` exit 2.

## `export planning --json`

`etat-major export planning --json --workspace DIR --project P` prints the
Planning payload to stdout. It accepts the same input flags as `serve`
(except `--port`) and needs no web extra: it does not import fastapi,
starlette or uvicorn. `--json` is required and is the only supported format.

The document is the bare payload, not the `data`/`issues` envelope above. It
carries the top-level marker `"schema": "etat-major/planning@1"`, described by
[`planning.schema.json`](schemas/planning.schema.json) (JSON Schema Draft
2020-12). The marker is an additive change: `version` stays `1` and every
existing key is unchanged, so clients that ignore unknown keys are unaffected.
It is the same object that `serve` returns at `/project.json`, produced by one
shared function, so the two cannot drift. Task `state` is the derived board
column (`draft`, `ready`, `in-progress`, `review`, `done`, `blocked`), not the
stored status.

The schema is strict (`additionalProperties: false`), so any new key needs a
schema update or an `@2` marker. A client must treat `schema` as the
compatibility gate and reject values it does not know.
Top-level keys include `schema`, `project`, `features`, `components`, `tasks`,
`sources`, `issues` and `version`. The `meute`, `manual_review` and
`execution_links` keys, and [`acceptance_tests`](acceptance-tests.md) for `--junit`,
appear only when those inputs are supplied. The optional
[`roadmap`](planning-roadmap.md) section exposes milestone horizons, membership,
task blockers and authored acceptance items. Keys are
sorted, output is indented two spaces and ends with one newline, so the same
inputs produce identical bytes.

A bad workspace or project prints a file-and-field message on stderr, leaves
stdout empty and exits 2, with no traceback; the message names
`export planning`. A missing `--json` is an argument error and also exits 2.
A bad recorded input, such as an unreadable `--graph`, can still exit 0: the
problem is listed in the payload's `issues` instead. Check `issues` before
trusting the data.

## `export snapshot` (HTML)

`etat-major export snapshot --workspace DIR --project P --milestone ID` prints one
self-contained HTML file to share with someone who does not use État-major. Repeat
`--milestone` for more milestones (at most 100). It is the only export that is not
JSON, so it takes no `--json` flag and carries no `schema` marker. The markup is for
reading and may change.

| Shown for each chosen milestone | Never in the file |
| --- | --- |
| ID, title, horizon, outcome and target date | Other milestones, features, tasks and projects, and any count of them |
| Checkpoint titles, the kind of proof each needs, and `proven` or `unverified` | Research, decisions, and names of reviewers, owners and people who accepted work |
| ID, title and state of the features that list the milestone | Record bodies, feature problems and outcomes, acceptance items, architecture links, vision |
| ID, title and state of the tasks that name the milestone | Proof references, session links, blockers and dependency IDs |

There is no option that adds the right-hand column. Text the chosen records hold is
shown as written, apart from the redaction below, so read the file before you send it:
a title can itself say something private. A state can also depend on a record that is
not shown. For example, a feature reads `rejected` because of its Decision.

**States** are those of `export planning` for the same inputs. `--repo`, `--prs` and
`--releases` supply evidence. Without them, states that need a commit, pull request,
check or release read `unverified`. There are no percentages or totals.

**Source.** The page shows the export date, the workspace's `HEAD` commit with its
date, and whether the workspace records had uncommitted changes. All dates are UTC. The
repository is the nearest one at or above `--workspace`, which can differ from `--repo`.

- `yes`: a file in the record folders (`research`, `decisions`, `features`, `tasks`,
  `milestones`, `visions`, `components`, `diagrams`) was edited, added, deleted or staged.
  An added file counts even if Git ignores it. Changes elsewhere in the repository do not.
- `unverified`: the workspace is not in a readable Git repository, `HEAD` holds none of
  its records, it changed during the export, or a file could not be compared.

File contents are compared without running Git's filters, so a file that a Git filter
rewrites can read `yes`. A change of file mode alone is not detected.

**Output.** The page goes to stdout as ASCII, with character references for other characters. `--out FILE` creates that one new file
instead. It refuses an existing file and any symlink in the path. Each milestone shows at
most 20 features and 20 tasks and counts the rest. A file over 256 KiB is refused. Text is
escaped and redacted as in the other exports.

**Exit codes.** 0 on success. 2 for a bad argument, an unknown or invalid milestone, an
unreadable input, a refused output or a file over the limit, with a message on stderr and
nothing on stdout. When project records, research or decisions have problems, the export
still exits 0, and both the page and stderr say that it may be incomplete. Run
`workspace validate` first.

## `task context` (Markdown)

`etat-major task context task:<project>/<id> --workspace DIR` prints one Markdown text that a
person can copy into a new session. It takes no `--format` or `--json` flag and carries no
`schema` marker. The wording is for reading and may change. Nothing is sent, started, queued
or recorded. The Planning page shows the same text for each task. No JSON export holds it.

| Section | What it holds |
| --- | --- |
| Goal | Task title and notes (the record's body), milestone title and outcome, and title, problem and outcome of the features that list the task |
| Acceptance items | Items of the task and of those features, each `unverified`, with the state of [recorded tests](acceptance-tests.md) when `--junit` names them, and the task's checkpoint, or a statement that it is not recorded or does not resolve |
| Linked decisions | Decisions linked to those features, whatever their status: question, choice, alternatives with the reason against each, rationale, and the research each one cites |
| Cited research | Findings that the features or decisions cite, with review status, provenance, `unsourced`, evidence class, source URL and date |
| Constraints | Decided Decisions, blocked mark, dependencies, target date, code targets and architecture links. No record type holds general constraints, and the pack says so |
| Evidence so far | Stored and derived state, evidence references per rung, dated human acceptance, and which inputs were read |
| Open questions | Research questions, unresolved points of the cited research with its review status and provenance, and proposed or postponed Decisions |

**Where text comes from.** Each statement names its record. Text copied from a record is only
on lines that start with `>`, so it cannot read as a line État-major wrote. `&`, `<` and `>` in
it are written as HTML entities, as in the research briefs, and control and formatting
characters as visible `\uXXXX`. A part that is not recorded, does not load or was not supplied
is stated and never filled in. Names of owners, reviewers and people who accepted work are not
added. Features of other projects are counted, not named.

**Evidence.** `--repo`, `--prs`, `--releases`, `--junit` and `--junit-revision` work as in
`progress`, and each is optional. Without them the matching evidence reads `unverified`. States
are those of `export planning` for the same inputs, unless one rests on a
repeated ID (below). Generated reports (Meute, manual review) are not in the pack, which says
so. Code targets and architecture links are not checked.

**Repeated IDs.** When several records share the ID of a dependency, a milestone or cited
research, the pack says so and takes no text, date or state from any of them. Features and
decisions that share an ID are all shown when they are linked, with a warning. So are findings
that share an ID in one research record. A derived state that rests on a repeated task,
feature or decision ID is not given.

**Redaction.** Free text gets the redaction of the other exports and then the check of the
research briefs, which also covers host names, e-mail and IP addresses, credential labels and
long tokens. A brief is refused at the first match. A pack replaces the match, and what follows
it on the line when that may be private, with `[redacted]`. A credential word such as
`password`, `token` or `api key` that is part of a match, or that is followed by `:`, `=` or
`is`, can have its value on a later line. Everything from there on becomes
`[redacted to the end of this text]`. When a match cannot be cut out, the whole field is
withheld and the pack says so. Plain file names such as `cli.py` and lowercase names joined by
`-`, `_` or `/` stay readable, except a name of 32 characters or more that holds a credential
word or a word of 30 letters or more. Source URLs appear without credentials, query and fragment. This is best effort, so read
the text before you paste it.

**Limits.** A pack has at most 16,384 characters, 1,000 characters per field and 60 entries per
section. When space runs out, every section keeps its first entries. A cut field, a cut section
and the top of the pack each say so. The same inputs give identical bytes. There is no time in
the text.

**Output and exit codes.** The text goes to stdout. `--out FILE` creates one new file instead,
and refuses an existing file or a symlink. Exit 0 on success, also when some records have
problems: the pack and stderr then say that parts may be missing. Exit 2, with a message and
nothing on stdout, for an unknown task, a malformed reference, an ID that two task records
share, an unreadable input or a refused output.

## `export discover --json`

`etat-major export discover --json --workspace DIR --project P` prints the
Discover view (research and decisions) to stdout. It needs no web extra and
`--json` is required. Errors name `export discover`.

Only `--workspace`, its Git history (see [`review_changes`](#review_changes)) and `--project` affect the output. The parser accepts the
other `export planning` input flags (`--graph`, `--trail`, `--repo`, `--prs`,
`--releases`, `--meute` and so on), but they are loaded and ignored for
Discover, and problems with them are not reported because the payload has no
`issues` list. `issue_count` counts only research and decision records that
failed to load; run `workspace validate` for the details. As in the `/discover`
page of the web app, the project must have planning records (features, tasks,
milestones or components); a project with only research and decisions exits 2
with `no records for the configured project`.

The document is a bare payload with the top-level marker
`"schema": "etat-major/discover@1"` and `"version": 1`, described by the closed
[`discover.schema.json`](schemas/discover.schema.json) (Draft 2020-12). It is
built by `discover_view.discover_payload` from the view dataclasses, so keys
mirror them: `research`, `decisions`, `omitted_research`, `omitted_decisions`,
`issue_count` and `query` (always empty in an export). Dates (`source_date`,
`decided_on`) are ISO 8601 strings or `null`. Each finding's `kind` is its source's kind (`reddit`, `github-issue`, `docs`, `article`, `store-review`, `ux` or `other`), or `null` when the finding has no dated source or its source has no kind. A finding's optional `capability` is shown on the Discover page only and is not in this export. Decision `alternatives` are
`[option, why_not]` pairs.

Imported [feature requests](research-decision-proposals.md) add two optional keys, absent when a
workspace has none. A finding that is a request has `request` with `origin`, `requested_on` and
`same_as` (each may be `null`); its `source_date`, when sourced, is its own request date. The
document has `requests_by_feature`: one entry per feature that lists a request, ordered by project
and feature ID, with `feature`, `title`, `context_count`, `requests` (at most 50, in record order)
and `omitted_requests`. `context_count` is context only: it is never a priority or a score, and
nothing is ordered by it. Each request has `ref`, `text`, `source`, `origin`, `requested_on`,
`unsourced`, `same_as`, `status` and `provenance`.

Text is already sanitized for display (see the
line-break rule under [Stability and input
handling](#stability-and-input-handling)); Discover also redacts what would read
as a location once line breaks and controls are escaped. Output is
sorted, indented two spaces and ends with one newline. As with planning, a
new key needs a schema update or an `@2` marker; clients must gate on `schema`.

## `review_changes`

An optional key on `research` and `decisions` rows of `export discover` and on `features` and
`tasks` rows of `export planning`. It is present only when a person recorded a review: research
with `status: reviewed`, an `approved`, `rejected` or `postponed` Decision, or a feature or task
with `accepted_by`. Both schemas define it, and all its keys are always present.

| Key | Meaning |
| --- | --- |
| `state` | `changed`, `unchanged` or `unverified`, compared with the commit that recorded the review |
| `reason` | `null` unless `unverified`: `no-repository`, `not-committed`, `incomplete-history` (a shallow clone, even one that holds the review), `unreadable`, `ambiguous` (several files or commits match, as when a rename is split over two commits) or `limit` |
| `commit` | The full ID of that commit, or `null` when `unverified` |
| `uncommitted` | The file's text differs from `HEAD` |
| `diff` | At most 40 lines without context, with best-effort redaction (see below). Each starts with `@@`, `-` or `+` |
| `omitted_lines` | Diff lines left out. With an empty `diff`, the change was too large to show |

Show `unverified` as unknown, never as unchanged. `diff` is untrusted record text: escape it.
Its redaction covers links, paths and some well-known token formats. It is not secret scanning:
other secrets, such as passwords, API keys, bearer tokens and private keys, and email addresses
and host names pass through, so check an export before you share it.
The commands read the nearest Git repository at or above `--workspace`, so output also depends
on its history, and on a time limit when that history is slow to read. A problem there never
changes the exit code. [Planning](../PLANNING.md#changes-since-review) explains how the commit is
found and what the comparison cannot see.

## `export understand --json`

`etat-major export understand --json --workspace DIR --project P` prints the
Understand view: the reviewed components, artifact status and coverage limits,
a symbol summary and the issues found while reading. It needs no web extra and
runs no Git or other tool. The only other flags are `--components`, `--graph`,
`--trail`, `--source-revision`, `--floorplan-revision`, `--trail-revision` and
`--include-files` (file paths, off by default). Evidence flags such as `--repo`
or `--prs` are argument errors.

The document is a bare payload with the top-level marker
`"schema": "etat-major/understand@1"` and `"version": 1`, described by the closed
[`understand.schema.json`](schemas/understand.schema.json) (Draft 2020-12). The
[Understand export contract](understand-export.md) defines every field, the
redactions and what is not redacted, the size caps and the answers that are
still provisional. Output is sorted, indented two spaces and ends with one
newline, with no generation time, so the same inputs produce identical bytes.

A missing or invalid recording can still exit 0, listed in `issues`; check
`issues` and `coverage` before trusting the data. Errors exit 2 with a message
naming `export understand` and empty stdout: a bad project or revision, no
records for the project, neither a component model nor a recording, or a
document over 4 MiB.

## Stability and input handling

Object keys are sorted. Arrays follow the command's stable order, including
authored order where it carries meaning. The same inputs produce identical
bytes, including the final newline. `index` exports the caller-provided
`--indexed-at` timestamp when supplied. Its coverage includes
`unknown_node_kinds` and `unknown_link_kinds` from the Floorplan layer.
`progress --as-of YYYY-MM-DD`
evaluates overdue milestones against that date and echoes it in
`data.as_of`. Without that flag, JSON uses `as_of: null` and an empty
`stale_milestones` array. The text progress report defaults to the current
UTC date.

JSON encodes untrusted text as values and escapes control and Unicode
formatting characters.

The Planning, Discover and Understand payloads follow one rule for line breaks.
Prose (feature `outcome`, component `summary`, finding `text`, decision
`chosen`, `rationale` and each `why_not`) keeps real line feeds, with CRLF and
CR written as LF, including the final one that a YAML block scalar carries.
Every other free-text string is a single line: each run of spacing that holds a
tab, CR or LF becomes one space and the ends are trimmed. In both kinds, every
other control, bidirectional and formatting character, U+0085 and U+2028 among
them, arrives as visible `\uXXXX` text, and so does a tab in prose. Paths
(component `paths`, issue `path` and Understand file lists) are the exception:
they are never flattened or trimmed, only escaped. A component path that is not
usable, or an issue path that is not a usable path or ref, becomes
`[redacted location]`. The Understand file lists leave an unusable path out; it
is counted in `unmatchable_paths`.

Workspace prose and diagnostics redact filesystem
locations, remote URLs and some well-known token prefixes, on a best-effort
basis; an absolute or home path takes the rest of its line or quotation with
it. The [Understand export contract](understand-export.md#excluded) lists what
is and is not redacted. Research citations remain URLs in their
dedicated source fields, and index route paths remain HTTP paths. Treat
decoded strings as untrusted when displaying them.
