# Research-to-delivery traceability

The central relationship in État-major is a navigable chain, in both directions:

**Research → Decision → Feature → Design → Code → Evidence**

Click a module to see which features it implements and why they were chosen. Click a feature to see its research, its intended architecture, its tasks, the existing code it touches, its progress and the acceptance criteria still open. This document defines the smallest model that makes that possible. Contracts for the code and evidence ends are in [VISUALIZATION-ARCHITECTURE.md](VISUALIZATION-ARCHITECTURE.md).

## Principles

- **Git is the durable store.** Research, decisions, features and tasks are Markdown with YAML frontmatter in the intent workspace. Generated code maps are local caches and are never the only record of a decision.
- **Research is not a task.** A finding may lead to a rejection, a postponement or a change of strategy. Those outcomes are kept so that people and agents do not re-propose evaluated ideas.
- **Provenance everywhere.** Each fact is `verified`, `inferred`, `ai-generated` or `human`. A well-written AI summary is still `ai-generated` until a person reviews it and its sources.
- **No invented sources.** A finding without a source URL and date is stored as `unsourced` and never counts as evidence. One exception, decided 2026-12-26: a person who opened an undated page may confirm it for one decision made on [advice](contracts/advice.md). The day is stored in that decision, and the finding stays `unsourced`.
- Keep it small. No database, and no schema beyond what these four records need.

## Layout

```text
workspace/
  research/0007-android-network-tools.md     # ResearchArtifact
  decisions/0012-add-latency-graph.md        # Decision
  features/netlens/0031-latency-graph.md     # Feature
  tasks/netlens/0042-...md                   # Task (existing contract)
  components/netlens.yaml                  # Reviewed component model
```

**Reference grammar.** Every cross-reference is `<kind>:<id>`. Project-scoped records use `<project>/<id>`, for example `feature:netlens/0031`, `task:netlens/0042`, `milestone:netlens/m3` and `component:netlens/ui.hostdetail`. Component IDs follow the [reviewed component contract](contracts/components.md). `research` and `decision` ids are global (`research:0007`, `decision:0012`). A finding inside research is `research:0007#f1`. Code references are prefixed by layer: `fp:n:<component>` or `fp:f:<path>` (Floorplan), `trail:<path>#<symbol>` (Trail). Loaders reject any other spelling.

File paths in code references are repository-relative. Trail paths may contain spaces. Use ASCII `/` between non-empty segments. Leading `~`, drive-letter prefixes, dot segments, backslashes and Unicode slash lookalikes are invalid.

**Minimum for Slice 1.** Each record needs an `id` and `status`. Research also needs a `title`, `provenance` and at least one source with a URL and date, with an exception for imported drafts described below. A Decision needs a `question` and, when approved, rejected or postponed, `decided_by: human`. A Feature needs a `project` and `title`. The planned status requires an approved linked Decision.

## Records

### ResearchArtifact

```yaml
id: 0007
title: What do Android network-tool users complain about?
question: Which gaps do users report in competing Android network tools?
project: netlens            # optional; may be cross-project
status: reviewed            # unreviewed | reviewed | superseded
provenance: ai-generated    # set by the importer; a human may reclassify per finding
collected_by: chatgpt       # tool or person that gathered it
collected_on: 2026-11-21
sources:
  - url: https://example.org/thread/123
    date: 2026-09-14
    kind: reddit            # reddit | github-issue | docs | article | store-review | ux | other
    evidence: firsthand     # firsthand | author | secondhand | opinion | unverified
findings:
  - id: f1
    text: Users report slow scans on large subnets.
    source: https://example.org/thread/123
    confidence: medium      # low | medium | high
    conflicts_with: [f3]    # optional
    capability: Subnet scan # optional, one line of at most 80 characters
  - id: f3
    text: The impact of slow scans on repeat users is unclear.
    evidence: unverified
unresolved:
  - Is the complaint specific to one competitor?
```

