# Proposal: a guided brainstorm page that produces a Git patch

**Status: decided on 2026-12-16, and built in the Paseo plugin.** The maintainer accepted the answers in section 10, which confirm the shipped design: the walk lives in the plugin over the existing CLI loop, and the core web view stays read-only with no brainstorm page, route or test. [Plugin v0.10.4](https://github.com/bearyjd/paseo-etat-major/releases/tag/v0.10.4) shipped the walk (paste box and guided steps) and a phone check on 2026-12-15 opened all seven steps and previewed a patch. The `schema` key (decision 5) is now accepted by `roadmap-preview`; the plugin does not send it yet. The other open work is the maintainer's own acceptance walk. Sections 1 to 9 are the earlier proposal text and describe the walk as not yet built.

## 1. Goal

[CLAUDE.md](../CLAUDE.md) states the north star: État-major is about brainstorming and building roadmaps and milestones. The Later row of the [delivery roadmap](DELIVERY-ROADMAP.md) asks for a guided page over the loop that exists today on the command line:

1. `etat-major research brief project:<id>` writes a brief. It already asks the researcher for two or three approaches, at most five clarifying questions, a prioritization rationale and one JSON object of draft milestones and features.
2. The person pastes the brief into ChatGPT and brings the answer back. Nothing is sent by État-major.
3. `etat-major research import` turns the findings into an unreviewed draft in the workspace.
4. `etat-major research roadmap-preview` validates the JSON object and prints a patch. The person applies it in Git.

The page would walk a person through the same loop and serve three of the [roadmap practices](ROADMAP-PRACTICES.md):

- Practice 1: approaches with trade-offs, and a person picks one.
- Practice 2: a capped list of clarifying questions, with the answers kept.
- Practice 6: Now, Next and Later horizons and a stated prioritization rationale, which is prose and not a stored score.

Success means the maintainer can go from an idea to a reviewable patch of new milestones and proposed features without a terminal, on a phone, and the tool gains no new authority.

## 2. What exists today

Every statement here was checked against the code on this branch, and for the plugin against its `main` branch (v0.10.2), on 2026-12-14.

| Piece | Where | What it does today |
| --- | --- | --- |
| Project brief | `research_brief.py`, shown on Discover by `discover_html.py` | Builds the brief from the vision, goals, features, decisions and milestones. Discover shows it in a read-only box and names the `roadmap-preview` command. |
| Decisions check | `discover_html.py`, `GET /discover?q=` | Lists decisions, including rejected and postponed ones, with a text filter. |
| Patch builder | `roadmap_preview.py`, `etat-major research roadmap-preview FILE --project P --workspace W` | Reads a JSON file of up to 64 KiB with the keys `milestones` and `features` and an optional `schema` of `etat-major/roadmap-proposal@1` (a missing key is the legacy shape and still works), at most 20 records in each. Prints a patch of new files under `milestones/<project>/` and `features/<project>/`. Writes nothing. |
| Research import | `research_import.py`, `etat-major research import` | Parses only `### F<n>` finding blocks. Writes frontmatter with no body into `research/`, stamped `unreviewed`, `ai-generated` and `collected_by: chatgpt`. |
| Edits to existing records | `milestone_proposal.py`, `record_proposal.py` | Patches for one existing milestone, task or feature. Not used for new records. |
| Text checks | `text_safety.py` (`safe`, `safe_field`, `public_text`) | Escaping for display and the checks the builder and the brief rely on. |
| Web view | `web.py` (`create_app`, `run_serve`) | Serves one project, chosen when `serve` starts. Read-only. |
| Plugin | `server/runner.ts` in the plugin repository | Runs the configured `etat-major` executable. For `milestone propose` and `record propose` it writes the proposal to a private temporary file, passes the path, shows the returned patch and offers **Copy Git patch**. |

Four facts shape every option.

**The builder refuses, it does not repair.** Each text value must be one line of at most 1,000 characters with no control characters. A value that looks like a local path, a hostname or a secret fails with "redaction check found sensitive content". The fields `status`, `project`, `accepted_by` and `accepted_on` are refused. Every feature is written as `proposed`. A milestone stores no status, and each checkpoint names a proof type (`commit`, `pr`, `check`, `release` or `acceptance`) and stays `unverified`. An ID that already exists is refused. A research link must resolve to research already in the workspace, or it fails with "research does not resolve".

**The web view forbids scripts and form posts, with one later exception.** Since this was written, a Planning page with vision diagrams also allows `script-src 'self'` for the bundled Mermaid (see [PLANNING.md](PLANNING.md#diagrams)). Every other response carries `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'`. That blocks scripts, form submissions and `fetch()`. Every route is a GET. Only `/refresh` and `/fleet-refresh` check a nonce, and that nonce exists only when the app is built with a reload function, as `serve` does (`_Snapshots.token` is `None` otherwise, and `permits` then refuses everything). The header is set per response, so one page can carry a different policy without changing the others.

**The web view is not reachable from a phone by itself.** `serve` binds to `127.0.0.1` and the trusted-host check accepts only `127.0.0.1` and `localhost`. [PLANNING.md](PLANNING.md) says to open it on the machine running the service. The phone path that has been checked is the Paseo plugin (see the [delivery roadmap](DELIVERY-ROADMAP.md)). The legacy Codeman tab showed the pages in a sandboxed frame. No page has a form, so a form post from such a frame has never been tried.

**No record holds the brainstorm notes.** The patch format has no place for approaches, questions, answers or rationale. Section 6 covers this.

## 3. The walk

One step per screen. Steps 3 to 5 produce notes. Step 6 produces the records.

1. **Context.** The configured project, its vision and goals, existing features and milestones, and existing decisions, including rejected and postponed ones, so that evaluated ideas are not proposed again. All read-only. The project is the configured one and is never typed.
2. **Brief and handoff.** The project brief, to review and copy. The person runs the research elsewhere and comes back. The page sends nothing.
3. **Approaches.** Two or three approaches, each with a name, a summary and trade-offs. The person marks the one they picked and says why not the others.
4. **Clarifying questions.** At most five, with the person's answers. Unanswered ones stay visible as open.
5. **Prioritization rationale.** Free text naming the method (for example MoSCoW or ICE) and the argument. It is not a score.
6. **Proposals.** New milestones in Now, Next and Later with checkpoints, and proposed features linked to milestones. The person pastes the JSON object from the answer or fills in fields that build the same object. Research links can be added once `research import` has run on the CLI and the draft is in the workspace.
7. **Patch.** The builder's patch, or its error naming the field. Beside it, the notes from steps 3 to 5 as plain text. The person copies both, reviews the patch and applies it with Git.

The smallest useful slice is steps 6 and 7 with a paste box only: paste the JSON object, get the patch or the failing field. It needs no change to the proposal format.

## 4. Options

### A. A script in the web view builds the JSON, and the person runs the CLI

A new page in the web view builds the proposal JSON in the browser. The person saves it to a file and runs `etat-major research roadmap-preview`.

- Calls: a new GET route in `web.py` (`create_app`), rendered like `discover_html.py`, plus one served script file. The CLI path calls `roadmap_preview.py` unchanged.
- Needs: scripts allowed for the first time (`script-src 'self'`, a static file, no inline script) and the app's first static file route.
- For: no input route on the server. The builder is untouched.
- Against: it gives up the property that an escaping mistake cannot run code, which holds today because no script is allowed. The person still needs a terminal, so it adds little to what Discover already offers. Errors arrive late, in the terminal. It does not reach the phone.

### B. A loopback route in the web view returns the patch

A form posts to a new route in the web view. The route validates with the existing builder and returns the patch text or the failing field. Nothing is stored or written. Only the script-free form is worth considering. A `fetch()` variant needs scripts as well and is strictly worse.

- Calls: `web.py` (`create_app`, `run_serve`), `roadmap_preview.py`, `text_safety.py`, `workspace.py`, and `discover_html.py` for the context steps.
- Needs:
  - `form-action 'self'` on the brainstorm responses only. Every other page keeps today's policy.
  - The first POST route. `create_app` receives a loaded view today and not the workspace path, so it must also be given that path from the `serve` arguments. The request never supplies a path or a project.
  - A builder entry point that takes parsed data. `_read_proposal` reads a file path today. The 64 KiB cap is enforced on that file read, so the route needs its own body cap before parsing.
  - A nonce that always exists. The refresh token in `_Snapshots` cannot be reused as it is (section 2).
  - A way to read the form body. Starlette's form parsing needs `python-multipart`, which the `web` extra does not include, and [AGENTS.md](../AGENTS.md) says not to add dependencies. The alternative is to parse the capped body with the standard library.
- For: it works with no session host. One step from form to patch, with the failing field named. Scripts stay forbidden, so typed text echoed back in an error could not run as code even if escaping failed.
- Against: the first input route and the first policy loosening in a server that is read-only by design. It is reachable only on the machine running the service, so it does not meet the phone goal. Without scripts there is no copy button (a read-only box, as on Discover), no draft kept between visits, and a list of records needs fixed slots or a round trip per added row. The paste box avoids the last point. The route checks the files on disk at request time, as the CLI does, while the context pages show the snapshot taken at startup or at the last update.

The route would have no side effect and send no CORS headers, so a forged request from another site could not change anything or read the answer. It could only make the server load the workspace. The nonce and the Origin check in rule 8 are there to stop that.

### C. The plugin hosts the walk and calls the existing command

The Paseo plugin shows the walk. Its runner hands the proposal to `etat-major research roadmap-preview`, the same way it calls `milestone propose` and `record propose` today, and shows the patch with the existing preview and copy.

- Calls: `roadmap_preview.py` through the CLI, unchanged. `research_brief.py` and the Discover and Planning exports, which the plugin already reads. In the plugin: a new method in `server/runner.ts` beside `proposeMilestone`, and a screen like its milestone and record edit forms.
- Needs: no change in État-major for the first slice. The plugin's [product split](https://github.com/bearyjd/paseo-etat-major/blob/main/docs/PRODUCT-SPLIT.md) asks for a versioned proposal, and the roadmap proposal had no `schema` key then, unlike `etat-major/milestone-proposal@1`. It now accepts an optional one (decision 5).
- For: it is the only option that reaches the phone today. The web view keeps its policy and gains no route. Scripts, copy and patch preview already exist there. Creating records as proposals is already step 3 of the split and a Later item on the plugin roadmap.
- Against: the walk exists only with Paseo. Hard constraint 5 is still met, but by the CLI loop and not by the page. The roadmap row says "in the web view", so the maintainer would have to reword it. The split says the plugin must not grow authoring logic, so the form may hold fields only: every check, every cap and the patch stay in État-major. The work lands in a second repository with its own security model. The plugin shows only a short result code for a refused proposal today, so naming the failing field needs the runner to pass État-major's error text through.

## 5. Rules the page must keep

| # | Rule | Source |
| --- | --- | --- |
| 1 | No model call. The page runs no model, no agent and no background research, and it has no "ask the model" button. | Hard constraints 4, 5c |
| 2 | No network call. The page makes no outbound request, loads no remote script, font or image, and holds no token. The existing source guard (`tests/test_src_guard.py`) covers any new code under `src/`. Under option C the walk offers preview and copy only, as the plugin's record edits do today, and not the plugin's draft pull request publishing. | Hard constraints 1, 5c, 5d |
| 3 | The ChatGPT handoff stays manual. The page shows the brief. The person pastes it and brings the answer back. Nothing is sent or scraped. | Hard constraint 5c |
| 4 | No workspace write. The output is patch text on the screen. The person applies it in Git. `research import` stays a command the person runs. | Hard constraint 2 |
| 5 | Proposed records only. Features are `proposed`. Milestones are new records with no stored status, and their checkpoints stay `unverified` until proof exists. The page writes no Decision, no acceptance, no feature status past `proposed` and no task status. | Hard constraints 2, 3, 5b |
| 6 | Text typed by a person is never labelled as an AI finding, and no source or date is invented for it. ChatGPT findings enter only through `research import`, as `unreviewed` and `ai-generated`. | Hard constraints 5b, 7 |
| 7 | Untrusted text. Everything typed or read from the repository is escaped when shown. The builder refuses control characters, multi-line values and over-long values, and names the field. Limits: 20 records per section, 64 KiB, five questions. | Hard constraint 7 |
| 8 | Input route (option B only). Loopback only, with the trusted-host check kept. The policy is loosened by `form-action 'self'` and nothing else, on the brainstorm responses only. POST only, with a per-process nonce that exists whatever the reload setting, compared in constant time. A request whose Origin names another site is refused. A browser sends `Origin: null` from a sandboxed frame, and by the Fetch standard also from a page served with `Referrer-Policy: no-referrer`, which the refresh pages send today. So the handling of `null` has to be decided and tested in a real browser, and the nonce is the control that does not depend on it. No CORS headers, `no-store`, a body cap, no stored state and no logged body. No path or project is taken from the request. | Hard constraint 7; trust model |
| 9 | No credential field of any kind. The page needs no secret and no configuration pointer to one. | Hard constraint 1 |
| 10 | Public repository hygiene. The builder refuses any field that holds a local path, a hostname or a secret, as it does today, and the page shows which field failed. Text is never rewritten silently. | Hard constraint 8 |
| 11 | Useful with no session host, no Meute and no running agent. Under option C that means the CLI loop keeps working unchanged. | Hard constraint 5 |

## 6. Where the approaches, answers and rationale live in Git

The notes are human intent and should not be lost with the screen. The patch cannot carry them today: the builder accepts only milestone and feature fields.

Each kind of note has a different natural home:

- **The approach picked, the others and why not.** This is the shape of a Decision record: `question`, `chosen`, `rationale` and `alternatives` with `option` and `why_not`. Only a human records a Decision, so the page writes no decision file. It shows the text the person typed, and the person writes the Decision in Git as they do today.
- **Clarifying answers.** No record holds them. The practices page says answers go back into the next brief, but the brief is built only from the vision, goals, features, decisions and milestones. An answer reaches the next brief today only when the person folds it into one of those, for example as a goal in the vision file.

Candidates for keeping the notes as their own text:

| Candidate | Works today | What it would need |
| --- | --- | --- |
| The commit message or pull request description of the commit that applies the patch | Yes | Nothing. The text is in Git history. No command reads it back. |
| A research artifact in `research/` | No | `research import` accepts only finding blocks and stamps them `ai-generated`. A hand-written file with `provenance: human` (a valid value) and no dated source fails with "at least 1 dated source is required", because `_require_dated_sources` in `records.py` allows an empty source list only for `unreviewed` and `ai-generated`. The Markdown body of a research file is not loaded, so no view would show it. Labelling the answers `ai-generated` is a mislabel, and inventing a source breaks hard constraint 5b. So this needs a contract change. |
| New optional fields in the roadmap proposal | No | A contract change, and a decision on which record the builder writes them into. |
| A new record type such as `brainstorms/` | No | A new contract, loader, export and plugin support. |

Recommended for the first version: store nothing new. The patch screen shows the notes as plain text for the commit message or pull request description, and reminds the person that the approach they picked becomes a Decision only when they record one. If the maintainer wants État-major to read the answers back into the next brief, that is a contract change with its own tests-first change, and question 4 asks which one.

## 7. Phone-width behaviour

The first reader is a maintainer on a phone, so the walk is designed at that width first. These rules apply wherever the page lives.

- One step per screen, a visible step counter, back and next, and no horizontal scroll.
- Touch targets of at least 48dp, labels in the user's words, and state never shown by color alone.
- Text stays readable at larger system font sizes.
- Every message names the problem and the fix, for example "Milestone ID m4 already exists. Pick another."
- No drag or swipe is required anywhere.
- The patch is copied with a button where scripts exist (option C). In the script-free web view (option B) it is a read-only box that the person selects and copies, as on Discover.
- A draft lives only in the open screen. Under option B nothing is kept between visits. Under option C, whether it should survive closing the screen is question 6. It is never stored in the workspace.

## 8. Exit evidence and first tests

A reviewer can check these without trusting any agent. Tests are written before the code.

For any option:

1. No workspace write: a test runs the walk against a copy of a seeded workspace and compares a tree hash before and after.
2. The patch applies to a clean copy with `git apply`, `etat-major workspace validate` passes on the result, and the reverse patch restores the tree.
3. More than 20 records in a section, input over 64 KiB, a value over 1,000 characters, a multi-line value, a control character, and path, host or secret text are each refused, naming the field. Nothing is rewritten.
4. The patch holds only files under `milestones/` and `features/`. Every feature is `proposed`. A proposal carrying `status`, `project`, `accepted_by` or `accepted_on` is refused.
5. A phone-width screenshot of every step, and a walk-through by the maintainer, on a real phone where the option reaches one. That is human acceptance, and no agent can record it.

For option B, in addition:

- The policy header on the brainstorm responses is asserted exactly, and every other route still sends today's header.
- A missing nonce, a wrong nonce and a foreign Origin each return 403. A non-loopback Host is refused by the existing trusted-host check. The route that builds the patch accepts POST only. An oversized body is refused before parsing. The response has no CORS headers.
- The nonce check passes when the app is built without a reload function.
- The same proposal gives the same patch from memory and from a file.
- No dependency is added unless the maintainer approves it.

For option C, in the plugin repository:

- The runner passes exactly `research roadmap-preview FILE --project=P --workspace=W`, with no shell, and removes its temporary file.
- The plugin's source guard (`tests/guard.test.ts`) still passes: only the runner starts a process, and the walk adds no network call.
- The plugin writes nothing to the workspace.

A contract change, if one is chosen (a `schema` key, or a place for the notes), updates the JSON Schema where one exists, `docs/contracts`, the smoke baseline pin and the Unreleased changelog, in its own change.

## 9. Out of scope

- Roadmap Phase 6 click-to-run hand-off, and any start of agent work.
- Any background or automatic research, and any automatic sending to or reading from ChatGPT.
- Recording Decisions, acceptance or feature statuses past `proposed`.
- Writing files into the workspace, or opening a pull request on the person's behalf.
- Running `research import` from the page.
- Editing existing records. That stays with `milestone propose` and `record propose`.

## 10. Decisions

The maintainer accepted these answers on 2026-12-16. They resolve the open questions of the earlier proposal, which recommended option C starting with the paste-box slice.

| # | Question | Decision |
| --- | --- | --- |
| 1 | Where does the walk live? | In the Paseo plugin (option C). It is the only place a phone reaches today. The form holds fields only, and every check, cap and the patch stay in État-major. The plugin runner passes État-major's error text through so a refusal names the failing field. The roadmap row now says "in the Paseo plugin, over the CLI loop", not "in the web view". The CLI loop still meets hard constraint 5 with no session host. |
| 2 | May the web view gain a POST route and `form-action 'self'`? | No. Option B is not built. If the core page is wanted later, revisit it as a script-free paste-box slice, with its own nonce and Origin handling tested in a real browser. |
| 3 | May the web view ever allow scripts? | No. The web view stays read-only and script-free. Copy and scripts exist in the plugin. |
| 4 | Where do the approach picked, the answers and the rationale live? | Nowhere new in the first version. The patch screen shows them as plain text for the commit message or pull request description, and reminds the person that the approach becomes a Decision only when they record one. Clarifying answers reach the next brief only if the person folds them into the vision or a goal. Revisit only if the pilots show lost notes. If so, prefer optional proposal fields over a new record type. |
| 5 | Should the roadmap proposal gain a `schema` key? | Yes: `etat-major/roadmap-proposal@1`, like the milestone and record proposals. Make it its own tests-first change in État-major, before the plugin depends on the shape. |
| 6 | Should a draft survive closing the screen? | No. A draft lives only in the open screen and is never stored in the workspace. |
| 7 | Is the paste-box slice enough to start? | Yes. Slice 1: paste the JSON object, État-major validates it, and the plugin shows the patch or the failing field with copy. Slice 2: guided fields for approaches, questions and rationale, kept as notes text and building the same JSON. |

### Order of work

1. Done in the plugin: the paste-box slice and the guided fields (v0.10.4), without a `schema` key.
2. Done in État-major (unreleased): the optional `schema` key on the roadmap proposal, with tests, `docs/contracts` and the Unreleased changelog. No JSON Schema exists for this proposal and the smoke baseline is unchanged. Still open: the plugin sends and checks it.
3. Maintainer: walk it on a real phone against a real milestone. That is human acceptance and no agent can record it.

Sections 4 to 8 stay as the reasoning behind these decisions. Options A and B are not chosen.
