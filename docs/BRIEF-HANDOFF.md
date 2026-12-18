# Proposal: hand the research brief to an existing agent session with one click

**Status: proposal for maintainer review. Nothing in this document is built.** It changes no code, no contract and no rule. The maintainer chooses an option in section 5 before any implementation starts. The maintainer asked on 2026-12-18 for this to be on the roadmap and ran the first real loop by hand.

## 1. Goal

Today the loop is manual end to end: the Paseo plugin (or `etat-major research brief`) writes a project or feature brief, the person copies it, pastes it into ChatGPT, saves the answer and brings it back for `research import`. The goal is to shorten the first hop on a phone: from the generated brief to a research agent in the right workspace, on a single deliberate tap, without giving up any of the safeguards that the manual hop provides.

## 2. What exists today

Checked on 2026-12-18 against this repository and the plugin's `main` (v0.11.6).

| Piece | What it does today |
| --- | --- |
| Project and feature briefs | Generated locally by `etat-major research brief` and shown with copy in Discover and in the plugin. Nothing is sent anywhere. |
| Task session handoff (plugin) | Opens an existing Paseo session that carries the label `etat-major-task=<project>/<task>` and returns to the task from the sidebar. It **navigates only**: it sends no text to the session and starts nothing. |
| ExecutionLink contract | The recorded link between a task and a session. See `docs/contracts/execution-links.md`. |
| Research import | `etat-major research import` turns `### F<n>` finding blocks into `unreviewed`, `ai-generated` research in Git. It is a command the person runs. |

## 3. Rules the change must keep

| # | Rule | Source |
| --- | --- | --- |
| 1 | ChatGPT stays manual. No automatic sending to ChatGPT, no scraping of ChatGPT sessions, no undocumented API, no background research agent. A one-click send applies only to an existing Paseo agent session, such as Codex, which `CLAUDE.md` already allows for Reddit research. | Hard constraint 5c |
| 2 | État-major starts and queues nothing. Any send is an explicit human click per action, uses the session host's documented interface, stores nothing about the request except an ExecutionLink, and sets no credential-bearing environment. | Hard constraint 4 |
| 3 | No credentials. The page and the plugin hold no token, and the person's own session keeps its own login. | Hard constraint 1 |
| 4 | Show what will be sent. The full brief text is visible before the tap, and the target session is named. Nothing is sent from a state the person has not seen. | Hard constraints 5c, 7 |
| 5 | The answer comes back by hand. The plugin does not read the session's reply. The person saves it and runs `research import`, so source review and `unreviewed` stamping stay in place. | Hard constraints 5b, 5c |
| 6 | The core still works with no session host. Briefs stay copyable, and the plugin gains authority only inside Paseo. | Hard constraint 5 |

## 4. Options

### A. Copy only (today)

The brief is shown and copied. The person opens ChatGPT and pastes.

- For: no new authority, and it works with any research partner.
- Against: several taps on a phone, and the person must find the right workspace and session.

### B. Open a labelled research session (navigation only)

A research session in the right workspace is labelled `etat-major-research=<project>`. A button in Discover opens it the way the task handoff does, so the person arrives where the brief should be pasted, with the brief already on the clipboard.

- Calls: the same documented session-label lookup the task handoff uses. It sends no text and starts nothing.
- For: zero new authority, because it is navigation plus copy. It follows an existing, reviewed pattern.
- Against: still one paste, and it needs a session the person has prepared and labelled.

### C. Send the brief to a labelled existing session on click

The same button also puts the brief into that session as a message, after the person has seen the full text and the session name.

- Needs: a documented Paseo call that lets a plugin send a message to an existing session. **I have not checked that one exists.** Without one, this option is not available, and scraping or driving the session is not allowed.
- For: a single tap from brief to the agent.
- Against: it is the first time the plugin writes into an agent's input, so it needs the maintainer to decide that this fits constraint 4 and the Phase 6 hand-off. The agent then runs the research, which is work the session host owns. The plugin records nothing but an ExecutionLink, and the answer still returns by hand.

## 5. Recommendation and questions for the maintainer

**Recommended: B first, then C only if Paseo documents a call for it and the maintainer approves.** B delivers most of the saving without new authority. C is a Phase 6 decision and not an implementation detail.

1. Is B enough to start, or is C the goal?
2. For C: does Paseo document a plugin call that sends a message to an existing session? If not, C is out of scope.
3. Which agent is the research partner for a click: Codex only? ChatGPT stays manual under rule 1.
4. Should a send write an ExecutionLink, or record nothing?
5. Should the research session label be per project, or per project and brief kind (project or feature)?
6. May a send ever include a feature brief, or only the project brief?

## 6. Exit evidence and first tests

- For B, in the plugin repository: the button opens only a session whose label matches, copies exactly the brief the CLI prints, sends and starts nothing, and shows a clear message when no session carries the label. The plugin's source guard still passes.
- For C: a test proves that nothing is sent without a tap, that the displayed text equals the sent text, and that a missing or unlabelled session sends nothing.
- A maintainer walk on a real phone against a real workspace. That is human acceptance, and no agent can record it.

## 7. Out of scope

- Any automatic or scheduled research, and any ChatGPT automation.
- Reading the agent's answer, and importing findings without the person's review.
- Choosing, switching or pooling accounts, or any credential handling.
