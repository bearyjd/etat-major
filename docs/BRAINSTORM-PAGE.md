# Proposal: a guided brainstorm page that produces a Git patch

**Status: proposal for maintainer review. Nothing in this document is built.** There is no brainstorm page, route, module or test today. This design changes no code and no rule. The maintainer must choose an option below before any implementation starts.

## 1. Goal

[CLAUDE.md](../CLAUDE.md) states the north star: État-major is about brainstorming and building roadmaps and milestones. Today the loop works from the command line: `research brief`, a manual ChatGPT handoff, `research import`, `research roadmap-preview`, and a human applying the patch in Git. The Later row of the [delivery roadmap](DELIVERY-ROADMAP.md) asks for a guided page in the web view over the same loop.

The page would help a person think, then hand them a patch. It would serve three of the [roadmap practices](ROADMAP-PRACTICES.md):

- Practice 1: approaches with trade-offs, and a person picks one.
- Practice 2: a capped list of clarifying questions, with the answers kept.
- Practice 6: Now/Next/Later horizons and a stated prioritization rationale, which is prose and not a stored score.

Success means a maintainer can go from a blank idea to a reviewable patch of draft milestones and proposed features on a phone, without hand-writing JSON, and with no new authority for the tool.

## 2. The walk

Each step is a form section. The page keeps the steps in the browser only until the patch is shown. Keeping state in the browser, and copy to clipboard, both need scripts, which the web view forbids today (section 4, CSP). Without scripts, steps are separate server-rendered pages that carry earlier answers forward, and the patch is shown in a read-only box like the one in `discover_html.py`.

1. **Project context.** Project ID, vision, current state, constraints. Prefilled read-only from the workspace (existing features, milestones, decisions, research).
2. **Approaches.** Two or three approaches, each with a name, a summary and trade-offs. The person marks one as chosen. These can be typed or pasted from a reviewed ChatGPT answer.
3. **Clarifying questions.** At most five questions with the person's answers. Unanswered ones stay visible as open.
4. **Prioritization rationale.** Free text naming the method used (for example MoSCoW or ICE) and why. It is not a score.
5. **Draft horizons.** Milestones in Now, Next and Later, each with checkpoints that have a proof type (commit, PR, check, release or human acceptance), and proposed features linked to milestones and research.
6. **Patch.** A unified diff of new files. The person copies it, reviews it and applies it with Git.

The page never skips the check against `decisions/`: step 1 lists existing decisions, including rejected and postponed ones, so evaluated ideas are not proposed again.

## 3. What it reuses and what would be new

Reused as is:

| Piece | Module or command | Use |
| --- | --- | --- |
| Project brief text | `research_brief.py`, `etat-major research brief project:<id>` | Shown for the manual handoff, so step 2 can be filled from a reviewed answer |
| Research import | `research_import.py`, `etat-major research import` | Run by the person on the CLI. The page links to it and writes nothing |
| Proposal format and patch builder | `roadmap_preview.py` (`roadmap_preview(path, workspace, project)`), at most 20 records, 64 KiB | Validates and renders the patch for milestones and features |
| Milestone and record proposals | `milestone_proposal.py`, `record_proposal.py` | Later changes to existing records after adoption |
| Sanitizing | `text_safety.py` (`safe`, `safe_field`, `public_text`) | All typed and repo text |
| Workspace reading | `workspace.py`, `planning_view.py` | Context and ID collision checks |

New, in any option:

- A form that assembles the roadmap-proposal JSON that `roadmap_preview` already accepts.
- Fields for approaches, questions, answers and rationale. The proposal format has no place for them today: `_read_proposal` accepts exactly the keys `milestones` and `features`, and the builder emits only `milestones/` and `features/` files. This is a contract question (section 6).
- Page layout and step state. Copy-to-clipboard and browser-side state need scripts, so they depend on the CSP decision in section 4.
- A research section in the patch, if answers are to live in a research artifact (section 6). Today the builder cannot emit one, and `_validate_research_links` resolves research references only against the loaded workspace, so a feature that links to a research draft proposed in the same patch is rejected with "research does not resolve". Supporting it means a new research section in the builder (or a separate builder) and validation of links to records proposed in the same patch. That is a contract change: schema, `docs/contracts`, the smoke baseline pin and the changelog.

