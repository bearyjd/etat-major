# Understand export contract

**Status: implemented, with provisional answers.** It specifies
`etat-major export understand --json`, the Understand counterpart of
[`export planning --json`](cli-json.md#export-planning---json). The command
follows the answers marked "recommended" in [Open questions](#open-questions)
and the [implementation choices](#implementation-choices). Both stay proposals
until the maintainer decides; neither is a recorded decision.

Sources read to write this contract: `understand.py` (the `Understand` lookup
and `build`), `understand_html.py` (the `/understand` route), `components.py`
(`Component`, `Summary`), `trail.py` (`Symbol`, `SymbolIndex`,
`SymbolCoverage`) and the [Understand MVP](../UNDERSTAND-MVP.md).

## Purpose and shape

A machine-readable, read-only snapshot of how one project works: its reviewed
components, what the recorded artifacts cover, a symbol summary and the
issues found while reading. It exports what the Understand page shows, minus
anything that exists only for browser navigation.

- Marker: `"schema": "etat-major/understand@1"`, plus `"version": 1`.
- The document is the bare payload, not the `data`/`issues` envelope, like
  `export planning`.
- Flags: `--json` (required, only format), `--workspace DIR`, `--project P`,
  `--components`, `--graph`, `--trail`, `--source-revision`,
  `--floorplan-revision`, `--trail-revision`, and `--include-files`. The
  command does not accept `--repo`, `--prs`, `--releases`, `--meute`,
  `--manual-review`, `--execution-links`, `--codeman-origin` or
  `--immutable-source`: the export uses none of that evidence, and `--repo`
  would run Git. No web extra is needed.
- Deterministic: sorted keys, two-space indent, one trailing newline, same
  inputs give identical bytes.
- Built by one shared function, so a future JSON route cannot drift from the
  CLI. It uses a narrower loader than `load_planning_view`, calling
  `_load_component_model` and `_load_indexes` directly, then `understand.build`
  over the result. It reads no new input and loads no Git, PR, release, Meute
  or manual-review evidence. Because it skips `load_planning_view`, it must
  repeat that function's safeguards: `project` is validated with the same
  project identifier rule as `load_planning_view` (pattern and length limit)
  before use, since it is echoed into every qualified `project/id`; and when
  the component model is absent and nothing else belongs to the project, it
  fails with the same "no records for the configured project" error rather
  than exporting an empty document. Every issue passes `public_issue` (see
  item 7 of [Excluded](#excluded)).
- The CLI makes no network or `gh` call, runs no tool and runs no Git. Errors exit 2 with a
  file-and-field message on stderr naming `export understand`, empty stdout.
- A JSON Schema ([`schemas/understand.schema.json`](schemas/understand.schema.json),
  Draft 2020-12, `additionalProperties: false`) describes the payload. A client
  must reject a `schema` value it does not know.

## Exported fields

| Key | Content |
| --- | --- |
| `schema`, `version`, `project` | Marker, `1`, project ID |
| `artifacts` | Exactly two rows, `Floorplan` then `Trail`: `label`, `status` (`present`, `missing`, `invalid`), `freshness` (`fresh`, `stale`, `unknown`), `revision` (full commit SHA or null), `digest` (hex SHA-256 of the recorded bytes or null). See the note below on what `freshness` means |
| `coverage` | Limits, see [Coverage limits](#coverage-limits) |
| `components` | Array sorted by `id`, see [Components](#components) |
| `files` | Optional. Sorted workspace-relative paths per owner, see [Files](#files) |
| `symbols` | Summary only, see [Symbol summary](#symbol-summary) |
| `issues` | Sorted `path`, `field`, `message`, `severity`, `blocking` rows. Sanitized exactly as `public_issue` does (item 7 of [Excluded](#excluded)). `blocking` is the real `Issue.blocking` boolean, exported as a plain bool |

`revision` and `freshness` come from caller-supplied flags
(`--source-revision`, `--floorplan-revision`, `--trail-revision`). `fresh`
means only that the Floorplan or Trail revision string equals the source
revision string; it says nothing about file content. With no recorded bytes
(`digest` null) or a missing revision, `freshness` is `unknown`. The planned
CLI has no equivalent of the web server's `bind_startup_revisions`, which
drops revisions that did not come from the operator's startup recordings, so
the export trusts the flags as given.

Source revision, not a clock: no key holds a generation time, so output is
reproducible.

### Components

One row per `Component` in the reviewed model, sorted by `id`:

| Key | From | Notes |
| --- | --- | --- |
| `id`, `label`, `kind`, `parent`, `owner` | `Component` | `id` and `parent` are qualified `project/id`, as in planning. `parent` and `owner` are null when absent |
| `paths` | `Component.paths` | Workspace-relative globs/prefixes, at most 1000 each |
| `summary` | `Component.summary.text` | Null when absent. Passed through `planning_text` as prose, so it keeps line feeds |
| `summary_provenance` | `Component.summary.provenance` | `human`, `ai-generated`, `inferred`, `verified`; null when no summary |
| `provenance` | `kind` equals the seed proposal kind | `proposed` or `declared`, the same values planning uses. A seeded proposal is not reviewed intent |
| `reviewed` | `Summary.reviewed_by` and `reviewed_on` | Boolean only. Reviewer name and date are not exported (see Q4) |
| `files` | Derived count | Files owned in the recorded inventory |
| `symbols` | Derived count | Trail symbols whose file the component owns |

These key names and meanings match planning's `ComponentRow` and its
`project/id` qualification; where this table differs from planning, it says
so. Conversion: the pydantic `Component` is frozen with tuple fields. Export
builds plain dicts by explicit field mapping, never `model_dump()` of the whole model, so a field added to the model later
is not exported until the schema says so. Tuples become JSON arrays in
declared order. `Summary` flattens into `summary` plus `summary_provenance`.

### Files

Opt-in with `--include-files`, default off. When on, `files` maps each
component `id` (plus the two synthetic groups `[Unowned files]` and
`[Tied ownership]`) to its sorted workspace-relative paths. Paths come from
the union of the recorded Floorplan file list and Trail symbol paths, after
the same path validation the loaders apply. Ties list the competing component
IDs, sorted.

`planning_path` returns the fixed string `[redacted location]` for a path that
fails validation, so distinct bad paths would collapse into one. Rule: such
paths are never listed. They are counted once in `unmatchable_paths` (an
integer in `coverage`), and the redacted string appears in no `files` list.

### Symbol summary

Never one row per symbol. Per component and in total. Counts use the
deduplicated symbol set: `understand.build` keeps the first symbol seen for
each Trail `id` (`setdefault`), so a later duplicate `id` is ignored for counts
and attribution even when its `path` differs. That duplicate's `path` still
joins the file set, so it can appear in `files` and in the owned or unowned
counts. Only the first symbol's path is used to attribute the symbol.

- counts by `kind`, from `Symbol.kind` (unknown kinds reported under
  `unknown_kinds`, a sorted, capped list of sanitized strings, as in `index`)
- counts of recorded edges by `relation` and `confidence`. Only known values
  are keys. Any other value is counted under the fixed key `unknown`, and its
  sanitized, capped names go in a separate sorted list
- `unresolved_relations` counts from `SymbolCoverage`
- `languages` and `module_scopes` from `SymbolCoverage`, sanitized and capped
- `files_without_symbols` as a count (the list only with `--include-files`)

`SymbolCoverage` holds whole-index totals only, so the per-component figures
are derived, not read from it. Attribution: a symbol counts for the component
that owns its file, and an edge counts for the component that owns its source
symbol, never double-counted for the target. Symbols and edges in unowned
files or in files with tied ownership go to buckets matching the `files`
groups `[Unowned files]` and `[Tied ownership]`. An edge whose source symbol
is unresolved counts only in the total, under an `unresolved_source` count.

`Symbol` is a frozen dataclass, so it is never serialized directly. Its `id`
is a Trail node ID and its `provenance` is always `verified`. Individual
symbols are excluded in `@1`; see Q2.

### Coverage limits

Always present, never omitted, so a reader cannot mistake absence for health:

- integer file counts `owned`, `unowned`, `tied` and `total`, where `total` is
  the number of recorded paths (the union described under Files) and
  `owned + unowned + tied = total`. These describe the recorded inventory, not
  the repository. `understand_html` shows "N of M" (owned of total), not a
  percentage, and `percentage_owned` has no counterpart in `src/`, so it is not
  exported: no float, consumers divide themselves
- `unmatchable_paths`: an integer that is a subset of `unowned`, not a peer
  count. `unmatchable` is a subset of `unowned`: a path that fails the
  ownership grammar is counted in `unowned` (the `[Unowned files]` group) and
  also in `unmatchable_paths`. It is not added to `total` again
- per artifact: status and freshness (above), so a stale or missing Trail is
  visible beside the numbers it affects
- `notes`: fixed strings from a constant table pinned by tests, for example
  "Trail's cross-module Kotlin calls were weak on the measured sample"
  (NEXT.md, FLOORPLAN-PROOF.md) and "Trail imports are unresolved for
  Kotlin"
- when both artifacts are missing, `components` is still exported and
  `coverage.inventory` is `unavailable`

## Provenance labels

| Label | Meaning in this export |
| --- | --- |
| `verified` | Recorded by a deterministic tool and not model-written: Trail symbols, Floorplan file lists, and a component summary the model marks `verified` |
| `inferred` | Derived by heuristic: name-matched calls, seeded component proposals, summaries marked `inferred` |
| `ai-generated` | Written by a model. Always paired with `reviewed: false` until a person records review |
| `human` | Authored by a person. Exported as in the component model; clients treat it as reviewed intent |

The export must not upgrade a label. `reviewed: true` requires both
`reviewed_by` and `reviewed_on` in the model. An edge with `inferred`
provenance stays `inferred` even when both endpoints resolve.

## Excluded

Never exported, and the schema forbids them (`additionalProperties: false`):

1. Navigation tokens: the `u-` + 32 hex SHA-256 IDs, and the `lookup` table
   that maps them back. They are per-startup UI handles, not identity. Use
   component `id` and workspace-relative paths.
2. `symbol_pages` and `PAGE` paging, `groups`, and the reverse `owner` map.
3. Absolute paths, the `immutable_source` root, home directories, and Git
   remotes or URLs found in third-party data. The sanitizer redacts
   `scheme://` URLs, `user@host:` and `user@host/path` remotes, absolute,
   `~/` and `~user/` paths, `file:` URLs (an absolute path preceded by an
   underscore only when it starts at a well-known root such as `/home/` or
   `/srv/`) and scp-style `host:path` forms. Because a path may hold spaces,
   redaction of an absolute or home path runs to the matching closing quote,
   backtick or `>` if the path follows an opening one, and otherwise to the
   end of the line, so prose after a path is lost. This applies to anything
   that starts like a path, including an HTTP route. A `/` straight after
   `.`, `)`, `}` or `*`, and text starting `//` or `/*`, do not take the
   rest of the line (the text up to the next space is still redacted), so
   source comments and relative paths keep what follows. Well-known roots
   such as `/home/` or `/srv/` are the exception for `.`, `)`, `}` and `*`.
   Tokens are redacted on a best-effort basis by well-known prefix only
   (`ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_`, `github_pat_`, `sk-ant-`, `sk-`
   strings of 16 or more characters with a digit within about the first 65
   after `sk-`, `glpat-`, `xoxa-`, `xoxb-`, `xoxp-`, `xoxr-`, `xoxs-` and
   `AKIA` followed by 16 or more capitals or digits) and use the same
   placeholder. This is not secret scanning: other secrets pass through. It
   does not detect bare hostnames in human-written prose (a label or summary
   saying "runs on build-box.lan" passes through), bare IP addresses,
   `localhost:port` forms or email addresses, and the export does not claim
   to remove them; see Q11. Overlapping or touching matches become a single
   placeholder. Known gaps: a second scp-style remote joined to the first by
   anything other than whitespace, a quote, `<` or `>` (for example a bare
   comma) can leave its `:path` visible, a dotless `host:name.git` followed
   by a colon is not detected, and a relative path with spaces is not
   detected. Part of a path with spaces can also stay visible when it starts
   `//`, when an apostrophe in it reads as the closing quote, when it
   follows `.`, `)`, `}` or `*` (as in `${HOME}/My Files`), or when quoting
   inside or beside it is irregular. A token written straight after letters
   or digits is missed, as is a short GitHub token followed by `_` and more
   text. A host of one to three numeric parts, with an optional leading `v`
   or trailing `x` (`@v4/`, `@2x/`), is not read as a remote; other version
   strings such as `@1.0.0-rc/` are redacted. A long `sk-` name with such a
   digit is redacted even if it is not a token. Paths are always
   workspace-relative and re-validated with `planning_path`.
4. Source excerpts, file bodies and anything read from the scanned repository
   other than paths and recorded symbol metadata.
5. Raw Floorplan or Trail records, including model-written Floorplan layers,
   blueprints and edge lists. Floorplan is advisory and has no stable contract.
6. No credential or environment value is read by the export; text in
   recordings or the component model is not scanned for secrets beyond the
   token prefixes in item 3.
7. Anything unsanitized. Issue rows follow `public_issue`: `path` goes through
   `_issue_path` (a valid `feature:`, `task:` or `milestone:` ref is kept with
   a 256-character limit, anything else passes `planning_path`), `field`
   defaults to `file` and is cut to 80 characters through `planning_text`, and
   `message` passes `planning_text`. Every string taken from a recorded artifact, object
   keys included, passes `planning_text` (`public_text` with scp remotes,
   then `safe_field` with a 512-character limit and an ellipsis cut) or
   `planning_path` before it is emitted. `safe_field` escapes like `safe` but
   handles line breaks by the [line-break
   rule](cli-json.md#stability-and-input-handling): `summary` keeps line feeds,
   every other `planning_text` string is flattened to one line and trimmed.
   That covers `label`, `kind`, `owner`, issue `field` and `message`,
   `languages`, `module_scopes`, `unknown_kinds` and the relation and
   confidence names. Paths are the exception: issue `path`, component `paths`
   and the `--include-files` lists are never flattened or trimmed. They are
   escaped with `safe` and cut at 256 characters. An issue `path` that is not
   a usable path or ref, or a component path that is not usable, becomes
   `[redacted location]`; the file lists leave such paths out (see
   [Files](#files)). JSON also escapes Unicode formatting characters. Apart
   from those file lists, there is no sanitizing drop rule: sanitizing redacts,
   escapes or cuts a string and never withholds it. The [size
   caps](#size-caps) and the de-duplication of names apply separately.

Treat decoded strings as untrusted when displaying them.

## Size caps

The export is bounded independently of the 64 MiB input caps in
[LIMITS](../LIMITS.md):

| Cap | Value |
| --- | --- |
| Components | 500 (`MAX_COMPONENTS`) |
| Paths per component | 1000 (`MAX_PATHS`). `components.py` also rejects a model whose paths sum above 1000 across the whole model, so 1000 is a model-wide cap too |
| Files with `--include-files` | 20,000 total, then truncated with `files_truncated: true` and an `issues` warning |
| `summary` text | 512 characters, the `planning_text` limit |
| `issues` | 200 rows, the rest as `omitted_issues` (as other workspace commands) |
| Whole document | 4 MiB. Over the cap exits 2 with a message naming `export understand` and the cap, never a silent cut |

Truncation is always declared in the payload. The caps are constants in one
module (the component and path caps stay with the component loader) and are
pinned by tests.

## Stability

`@1` is additive: new optional keys need a schema update; removing or
changing a key needs `@2`. `version` stays `1` within `@1`. Arrays have a
stable order (sorted by `id` or path). No timestamps, so identical inputs give
identical bytes.

## Implementation choices

Shapes the text above leaves open. All are provisional.

- `coverage.inventory` is `available` when at least one artifact is `present`,
  otherwise `unavailable`. `coverage.artifacts` repeats each `label`, `status`
  and `freshness`. Both `notes` are always emitted.
- Component IDs are qualified `project/id` in `files`, `ties` and
  `symbols.by_component`. Every component and both synthetic groups are keys,
  even when empty.
- `ties` is a top-level array of `{path, components}`. It, `files`,
  `files_truncated` and `symbols.files_without_symbols_paths` appear only with
  `--include-files`. The 20,000 cap applies to the paths in `files` together,
  and separately to the files-without-symbols list.
- A path that fails either the ownership grammar or `planning_path` counts as
  unmatchable and unowned, and is in no list.
- A symbol bucket is `{count, kinds, edges}`, with `edges` nested by relation
  then confidence. File nodes count as symbols and zero counts are omitted.
- `languages`, `module_scopes` and the `unknown_*` lists are sorted and
  deduplicated, each string cut at 512 characters. Only the document cap bounds
  their length.
- `issues` includes the project's workspace record diagnostics, as planning
  does. `omitted_issues` is always present. Under the cap the export's own
  warnings are kept first, then errors.
- An artifact flag left out adds a warning for `graph` or `trail`. A configured
  file that is absent already has the loader's error row.
- With no component model and no project records the command exits 2 even if
  artifacts exist ([Purpose](#purpose-and-shape) wins over Q7). With records
  but no model, a recording that is `invalid` counts as existing, so the
  command exits 0.
- A read error from another file is reported under `export understand`, with the
  file name in the message. Argument errors come from the shared CLI parser.

## Open questions

| # | Question | Recommended answer |
| --- | --- | --- |
| Q1 | Envelope or bare payload? | Bare payload with the marker, matching `export planning`. |
| Q2 | Export individual symbols? | No in `@1`; summary counts only. Per-file symbols can arrive as `@2` or a separate `--file` export once a consumer exists. |
| Q3 | Include file lists? | Opt-in `--include-files`, default off, capped. Large and mostly derivable from component `paths`. |
| Q4 | Export reviewer name, review date and `owner`? | Boolean `reviewed` only for the reviewer. `owner` is free text that can hold a person's name (SPEC.md uses `owner: alice`), and planning already exports it, so it is exported for parity with planning, sanitized. The maintainer may instead withhold `owner` in both exports. |
| Q5 | Export `ai-generated` summaries? | Yes, labeled and with `reviewed: false`, so a consumer can filter. Never relabel. |
| Q6 | Include stale artifacts? | Yes, with `freshness: stale` and a warning issue. Omitting would hide that a map exists. |
| Q7 | Exit code when an artifact is missing? | 0 with an `issues` row and `coverage` showing `unavailable`. Exit 2 only if no component model loads and no artifact exists. |
| Q8 | Whole-document cap value? | 4 MiB, error not truncation. Revisit after measuring a large recording; behavior near the input cap is unmeasured. |
| Q9 | Should the Understand web route expose the same JSON (`/understand.json`)? | Not in the first PR. Add it later through the same shared function, as `/project.json` does for planning. |
| Q10 | Should the CLI accept the Floorplan graph and Trail wiring as flags, without `serve`? | Yes, only the flags listed under Purpose and shape, read through the existing component and index loaders. No `--repo` or other evidence flags, no new reader. |
| Q11 | Should bare hostnames in prose be redacted? | Not in `@1`: it needs a new detector with tests and would change `export planning` too. Until then the contract promises only the redactions listed in Excluded item 3. |
