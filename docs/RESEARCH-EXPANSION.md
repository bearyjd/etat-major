# Proposal: deeper market, feature and UX research with milestone checkpoints

Status: proposal for maintainer review; it is not decided as a whole. The maintainer approved the scope of A1 and A2 on 2026-12-22. Both are implemented and not yet released: `research brief project:<id> --type comparison` or `--type market`, and the optional `capability` field on findings (see the [answer format](contracts/research-answer-format.md)). The maintainer approved the scope of B2 and C1 on 2026-12-22. Both are implemented and not yet released: the loopback Planning page lists milestones without checkpoints and checkpoints that no task links to, and the Discover page groups `ux` findings by the features whose records cite them. C1 groups by feature only, because no record links a finding to a screen. Two other changes are implemented and released: A3 (the `ux` finding kind and the UX review section of the project brief) and B1 (milestone checkpoints) in v0.6.0, with proof-derived checkpoint states in v0.7.0; the feature brief gained the checklist in v0.6.2. The sections below are the proposal as written before that work. Governing rules: [CLAUDE.md](../CLAUDE.md) items 1, 4, 5b, 5c and the [traceability model](TRACEABILITY.md).

## Request

Go deeper on feature comparison and market research, help generate roadmaps and plan milestones and checkpoints from them, and add a best-practice analysis of UI, UX and workflow ergonomics. The request also asked for État-major to call Codex and Anthropic models to do the searching.

## What already exists

- `research brief project:<id>` writes a competitor brief with the vision, goals, existing features, decisions and milestones. It asks for claims labelled Shipped, Publicly announced, User requested or Inferred, feature proposals, and Now, Next and Later milestones with acceptance checks.
- `research import` accepts findings with source URL, date, kind and evidence strength. Findings without a source are `unsourced`. Imported research is `unreviewed`.
- `research roadmap-preview` validates proposed features and milestones and prints a Git patch. Nothing is applied automatically.
- Discover shows decisions, research and copyable briefs. Planning shows Now, Next and Later.

## Gaps

1. No structured **feature comparison**: findings are free text, so a product-by-capability matrix cannot be built or checked.
2. No **market research** brief: users, segments, pricing and positioning are not asked for.
3. No **UI, UX and workflow ergonomics** brief or record kind. UX findings would be mixed into feature findings.
4. Milestones carry an outcome but no **checkpoints**: the dated or evidence-based steps inside a milestone, each with the proof that closes it.

## Proposed changes that fit the current rules

Each change is a manual-handoff step. The person pastes the brief into ChatGPT, Codex or Claude, reviews the answer, and imports it. État-major makes no model call.

| # | Change | Contract impact |
| --- | --- | --- |
| A1 | Feature-comparison brief for a project. It asks for a table of products against capabilities, each cell citing a source and labelled Shipped, Announced, Requested or Inferred. | Adds an optional `capability` field to a finding. Tests first. |
| A2 | Market brief covering users and jobs, segments, pricing and positioning, with the same labels. | New brief text only. |
| A3 | UI, UX and workflow brief. It asks for best-practice sources (platform guidelines, accessibility standards, published usability research), the specific screens or flows to review, and what breaks. | Adds kind `ux` to finding Kind. Tests first. |
| B1 | Checkpoints on milestones. Each checkpoint has an id, a title and the evidence that would close it (commit, PR, check, release or human acceptance). It stays `unverified` until proven. | Extends the roadmap proposal JSON and the Milestone record. Tests first. |
| B2 | A planning check that lists milestones without checkpoints and checkpoints without a way to prove them. | Read-only. |
| C1 | In Discover, group UX findings by the feature or screen they affect, with their sources and review status. | View only. |

A checkpoint is never closed by an agent's estimate. Only the evidence rules in CLAUDE.md item 3 close it.

## What needs a rule change (not proposed for now)

Having État-major call Codex or an Anthropic model itself would conflict with CLAUDE.md items 1, 4, 5b and 5c: no background research agent, no automatic sending, no queued agent work, and no handling of model credentials. The nearest allowed form is the optional Phase 6 hand-off, which runs only on an explicit human click per action, stores nothing about the request beyond an ExecutionLink, and sets no credential-bearing environment overrides. Decided 2026-12-18: the separate Paseo plugin may send a brief to a Paseo agent session on one explicit click per run (items 4 and 5c amended; see [BRIEF-HANDOFF](BRIEF-HANDOFF.md)). État-major itself still makes no model call and holds no credential.

## Decisions for the maintainer

1. Accept A1 to A3, B1, B2 and C1 as the scope, or trim it?
2. Should `ux` be a Kind value or a separate research record type?
3. Should checkpoints live inside the milestone file or as their own records?
4. Do you want a Phase 6 amendment proposal for a click-to-run hand-off?

## Order if accepted

A3 and B1 first, each with its contract tests. A1, A2, B2 and C1 follow. Re-run the real-data smoke check after each contract change.
