# Recorded-input limits and measurements

Status: two sizes measured from real recordings, plus synthetic inputs at the caps (see [Synthetic inputs at the caps](#synthetic-inputs-at-the-caps)). **No real recording near a cap has been measured.** The first set of figures comes from the two checked-in trimmed recordings (about 100 KB each). The second comes from full NetLens recordings (about 8.8 MB combined) that are not in the repository. Do not extrapolate the timings to larger inputs.

## Enforced caps

| Limit | Value | Where |
|-------|-------|-------|
| Floorplan graph file | 64 MiB | `floorplan.py` `_LIMIT_MIB` |
| Trail wiring file | 64 MiB | `trail.py` `_LIMIT_MIB` |
| Entries in a recorded array (for example Trail `nodes` and `edges`) | 50,000 | `taskfile.py` `check_recorded_array` |
| JUnit XML file | 8 MiB; 32 levels; 50,000 tests; 50,000 item names | `junit_xml.py` |
| Acceptance test evidence | 256 KiB; 100 features; 20 items per feature; 20 tests per item; 100 unmatched names | `acceptance_tests.py`; the rest is counted. `milestone closeout` uses the same counts per feature and item but not the 256 KiB, so a `delivered` item always names its tests; the JUnit file limits above bound it |
| Closeout comparison | 100 features; 100 tasks; 100 named unreadable records; 20 acceptance items per record; 200 changes per Decision (merges that only took over a version count only if the history of that Decision takes a call of its own); 60 seconds for the Git history, all its calls together; 4,000 Git calls; 128 MiB of record versions and folder listings together, each version up to 1 MiB; 16 MiB of output per Git call that lists commits, files or object sizes | `closeout.py`, `closeout_commits.py`, `closeout_git.py`; left-out items are counted. Past the time, call or size limits the reason is given and nothing is compared. Calls do not grow with the number of features, Decisions or approvals, with these exceptions, each of which costs one more call: a Decision that a merge itself changed, that has over 200 changes, or that has an unreadable version in a history with merges; a stored record version that is damaged; and each further 16 MiB of record versions. A folder listing above 16 MiB is read in parts, at the cost of a few more calls for each further 16 MiB. It lists what differs between neighbouring commits in history order, so it grows with the changes, but also with approvals on branches that stay far apart: many branches that started from the same old commit (about 400 of them with one feature and Decision each need 23 MiB), or one long branch that is merged into main again and again but never takes main in (600 such merges, with one feature and Decision on each side, need about 103 MiB and 32 calls, against 18 calls for 300). Opening the repository and reading `--repo` evidence have their own limits. Task checklists are lined up in full before the cut, in O(n log n) time |
| Source excerpt file | 256 KiB | `understand.py` `excerpt` |
| Understand page | 256 KiB (`LIMIT` in `understand_html.py`) | a longer page is replaced by a truncation notice |
| Portfolio page | 256 KiB; 50 projects; 20 milestones, blocked tasks and record errors each per project | larger projects are shortened first, with a notice (`portfolio.py`, `portfolio_html.py`) |
| Changes since review | 1,000 Git calls and 8 seconds per load, shared by Discover and Planning; 200 versions per file name; 256 KiB per record; 400 differing lines per side; 40 diff lines of 256 characters per record; 64 KiB of diff text per view | each view first gets an equal share, then unused calls and seconds go to records a share did not reach; the records Discover leaves out (past 200 Decisions and 200 research records) are not compared; a record past a Git limit reads `unverified`; hidden diff lines are counted (`review_changes.py`, `review_history.py`) |
| Roadmap snapshot | 256 KiB; 100 milestones; 20 features and 20 tasks per milestone | a larger file is refused; hidden rows are counted (`roadmap_snapshot.py`) |
| Task context pack | 16,384 characters; 1,000 characters per field; 60 entries per section | what was cut is marked and counted (`context_pack.py`, `context_pack_text.py`) |
| Context packs on the Planning page | 50 packs; 262,144 characters together; no further pack after 524,288 checked characters of record text | open tasks first; the others name the command (`context_pack_html.py`) |
| Plan import, read | 256 KiB per file; 4 MiB of Markdown; 2,000 files and folders; 8 folders deep; Markdown nested under 40 levels | `plan_source.py`, `plan_markdown.py`; a larger plan is refused |
| Plan import, written | 20 features; 200 draft tasks; 20 items per record; 1,000 characters per field | more folders or tasks are refused, a longer task group is split, other items over a limit are listed (`plan_import.py`, `plan_fields.py`) |
| Feature request import | 1 MiB; 50 requests; 500 characters of text, 120 of source name; 50 requests listed per feature | a larger input is refused; extra listed requests are counted (`request_import.py`, `request_view.py`) |
| Vision diagram file | 48 KiB on disk (`MAX_KIB`), and 50,000 characters (UTF-16 units) once tabs, escapes and redactions are written out (`MAX_CHARACTERS` in `planning_diagrams.py`) | a larger one is named with the reason, not drawn |
| Vision diagrams shown | 10 (`MAX_DIAGRAMS` in `planning_diagrams.py`) | the rest are counted |
| Rows per list page | 25 (`PAGE` in `understand.py`) | symbol and file lists are paged |

Files over a file cap are rejected with an error that names the file and the limit. These caps are enforced by tests; the measurements below are not.

## Tool pins

From `pins.toml`: Floorplan `floorplan--v0.11.0` (commit `94f81b463b7617e06d873ac71323ce71644c8399`), Trail `0.30.5`. The recordings are trimmed outputs of those versions. No tool was run to produce these figures; only État-major's loaders were timed.

## Observed figures (small sample)

Measured with Python 3.14.10 on Linux, one machine, one session. Timings are wall-clock seconds from `perf_counter`, 5 repeated runs, reporting min and median. Load time includes reading and validating the file. The index build loads both files and builds the repository index. Timings are indicative of nothing beyond these two small files.

Command (from the repository root):

```
PYTHONPATH=src python scripts/measure_recordings.py \
  tests/fixtures/floorplan/graph-real.json tests/fixtures/trail/wiring-kotlin.json
```

Output:

```
runs: 5
graph-real.json (floorplan): bytes=122938 nodes=34 edges=215 files=170 load_min=0.007527s load_median=0.007715s
wiring-kotlin.json (trail): bytes=101218 nodes=160 edges=20 symbols=144 load_min=0.005268s load_median=0.005330s
index build: min=0.016922s median=0.017230s (runs=5)
```

Counts: for Floorplan, `nodes` are components, `edges` are links and `files` are file entries. For Trail, `nodes` are all graph nodes, `symbols` are the nodes whose kind is not `file`, and `edges` are relations. Pass `--runs N` to change the repeat count and `--json` for machine-readable output. Output names files by base name only.

## Observed figures (full NetLens recordings)

The recordings were generated from a disposable export of NetLens revision `5188ca6725007bd663ce0eaa5ad2de9e460d26a0`, the revision pinned by the [full NetLens baseline](examples/netlens-real-data-smoke.json). Trail 0.30.5 produced the wiring through the Trail runner. Floorplan `floorplan--v0.11.0` produced the graph through the Floorplan runner (`scan`, then `build`) with the one-component `architecture.json` from [REAL-DATA-SMOKE](REAL-DATA-SMOKE.md). The recordings are private repository data and are not committed. File, node and edge counts equal the baseline's `index` expectations (716 files, 5,498 nodes, 14,386 edges).

Measured with Python 3.14.10 on Linux with 22 logical CPUs, one machine, one session, 5 repeated runs (min and median of `perf_counter`).

```
runs: 5
graph.json (floorplan): bytes=690916 nodes=2 edges=2200 files=716 load_min=0.051615s load_median=0.052512s
wiring.json (trail): bytes=8071092 nodes=5498 edges=14386 symbols=4783 load_min=0.189582s load_median=0.193425s
index build: min=0.674171s median=0.723427s (runs=5)
```

Against the trimmed recordings, the Trail file is about 80 times larger and loads about 36 times slower (median 0.193 s against 5.3 ms). The index build is about 42 times slower (median 0.72 s against 17 ms). These figures are one sample on one machine. The graph has two components because the supplied architecture input defines one; the model-written layer was not run.

## Understand export on full NetLens recordings

État-major v0.5.1 with Python 3.12.16 on Linux exported fresh recordings from the
same pinned NetLens revision. The Floorplan graph was 690,872 bytes with 716 files
and 2,200 links. The Trail wiring was 8,071,092 bytes with 5,498 nodes and 14,386
edges. Both artifacts used the pinned deterministic runners and disposable copies.

| Output | Bytes | Median elapsed | Peak RSS (maximum of five runs) |
| --- | ---: | ---: | ---: |
| Summary | 38,522 | 0.50 s | 78.7 MiB |
| With file paths | 109,736 | 0.54 s | 78.6 MiB |

Both outputs passed JSON Schema validation and reported SHA-256 digests that
matched the source recordings. Each mode produced identical bytes across five
runs. The 41 seeded component proposals accounted for all 716 recorded paths.
The isolated Paseo plugin v0.9.0 accepted both outputs. Its Planning RPC
reported counts of 22 files and 180 Trail graph nodes for the Ping component. This exercise used unreviewed proposals. A human-reviewed
component and verification in the deployed client are still open.

## Synthetic inputs at the caps

These inputs were generated by repeating records from `wiring-kotlin.json` and
`graph-real.json` under new path prefixes, with generated `calls` and `import`
edges. They show size behavior, not what a real repository of that size looks
like. Python 3.12.16, Linux, 20 logical CPUs, one machine, **one run each**.
Memory is the peak resident size of the whole process. Timings are wall-clock.

The array cap binds before the file cap for realistic shapes. At about 2.6 edges
per node, as in the full NetLens recording, `edges` reaches 50,000 at about
19,000 nodes and 27 MiB. A 32 MiB and a 60 MiB file with more edges were both
rejected with `field 'edges': array exceeds 50000 entries`. The server still
started and the source was marked `invalid`.

| Trail input | Size | Load Planning view | `export understand` | with `--include-files` | Peak memory |
|---|---|---|---|---|---|
| 5,760 nodes, 14,976 edges | 8.1 MiB | 0.3 s | 0.6 s | 0.7 s | 93 MiB |
| 19,000 nodes, 50,000 edges | 26.9 MiB | 1.0 s | 2.0 s | 3.5 s | 195 MiB |
| 50,000 nodes, 50,000 edges | 44.6 MiB | 2.5 s | 5.2 s | 6.5 s | 287 MiB |
| the same, padded signatures | 60.0 MiB | 4.1 s | 4.4 s | 7.6 s | 338 MiB |

These runs had no component model matching the files, so every file was unowned.

- Understand pages (index, component, file, symbol) each answered within 0.05 s
  and stayed under 25 KB, including a symbol with 50,000 callers (2,000 pages).
  No page was truncated.
- With 119 components owning all 16,272 files of the 19,000-node input, the
  export was 84 KB, or 1.9 MB with `--include-files`, under its 4 MiB cap.
- A Floorplan graph with 50,000 files and 50,000 links (27.5 MiB) loaded in
  3.4 s.
- A process that ran several of these loads in turn, with the large graph,
  peaked at 592 MiB.

## Still unmeasured

- Real recordings larger than about 8 MB.
- The export with more than 16,000 owned files, so its 4 MiB and 20,000-file
  caps were not reached.
- Repeated refreshes and concurrent requests.
- Browser rendering, other machines and other Python versions.