`roadmap_preview` reads a file path today. Options B and C need a variant that takes validated data in memory. That refactor is needed by B and C. It does not cover the research section above, which is a separate contract change.

## 4. Options

**The CSP constraint applies to every option.** Every route in `web.py` is served with `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'`. That blocks all scripts, all form posts and all `fetch()` calls (`connect-src` falls back to `default-src 'none'`). `discover_html.py` already notes that the page allows no scripts and so has no copy button. No option is free of a security decision, and each one changes a different directive.

### A. Assemble the JSON, run the existing CLI

A static page, served by the existing loopback web view, builds the roadmap-proposal JSON in the browser. The person copies it to a file and runs `etat-major research roadmap-preview FILE --project P --workspace W`.

- CSP change: the page needs JavaScript, so the app must allow scripts for the first time. The narrowest form is `script-src 'self'` with the script served as a static file from the app and no inline script. The alternative is a script-free multi-step form, but that needs an input route and so is option B in effect.
- Calls: a read-only page like those registered in `discover_html.py`, plus one served static script; the CLI path calls `roadmap_preview.py` unchanged.
- For: the server keeps no new input route, so no CSRF surface. Works with no session host.
- Against: the first script allowance in an app that has none, which widens the XSS impact of any sanitizing gap. The person still runs a command and moves a file, which is poor on a phone. Validation errors arrive late, after the form is gone.

### B. Loopback endpoint that returns the patch in memory

The page POSTs its form to a loopback route. The route validates the data with the existing builder and returns the patch text. Nothing is stored or written.

- CSP change: a plain HTML form post needs `form-action 'self'`, and a `fetch()` from script needs `connect-src 'self'` plus the script allowance from option A. The script-free form variant needs only `form-action 'self'`, keeps `default-src 'none'`, and shows the patch in a read-only box.
- Calls: `web.py` (`create_app`, the `_Snapshots.permits` nonce check), `roadmap_preview.py` (refactored to accept parsed data), `text_safety.py`, `workspace.py`.
- For: one step to a patch, immediate validation errors, usable on a phone, and the script-free variant keeps scripts forbidden.
- Against: the first route in this app that takes input. Today every route is a GET and only `/refresh` and `/fleet-refresh` take the nonce. A POST route needs its own stated protection (section 5, rule 8) and a body size cap. It enlarges the attack surface of a server that is read-only by design.

### C. Build it in the Paseo plugin

The plugin hosts the page, as the best fit for the phone. See `docs/PRODUCT-SPLIT.md` in the plugin repo.

- Calls: the plugin's existing export consumers and the État-major CLI exports. The patch builder would have to run on the État-major side, because the split says the plugin should not grow its own authoring logic.
- For: the plugin is already the phone interface and already previews patches and copies them.
- Against: the split puts authoring in État-major, so a plugin-only page either duplicates the validator or needs État-major to expose a builder, which is option B again. It also ties the feature to one session host, and hard constraint 5 says the core must work without one.

## 5. Rules the page must keep

