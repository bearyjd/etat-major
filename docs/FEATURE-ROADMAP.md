# Feature roadmap from a competitive survey

**Status: on 2026-12-23 the maintainer asked for steps 2 to 4 of the [proposed order](#proposed-order) to be built now, without waiting for the pilot in step 1.** "Later" stays a proposal. An item marked "Merged, unreleased" had that state on 2026-12-23 and names its pull request. An item without a mark says nothing about its state. For the current state, read the changelogs of [État-major](../CHANGELOG.md) and the [plugin](https://github.com/bearyjd/paseo-etat-major/blob/main/CHANGELOG.md). The [delivery roadmap](DELIVERY-ROADMAP.md) still governs the human acceptance work. Survey date: 2026-12-22.

**The research is AI-generated and unreviewed.** Codex ran four live web searches on the survey date: commercial products, open-source tools, user voice (Reddit, Hacker News, GitHub issues) and a skeptic told to argue against adding features. Claude then opened some of the cited pages again. The [source table](#sources) says which. No person has checked any of it, and no product was tried. The gaps and problems below describe État-major on the survey date, before the work marked as merged.

## What the survey says

1. **The research-to-evidence chain is still the gap.** The searches found no product that links reviewed research and rejected options to code and to proof of delivery, all in Git. That means "not found", not "does not exist".
2. **The gap is narrowing.** Linear shipped Documents for specs, research and technical decisions on 2026-12-03 and lists an agent that captures project decisions as coming soon [S1, S2].
3. **The clearest missing piece was proof per acceptance item.** On the survey date État-major showed evidence for checkpoints and tasks, not for single acceptance items (see X1). Sphinx-Test-Reports can link a test result to a single requirement [S4], and two OpenSpec issues ask for better ways to verify work against a spec [S6].
4. **Most planning tools can hand a stakeholder a view of the plan.** On the survey date État-major had no export made for that (see N3).
5. **More features are a risk.** The skeptic run argued for a freeze. It suggested that upkeep without a visible benefit is a likely reason traceability and decision records get dropped. That is its inference, not a finding: one case study reports that people struggle to see the benefit of traceability, as one challenge among several [S14], and the decision-record study leaves the cause open [S15]. As a precaution, each item below must save a reader work and must not add a mandatory field.

## Proposed order

This order joins the features below with the plugin's own [proposed roadmap](https://github.com/bearyjd/paseo-etat-major/pull/150).

| Order | Work | Where |
| --- | --- | --- |
| 1. Prove what exists | Fix review findings, release plugin v0.12.0 and then exporter v0.9.0, run one real research loop and the two-reviewer pilot. | Both, mostly a person's work |
| 2. Finish the change loop | Draft pull requests for acceptance and dependency edits (Merged, unreleased: [plugin #154](https://github.com/bearyjd/paseo-etat-major/pull/154)). Follow every proposal (Merged, unreleased: [plugin #155](https://github.com/bearyjd/paseo-etat-major/pull/155)). Show when merged work has not reached the workspace (Merged, unreleased: [plugin #156](https://github.com/bearyjd/paseo-etat-major/pull/156)). Start a proposal from a reviewed finding (Merged, unreleased: [plugin #157](https://github.com/bearyjd/paseo-etat-major/pull/157)). | Plugin (its items 6 to 9) |
| 3. Review and share | N1, then N2 and N3. | Core first. The plugin can show N1 and N2 once the core exports them. |
| 4. Close the proof gap | X1 and X2, then X3 and X4. | Core first |

Step 1 is a person's work and stays open beside the building. If the pilot shows a different problem, that problem outranks whatever is left of steps 2 to 4. N1 leads step 3 because it is the only addition the skeptic run supported, and the plugin's own item for it waits on the core.

## Step 3: make review and sharing work

| # | Feature | Problem | Who has it, and demand | Done when |
| --- | --- | --- | --- | --- |
| N1 | **Changes since review.** On a reviewed research record, a decided Decision or an accepted feature or task, show the Git diff since the commit that recorded the review. Implemented, unreleased: [#136](https://github.com/bearyjd/etat-major/pull/136). | A record can change after a person approved it, and nobody notices. | GitHub shows diffs in pull requests. Cursor users asked for visible plan changes [S7]. The only addition the skeptic run supported. | An edit made after review is shown with its diff, and an unchanged record says so. Unknown history reads `unverified`. |
| N2 | **Task context pack.** Copy one Markdown block for a task: goal, acceptance items, decisions with rejected options, constraints, evidence so far and open questions. Implemented, unreleased: [#139](https://github.com/bearyjd/etat-major/pull/139). | Settled choices get lost between agent sessions. On the survey date a recorded handoff carried a session link, not the reasoning. | One request to keep compacted context in local files, so earlier decisions can be recovered in a long session [S8]. It does not ask for a handoff to another session. Not confirmed: a Reddit thread on sharing information between tools [S9]. | A person starts a session from the pack without reopening the records. Unreviewed content keeps its label. |
| N3 | **Shareable roadmap snapshot.** Export chosen milestones to one self-contained HTML file with the source revision and date. Research and decisions are never included. Merged, unreleased: [#134](https://github.com/bearyjd/etat-major/pull/134). | People keep a second roadmap just to show others. | ProductPlan exports PDF, PNG and XLS. airfocus shares filtered links. Jira users asked about PDF export and outside sharing [S10 to S13]. | A test proves that nothing unpicked is in the file. The page shows its revision, so an old copy is recognizable. |

## Step 4: close the proof gap

| # | Feature | Problem | Who has it, and demand | Done when |
| --- | --- | --- | --- | --- |
| X1 | **Proof per acceptance item.** Read a recorded JUnit XML file whose tests name an acceptance item, and show which items had a passing test at which revision. Merged, unreleased: [#135](https://github.com/bearyjd/etat-major/pull/135). | A green check does not say which behavior it covers. | Sphinx-Test-Reports [S4]. GitLab can mark requirements satisfied from CI [S6]. Not confirmed: reqstool [S5], and StrictDoc, whose guide lists a JUnit XML section that was not read [S3]. | An item shows the test, result and revision. A result from another revision is never shown as current. A pass is not human acceptance. |
| X2 | **Closeout comparison.** When work finishes, show the approved wording beside what was delivered, deferred or changed, and prepare a patch for the person to apply. Merged, unreleased: [#137](https://github.com/bearyjd/etat-major/pull/137). Closing a real milestone with it is still open, and is a person's step. | Plans drift after small fixes, and the record goes stale. | OpenSpec folds changes into its living spec, and users still report drift [S16]. | One real milestone is closed with it. Skipping it is allowed and shown plainly. |
| X3 | **Import an existing plan.** Turn Spec Kit or OpenSpec Markdown from a local folder into a reviewable patch of `proposed` records. Merged, unreleased: [#138](https://github.com/bearyjd/etat-major/pull/138). | Adopting État-major means retyping a plan. | A Spec Kit user asked to import an existing requirements document [S17]. | One real public project of each format imports with its source paths kept. Nothing is written without a patch review. |
| X4 | **Request intake.** Import requests from a pasted list or a local export as unreviewed findings, and let a person group duplicates and link them to a feature. Merged, unreleased: [#140](https://github.com/bearyjd/etat-major/pull/140). | Repeated requests lose their origin and their link to a decision. | Productboard, Linear and Fider have intake. Demand evidence for a Git-based version: not found. | A feature lists its requests with sources. Counts are context and never a priority. |

X1 needed one contract choice: how a test names an acceptance item. The [default below](#choices-made-for-the-build) stores no link in a record (see the [contract](contracts/acceptance-tests.md)), so it leaves open the stored-link options in [ACCEPTANCE-COVERAGE.md](ACCEPTANCE-COVERAGE.md).

## Later: only after a real need appears

| # | Feature | Trigger to start |
| --- | --- | --- |
| L1 | **Decision record import and export** in the common MADR Markdown format, keeping supersession links [S18]. | A repository with existing decision records adopts État-major. |
| L2 | **Spec readiness checklist**: ambiguous items, missing failure cases, open choices. Advice, never a gate. | The pilot shows agents building from unclear acceptance items. |
| L3 | **Shipped-work draft**: a release note or reply built from accepted evidence, for a person to send. | X4 is in use and people ask what happened to a request. |
| L4 | **Ownership import** from Backstage YAML into proposed components. | A real multi-team repository needs owners on the map. |
| L5 | **Plan export** to Spec Kit, OpenSpec or Backlog.md files. | X3 is in use and someone needs the return trip. |

## Do not build

| Idea | Reason |
| --- | --- |
| Agent dispatch, scheduled research, automatic acceptance | Breaks hard constraints 4, 5b and 5c in [CLAUDE.md](../CLAUDE.md), and agent platforms already compete there [S2]. |
| Percentages, burndown, velocity, rollups | Breaks the evidence rule (hard constraint 3). |
| A stored priority score | Common in commercial tools, but [ROADMAP-PRACTICES.md](ROADMAP-PRACTICES.md) already chose a written rationale over a score. |
| Live sync with Jira, Linear or GitHub Issues | Needs credentials and network calls in the core, and creates a second source of truth. |
| A mandatory link from every requirement to code | It adds upkeep to every requirement. The skeptic run argued, without proof, that upkeep with no visible benefit gets dropped (see [item 5](#what-the-survey-says)). |
| A hosted feedback portal with voting | Needs public accounts and hosting. Fider already does it. |
| A fuller kanban or Gantt chart | Duplicates GitHub Projects and Linear. Keep the board thin. |

## Weak spots to watch

The skeptic run named three existing parts as weakest: the kanban as a daily destination, the client as a general agent-session interface, and feature-to-symbol links kept by hand. The pilot should record whether reviewers use them.

## Choices made for the build

The maintainer has not ruled on these. They are the defaults used so that work could start, and each can change before a release.

1. X1: a test names an acceptance item through a JUnit property, so no record gains a field.
2. N3: one self-contained HTML file. Markdown can follow if someone needs it.
3. X3: both formats, Spec Kit first.

## Sources

"Reopened" means Claude loaded the page on 2026-12-22 and found text supporting the claim. "Codex only" means it was not confirmed a second time.

| Ref | Source | Date | Check |
| --- | --- | --- | --- |
| S1 | [Linear Documents](https://linear.app/changelog/2026-12-03-linear-documents) | 2026-12-03 | Reopened (vendor claim) |
| S2 | [Linear Orbit launches](https://linear.app/changelog/2026-12-17-orbit-launches) | 2026-12-17 | Reopened (vendor claim) |
| S3 | [StrictDoc user guide](https://strictdoc.readthedocs.io/en/stable/stable/docs/strictdoc_01_user_guide.sdoc.html), JUnit XML section | 2026-12-11 (date from Codex) | Contents list only; does not confirm a link from a test result to a requirement |
| S4 | [Sphinx-Test-Reports](https://sphinx-test-reports.readthedocs.io/en/latest/index.html) and [property mapping](https://github.com/useblocks/sphinx-needs-demo/issues/62) | not shown; 2026-05-21 | Reopened |
| S5 | [reqstool 1.1.0](https://github.com/reqstool/reqstool-client/releases/tag/1.1.0) | 2026-11-29 | Codex only (repository and MIT license confirmed) |
| S6 | [OpenSpec #1967](https://github.com/Fission-AI/OpenSpec/issues/1967), [OpenSpec #381](https://github.com/Fission-AI/OpenSpec/issues/381), [GitLab requirements](https://docs.gitlab.com/user/project/requirements/) | 2026-09-24; 2025-12-21; not shown | Reopened |
| S7 | [Cursor forum request](https://forum.cursor.com/t/please-add-green-red-diff-highlights-to-plan-document/156122) | 2026-03-28 | Reopened |
| S8 | [Claude Code #17428](https://github.com/anthropics/claude-code/issues/17428) | 2026-01-11 | Reopened |
| S9 | [r/ChatGPTCoding thread](https://www.reddit.com/r/ChatGPTCoding/comments/1qaomxf/workflows_for_sharing_information_between_chatgpt/) | 2026-01-12 | Codex only |
| S10 | [ProductPlan export](https://support.productplan.com/exporting-your-roadmap) | not shown | Reopened |
| S11 | [airfocus shared views](https://help.lucid.co/hc/en-us/articles/43200662995092-Share-views-in-airfocus) | 2026-11-06 (date from Codex) | Reopened |
| S12 | [Jira Product Discovery Q&A](https://community.atlassian.com/forums/discussion/2375106/how-to-get-started-with-jira-product-discovery-webinar-recording-q-a) | not shown | Reopened |
| S13 | [Jira external sharing request](https://community.atlassian.com/forums/discussion/3015811/external-sharing-roadmap) | not shown | Reopened |
| S14 | [When Traceability Goes Awry](https://arxiv.org/abs/2206.04462); [traceability case study](https://d-nb.info/1174791950/34) | 2022-06-09; 2018-11-21 | Claude searched the text of both on 2026-12-23. The first did not study the root cause. The second reports unseen benefits as one challenge among several |
| S15 | [Decision record adoption study](https://phaidra.ustp.at/api/object/o%3A5493/get) | 2023-06-19 | Claude searched the text on 2026-12-23. It leaves the reasons for dropping decision records to future research |
| S16 | [OpenSpec discussion 169](https://github.com/Fission-AI/OpenSpec/discussions/169) | opened 2025-10-13 | Reopened |
| S17 | [Spec Kit #1527](https://github.com/github/spec-kit/issues/1527) | 2026-01-26 | Reopened (closed issue) |
| S18 | [Log4brains discussion 22](https://github.com/Thomvaill/log4brains/discussions/22) | 2021-01-26 | Reopened |

Statements about products without a reference come from the Codex runs and were not checked again. Most demand evidence is one person's request, which is a reason to test an idea and not proof of a market.
