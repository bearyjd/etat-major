# État-major (working title)

**North star (maintainer, 2026-12-12): État-major is about brainstorming and building roadmaps and milestones.** Judge priorities by that first; the views below serve it. See [docs/ROADMAP-PRACTICES.md](docs/ROADMAP-PRACTICES.md).

Self-hosted visual product-development workspace with four connected views: Discover (why we build: research, decisions, feature proposals), Understand (what exists: architecture and code maps), Design & Build (what should exist: features, roadmap, planned architecture) and Progress (how we are getting there, with evidence). The central chain is Research → Decision → Feature → Design → Code → Evidence, navigable both ways. It is useful with no agent running. It is not a terminal, a coding-agent runner, a scheduler or a general project-management platform. Public repo, AGPL-3.0, French naming for projects. Owner: the repo maintainer.

Governing documents: [docs/VISUALIZATION-ARCHITECTURE.md](docs/VISUALIZATION-ARCHITECTURE.md) (design, contracts, trust model), [docs/TRACEABILITY.md](docs/TRACEABILITY.md) (research-to-delivery model, ChatGPT handoff), [docs/TOOL-EVALUATION.md](docs/TOOL-EVALUATION.md) (Floorplan, Trail, Understand Anything) and [docs/VISUALIZATION-ROADMAP.md](docs/VISUALIZATION-ROADMAP.md) (phases). They win over [docs/SPEC.md](docs/SPEC.md), whose control-plane, router, runner and phase plans are superseded. If this file and the architecture document disagree, the architecture document wins; tell the maintainer.

## Product goals (judge every decision against these)
0. Brainstorm and plan: turn research and decisions into roadmaps, Now/Next/Later horizons and milestones with proof-typed checkpoints, through the research handoff (copy by hand, or one click to a Paseo session; see `docs/BRIEF-HANDOFF.md`). Everything below supports this.
1. Discover: persistent, attributable research and decisions (including rejected ones) linked to features, so evaluated ideas are not proposed again.
1b. Understand: a verifiable map of how each repository works, with provenance and coverage limits always visible.
2. Build: a Git-backed roadmap and board linked to the code it touches.
3. Progress: completion shown only through evidence (commits, PRs, checks, tests, releases, human acceptance), otherwise `unverified`.
4. A second user later, under their own logins, once credential isolation is verified in the session-host deployment (Paseo for the current rollout; see the architecture document). État-major itself handles no credentials.