| # | Rule | Source |
| --- | --- | --- |
| 1 | No model call. The page runs no model, no agent and no background research. | Hard constraint 4, 5c |
| 2 | No network call. The page makes no outbound request, loads no remote script, font or image, and holds no token. | Hard constraint 5c, 5d |
| 3 | The ChatGPT handoff stays manual. The page may show the brief text. The person pastes it and brings the answer back. Nothing is sent or scraped. | Hard constraint 5c |
| 4 | Nothing is written to the workspace. The output is patch text. The human applies it in Git. | Hard constraint 2 |
| 5 | Proposed records only. Features are `proposed`, milestones are drafts, imported ChatGPT research is `unreviewed` and `ai-generated`; human-typed answers are never labelled as AI findings (section 6). The page never produces a Decision, a human acceptance, a feature status past `proposed`, or a task status of `done`. | Hard constraints 2, 3, 5b |
| 6 | All typed and repo text is sanitized for rendering and for the patch, and capped in size and count (20 records, 64 KiB, five questions). Provenance labels show on every imported item. | Hard constraint 7 |
| 7 | Useful with no session host, no Meute and no running agent. | Hard constraint 5 |
| 8 | Input-taking route, if any (option B). The CSP must be loosened for it and only as far as needed: `form-action 'self'` for a form post, `connect-src 'self'` for `fetch()`, and `script-src 'self'` (static file, no inline script, no `unsafe-inline`) only if scripts are allowed at all. Bind to loopback only, keep the trusted-host check, accept POST only with a per-process nonce delivered in the page like the refresh token, compare it in constant time, reject cross-origin requests by Origin header, return no CORS headers, and set `no-store`. The route holds no state and logs no body. | Hard constraints 5, 7; trust model |
| 9 | No credential field of any kind. Config refers to secrets by pointer, and this page needs none. | Hard constraint 1 |
| 10 | Public repo hygiene. The patch builder rejects any field containing local paths, hostnames or secrets, as `roadmap_preview` does today (`_validate_values` raises "redaction check found sensitive content"), and the page shows which field failed. It never rewrites the text silently. | Hard constraint 8 |

Rules 1 to 3 are also why the page has no "ask the model" button, however convenient.

## 6. Where the answers to clarifying questions live in Git

The answers are human intent and should not be lost with the browser tab. Two candidates:

1. **Inside the research artifact body.** A "Clarifying questions and answers" section in a `research/NNNN-*.md` draft, with the approaches considered and the rationale. Today `etat-major research import` cannot carry this: `research_import.py` parses only `### F<n>` finding blocks with the fixed fields Claim, Source URL, Date, Kind, Evidence, Conflicts and Not verified, and rejects any other heading (`line N: expected ### F<n>`). It writes frontmatter only, with no body, and stamps `provenance: ai-generated` and `collected_by: chatgpt`. Squeezing human answers into F-blocks would store them as unsourced ChatGPT findings, which mislabels human-typed intent. So there is no path without a contract change. The real options are: (a) change `research import` or the patch builder to accept a body section and a non-AI provenance or `collected_by` value (a contract change: schema, `docs/contracts`, smoke baseline pin, changelog); or (b) the person hand-writes the research file and commits it, then applies the roadmap patch whose features link to it. Route (b) is not free of contract changes either. `ResearchArtifact` (`_require_dated_sources` in `src/etat_major/records.py`) requires at least one dated source unless status and provenance are exactly `unreviewed` and `ai-generated`. A file holding only human-typed answers has no source URL, and `provenance: human` (already a valid value) with `sources: []` fails validation with "at least 1 dated source is required". So route (b) needs one of: labelling human answers `ai-generated` (a mislabel, rejected above); inventing a source and date (forbidden by hard constraint 5b); relaxing `_require_dated_sources` for `provenance: human` (a contract change: schema, `docs/contracts`, smoke baseline pin, changelog); or keeping the answers outside `research/`. Which `collected_by` value to use remains an open maintainer question.
2. **A new record type** such as `brainstorms/`. Cleaner, but it is a new contract: schema, `docs/contracts`, the smoke baseline and the plugin export would all change.

Recommended, pending a maintainer decision: keep the human-typed answers outside `research/` (for example in the commit or a plain document), or relax the sources rule for `provenance: human`, which is a contract change. Hand-writing a research file does not avoid a contract change. Answers typed by a person are not AI findings, so the maintainer must confirm the provenance and `collected_by` values. If the maintainer wants the page or the importer to produce the file, that is route (a), also a contract change. The brief for the next ChatGPT round would include earlier answers so nobody is asked twice (checklist item 12).

## 7. Phone-width behaviour

The first reader is a maintainer on a phone, so the page is designed at that width first.

