"""Server-rendered, read-only Discover page: research and decisions with provenance."""

from html import escape

from etat_major.discover_view import MAX_QUERY, DiscoverView, filter_decisions
from etat_major.planning_issues import planning_text
from etat_major.review_changes_html import changes_section

LIMIT = 256 * 1024
_STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f7f7f2;color:#1e302b;
font:1rem/1.5 system-ui,sans-serif;overflow-wrap:anywhere}header,main{max-width:64rem;
margin:auto;padding:1rem}a{color:#064f56;text-underline-offset:.18em;display:inline-block;
padding:.25rem 0}a:focus-visible{outline:3px solid #945300;outline-offset:2px}
section,article{background:white;padding:1rem;border:1px solid #ccd4d0;
border-radius:.4rem;margin-bottom:1rem}h1,h2,h3,p{margin:.3em 0}li{margin:.3rem 0}
.badge{border:1px solid #1e302b;border-radius:.3rem;padding:0 .35rem;margin-right:.3rem;
font-size:.875rem}.notice{border-left:.3rem solid #945300;padding-left:.6rem}
textarea{width:100%;min-height:14rem;font:.875rem/1.4 ui-monospace,monospace}
code{background:#eef0ea;padding:0 .25rem}"""
_MAX_LISTED = 20
_NO_CHANGES = (
    '<p class="notice">Changes since review are left out to keep the page small, so a reviewed '
    "record here may have changed.</p>"
)
_IMPORT = "etat-major research import ANSWER.md --workspace WORKSPACE --id NNNN"


def _t(text):
    # The view has already flattened single-line fields; keep the line feeds in prose.
    return escape(planning_text(text, multiline=True))


def _badges(*values):
    return "".join(f'<span class="badge">{escape(v)}</span>' for v in values if v)


def _omitted(count, noun):
    return f'<p class="notice">{count} more {noun} omitted.</p>' if count else ""


def _id(value):
    return f"<code>{escape(planning_text(value, limit=32, match_escaped=True))}</code>"


def _finding(row, *, numbered=False):
    if row.unsourced:
        source = "no dated source"
    else:
        source = f"{escape(row.source or '[source redacted]')} · {row.source_date}"
    state = "unsourced" if row.unsourced else "sourced"
    number = f" · {_id(row.id)}" if numbered else ""
    capability = f"Capability: {_t(row.capability)} · " if row.capability else ""
    return f"<li>{_badges(state)}{_t(row.text)} <small>{capability}{source}{number}</small></li>"


def _checklist(row):
    unsourced = [f.id for f in row.findings if f.unsourced]
    notes = []
    if unsourced:
        listed = ", ".join(map(_id, unsourced[:_MAX_LISTED]))
        more = len(unsourced) - _MAX_LISTED
        listed += f" and {more} more unsourced" if more > 0 else ""
        notes.append(f"Unsourced: {listed}. These do not count as evidence.")
    if row.omitted_findings:
        notes.append(f"{row.omitted_findings} findings are not shown and were not checked here.")
    notes += [
        "Open each source and check that it says what is claimed.",
        "Correct each kind and evidence classification.",
        "Then set <code>status: reviewed</code> in the record file yourself.",
    ]
    items = "".join(f"<li>{note}</li>" for note in notes)
    return f"<details><summary>Before marking this reviewed</summary><ul>{items}</ul></details>"


def _research(row, *, review=True, diffs=True):
    project = escape(row.project) if row.project else "not linked to a project"
    features = ", ".join(map(escape, row.features)) or "none"
    review = review and row.status == "unreviewed"
    findings = "".join(_finding(f, numbered=review) for f in row.findings)
    return (
        f'<article id="research-{escape(row.id)}"><h3>{escape(row.id)} · {_t(row.title)}</h3>'
        f"<p>{_badges(row.status, row.provenance)} project: {project} · features: {features}</p>"
        f"{changes_section(row.review_changes, 'review', diffs=diffs)}<ul>{findings}</ul>"
        f"{_omitted(row.omitted_findings, 'findings')}{_checklist(row) if review else ''}</article>"
    )


_CITE_LABELS = {"ok": "resolves"}


def _cite(row):
    cited = _badges(row.status, row.provenance)
    state = _CITE_LABELS.get(row.state, row.state)
    return f"<li>{_t(row.ref)} {_badges(state)}{cited}</li>"


_CHECKED_BY = {"ai": "checked by an AI agent, not by a person", "person": "opened by a person"}


def _advice(advice):
    if advice is None:
        return ""
    against = "".join(f"<li>{_t(item)}</li>" for item in advice.against)
    checks = "".join(
        f"<li>{_t(c.ref)} {_badges(c.result)} {_CHECKED_BY[c.checked_by]}"
        f"{f' on {_t(c.checked_on)}' if c.checked_on else ''}"
        f"{f': “{_t(c.quote)}”' if c.quote else ''}</li>"
        for c in advice.checks
    )
    return (
        f"<h4>Advice this was decided on</h4><p>{_badges(advice.provenance)} "
        f"recommended: {escape(advice.recommendation)}</p><h5>The case against</h5>"
        f"<ul>{against}</ul><p>Changed because of it: {_t(advice.changed)}</p>"
        f"<p>Would change this advice: {_t(advice.would_change)}</p>"
        + (f"<h5>Source checks</h5><ul>{checks}</ul>" if checks else "")
    )


def _decision(row, *, diffs=True):
    alternatives = "".join(
        f"<li>{_t(option)}: not chosen because {_t(why)}</li>" for option, why in row.alternatives
    )
    features = ", ".join(map(escape, row.features)) or "none"
    when = f" · decided {row.decided_on}" if row.decided_on else ""
    when += f" by {_t(row.decided_name)}" if row.decided_name else ""
    parts = [f'<article id="decision-{escape(row.id)}"><h3>{escape(row.id)} · {_t(row.question)}']
    parts.append(f"</h3><p>{_badges(row.status)}{when} · features: {features}</p>")
    parts.append(changes_section(row.review_changes, "decision", diffs=diffs))
    if row.advice and row.advice.followed:
        who = _t(row.decided_name) if row.decided_name else "a person"
        parts.append(
            f"<p>{_badges(row.advice.provenance)} An AI agent wrote the choice, rationale and "
            f"alternatives below. {who} agreed to them.</p>"
        )
    if row.chosen:
        parts.append(f"<p>Chosen: {_t(row.chosen)}</p>")
    if row.rationale:
        parts.append(f"<p>Rationale: {_t(row.rationale)}</p>")
    if alternatives:
        parts.append(f"<h4>Alternatives</h4><ul>{alternatives}</ul>")
        parts.append(_omitted(row.omitted_alternatives, "alternatives"))
    if row.cites:
        parts.append(f"<h4>Cited research</h4><ul>{''.join(map(_cite, row.cites))}</ul>")
        parts.append(_omitted(row.omitted_cites, "citations"))
    return "".join(parts) + _advice(row.advice) + "</article>"


def _ux_entry(row):
    record = escape(row.research_id)
    return (
        f'<li>Research <a href="#research-{record}">{record}</a> '
        f"{_badges(row.research_status, row.research_provenance)}"
        f"<ul>{_finding(row.finding)}</ul></li>"
    )


def _ux_group(group):
    heading = _t(group.title)
    if group.feature is not None:
        key = escape(group.feature)
        anchor = f"feature-{key.replace('/', '-')}"
        heading = f'<a href="./planning#{anchor}">{key}</a> · {heading}'
    return f"<h3>{heading}</h3><ul>{''.join(map(_ux_entry, group.findings))}</ul>"


def _ux(view, *, shown=True):
    if not (view.ux_groups or view.omitted_ux):
        return ""
    if shown:
        body = "".join(map(_ux_group, view.ux_groups)) + _omitted(view.omitted_ux, "UX entries")
    else:
        body = '<p class="notice">UX groups left out to keep the page small.</p>'
    return (
        "<section><h2>UI and UX findings</h2><p>Findings whose source is a UI, UX or workflow "
        "review, grouped by the features whose records cite them. A finding cited by two "
        "features appears under both. No link is guessed from the text, and a link does not "
        "mean the finding was reviewed.</p>"
        f"{body}</section>"
    )


def _request(row):
    if row.unsourced:
        where = f"no dated source · {_t(row.origin)}" if row.origin else "no dated source"
    else:
        where = escape(row.source or "[source redacted]")
    when = f" · {row.requested_on}" if row.requested_on else ""
    same = f" · duplicate of {_t(row.same_as)}" if row.same_as else ""
    state = _badges("unsourced" if row.unsourced else "sourced", row.status, row.provenance)
    return f"<li>{state}{_t(row.text)} <small>{_t(row.ref)} · {where}{when}{same}</small></li>"


def _request_group(group):
    key = escape(group.feature)
    anchor = f"feature-{key.replace('/', '-')}"
    noun = "request" if group.context_count == 1 else "requests"
    return (
        f'<h3><a href="./planning#{anchor}">{key}</a> · {_t(group.title)}</h3>'
        f"<p><small>{group.context_count} {noun}, shown as context only: not a priority or a "
        f"score.</small></p><ul>{''.join(map(_request, group.requests))}</ul>"
        f"{_omitted(group.omitted_requests, 'requests')}"
    )


def _requests(view, *, shown=True):
    if not view.requests_by_feature:
        return ""
    if shown:
        body = "".join(map(_request_group, view.requests_by_feature))
    else:
        body = '<p class="notice">Requests left out to keep the page small. Use the export.</p>'
    return (
        "<section><h2>Feature requests</h2><p>Imported requests a person linked to a feature, "
        "with the duplicates a person grouped under them. Features are listed by ID, never by "
        f"how many requests they have.</p>{body}</section>"
    )


def _banner(view, stale):
    notes = []
    if stale:
        notes.append("Update unavailable. Showing the previous snapshot.")
    if view.issue_count:
        noun = "diagnostic" if view.issue_count == 1 else "diagnostics"
        notes.append(f"{view.issue_count} {noun} in decision or research records.")
    notes.append(
        "Research and decisions are not scoped to a project: all are shown with the project "
        "and features they link to. A citation badge only means the citation resolves, not "
        "that the research was reviewed. Review means a person edits the record file."
    )
    return "".join(f'<p class="notice">{escape(n)}</p>' for n in notes)


def _decisions(view, *, diffs=True):
    if view.decisions:
        body = "".join(_decision(row, diffs=diffs) for row in view.decisions)
    elif view.query:
        body = "<p>No prior decision found for this query.</p>"
    else:
        body = "<p>No decisions recorded.</p>"
    query = f"<p>Filter: {_t(view.query)}</p>" if view.query else ""
    note = _omitted(view.omitted_decisions, "decisions") + (
        "<p>The filter searches the decisions shown here.</p>" if view.omitted_decisions else ""
    )
    return f"<section><h2>Decisions</h2>{query}{body}{note}</section>"


def _brief(row):
    title = f" · {_t(row.title)}" if row.title else ""
    head = f"<details><summary>{escape(row.feature)}{title}</summary>"
    if row.text is None:
        reasons = {
            "size": "The brief is too long to show here.",
            "ambiguous": "No brief: the feature reference is ambiguous.",
        }
        refused = f"No brief: the redaction check refused the field {escape(row.refused)}."
        reason = reasons.get(row.refused, refused)
        return f'{head}<p class="notice">{reason}</p></details>'
    # A read-only box, because the page allows no scripts and so has no copy button.
    label = f"Research brief for {escape(row.feature)}"
    return f'{head}<textarea readonly aria-label="{label}">{escape(row.text)}</textarea></details>'


def _briefs(view, *, shown=True):
    if not (view.briefs or view.project_brief):
        return ""
    if shown:
        project = ""
        if view.project_brief:
            project = (
                "<details><summary>Project competitor research and roadmap</summary>"
                '<textarea readonly aria-label="Project competitor research brief">'
                f"{escape(view.project_brief)}</textarea>"
                "<p>Save the roadmap proposals as JSON, then preview the patch with "
                "<code>etat-major research roadmap-preview PROPOSALS.json "
                "--project PROJECT --workspace WORKSPACE</code>.</p></details>"
            )
        body = project + "".join(map(_brief, view.briefs))
        body += _omitted(view.omitted_briefs, "features")
    else:
        body = '<p class="notice">Briefs left out to keep the page small. Use the CLI.</p>'
    return (
        "<section><h2>Research briefs</h2><p>Read a brief before you copy it: nothing is sent "
        "from here. Paste it into your research tool, save the answer to a file, then run "
        f"<code>{_IMPORT}</code>. The import creates an AI-generated draft "
        "that still needs your review.</p>"
        f"{body}</section>"
    )


def render(view: DiscoverView, *, stale: bool = False) -> str:
    head = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Discover</title><style>{_STYLE}</style></head><body>"
        '<header><nav><a href="./planning">Planning</a></nav><h1>Discover</h1>'
        f"{_banner(view, stale)}</header>"
    )
    # Optional parts give way in turn, so they never push the records off the page.
    steps = (
        (True, True, True, True),
        (True, True, True, False),
        (True, False, True, False),
        (False, False, True, False),
        (False, None, False, False),
        (False, None, False, None),
    )
    for review, briefs, ux, diffs in steps:
        research = "".join(_research(row, review=review, diffs=diffs) for row in view.research)
        note = _NO_CHANGES if diffs is None else ""
        decisions = _decisions(view, diffs=diffs)
        html = (
            f"{head}<main>{note}{decisions}{_ux(view, shown=ux)}{_requests(view, shown=ux)}"
            "<section><h2>Research</h2>"
            f"{research or '<p>No research recorded.</p>'}"
            f"{_omitted(view.omitted_research, 'research')}</section>"
            f"{'' if briefs is None else _briefs(view, shown=briefs)}</main></body></html>"
        )
        if len(html.encode()) < LIMIT:
            return html
    return (
        head + "<main><p>Display truncated. Narrow the decisions with ?q=.</p></main></body></html>"
    )


def _query(params):
    if any(key != "q" for key in params):
        raise ValueError("unexpected parameter")
    values = params.getlist("q")
    if len(values) > 1:
        raise ValueError("repeated query")
    return values[0] if values else ""


def register(app, current, stale, headers):
    from fastapi import Request
    from fastapi.responses import HTMLResponse

    @app.get("/discover")
    def discover(request: Request):
        view = current()
        if view is None:
            return HTMLResponse("Discover snapshot unavailable.", status_code=404, headers=headers)
        try:
            filtered = filter_decisions(view, _query(request.query_params))
        except ValueError:
            return HTMLResponse(
                f"Invalid Discover query (at most {MAX_QUERY} printable characters). "
                '<a href="./discover">Return to Discover</a>',
                status_code=400,
                headers=headers,
            )
        return HTMLResponse(render(filtered, stale=stale()), headers=headers)