An imported feature request is a finding with an optional `request` key (`origin`,
`requested_on`, `same_as`); see [request intake](contracts/research-decision-proposals.md). An
`unreviewed`, `human` record that holds only requests may also have an empty `sources` list.

Findings without a `source` are allowed only with `evidence: unverified` and are shown as unsourced.
Imported findings with an undated URL keep it as `source` and also carry
`source_date_missing: true`. An `unreviewed`, `ai-generated` artifact may have
an empty `sources` list when the answer contains no dated citation.

### Decision

```yaml
id: 0012
question: Should NetLens add a live latency graph?
status: approved            # proposed | approved | rejected | postponed | superseded
decided_on: 2026-11-21
decided_by: human           # only a human records a decision
chosen: Add a live latency graph to the host detail screen.
alternatives:
  - option: Export CSV only
    why_not: Does not address the reported need to see trends.
rationale: Repeated firsthand complaints; competitors lack it.
evidence: [research:0007#f1]
features: [feature:netlens/0031]
revisit_on: 2027-03-01      # optional
```

A decision made on [advice](contracts/advice.md) also has `decided_name` and an `advice` block: the
recommendation, the case against it, and source checks labelled `ai` or `person`.

Rejected and postponed decisions are first-class and searchable. Before proposing a feature, check `decisions/` for the same question.

### Feature

```yaml
id: 0031
project: netlens
title: Live latency graph
problem: Users cannot see latency trends during a scan.
outcome: A graph of round-trip time per host over the last 5 minutes.
research_questions:        # optional, used by the manual research brief
  - How do similar tools present latency trends during a scan?
status: planned             # stored intent only: idea | researching | proposed | planned
priority: 2
research: [research:0007]
decisions: [decision:0012]   # approved/rejected/postponed come from the linked Decision
milestones: [milestone:netlens/m3]
tasks: [task:netlens/0042, task:netlens/0043]
acceptance:
  - id: a1
    text: Graph updates at least once per second.
  - id: a2
    text: Graph is covered by an automated test.
architecture:               # ArchitectureLink records
  - ref: component:netlens/ui.hostdetail # reviewed component this feature changes
    relation: modifies                 # new | modifies | uses
  - ref: fp:f:app/src/main/kotlin/net/Latency.kt
    relation: new
```

### ArchitectureLink

Embedded in a Feature or a Task, never a separate file. Stored fields: `ref` (layer-prefixed, see the grammar) and `relation` (`new`, `modifies`, `uses`); `provenance` is `human` unless stated. Nothing about built or planned is stored; it is computed against an indexed revision:

- `new`: ref absent is a **gap** (planned, not yet built); ref present is **built**.
- `modifies` or `uses`: ref present is **existing** (not evidence of progress); ref absent is **stale** (the link points at code that no longer exists, or was renamed; the rename reconciler in Phase 2 resolves renames, until then a rename reads stale).

In a Feature, `component:<project>/<id>` resolves against Git-backed component intent. Pass `--components` with a project YAML file or a directory of project YAML files. A present component is **existing** for any relation and the trace lists its paths and ancestor IDs, nearest parent first. An absent component is **stale**. Omit `--components` to leave these links **unverified**.

**Precedence.** A Feature's ArchitectureLinks are the authoritative statement of planned architecture. A Floorplan `plan.json` blueprint is a generated view of the `new` links (it cannot reference existing code); it is never edited as the source.

## Lifecycle

`Idea → Researching → Proposed → Approved → Planned → Implementing → Verified → Released`, plus the exits `Rejected` and `Postponed` from any step before Approved.

| Stage | Stored in the file? | How it is known |
| --- | --- | --- |
| Idea, Researching, Proposed | Yes (human intent) | The Feature file; Researching expects at least one ResearchArtifact |
| Approved, Rejected, Postponed | **Derived from the linked Decision**, which is the single authority | A Decision with `decided_by: human`. A Feature file may not say `planned` without an approved Decision |
| Planned | Yes | The human has created tasks from the approved Feature |
| Implementing | **Derived** | Linked work has a branch, commit or open or merged PR, and at least one linked task awaits acceptance |
| Verified | **Derived** | All linked tasks are accepted and merged with passing checks on the merge commit. A failing or pending head or merge check does not qualify. The Feature carries `accepted_by` and `accepted_on` (the same human-acceptance fields as tasks, added with the Phase 4 contract). Per-acceptance-item verification is an open question; until then the human states in the acceptance that the criteria are met |
| Released | **Derived** | A release or tag contains the merge commits |

