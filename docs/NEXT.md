# Handoff for current work

Updated 2026-12-14. Keep this file under 60 lines. Working rules are in `AGENTS.md` and `CLAUDE.md`.

## State

- [v0.6.2](https://github.com/bearyjd/etat-major/releases/tag/v0.6.2) is the current release: it hardens the propose commands and gives the feature brief the approaches, questions and UX checklist. v0.6.1 fixed `milestone propose` and `record propose` crashes and patch hazards found in review. v0.6.0 added `milestone propose` and `record propose` (#85) and a `revision` on exported milestones, tasks and features. It was merged and tagged before the independent review `RELEASING.md` asks for. That review ran afterwards: its four should-fix findings are fixed in v0.6.1. Three of its nits (single-read records, 20-item truncation, duplicate dependencies) are fixed in v0.6.2, together with readable Unicode in patches; the schema now requires `revision` too. The live Paseo daemon runs exporter v0.6.2 with [plugin v0.10.4](https://github.com/bearyjd/paseo-etat-major/releases/tag/v0.10.4), which adds the guided Brainstorm walk (phone check on 2026-12-15: all seven steps opened and a test proposal produced a patch preview). It first ran plugin v0.10.3 (switched 2026-12-15; the phone's Planning view showed a fresh 0.6.2 export). Rollback is the settings backup `etat-major.json.bak-pre-0.6.2` plus the 0.6.1 exporter install left in place. v0.5.1 added the project research brief and roadmap patch preview (#64). `export planning|discover|understand --json` remain available.
- Renovate groups GitHub Actions updates and skips Python bumps. A bump of a pinned release action also needs `tests/test_release_workflow.py` updated. The v7 release pins passed through v0.5.1.
- The CLI reads local and recorded data for trace, index, decisions, research, progress, workspace validation and Gradle analysis. The reviewed [component model](contracts/components.md) provides validation, ownership, coverage and seed proposals.
- [Planning and Fleet](PLANNING.md) present read-only browser snapshots with recorded Meute evidence, manual review evidence, copyable task handoffs and nonce-gated in-memory refresh. Planning keeps project diagnostics and shared counts.
- The read-only [Discover page](PLANNING.md#discover-page) shows decisions, research, copyable feature and project research briefs, import commands and a review checklist. Research import, source review and roadmap adoption are maintainer steps. The project brief passed local phone-width checks.
- The [Trail runner](contracts/trail-adapter.md#building-a-fresh-local-graph) builds in disposable checkouts and validates `meta.version`. Real-data checks covered both `graft/` and `.trail/cache/`.
- The [Floorplan runner](FLOORPLAN-RUNNER.md) runs only deterministic `scan`, `build` and `refresh`. A real Android checkout copy retained all 80 authored component IDs across a rename and reported both paths.
- The read-only [Understand inspector](UNDERSTAND-MVP.md) (#23) shows components, files and symbols with coverage and provenance. The [real-data smoke runner](REAL-DATA-SMOKE.md) now passes all 23 pinned NetLens operations, including the three exports and roadmap preview. The run also exercised the local Understand route.
- NetLens v0.5.0 passed isolated deployment-host staging from release commit `e1d0873`. Loopback browser, matched Meute evidence, both refresh controls and stale-snapshot checks passed. Staging stopped with input checksums unchanged.

## Deployment-host follow-ons

Use Paseo as the session host. The [Paseo État-major plugin](https://github.com/bearyjd/paseo-etat-major) runs on the deployment daemon and reads the Planning and Discover exports. Codeman is retired on the deployment host. Its [delivery plan](DEPLOYMENT-MVP-DELIVERY.md) and [runbook](DEPLOYMENT-READ-ONLY-RUNBOOK.md) record the earlier pilot and staging checks.

1. The separate NetLens installation previously passed live Planning and Discover calls and refreshes on plugin v0.8.2 with exporter v0.5.1. The Planning export included milestones (#69). The instance was restored with [plugin v0.9.0](https://github.com/bearyjd/paseo-etat-major/releases/tag/v0.9.0) and exporter v0.5.1. Live Planning and Discover calls and refreshes passed, the Planning export included milestones, and the project brief matched the CLI. The isolated tagged install also matched the preview and clipboard at desktop and phone widths. On 2026-12-12 the phone's Paseo client connected to the host with the deployed [plugin v0.9.4](https://github.com/bearyjd/paseo-etat-major/releases/tag/v0.9.4) and exporter v0.5.1. Planning, Discover, Milestones and refresh loaded the NetLens workspace there. The earlier stop at the pairing screen came from a mistyped host in the saved connection form, and the phone's VPN had to be on. No session is labelled for a handoff, so the linked-session round trip remains open. See [Paseo preflight and rollback](PLANNING.md#open-planning-in-paseo).
2. A fresh competitor research rehearsal used a disposable copy of the demo-derived NetLens intent. The CLI imported eight unreviewed findings and previewed a Git patch with four proposed features and two new milestones. The patch applied and reversed cleanly, workspace validation passed, and isolated Paseo showed the research and proposals across Now, Next and Later. A narrowed Now-only proposal (Ping gap and recovery evidence) was merged into the NetLens Android repository under `docs/etat-major/` as `proposed` and `unreviewed` (netlens-android #249). Human source review, a real milestone and adoption remain open. See the [delivery roadmap](DELIVERY-ROADMAP.md#now-next-and-later).
3. Keep Meute Fleet actions behind their separate deployment scope and access checks.
4. [Plugin v0.10.0](https://github.com/bearyjd/paseo-etat-major/releases/tag/v0.10.0) previews milestone, task and feature change proposals through the v0.6.0 commands. The maintainer reported that on 2026-12-14 it ran on the live Paseo daemon with exporter v0.6.1 and passed the phone check: the view showed "Exported just now" and exporter 0.6.1 for the configured workspace. Rollback is the settings backup taken before the 0.6.1 switch (`etat-major.json.bak-pre-0.6.1`) plus the 0.6.0 exporter install left in place. Plugin v0.10.1 and v0.10.2 are released, and a read-only check on 2026-12-14 found the daemon's plugin checkout at v0.10.2 with settings pointing at exporter 0.6.1. v0.10.2 has not been phone-checked. The linked-session round trip and the brief-on-phone check stay open.

## Proposals

- [Research expansion](RESEARCH-EXPANSION.md): a proposal, not a decision, for feature-comparison, market and UX briefs and milestone checkpoints, all through the manual handoff.
- Checkpoint proofs (unreleased): a task's optional `checkpoint` link makes the Planning export and page show that checkpoint as `proven` with proof refs, or `unverified`. The widened `state` needs a coordinated plugin release, and the NetLens m4 tasks 0104 and 0105 still need the link recorded. See the [contract](contracts/planning-roadmap.md).
- The north-star work (brainstorming and building roadmaps and milestones) is scheduled in the [delivery roadmap](DELIVERY-ROADMAP.md#now-next-and-later). Next actions: work the five m4 tasks accepted as drafts in [netlens-android#268](https://github.com/bearyjd/netlens-android/pull/268), and run one real loop. The full NetLens real-data smoke passed 23 of 23 operations on 2026-12-14 (see [the smoke guide](REAL-DATA-SMOKE.md#netlens-snapshot)).
- [Roadmap practices](ROADMAP-PRACTICES.md): a proposal, not a decision, that records the north star (brainstorming and building roadmaps and milestones) and the verified practices from popular planning skills.

## Understand and indexing

- The [Understand MVP](UNDERSTAND-MVP.md) is merged. Remaining acceptance: repeat it with a human-reviewed component in the deployed Paseo workflow. Browser checks so far were local (phone and desktop widths, simulated opaque Web Tab, seeded component).
- Milestone 5: freshness, missing-input and oversize behavior is pinned by tests (#26). `scripts/measure_recordings.py` and [LIMITS](LIMITS.md) record small-sample figures from the trimmed recordings. Full NetLens recordings (about 8.8 MB, revision `5188ca6`) were also measured. [LIMITS](LIMITS.md) also records synthetic inputs at the caps: the 50,000-entry array cap binds before 64 MiB for realistic shapes. No real recording near a cap has been measured.
- `export understand --json` follows the [Understand export contract](contracts/understand-export.md). Its answers and shape choices are provisional until the maintainer decides. The v0.5.1 exporter passed both output modes on full NetLens recordings, and isolated Paseo accepted them. The real sample stayed well below the 4 MiB cap. See [the export measurements](LIMITS.md#understand-export-on-full-netlens-recordings).
- Re-run the [real-data smoke runner](REAL-DATA-SMOKE.md) after changes to compare CLI results with pinned expectations.

**Subprocess exception for the runner wrappers only.** Each dedicated wrapper
may invoke its specified tool with fixed arguments, no shell, a scrubbed
environment with telemetry off and no credentials, a timeout and an output cap.
Run only inside a throwaway copy or worktree supplied by the caller. Tests use
fake executables. Real execution is limited to maintainers and real-data smoke
checks. The general execution ban in `AGENTS.md` still applies.

## Evidence limits and open questions

Floorplan's deterministic imports are useful as optional file evidence. Its model-written layer missed the accuracy target and its graph contract has no stability promise. Trail's Kotlin imports remain unresolved and cross-module calls are weak. Gradle drift on the real 33-module sample found 102 declared-and-used dependencies, 37 implicit through plugins, one hand-verified undeclared dependency and four hand-verified unused candidates. See [real-data proof](FLOORPLAN-PROOF.md).

Credential isolation, for whichever session host is used (legacy Codeman included), and account eligibility remain gates before adding a second user.
