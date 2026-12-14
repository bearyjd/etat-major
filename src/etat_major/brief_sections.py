"""Brief sections shared by the project and feature research briefs."""

UX_CHECKLIST = """\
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
"""

FEATURE_APPROACHES = """## Approaches

Return research findings in one response section using the exact Answer format below.
Keep the approaches and the clarifying questions in their own sections, so only the
findings are pasted into the importer.

Offer two or three approaches for this feature, each with its trade-offs and what
would make it wrong. A person picks one. Do not pick for them.
"""

FEATURE_CLARIFYING = """## Clarifying questions

List at most five questions whose answers would change the feature. Keep them in their
own section. They are not part of the findings and are not imported.
"""

FEATURE_UX = f"""## UI, UX and workflow checklist

Apply the checklist to the screens or flows this feature touches. Use Kind: ux for
these findings. Name the screen or flow, what works, what breaks and who reports it.

{UX_CHECKLIST}"""

FEATURE_PLANNING = "\n".join([FEATURE_APPROACHES, FEATURE_CLARIFYING, FEATURE_UX])