## Hard constraints
1. Never store, proxy, harvest or pool Claude or Codex credentials. Never switch accounts to dodge limits. Configuration refers to secrets by pointer (an env var name or path), never by value.
2. Git holds durable intent (Markdown + YAML frontmatter, Mermaid). Derived data lives in a rebuildable cache that is never authoritative. Stored task statuses are only `draft`, `ready`, `blocked`, `done`; In Progress and Review are derived from Git and PR evidence. Only a human records acceptance for `done`.
3. Every completion claim links to a commit, PR, check, release or human acceptance. Without proof it is `unverified`. Never use an agent's self-estimate as progress.
4. Never run, schedule or queue agent work. The session host (the tool that owns interactive agent sessions; Codeman is the legacy host) owns interactive sessions and Meute owns unattended runs. Exactly one scheduler owns any job. État-major itself (the core, the CLI and the loopback pages) starts and queues nothing. A later optional hand-off (roadmap Phase 6) may call their documented interfaces (roadmap Phase 6) only on an explicit human click per action, stores nothing about the request beyond an ExecutionLink, and never sets credential-bearing environment overrides. Decided 2026-12-18, the one exception: the separate Paseo plugin may send a research brief to a Paseo agent session (Codex or Claude, under the person's own login) through Paseo's documented interface, on one explicit click per run, after the full brief text and the target session are shown. Never automatic, scheduled, repeated or in the background. The plugin never passes `env` or any credential when it creates or messages a session, and it does not read the reply. A send queues behind any running turn (`queue`), never `interrupt` or `steer`. Creating a session is a separate action that needs its own click showing the provider, working directory and prompt. See `docs/BRIEF-HANDOFF.md`.
5. The core must work with no session host, no Meute, no live Floorplan service and no running agent.
5b. Research and decisions live in Git as Markdown. AI-produced research is `ai-generated` and `unreviewed` until a person checks its sources; a finding without a source URL and date is `unsourced`. Never invent threads or citations. Only a human records a Decision. Check `decisions/` before proposing a feature.
5c. ChatGPT is the preferred external research partner, especially for Reddit. For ChatGPT the handoff is manual: État-major writes a brief, the human reviews and pastes it, and brings the answer back for review. No automatic sending, no scraping of ChatGPT sessions, no undocumented API, no background research agent. The separate path (decided 2026-12-18, see constraint 4) is a one-click-per-run send of the brief to a Paseo agent session through Paseo's documented interface. It is never ChatGPT web, never scheduled, and the answer still returns through `research import` and human source review. Nothing becomes reviewed, accepted or a Decision without a person's own action.
5d. GitHub evidence is recorded, not fetched, by État-major. The core reads only the recorded `prs.json` and `releases.json`, calls no GitHub API and holds no token. The capture script is implemented (`scripts/record_github.py`): a human may run the narrow capture script described in the `AGENTS.md` exception, which uses the person's own `gh` login and stores no credential.
6. Reuse existing analysis tools; do not build or run a second engine without a demonstrated gap. Floorplan (architecture layer) and Trail (symbol layer) are read through versioned, read-only adapters with pinned versions and checked schema markers; never fork or modify them, never run their model-backed steps, and never run `trail init`. Understand Anything is not an indexer here. Index a copy or worktree, never write into a source repository, and never run `trail init`.
7. Untrusted content (repo Markdown, Mermaid, AI-generated text) is sanitized before rendering and labelled by provenance.
8. Public repo hygiene: no personal paths, hostnames or keys in code or docs; config files plus a seeded demo workspace.

## Trust model
First deployment is a trusted family on one machine over loopback or a private network. No per-user containers or Unix accounts at first. Open risk: Codeman (legacy) multi-user mode shares one OS account and one Claude login by default, and credential isolation must be verified for whichever session host is used. Do not add a second user until credential isolation is verified end to end and account eligibility is confirmed. See "Security and trust" in the architecture document.

## Phases
See the [visualization phases](docs/VISUALIZATION-ROADMAP.md), [delivery roadmap](docs/DELIVERY-ROADMAP.md) and [current handoff](docs/NEXT.md). The core ships local and recorded-data CLI exports, loopback Planning, Fleet, Discover and Understand views, project and feature research briefs, draft import and roadmap patch preview. The separate Paseo plugin consumes the exports for Planning, Discover and Milestones and offers an explicit handoff to existing sessions, plus a one-click-per-run send of a research brief to a Paseo agent session (decided 2026-12-18; sent since plugin v0.11.9). The core and CLI make no network calls. Real-data checks and the remaining human acceptance gates are linked from the handoff.

## Build vs adopt (as of 2026-11-21; verify each license in its own repo)
- Architecture layer: a reviewed component model kept in Git (seeded from Gradle modules and Trail scopes) is the source of truth. Floorplan (MIT, pre-1.0, `graph.json` not a stable contract) is an optional deterministic provider of file-level import links only; its model-written layer and blueprints are advisory. Function-level graph: Trail. Understand Anything: skip. See `docs/TOOL-EVALUATION.md` and `docs/FLOORPLAN-PROOF.md`.
- Graph UI: start from Floorplan's generated viewer for architecture; Cytoscape.js (lean) over React Flow for overlays and the function layer; Mermaid for diagrams. Confirm in roadmap Phase 2.
- Phone terminal and voice: the session host (separate; Codeman is the legacy host). Herdr is a candidate only if needed later.
- Task format: our own contract (see `docs/spikes/phase1-spike.md`); Backlog.md is a reference only.
- Avoid: Vibe Kanban (maintainer status doubtful, unverified), amux (Commons Clause), Agent Kanban (FSL), account switching or pooling.

## Open questions
Quality and cost of an LLM-written Floorplan architecture layer; Floorplan schema stability; cache format (SQLite or JSON); language coverage beyond Python; large-repository limits; the session-host deep link that works on a phone; the live schema of Meute's `inbox.py dump`; the second user's CLI, account eligibility and credential isolation; repo name, license header and demo workspace. Re-read Anthropic's current terms before any release; they changed several times in 2026.

## Related projects (separate; connect through the four contracts)
Session host (interactive sessions; Codeman is the legacy host), Meute (unattended runs), Floorplan (architecture maps), Trail (code index), ChatGPT (manual research), Git and GitHub (source of truth). Contracts: RepoIndex, ProjectIntent, ProgressEvidence, ExecutionLink, ResearchArtifact, Decision, Feature, ArchitectureLink.

## How to work in this repo
- Small, reviewable steps; tests first with every contract change.
- Reddit research must go through ChatGPT (manual handoff) or Codex, not Claude's own search (it cannot reach Reddit). The Codex path may be a click in the Paseo plugin (the brief send shipped in v0.11.9; constraint 4). See the `reddit-via-codex` skill.
- Keep secrets, hostnames and personal paths out of the repo.
