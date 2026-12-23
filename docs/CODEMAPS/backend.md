# Backend: CLI and web routes

Entry `etat-major = etat_major.cli:main`. Dispatch dict maps command -> handler; exit codes via `cli_json.py` (OK / PROBLEMS / USAGE). `--format text|json` on trace, index, decisions list, progress, workspace validate, components, gradle.

## CLI: command -> handler -> main callees
```
trace <ref>            cli._trace            load_workspace, load_graph/load_wiring (_load_indexes), trace_cli.trace_report:
                                             feature ref: trace.trace_feature, render.render_trace
                                             code ref: code_trace.trace_code, render.render_code_trace
                                             research/decision ref: consequences.trace_consequences,
                                             render.render_consequences
decisions list         cli._decisions_list   load_workspace
index                  cli._index            repo_index.load_repo_index
progress               cli._progress         evidence.load_progress -> derive_progress, evidence_git.load_git,
                                             evidence_records.load_prs/load_releases, meute; evidence_render
workspace validate     cli._workspace_validate  load_workspace(validate_all=True)
research brief|import|roadmap-preview
                       cli._research          research_brief (brief_types, brief_sections) | research_import | roadmap_preview
research import --requests, research requests propose
                       request_cli.run_requests  request_import (request_rows, request_redaction) |
                                             request_proposal (patch only); Discover lists them via request_view
milestone propose      cli._milestone         milestone_proposal.milestone_patch (revision check, patch only)
milestone closeout     cli._closeout         closeout_cli.run_closeout: closeout_history.load_history (approved versions from Git),
                                             evidence.derive_progress, closeout.compare; --wording: closeout_wording.wording_patch
record propose         cli._record            record_proposal.record_patch; frontmatter_edit.edit_frontmatter
task context           task_cli.run_task     context_pack.pack_text (context_pack_records, _sections, _text)
plan propose           plan_cli.run_plan     plan_import.plan_patch: plan_source (bounded reads), plan_private (redaction check), plan_markdown (sections),
                                             plan_spec_kit | plan_openspec (mapping), plan_fields (shared rules, list of leftovers);
                                             ids from roadmap_preview, patch from proposal_input
export planning|discover|understand --json
                       export_cli.run_export  versioned local exports without the web extra
export snapshot        export_cli._run_snapshot  roadmap_snapshot (chosen milestones only) -> roadmap_snapshot_html.render;
                                             record_state (HEAD and uncommitted records)
gradle deps|drift      gradle_cli.run_gradle gradle.load_dependencies; drift: floorplan.load_graph(architecture=True),
                                             trail.load_wiring, gradle_drift.compare_dependencies
components validate|map|coverage|seed
                       components_cli.run_components  components.load_component_workspace; coverage: floorplan.load_graph;
                                             seed: components_seed.seed_components, component_paths
floorplan scan|build|refresh
                       floorplan_runner.run_floorplan_cli -> run_floorplan (node subprocess), renames reconcile
serve                  web.run_serve         planning_view.load_planning_view, uvicorn (127.0.0.1)
```
Errors: `TaskFileError` (file + field) -> message, no tracebacks.

## Web (web.py `create_app`, FastAPI, optional extra)
Host allowlist 127.0.0.1/localhost; docs/openapi off; CSP `default-src 'none'`, no-store (only the version-named Mermaid file may be cached). Planning adds `script-src 'self'` only with a diagram to draw (`planning_diagrams.page_headers`).
```
GET /, /planning   snapshots.responses[0]  <- planning_view.load_planning_view -> planning_html.render (context_pack_html: packs per task)
GET /fleet         responses[1]            <- planning_html.render_fleet
GET /assets/...    planning_diagrams.register  <- pinned Mermaid and assets/diagrams.js, two exact paths
GET /project.json  responses[2]            <- versioned Planning export
GET /discover      discover_html.register  <- discover_view (records, citations, UX groups, brief panels)
GET /understand    understand_html.register -> _selection -> render(nav)   (query params; 400 invalid, 404 no snapshot)
GET /portfolio     responses[3]            <- portfolio.build_portfolio -> portfolio_html.render (every project)
GET /refresh, /fleet-refresh, /portfolio-refresh  (token-gated, 403 otherwise)  -> _Snapshots.update(reload) re-runs load_planning_view
```
`load_planning_view` loads workspace, components, indexes, prs, releases, git, meute, manual review, execution links, then `derive_progress`, `understand.build` (which keeps the `HEAD` read by `load_git`). `review_changes.load_review_changes` compares reviewed records with the commit `review_history` finds in the workspace's own repository; `review_changes_html` renders it on Discover and Planning. `freshness.freshness_notice` renders the revision notice on Planning and Understand.
