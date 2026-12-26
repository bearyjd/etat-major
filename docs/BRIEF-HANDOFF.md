# Proposal: hand the research brief to an existing agent session with one click

**Status: decided on 2026-12-18 (see section 8). The send (option C) shipped in [plugin v0.11.9](https://github.com/bearyjd/paseo-etat-major/releases/tag/v0.11.9) ([#124](https://github.com/bearyjd/paseo-etat-major/pull/124)) for the project brief, and needs Paseo 0.18.2 or newer.** It goes to the one session labelled `etat-major-research=<project>` and writes no ExecutionLink. Creating a session is not built. No public record shows a brief sent to a real session from a phone, so the maintainer's walk stays open. Sections 1 to 7 are the proposal text as written before the build, and the gaps listed in section 8 items 3 and 4 are as of 2026-12-18. The decision amends hard constraints 4 and 5c in `CLAUDE.md`. No code and no contract changed with the decision itself. The maintainer asked on 2026-12-18 for this to be on the roadmap and ran the first real loop by hand.

## 1. Goal

Until now the loop was manual end to end: the Paseo plugin (or `etat-major research brief`) writes a project or feature brief, the person copies it, pastes it into ChatGPT, saves the answer and brings it back for `research import`. The goal is to shorten the first hop on a phone: from the generated brief to a research agent in the right workspace, on a single deliberate tap, without giving up any of the safeguards that the manual hop provides.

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
| 1 | ChatGPT web stays manual. No automatic sending to ChatGPT, no scraping of ChatGPT sessions, no undocumented API, no background research agent. A one-click send applies only to a Paseo agent session (Codex or Claude) reached through Paseo's documented interface. | Hard constraint 5c |
| 2 | The core, CLI and loopback pages start and queue nothing. The plugin's send is one explicit human click per run, never automatic, scheduled or repeated, uses the session host's documented interface, and sets no credential-bearing environment. It records nothing until the ExecutionLink contract gains a Paseo session kind. | Hard constraint 4 |
| 3 | No credentials. The page and the plugin hold no token, and the person's own session keeps its own login. | Hard constraint 1 |
| 4 | Show what will be sent. The full brief text is visible before the tap, and the target session is named. Nothing is sent from a state the person has not seen. | Hard constraints 5c, 7 |
| 5 | The answer to a brief comes back by hand. The plugin does not read the session's reply to a brief (decision drafts and advice on a feature are the exceptions, see `CLAUDE.md` constraint 4). The person saves it by hand (or exports it from the session) and runs `research import`, so source review and `unreviewed` stamping stay in place. | Hard constraints 5b, 5c |
| 6 | The core still works with no session host. Briefs stay copyable, and the plugin gains authority only inside Paseo. | Hard constraint 5 |
| 7 | Creating a session is a separate action from sending to one. If the plugin creates a session, it is its own click showing the provider, working directory and prompt, and it never passes `env`, credentials, `background` or `autoArchive` overrides. Queueing behavior is `queue`, never `interrupt`. | Hard constraints 1, 4 |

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

- Needs: a documented Paseo call that lets a plugin send a message to an existing session. **Checked on 2026-12-18: it is documented** (section 8). Scraping or driving the session is still not allowed.
- For: a single tap from brief to the agent.
- Against: it is the first time the plugin writes into an agent's input, so it needs the maintainer to decide that this fits constraint 4 and the Phase 6 hand-off. The agent then runs the research, which is work the session host owns. The plugin records nothing but an ExecutionLink, and the answer still returns by hand.

## 5. Recommendation and questions for the maintainer

**Original recommendation (superseded by section 8): B first, then C only if Paseo documents a call for it and the maintainer approves.** B delivers most of the saving without new authority. C is a Phase 6 decision and not an implementation detail.

1. Answered (section 8): C, as one click per run.
2. Answered (section 8): the send is documented in prose; typings still to confirm.
3. Which agent is the research partner for a click: Codex only? ChatGPT stays manual under rule 1.
4. Should a send write an ExecutionLink, or record nothing?
5. Should the research session label be per project, or per project and brief kind (project or feature)?
6. May a send ever include a feature brief, or only the project brief?

## 6. Exit evidence and first tests

- For B (the fallback if C is blocked; see section 8), in the plugin repository: the button opens only a session whose label matches, copies exactly the brief the CLI prints, sends and starts nothing, and shows a clear message when no session carries the label. The plugin's source guard still passes.
- For C: a test proves that nothing is sent without a tap, that the displayed text equals the sent text, and that a missing or unlabelled session sends nothing.
- A maintainer walk on a real phone against a real workspace. That is human acceptance, and no agent can record it.

## 7. Out of scope

- Any automatic or scheduled research, and any ChatGPT automation.
- Reading the agent's answer, and importing findings without the person's review.
- Choosing, switching or pooling accounts, or any credential handling.

## 8. Decisions

**2026-12-18, maintainer.** The research call is no longer a manual copy-paste.

1. **Option C is chosen, as one click per run.** The research call runs in a Paseo agent session (Codex or Claude), under the person's own login. It starts only on one explicit click, with the full brief text and the target session shown first. Fully automatic or scheduled runs are not approved.
2. **Unchanged.** État-major itself makes no model call, holds no credential, sets no credential-bearing environment, and never scrapes or drives the ChatGPT website or an undocumented API. ChatGPT web stays manual. The answer returns through `research import` and human source review. Nothing becomes reviewed, accepted or a Decision without a person's own action.
3. **Rules amended** in `CLAUDE.md` (constraints 4 and 5c and the sentences that repeat them), with a pointer in `AGENTS.md`, the visualization roadmap (Phase 6) and the delivery roadmap. The plugin's `tests/guard.test.ts` and `SECURITY.md` need matching changes in the plugin repository.
4. **Session send: documented = true.** Notes: DOCUMENTED, with a caveat on how this was verified. It was found in Paseo's prose docs and CLI help. It was **not** found in the installed `@getpaseo/plugin` `.d.ts` files (a search for `send(` with text, prompt or message returned nothing relevant). So client-side `usePaseo().agents.ref(id).send` is documented in prose, not confirmed in the installed typings. Typecheck against the plugin SDK before relying on it.

   Where it is documented:
   - SDK reference: the agent handle has `send(text, options?)`, which returns `Promise<void>` and resolves when the daemon accepts the prompt. `run(text, options?)` sends and waits for the turn (default timeout 10 minutes). The reference shows `remote.agents.ref("<agent id>").send("Continue the investigation")`. The agents guide says to use `send()` for fire-and-forget and `run()` when the outcome is needed.
   - Plugin hooks doc: a server hook calls `context.paseo.agents.ref(event.agent.id).send("Try again.")` through the server-side `paseo` object.
   - The `paseo-plugin` skill: client code uses `usePaseo()`, and `paseo.agents.ref(agentId).send(message, { activeTurnBehavior: "queue" })` is documented. Without `activeTurnBehavior`, non-agent callers such as plugins default to `interrupt`. Older hosts without non-agent queue support reject `queue` even when the agent is idle. Queue is the safe choice, with a graceful error path.
   - Session start is documented too: `paseo.agents.create({ config: { provider }, cwd, metadata, labels, prompt, ... })`. Its options include `env`, which the plugin must never pass (rule 7).
   - CLI (paseo 0.21.5): `paseo send <id> [prompt]` with `--behavior queue|steer|interrupt`, `--no-wait` and `--json`; `paseo run <prompt>` creates and starts an agent; `paseo agent update <id> --label` sets labels. `paseo plugin --help` lists no messaging command.
   - Finding the labelled session: the plugin already uses `agents.list({ filter: { labels: { [key]: value }, includeArchived: false, includeInternal: false, includeBackground: false }, page: { limit: 2 } })`.

   Gaps before building:
   - The plugin manifest requires paseo `>=0.17.4 <0.22.0`. Confirm which release added client `send` and `agents.create`, and raise `requirements.paseo` to it.
   - The plugin's `tests/guard.test.ts` forbids `agent.` calls, `.createAgent`, `.runAgent`, `.claude` and `.codex` patterns, and any `fetch(` outside `server/github-review.ts`. A new send module needs a narrow allow-list entry with positive and negative guard tests, the way `fetch` is allowed in one file only. `paseo.agents.ref(id).send(` does not match `\bagent\.`, but a variable named `agent` with `.send` would.
   - If the typecheck against the plugin SDK fails or the release cannot be confirmed, option C is blocked on a documented call and the plugin ships option B (open the labelled session, brief copied) until then.
5. **Still open** from section 5: which agent is the default research partner, whether a send writes an ExecutionLink (needs a `paseo-session` kind first), the label scheme, and whether feature briefs may be sent.
