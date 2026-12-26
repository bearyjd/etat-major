# Comparing CLI results on recorded repository data

Run the smoke from a trusted État-major checkout with its development dependencies installed. The checked-in baseline covers the trimmed real Floorplan and Kotlin Trail exports and Gradle scripts. The counts describe those extracts.

```sh
PYTHONPATH=src python scripts/real_data_smoke.py docs/examples/real-data-smoke.json \
  --partial --root tests/fixtures/gradle-real \
  --graph tests/fixtures/floorplan/graph-real.json \
  --trail tests/fixtures/trail/wiring-kotlin.json
```

Each line reports a CLI operation as `PASS`, `FAIL`, or `SKIP`. The script returns 0 when every selected result matches, 1 for mismatches and 2 for invalid configuration. The default requires an expectation for every operation. Use `--partial` to select a subset. Keep private baselines next to their inputs, and record the repository commit and the source of each expected value. Update expectations only after reviewing a difference.

## Running against a full repository

Use the recorded artifacts, intent workspace, Git repository, research answer and component-owned path from the same evaluation. The workspace should contain its component model under `components/PROJECT.yaml`. Use a regular checkout for Git evidence. Pin `--as-of YYYY-MM-DD` when comparing deadline-sensitive progress data. The optional `--meute FILE` adds a recorded Meute snapshot.

```sh
PYTHONPATH=src python scripts/real_data_smoke.py "$BASELINE" \
  --root "$GRADLE_ROOT" --repo "$GIT_CHECKOUT" --workspace "$WORKSPACE" \
  --graph "$GRAPH" --trail "$WIRING" --prs "$PRS" --releases "$RELEASES" \
  --project "$PROJECT" --feature "$FEATURE_REF" --path "$OWNED_PATH" \
  --answer "$RESEARCH_ANSWER" --proposal docs/examples/netlens-roadmap-proposal.json \
  --milestone-proposal docs/examples/netlens-milestone-proposal.json --milestone-id m3 \
  --record-proposal docs/examples/netlens-record-proposal.json \
  --review-proposal docs/examples/netlens-review-proposal.json --research-id 0007 \
  --request-proposal docs/examples/netlens-request-proposal.json \
  --decision-proposal docs/examples/netlens-decision-proposal.json \
  --advice-feature feature:netlens/0040 --advice-workspace "$ADVICE_WORKSPACE" \
  --advice-decision docs/examples/netlens-advice-decision.json \
  --advice-round docs/examples/netlens-advice-round.json \
  --milestone "$MILESTONE_ID" --task "$TASK_REF" \
  --plan tests/fixtures/plans/spec-kit \
  --as-of "$AS_OF" \
  --source "$PINNED_FLOORPLAN_SOURCE" --copy "$DISPOSABLE_COPY"
```

Baseline keys are the operation names printed by the script. Each contains a mandatory integer `status` (0 or 1) and at least one result field. The serve operation requires a field below `data.project`. Use a dot to descend into an object, a numeric index to select a list element, and `#` to count elements. Comparisons use the exact JSON type and value. For example, `"data.summary.unused_candidate": 4` checks a Gradle drift tier. CLI JSON commands expose their original envelopes. The progress check also exposes `revision` from a bounded read of the selected Git checkout’s HEAD. The full NetLens baseline pins that revision. Generate both index artifacts from the same revision. The other commands expose these observations:

| Operation | Fields to pin |
| --- | --- |
| research brief | `data.written` |
| research import | `data.status`, `data.provenance`, `data.findings.#` |
| research roadmap-preview | `data.lines` |
| milestone propose | `data.lines` |
| record propose | `data.lines` |
| research requests propose, research review propose, research review revision, decision propose, advice prompt, advice check, advice decide, plan propose, export snapshot, task context | `data.lines` |
| serve | `data.planning`, `data.fleet` (HTTP statuses), fields below `data.project` from GET /project.json |
| floorplan scan, build, refresh | `data.lines.0` for the recorded artifact, `data.lines.1` for refresh retention |

Research and component seed outputs go into a fresh temporary directory. The serve check exercises the CLI startup and read-only GET routes in process using the web and development extras. Add `--understand` when verifying a build with that route. It requires a successful GET and exposes `data.understand` for pinning.

