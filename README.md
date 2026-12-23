# État-major

A self-hosted visual product-development workspace. It connects **why** you are building something (research and decisions), **what exists** (how the code works), **what should exist** (features, roadmap, planned architecture) and **how you are getting there** (evidence), so you can move along **Research → Decision → Feature → Design → Code → Evidence** in either direction. It is useful with no agent running.

**Current core release: [v0.8.0](https://github.com/bearyjd/etat-major/releases/tag/v0.8.0).** The CLI reads local Git and recorded artifacts for trace, progress, indexing and Gradle drift. On `main`, not yet released, `trace` also takes a component, file or symbol reference and lists the features, decisions and research behind it, or a research or decision reference and lists what it led to, and `milestone closeout` compares a milestone's approved wording with the records and evidence now. `research import --preview`, `research review propose`, `decision propose`, `milestone propose` and `record propose` turn a bounded proposal for one milestone, task or feature into a Git patch and write nothing; the Planning export carries the `revision` a proposal sends back so a changed record is refused as stale. The optional loopback server provides read-only Planning, Fleet, Discover and Understand views. The [Paseo plugin v0.9.0](https://github.com/bearyjd/paseo-etat-major/releases/tag/v0.9.0) adds a native project research brief alongside Planning, Discover and Milestones.

Direction: [docs/VISUALIZATION-ARCHITECTURE.md](docs/VISUALIZATION-ARCHITECTURE.md). Plan: [docs/VISUALIZATION-ROADMAP.md](docs/VISUALIZATION-ROADMAP.md). Traceability model: [docs/TRACEABILITY.md](docs/TRACEABILITY.md). Tool choices: [docs/TOOL-EVALUATION.md](docs/TOOL-EVALUATION.md). [docs/SPEC.md](docs/SPEC.md) is the earlier agent-command-center design, partly superseded. Research notes: [docs/RESEARCH.md](docs/RESEARCH.md).

## Four connected views

1. **Discover (why):** market research, competitors, pain points, evidence, alternatives, decisions (including rejected ones) and feature proposals.
2. **Understand (what exists):** an architecture map and function-level code graph with source navigation. Verified, inferred and AI-generated information are always labelled apart.
3. **Design & Build (what should exist):** vision, approved features, a Now/Next/Later roadmap, Kanban, dependencies, diagrams and planned-architecture blueprints, linked to the code they touch.
4. **Progress (how we are getting there):** commits, pull requests, checks and releases mapped to features and milestones. Every completion claim links to proof or reads `unverified`.

## From research to a roadmap

1. Generate a feature or project brief in [Discover](docs/PLANNING.md#discover-page) or with `etat-major research brief`. Paseo plugin v0.9.0 can generate and copy the project brief.
2. Review the brief and paste it into your external research tool. The project brief asks for sourced competitor findings, feature ideas and draft Now, Next and Later milestones.
3. Check the returned sources. Use `research import` to save unreviewed findings and `research roadmap-preview` to generate a patch for Git review. See the [answer format and proposal contract](docs/contracts/research-answer-format.md).

To repeat this loop on another repository, follow the [loop playbook](docs/LOOP-PLAYBOOK.md). For rollout, the research-to-roadmap pilot and remaining verification, see the [delivery roadmap](docs/DELIVERY-ROADMAP.md).

## What it is not

Not a terminal, a coding-agent runner, a scheduler or a general project-management tool. Interactive agent sessions belong to the [Paseo](https://paseo.sh/) session host and unattended runs to [Meute](https://github.com/bearyjd/meute); both are optional and separate. Architecture maps come from [Floorplan](https://github.com/haydenschmitty/floorplan) and function-level structure from Trail, both through replaceable read-only adapters. Code analysis is reused, not rebuilt. External research uses a manual ChatGPT handoff that you review. Durable intent lives in Git as Markdown, YAML and Mermaid.

## Principles

- Git holds intent. A rebuildable cache holds derived data and is never authoritative.
- Progress comes from evidence (commits, PRs, checks, tests, releases, human acceptance), never from an agent's own estimate.
- Never store, proxy or pool Claude or Codex credentials, and never switch accounts to dodge limits.

## Working in this repo

Read [CLAUDE.md](CLAUDE.md) first. Keep personal paths, hostnames and keys out of the repo.

## Install

Until the first PyPI release, install from a source checkout of a tag
([docs/RELEASING.md](docs/RELEASING.md)). **Available only after the first publish:**

```sh
uv tool install "etat-major[web]"   # CLI plus the browser views
uv tool install etat-major          # the CLI alone (enough for the Paseo plugin)
uv tool install --force "etat-major==X.Y.Z"   # roll back to a known version
```

## Releases

[CHANGELOG.md](CHANGELOG.md) lists the changes in each version and states the versioning policy. [docs/RELEASING.md](docs/RELEASING.md) says how a release is made.

## License

[AGPL-3.0](LICENSE).