- One step per screen, a visible step counter, back and next, and no horizontal scroll.
- Touch targets of at least 48dp; labels in the user's words; state never shown by color alone.
- Text stays readable at larger system font sizes.
- Drafts could survive a reload through browser storage on the same device only, with a visible "clear draft" control. This needs scripts, so it exists only if the maintainer allows them (open question 1). Otherwise the page keeps nothing between visits.
- Every message names the problem and the fix, for example "Milestone ID already exists, pick another".
- The patch screen offers copy and a plain scrollable view. No drag or swipe is required anywhere.

## 8. Exit evidence and first tests

A reviewer can check, without trusting any agent:

1. The diff of an implementation PR adds no write to the workspace: a test runs the page against a copy of the demo workspace and compares a tree hash before and after.
2. A test patches the output onto a clean copy with `git apply`, then `etat-major validate` passes on the result and the reverse patch restores the tree.
3. Grep and test checks show no `http`/`https` fetch in the page, no new dependency, and no model SDK import.
4. A phone-width screenshot of every step, and a manual walk-through on a real phone by the maintainer (human acceptance; no agent can record it).

Tests an implementation would start with, written before the code:

- The CSP header on the page is asserted exactly: any option that loosens it is tested for the specific directive added and for nothing wider (no `unsafe-inline` or `unsafe-eval` in `script-src`, no `connect-src` unless fetch is used).
- If the research section is added to the builder: a feature linking to a research draft proposed in the same patch resolves, and one linking to a missing record is still rejected.
- The builder accepts the same proposal JSON in memory and from a file and returns identical patches.
- Records over 20, a body over 64 KiB, more than five questions, control characters and path, host or secret text in any field are rejected, naming the failing field. Nothing is rewritten silently.
- Output records are only `proposed` or draft, never a Decision or acceptance, and a proposal naming a `done` status is rejected.
- For option B: no nonce, a wrong nonce, a foreign Origin and a non-loopback Host each return 403; GET on the route is refused; the response has no CORS headers.
- The page renders with no network available and with no session host configured.
- Contract changes (if the proposal format gains fields) update the JSON Schema, `docs/contracts`, the smoke baseline pin and the Unreleased changelog.

## 9. Out of scope

- Roadmap Phase 6 click-to-run hand-off, and any start of agent work.
- Any background or automatic research, and any automatic sending to or reading from ChatGPT.
- Recording Decisions, acceptance or feature statuses past `proposed`.
- Writing files into the workspace, or opening a PR on the person's behalf.
- Editing existing records. That stays with `milestone propose` and `record propose`.

## 10. Recommendation and questions for the maintainer

**Recommended: option B in its script-free form, if the maintainer accepts one POST route.** Once the CSP is counted, A is not the lower-risk option: it requires the first script allowance in the app, while script-free B changes only `form-action`, keeps scripts forbidden, gives immediate validation errors on a phone, and its route can be protected by the rule 8 nonce, Origin and size checks. If the maintainer wants the server to stay strictly input-free, the fallback is the current CLI loop plus a brief generator, with no page. A with `script-src 'self'` is the choice only if the maintainer prefers allowing scripts to adding an input route. C is not recommended now because it splits authoring from État-major.

Questions:

1. May the web view's CSP be loosened at all? Which is acceptable: scripts (`script-src 'self'`, option A or fetch), or an input route with `form-action 'self'` (script-free option B), or neither?
1b. Is a read-only server with no input route a hard line, or may option B add one POST route under the rule 8 protections?
2. Where should clarifying answers live: a hand-written research artifact body (needs a validator change for `provenance: human`, since `sources` is required otherwise), answers kept outside `research/`, a research importer or builder change (route a, a contract change), or a new `brainstorms/` record type? Should `_require_dated_sources` be relaxed for `provenance: human` (`human` already exists as a value), and what `collected_by` should a human-typed answer carry?
3. May the proposal format gain optional fields for approaches, questions and rationale, or must they stay prose in the artifact?
4. Should the draft survive a reload in browser storage, or is a draft that disappears safer? (It survives only if scripts are allowed.)
5. Should the page live in the core web view, or should the plugin offer the same walk over an État-major-built patch (a later step after B)?
