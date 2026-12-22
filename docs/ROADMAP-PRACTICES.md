# Proposal: brainstorming and roadmap practices from existing tools

Status: proposal for maintainer review; it is not decided as a whole. Parts of it are built, as noted under [Proposed next steps](#proposed-next-steps). Survey date: 2026-12-12.

## Direction

The maintainer's stated north star (2026-12-12): État-major is about brainstorming and building roadmaps and milestones. [CLAUDE.md](../CLAUDE.md) and the [architecture document](VISUALIZATION-ARCHITECTURE.md) still describe a wider product with Understand and Progress views. They govern until the maintainer amends them. This page does not change any rule.

## What was checked

Stars and licenses were read from each repository on the survey date, including the LICENSE file where GitHub showed none. The workflow descriptions come from each project's README or skill files, read by a research agent. They were not run, and a person has not re-checked them.

| Project | Stars | License | What it produces | How completion is shown |
| --- | --- | --- | --- | --- |
| [obra/superpowers](https://github.com/obra/superpowers) | 336,756 | MIT | Brainstorming, then an approved design doc, then a checkbox plan per feature | Fresh verification output in the session, not stored |
| [github/spec-kit](https://github.com/github/spec-kit) | 155,316 | MIT | Constitution, then spec, plan and tasks per feature, with a capped clarify step | A code-versus-spec check by the agent, task checkboxes |
| [Fission-AI/OpenSpec](https://github.com/Fission-AI/OpenSpec) | 76,952 | MIT | A folder per change (proposal, specs, design, tasks) that is archived into living specs | Agent-ticked task list |
| [bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD) | 56,581 | MIT text, trademark notice | Initiative, epic and story files, briefs and PRDs | A person marks work done after review and tests |
| [anthropics/knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins) (product-management) | 37,938 | Apache-2.0 | Brainstorming modes, specs, a Now/Next/Later roadmap with prioritization methods | Self-reported, or the connected tracker's status |
| [eyaltoledano/claude-task-master](https://github.com/eyaltoledano/claude-task-master) | 28,617 | MIT with the Commons Clause | A task list parsed from a PRD | A status field and a test-strategy text, no link to evidence |
| [open-gsd/gsd-core](https://github.com/open-gsd/gsd-core) | 12,225 | MIT | Roadmap with milestones and phases, numbered requirements, per-phase decisions | Atomic commits, an agent-run verification file, a PR on ship |

Also read less closely: Anthropic's `doc-coauthoring` skill (5 to 10 questions, then section-by-section drafting and a fresh-reader test), `deanpeters/Product-Manager-Skills` (CC BY-NC-SA 4.0) and `snarktank/ai-dev-tasks` (Apache-2.0, last push 2025-11-05).

## What the survey shows

- None of them keeps research, decisions, milestones and evidence in one linked Git record. That chain is État-major's gap to fill.
- Most have no milestone layer. The unit is a feature or a change. Only GSD Core has explicit milestones and phases.
- Completion is mostly a checkbox ticked by the agent. GSD Core comes closest to evidence, but its verification is agent-run, and it orchestrates agents, which [CLAUDE.md](../CLAUDE.md) item 4 forbids here.
- Task Master (Commons Clause) and Product-Manager-Skills (non-commercial) have licenses that make copying their text risky in an AGPL repository. Reimplementing a pattern is fine. Copying text is not.

## Practices worth adopting

Each practice fits the existing rules. They work through the manual handoff and a human decision, so État-major still runs no model.

| # | Practice | Seen in | Fit in État-major |
| --- | --- | --- | --- |
| 1 | The researcher proposes two or three approaches with trade-offs, and a person picks one | superpowers, Anthropic PM plugin (5 to 7 options) | The project and feature briefs ask for approaches. Adoption stays a human Decision. |
| 2 | A capped list of clarifying questions before the proposals, kept separate from the importable findings | spec-kit (at most 5), doc-coauthoring | A short questions section in the briefs. Answers go back into the next brief. |
| 3 | A go, clarify or stop outcome | spec-kit assess | Already covered by Decision statuses `approved`, `rejected` and `postponed`. |
| 4 | Numbered requirements checked against the plan | GSD Core | Feature acceptance IDs exist. A later check can list acceptance items no checkpoint covers. |
| 5 | A person marks work done | BMAD | Already a hard rule. Checkpoints never close themselves. |
| 6 | Now, Next and Later horizons and a prioritization rationale (RICE, MoSCoW or ICE) | Anthropic PM plugin | Horizons exist. A brief can ask for a stated rationale with sources. It is not a stored score. |
| 7 | Fold a finished change into the living record | OpenSpec | Later. Needs a decision on what "living" means here. |
| 8 | A UI, UX and workflow checklist per screen or flow | see below | Part of the project brief (change A3 is merged). |

Not adopted: agent-run verification as proof of completion, agent-ticked checkboxes as progress, and any tool that starts agents.

## UI, UX and workflow checklist

A brief can ask a researcher to apply these to a named screen or flow, with a pass, fail or n/a and evidence for each. Anything not tested on a real device is `unverified`. Sources were fetched on 2026-12-12. The Material 3 and Apple pages could not be read, so no item cites them.

1. State the user, the task and the start and end of the flow. For each step, ask whether the user will try the right goal, notice the control, understand its label and see progress. Log every no. (NN/g, [Cognitive Walkthroughs](https://www.nngroup.com/articles/cognitive-walkthroughs/), 2022-02-13)
2. After every action, is there feedback on status: loading, saved, failed or stale? (NN/g, [10 Usability Heuristics](https://www.nngroup.com/articles/ten-usability-heuristics/), last reviewed 2024-01-30)
3. Do labels use the user's words rather than internal terms? (same)
4. Can an action be undone or cancelled, and are risky actions confirmed? (same)
5. Is everything needed for a decision on the screen, with nothing to remember from another screen, and no content competing with the main task? (same)
6. Do error messages say what went wrong and how to recover? (same)
7. Touch targets are at least 48dp on Android (WCAG 2.2 minimum is 24 CSS px). ([Android: Make apps more accessible](https://developer.android.com/guide/topics/ui/accessibility/apps), no date shown; [WCAG 2.2](https://www.w3.org/TR/WCAG22/) criterion 2.5.8, 2024-12-12)
8. Text contrast is at least 4.5:1, or 3:1 for large text, and state is never shown by color alone. (Android pages above)
9. Every drag, swipe or long-press has a tap or accessibility-action alternative. (WCAG 2.5.1 and 2.5.7; [Android: Principles](https://developer.android.com/guide/topics/ui/accessibility/principles), no date shown)
10. Raise the system font size and rotate the device. Text stays readable and the layout does not clip or overlap. (WCAG 1.4.4, 1.4.10 and 1.3.4)
11. With TalkBack on, every control is reachable with a short, unique label, headings are marked and alerts are announced. ([Android: Test accessibility](https://developer.android.com/guide/topics/ui/accessibility/testing), no date shown)
12. Data the user already gave is not asked for again, and help sits in a consistent place. (WCAG 3.3.7 and 3.2.6) When several reviewers take part, each does their own pass and the results are merged afterwards. ([NN/g, How to Conduct a Heuristic Evaluation](https://www.nngroup.com/articles/how-to-conduct-a-heuristic-evaluation/), 2023-06-25)

The System Usability Scale needs real participants, so a brief should offer it only as an optional follow-up. The accessibility skill in Anthropic's `knowledge-work-plugins` targets web pages and WCAG 2.1. It is a method reference only.

## Proposed next steps

1. Done (2026-12-12): the goals in [CLAUDE.md](../CLAUDE.md) and the architecture document now state the north star.
2. Done: the project brief asks for approaches, clarifying questions, a prioritization rationale and the UX checklist (practices 1, 2, 6 and 8). The feature brief asks for approaches, clarifying questions and the same UX checklist (practices 1, 2 and 8); it carries no roadmap JSON or prioritization rationale.
3. Done in the plugin repository: milestone checkpoints and UX finding labels ([plugin PR #61](https://github.com/bearyjd/paseo-etat-major/pull/61)), released in [plugin v0.9.6](https://github.com/bearyjd/paseo-etat-major/releases/tag/v0.9.6).
4. Practice 4 (acceptance items no checkpoint covers): build later, as a read-only list in the planning export with no stored status. Wait for the first real milestone with checkpoints. Design proposal: [ACCEPTANCE-COVERAGE.md](ACCEPTANCE-COVERAGE.md).
5. Practice 7 (fold finished work into the living record): not planned. It would rewrite records that Git already versions and could blur human decisions with derived data. Reopen only for a concrete need.
