# Portfolio page

Status: the maintainer approved the scope of this item on 2026-12-22. It is implemented and not yet released. No other decision is recorded here.

View 4 of the [architecture](VISUALIZATION-ARCHITECTURE.md) and Phase 6 of the [roadmap](VISUALIZATION-ROADMAP.md) name a portfolio page. This is its smallest useful form: one read-only page that shows every project of the configured workspace. Movement over time is not shown.

## What it shows

`GET /portfolio` on the loopback server (`etat-major serve`) has one card per project:

| Part | Source |
| --- | --- |
| Vision | The `vision` text of `visions/PROJECT.md`, cut at 256 characters |
| Milestones | Now, Next and Later, with id, target date, outcome and checkpoint states |
| Blocked tasks | Tasks whose derived board state is `blocked`, with the unmet dependencies |
| Record errors | Problems in the project's features, tasks, milestones and vision |

A project is any valid identifier that names a folder under `features/`, `tasks/` or `milestones/`, or a file in `visions/` or `components/`. A project with no records, or with only invalid ones, therefore still has a card. The configured project comes first and the others follow by name. The order is not a ranking.

## Evidence

The server takes evidence for one project (`--project`).

- **Configured project:** the card reuses the progress and roadmap objects of its Planning page, so the states cannot differ.
- **Other projects:** states are derived with no evidence source. Checkpoints that need a commit, pull request, check or release read `unverified`, and the page says why. A configured recording that names another project's task is not used.
- **Acceptance:** it is part of the task record (`done` with `accepted_by` and `accepted_on`), so an `acceptance` checkpoint can read `proven` in any project, as it would on that project's own Planning page.

## Limits

| Limit | Value |
| --- | --- |
| Projects | 50, the configured one always included |
| Milestones, blocked tasks, record errors | 20 each per project, Now before Next before Later |
| Page | 256 KiB, like Discover and Understand |

Every cut leaves a notice. If the page is too large, the largest card is shortened first: it loses outcomes and checkpoints, then its rows, but keeps its error count. Existing file, directory and roadmap caps still apply.

## Snapshot and safety

- The page uses the read of the workspace that Planning uses, at startup and on update. Vision files are read right after it. **Update Portfolio** (`/portfolio-refresh`, with the same token) updates every page.
- The refusal rule is Planning's, unchanged. A new error in the configured project's features, tasks or milestones, or in shared records, keeps the previous snapshot. A new error in another project is shown on its card and refuses nothing.
- The refusal rule does not check visions, although Planning reads the configured one for its diagrams, so a vision problem refuses nothing in any project, the configured one included. The update succeeds, and the card says that the vision could not be read and counts it as a record error.
- Record text is redacted and escaped as on Planning. There is no script, and the page keeps the policy without `script-src` even when Planning draws diagrams. Symlinks are not followed, and problems in shared records are counted without their names.

## Left out

No ranking, score, percentage or cross-project total. No CLI command and no JSON: `/project.json` and `export planning` are unchanged. Component files are not validated on this page. Evidence for several projects at once would need new configuration and its own decision.