Not every idea moves forward. Moving a Feature to Approved needs a human-recorded Decision; nothing auto-advances.

**Kanban mapping.** In Progress = branch or open draft PR; Review = open non-draft PR, or merged without acceptance; Done = `status: done` with acceptance; Blocked = stored status or unmet dependency. A task marked `done` with no PR evidence is shown Done but `unverified`.

**Tooling never decides for a human.** (`research review propose` and `decision propose` only print patches carrying a person's own inputs; they never write `reviewed`, `decided_by` or `decided_on`. See [the proposal contract](contracts/research-decision-proposals.md).) The importer, the UI and any agent write only `proposed`, `unreviewed` or `draft` values. They never write `approved`, `reviewed`, `decided_by`, `accepted_by` or `accepted_on`. A test enforces this. One exception, decided 2026-12-26: [`advice decide`](contracts/advice.md) prints a patch with a decided status from a person's own explicit answer. It never writes `reviewed`. Git author metadata cannot prove a human made a change; the trusted-family setup accepts that and designs no further mechanism.

## Two-way navigation (what the model must answer)

- **Module → why.** Given a file or symbol, find Features whose ArchitectureLinks reference it, then their Decisions and ResearchArtifacts. `etat-major trace` answers this for a code reference; see [Trace from code](#trace-from-code).
- **Feature → everything.** Research, decision, tasks, target components and files, progress rungs (see ProgressEvidence), open acceptance items, gaps and stale links.
- **Research → what it caused.** Decisions citing it, and the Features and code those led to, including rejected outcomes. `etat-major trace research:<id>` answers this; see [Trace from research or a decision](#trace-from-research-or-a-decision).
- **Decision → consequences.** Features, tasks and evidence; whether the original goal was met (the Verified stage compared with the stated outcome). `etat-major trace decision:<id>` lists the features, tasks and code links and leaves every outcome `unverified`; `etat-major progress` reports the evidence.

The minimum trace query, `etat-major trace feature:<project>/<id>`, prints that chain with provenance and marks each missing link `unverified` or `gap`.

### Trace from code

`etat-major trace REF --workspace D` accepts three code references: `component:<project>/<id>`, `fp:f:<path>` and `trail:<path>#<symbol>`. It lists each Feature that links the code, then that Feature's Decisions (rejected and postponed included) and ResearchArtifacts, each with status and provenance.

- **`direct`**: the Feature has an ArchitectureLink to exactly this reference.
- **`same_file`** (text: `same file, not this reference`): for a file or symbol, the link names the same path but not the reference itself: the symbol's file, a symbol in the file, or another symbol in the same file. It needs no component model.
- **`derived`**: only the component model given with `--components` connects the two. A component matches links to files, and to symbols in files, that it owns. A file or symbol matches links to the component that owns its path. The output names that component.

Ownership follows the [component contract](contracts/components.md): the most specific component owns a path, so parent and child components are not matched, and a tied path has no owner and is listed as tied. Component paths belong to one repository, so a component matches file and symbol links only in its own project's Features. File and symbol references carry no project, so a `direct` or `same_file` match can come from any project. A file or symbol never matches links to other files, even in the same component; trace the component to find those.

The code reads `existing` or `missing` against the matching input (`--graph`, `--trail` or `--components`) and `unverified` without it. Component matches read `unverified` when no component model covers the query. For a component, that means its project has no model, or a linked path cannot be expressed in it. For a file or symbol, it means that no supplied component owns or ties for the path, that a model cannot express the path, or that a Feature links a component of a project whose model was not supplied, because that component might own the path. Derived matches that were found are still listed. Code that no Feature links prints `no feature references this`.

### Trace from research or a decision

- `etat-major trace research:<id> --workspace D` prints the research, every Decision that cites it (rejected and postponed included), and the Features those Decisions link to. Features that cite the research themselves are listed too.
- `etat-major trace decision:<id> --workspace D` prints the Decision, the research it cites and the Features linked from either side.

Each Feature shows the link that brought it in, with the status of that record, so a Feature linked only to a rejected Decision is visible as such. It also shows its stated outcome, architecture links and tasks. Architecture states follow the same rules as a feature trace. Research keeps its `unreviewed` and `unsourced` labels. The outcome is always `unverified`, because this command reads intent and not evidence, and only a person can judge whether the goal was met.

Feature–Decision links are read from either record, and the workspace and trace warn when only one side lists the link.

Validation processes at most 2,000 entries per directory, including the `features/` directory itself. It reports unexpected directories without scanning their contents. `etat-major workspace validate --workspace D` reports all detected issues. Other workspace commands retain up to 200 validation issues and report the additional count. Each text `invalid:` line is limited to 512 characters after escaping. See the [CLI JSON contract](contracts/cli-json.md) for structured results.

### CLI exit codes

- `0` for success, including traces with warnings or unsourced findings, code that no feature references, and research or decisions that led to nothing.
- `1` for missing, stale or gap trace items, code missing from a supplied input, or workspace validation issues.
- `2` for usage errors, including malformed references, unknown features, research and decisions, missing or invalid workspace directories, and unavailable or invalid Floorplan graphs.

## Manual ChatGPT research handoff

ChatGPT is the preferred external research and brainstorming partner, especially for Reddit, which Claude's search tools cannot reliably reach. The workflow uses **manual copy and paste** across the research boundary. The external tool searches and brainstorms. État-major prepares the brief, imports a draft and validates proposed roadmap records.

1. **Brief.** `etat-major research brief feature:<project>/<id> --workspace D --out FILE` writes a Markdown prompt file. It contains the Feature's project context, the specific questions, the sources to examine (Reddit, GitHub, documentation), and the required answer format below. For project-wide competitor research, use `research brief project:<project>` with the same flags; `--type comparison` or `--type market` selects a feature-comparison or market brief. It reads the project vision and asks for separate findings and draft features and milestones. The loopback Discover page and the Paseo plugin also present project briefs for review. The command refuses to write if it detects sensitive content.
2. **Human review.** You read the brief and decide what leaves your machine. Nothing is sent by État-major.
3. **Paste into ChatGPT**, then copy its answer.
4. **Import.** `etat-major research import FILE --workspace D --id NNNN` parses the answer into a draft ResearchArtifact with `status: unreviewed` and `provenance: ai-generated`. Items without a URL and date are flagged `unsourced`. Source URLs are stored verbatim after credential checks. Trace output omits URL credentials, query strings and fragments.
5. **Review and approve.** You check the sources, fix classifications (firsthand, author, opinion) and mark the artifact `reviewed`. Only then may it back a Decision.
6. **Propose roadmap changes.** Run `research roadmap-preview PROPOSALS.json --project PROJECT --workspace D` to preview new feature and milestone files. Check and apply the selected patch on a branch for review. A human records any Decision and decides which work to adopt.

The brief and importer use the [manual research answer format](contracts/research-answer-format.md).

The importer does not check that a URL is real or says what is claimed. That check is the reviewer's job, which is why imported research is never `verified` automatically.

## Example: a NetLens feature

1. Research competing Android networking tools via the brief; import and review the answer (ResearchArtifact 0007).
2. Compare against existing capability using the Understand view of NetLens.
3. Record a Decision to add a latency graph, with rejected alternatives.
4. Draft the Feature with acceptance criteria and a Floorplan blueprint (planned components).
5. Approve it; create tasks.
6. Follow commits, checks and releases through ProgressEvidence.
7. At Verified, compare the delivered result with the Feature's `outcome`.
8. From any of these, navigate to the others.