The three Floorplan operations run in order through the existing pinned wrapper. Supply a disposable copy prepared for deterministic build and refresh, including its architecture input. The wrapper modifies that copy. Before running any operation, the script checks that the resolved copy path is separate from each supplied input, including the baseline file, workspace and source checkout. For a read-only run, omit those three expectations and both wrapper paths and use `--partial`. See the [Floorplan runner instructions](FLOORPLAN-RUNNER.md).

## NetLens snapshot

The [full NetLens baseline](examples/netlens-real-data-smoke.json) has expectations for 34 operations on revision `5188ca6725007bd663ce0eaa5ad2de9e460d26a0`. The original [NetLens run](https://github.com/bearyjd/etat-major/pull/24) passed its 17 operations. The baseline later added the three CLI exports, roadmap patch preview, milestone propose and record propose. The eleven newest operations (research requests propose, research review propose, research review revision, decision propose, advice prompt, advice check, advice decide, export snapshot, plan propose, task context and milestone closeout) are pinned from the demo-derived NetLens workspace and have not been run against the real NetLens checkout yet. For reproduction:

- Generate Trail wiring from a disposable copy of that revision. Supply the same recorded wiring to the index, Gradle and seed operations.
- For Floorplan, use the pinned deterministic runner with this architecture input in `floorplan/architecture.json`. Generate the read-only graph first, then prepare a separate disposable copy containing the same architecture input for the three wrapper checks.

  ```json
  {"$schema":"floorplan/architecture@1","project":{"name":"NetLens"},"nodes":[{"id":"app","label":"Android application","kind":"ui","paths":["app"]}]}
  ```

- Copy `tests/fixtures/demo-workspace` into a temporary workspace. Seed `components/netlens.yaml` there with `components seed`, the NetLens root and its Trail wiring. This model consists of unreviewed proposals. Use `netlens`, `feature:netlens/0031`, `core/network/build.gradle.kts`, `m3` and `task:netlens/0042` for the project, feature, map, milestone and task inputs.
- For `research requests propose`, import `docs/examples/netlens-requests.txt` into that temporary workspace with `research import --requests` and `git apply` the printed patch.
- For the three advice operations, make a second copy of `tests/fixtures/demo-workspace` and copy `docs/examples/netlens-advice-feature.md` into its `features/netlens/` as `0040-faster-scans.md`.
- Use the two recorded JSON files in `tests/fixtures/progress/`, the date `2026-11-23` and a temporary copy of `tests/fixtures/research/sample.md` with the `SOURCE_URL` placeholder replaced by `https://example.org/topic/1`. The intent, answer and GitHub records in this exercise are demonstration inputs. The Git history, scanned files, Gradle declarations, Trail symbols and Floorplan scan come from the named revision.

A separate run of the released v0.5.1 `export understand` checked both output modes against full recordings of the pinned NetLens revision. See [the export measurements](LIMITS.md#understand-export-on-full-netlens-recordings). On 2026-12-08, all 21 operations of the then-current baseline passed on that revision using fresh Floorplan and Trail recordings. The run also enabled `--understand` and received HTTP 200 from the local inspector. The component model consisted of seeded proposals.

On 2026-12-14 the full 23-operation baseline ran without `--partial` and with `--understand` on that revision: 23 PASS, 0 FAIL, 0 SKIP, exit code 0. The run used État-major commit `dd53e5b27de863ace6cdf8d3c663003280d6b7a7`, a stacked branch on main commit `786380309872c1f43f98de5b36ca26b41afaaa32` that adds the unmerged feature brief change and design documents. Floorplan was the pinned commit `94f81b463b7617e06d873ac71323ce71644c8399` (tag `floorplan--v0.11.0`) and Trail was 0.30.5 (structural build, no `trail init`). Only the deterministic scan, build and refresh steps ran, with no model-backed step and no viewer. The Floorplan graph came from one disposable copy and the three wrapper checks from a second. The component model consisted of seeded proposals.

## Data-size and latency observations

The smoke runner compares outputs. The separate [measurement report](LIMITS.md) records measurements from the full NetLens recordings and from synthetic inputs near the caps. The full-size samples remain below the caps. Real recordings near the caps, browser rendering and repeated or concurrent refreshes remain unmeasured.
