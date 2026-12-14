# Project competitor research and roadmap brief

Project: netlens

Vision: Make network behavior visible during a scan

- Goal: Show recent round-trip times for each host

## Existing project features

- [planned] Live latency graph

## Earlier decisions (including unscoped workspace decisions)

- [approved] Should NetLens add a live latency graph?

- [rejected] Should NetLens sync scan history to a cloud service?

## Existing project milestones

- [now] Latency history

Up to 20 records per section. Check the full local inventory before adoption.

## Competitor research

Compare products serving the same users or jobs. Search official product documentation,
release notes, public roadmaps, issue trackers, and user discussions. Explain why each
product is comparable. Prefix claims with Shipped, Publicly announced, User requested,
or Inferred. Treat an inferred competitor roadmap as a hypothesis. Cite the evidence
behind it and state what could disprove it. Do not infer absence from a missing mention.

## UI, UX and workflow review

Compare how the same products handle the core flows and screens. Prefer platform design
guidelines, accessibility standards and published usability research. Use Kind: ux for these
findings. Name the screen or flow, what works, what breaks and who reports it. Label each
claim Shipped, Publicly announced, User requested or Inferred. Do not present a style
preference as a best practice without a source.

For each named screen or flow, apply this checklist and give pass, fail or n/a with
evidence. Anything not tested on a real device is unverified.
- State the user, the task, and the start and end. At each step ask whether the user
  will try the right goal, notice the control, understand its label and see progress.
- Is there feedback on status after every action: loading, saved, failed or stale?
- Do labels use the user's words? Can an action be undone or cancelled, and are risky
  actions confirmed? Do error messages say how to recover?
- Is everything needed for a decision on the screen, with no competing content?
- Touch targets are at least 48dp on Android. Text contrast is at least 4.5:1 (3:1 for
  large text), and state is never shown by color alone.
- Every drag, swipe or long-press has a tap or accessibility-action alternative.
- Raise the system font size and rotate the device: text stays readable, nothing clips.
- With TalkBack on, every control is reachable with a short, unique label.
- Data already given is not asked for again, and help sits in a consistent place.

## Approaches

Before proposing features, offer two or three approaches to the roadmap, each with its
trade-offs and what would make it wrong. A person picks one. Do not pick for them.

## Clarifying questions

List at most five questions whose answers would change the roadmap. Keep them in their
own section. They are not part of the findings and are not imported.

## Feature and roadmap proposals

Return research findings in one response section using the exact Answer format below.
Keep the following in a separate section so only findings are pasted into the importer:

- Propose features that address evidenced user needs, then brainstorm original ideas.
  For each, state the user problem, expected outcome, supporting finding numbers or
  hypothesis, and dependencies. Check existing features and earlier decisions first.
- Draft Now, Next, and Later milestones. Assign proposed features to each milestone,
  state a measurable outcome, acceptance checks and checkpoints, and explain the sequencing.
  Give a prioritization rationale for the order (for example reach, impact, confidence and
  effort) with the sources behind it. It is a stated argument, not a stored score.
  Identify open decisions and assumptions. Avoid inventing dates or commitments.
- Return one separate JSON object with exactly two arrays, "milestones" and "features".
  A milestone has id (lowercase letters and digits), title, horizon (now, next, or later),
  and outcome, plus optional checkpoints: objects with id, title and proof, where proof
  is one of commit, pr, check, release or acceptance. A checkpoint names the step and the
  kind of evidence that would close it, never a status or an estimate. Omit target_date
  unless a date is provided. A feature has id (four digits
  in quotes), title, problem, outcome, milestones (references like milestone:PROJECT/m4),
  and acceptance (objects with id and text). Use unique provisional IDs.
  Leave out the project, status, and any human approval fields. The maintainer can
  add research references such as research:NNNN#f1 after importing the findings.
  Keep the JSON separate from any explanation and leave adoption for human review.


## Sources

Search Reddit, GitHub issues, and official documentation.

## Answer format

Repeat the following block for each finding, numbering headings from 1.
Use a full HTTP(S) source URL and a publication date in YYYY-MM-DD format when available.
Use one listed value for Kind and Evidence. Include conflicting views and their URLs
when available, and describe anything you could not verify.
If a detail is missing, do not invent threads or citations; write not found instead.
Use one line per field. Return the blocks without an introduction or code fences.

~~~text
### F<n>
Claim:
Source URL:
Date:
Kind: reddit|github-issue|docs|article|store-review|ux|other
Evidence: firsthand|author|secondhand|opinion|unverified
Conflicts:
Not verified:
~~~
