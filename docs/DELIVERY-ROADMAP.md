# Delivery roadmap

Updated 2026-12-14. The [visualization roadmap](VISUALIZATION-ROADMAP.md) describes the product phases. This page records the current delivery work and the evidence needed to close it. See the [handoff](NEXT.md) for implementation status and the [Paseo plugin roadmap](https://github.com/bearyjd/paseo-etat-major/blob/main/ROADMAP.md) for native client milestones.

## Released and checked

- [État-major v0.7.0](https://github.com/bearyjd/etat-major/releases/tag/v0.7.0) adds proof-derived checkpoint states (`proven` only from recorded evidence) and the `roadmap-proposal@1` schema key, and includes the read-only browser views, the Planning, Discover and Understand CLI exports, project and feature research briefs, draft research import, roadmap patch preview and read-only `milestone propose` and `record propose` patches that refuse a changed record as stale.
- [Paseo plugin v0.9.0](https://github.com/bearyjd/paseo-etat-major/releases/tag/v0.9.0) with exporter v0.5.1 passed an isolated tagged-install check on a NetLens workspace copy. At desktop and phone widths, the Discover preview and copied text matched the CLI brief. The earlier v0.8.2 deployment passed live Planning and Discover calls and refreshes, and its Planning export included milestones. The separate NetLens instance was restored on v0.9.0. Live Planning and Discover calls and refreshes passed, Planning returned milestone data, and the project brief response matched the CLI. On 2026-12-12 the phone's Paseo client loaded Planning, Discover, Milestones and refresh against the deployed plugin v0.9.4 with exporter v0.5.1. Both views showed the demo-derived NetLens workspace, not a reviewed roadmap. On 2026-12-14 the maintainer reported that plugin v0.10.0 with exporter v0.6.1 on the live Paseo daemon passed the phone check, showing "Exported just now" and exporter 0.6.1 for the configured workspace; plugin v0.10.2 is released and installed there but has not been phone-checked.
- The [Understand inspector](https://github.com/bearyjd/etat-major/pull/23) and [real-data smoke runner](https://github.com/bearyjd/etat-major/pull/24) are merged. The browser proof used seeded components. [Limits](LIMITS.md) records full-size NetLens samples and synthetic inputs near the caps.

- The external research rehearsal used fresh public sources and a disposable copy of the demo-derived NetLens intent. Research import, roadmap preview, Git patch application and reverse checks, and workspace validation passed. The isolated Paseo web client showed eight unreviewed findings and four proposed features across the three horizons. The draft adds Next and Later milestones and reuses the existing Latency history milestone for Now.

## Now, Next and Later

| Horizon | Milestone | Exit evidence |
| --- | --- | --- |
| Now | Complete client verification for the restored NetLens Paseo installation. | Planning, Discover, Milestones and refresh are verified on the phone's authenticated client (2026-12-12). Still open: the brief on that client, and an existing linked session and return to the exact task, which needs a session labelled for a handoff. Use the [rollout and rollback instructions](PLANNING.md#open-planning-in-paseo). |
| Now | Make the brainstorm-to-roadmap loop usable end to end (north star, see [ROADMAP-PRACTICES](ROADMAP-PRACTICES.md)). | État-major v0.7.0 and plugin v0.11.4 are released. The maintainer reported that plugin v0.10.0 with exporter v0.6.1 passed the phone check on 2026-12-14. A read-only check found plugin v0.10.2 installed since then, and it has not been phone-checked. The full NetLens real-data smoke passed 23 of 23 operations on 2026-12-14 (details in [REAL-DATA-SMOKE](REAL-DATA-SMOKE.md#netlens-snapshot)). Still open: run one real loop: project brief, manual ChatGPT handoff, import, roadmap preview, human adoption. |
| Now | Write the first real NetLens milestone with proof-typed checkpoints from the 0091 research. | The maintainer accepts it in Git. Every checkpoint names the proof that would close it, and none is shown as done without that proof. |
| Next | Complete the research-to-roadmap pilot with maintainer review. | Have a maintainer verify citations and record their review, decide which proposed work to adopt, and review the selected patch in Git. Refresh Discover and Planning after the reviewed change reaches the configured workspace. |
| Next | Complete Understand acceptance with a human-reviewed component and finish the two-reviewer trace pilot. | In the [local inspector](UNDERSTAND-MVP.md), drill from a component to a file, symbol, callers and callees, checking provenance, coverage and reflow. In Paseo, verify the component and recorded Understand evidence from the task trace. Collect the [pilot timing and evidence results](https://github.com/bearyjd/paseo-etat-major/blob/main/docs/TRACE-PILOT.md). |
| Next | Show checkpoint progress as recorded proofs (the brief half shipped in v0.6.x). | Implemented on a branch, not yet released: a task's `checkpoint` link derives `unverified` or `proven` plus proof refs, with no percentage or estimate. Open: a coordinated plugin release for the widened `state`, and linking the m4 tasks (0104, 0105) in the NetLens records. |
| Next | List acceptance items that no checkpoint covers (read-only, no stored status). | Build only after real milestones with checkpoints exist. A reviewer finds a real gap with it. |
| Later | Improve navigation, missing-evidence messages and large-repository handling based on the pilots. | Reproduce a real reviewer problem or recording limit, make a bounded change, and repeat the same check. Decide whether the provisional [Understand export](contracts/understand-export.md) shape meets the real consumer's needs. |
| Later | A guided brainstorm walk in the Paseo plugin over the CLI loop (decided in [BRAINSTORM-PAGE](BRAINSTORM-PAGE.md#10-decisions); shipped in plugin v0.10.4). The `roadmap-proposal@1` schema key is accepted since État-major v0.7.0 (the plugin does not send it yet). Still open: the maintainer's real-milestone walk. | It walks approaches, questions and rationale, then produces a Git patch for the maintainer to apply. It makes no model calls and the handoff stays manual. |
| Later | Consider a separately approved Fleet action and wider deployment. | Verify that Meute authenticates and authorizes an explicit action on an approved test item and owns its state. Verify credential isolation and account eligibility before adding a second user. |

The core remains useful without Paseo or Meute. Research search and source review use the manual handoff. Git review governs adoption. The optional Fleet action and wider rollout have separate scope and acceptance gates.

## Approval and verification

| Gate | Evidence |
| --- | --- |
| Before merge | Record the independent adversarial review, reconciliation and green CI on the current PR head. Use real artifacts for adapter changes. The maintainer authorizes the merge. |
| Before live verification | Record the exact plugin and exporter versions and rollback target privately. Verify the first instance in the authenticated client before widening rollout. |
| Before an authenticated Fleet action | Confirm the action, destination, operator and approved test item with the Meute owner. Keep the recorded Fleet view available. |
| Before adding a second user | Record passing end-to-end credential isolation and account eligibility, then obtain maintainer approval. |

The [deployment plan](DEPLOYMENT-MVP-DELIVERY.md) and [read-only runbook](DEPLOYMENT-READ-ONLY-RUNBOOK.md) preserve the earlier Codeman pilot and its staging evidence.
