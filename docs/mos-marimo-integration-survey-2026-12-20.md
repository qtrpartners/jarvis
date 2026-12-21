# Mos Eisley → marimo in Jarvis: integration survey

Historical survey, 2026-12-20. Subsequent project-plan updates govern delivery.
Credential placement is now the selected external broker in
[ADR 0003](adr/0003-external-research-github-broker.md) and the
[broker delivery plan](git-github-broker-plan.md); alternative recommendations
below remain survey history, not the current selected design.

Survey date: 2026-12-20. Status: survey complete; implementation proposed.

Mos cannot currently complete this workflow through its connected coding route. Jarvis needs a marimo runtime, and Mos needs a notebook-capable coding profile. Merely installing marimo or adding prompt instructions will not resolve the source-policy and workspace restrictions.

## Scope and evidence

Objective: identify what is required for Mos to author a native marimo notebook, validate it in a Jarvis-compatible environment, publish the approved source to the durable research workspace, and show it correctly in the browser.

Inspected working checkouts and locally cached `origin/main` trees:

- Mos Eisley: `64c02a82fe7bfefdb1afda84a14e5a9df23d5747`.
- Jarvis: `f60a51221a88234d0a863cd54c97006ab8a6430c`.

The working checkouts are older: Mos is on a documentation branch; Jarvis is 146 commits behind its cached upstream and has modified planning files. Findings about current implementation use the cached upstream trees. No remote fetch, cloud inspection, installed release qualification, paid inference, or production execution was performed. Existing working changes were preserved.

Work-note guidance: Mos's `templates/WORK_NOTE.md` informed scope, evidence, and handoff. Invariants: preserve private research source, existing coding containment, durable storage, and Jupyter operation. This was a bounded source investigation plus one focused unpaid validator experiment; no implementation or deployment was attempted.

## Findings

### 1. Jarvis already has a marimo plan, but no implementation

[Existing delivery plan](https://github.com/qtrpartners/jarvis/blob/f60a51221a88234d0a863cd54c97006ab8a6430c/docs/marimo-project-plan.md) explicitly labels JPR-024–030 not started. Source inspection agrees: no marimo dependency, lock integration, entrypoint branch, or Compose service. The notebook role starts Jupyter on loopback port 8888.

The plan already proposes a suitable foundation: keep Jupyter, add optional marimo on loopback port 2718, share the same immutable image and `/data/notebooks` mount, and integrate configuration, authenticated readiness, supervision, release, rollback, and recovery. Reuse that backlog. Its historical CI/recovery observations are dated and should not be treated as current deployment findings.

Relevant Jarvis files: `pyproject.toml`, `uv.lock`, `docker/Dockerfile`, `docker/entrypoint.sh`, `compose/notebook.yml`, `compose/notebook.storage.yml`, `ctl/configuration.py`, `ctl/commands/deploy.py`, `ctl/commands/shell.py`, `ctl/commands/logs.py`, `ctl/release.py`, `packer/gcp/files/jarvis-compose`, and `scripts/smoke-image.sh`.

### 2. Mos's source policy rejects native notebooks

[`coding_child.py`](https://github.com/joshuamyers22/mos-eisley/blob/64c02a82fe7bfefdb1afda84a14e5a9df23d5747/src/mos_eisley/coding_child.py#L84) implements `validate_pure_source`: only pure function modules are admitted. Imports, decorators, general calls, and top-level assignments are rejected. `CodingBrief.source_policy` is restricted to `pure_python_v1`. Validation occurs in source snapshots, patches, and the worker.

A native notebook requires `import marimo`, `app = marimo.App()`, and `@app.cell`, making it incompatible before execution begins. The connected API and subscription coding routes do not provide an escape from this source profile. Ordinary chat is also not an implicit file-writing grant.

Focused experiment: executed only the extracted upstream validator and its constants against three strings. A pure helper passed; a minimal native notebook failed with `Local coding supports pure function modules only`; a decorated cell failed with `Coding functions cannot register runtime hooks`. This establishes an actual admission failure, not just a documentation limitation. No notebook code was executed.

### 3. The Git workspace contract also needs attention

[`coding_vcs.py`](https://github.com/joshuamyers22/mos-eisley/blob/64c02a82fe7bfefdb1afda84a14e5a9df23d5747/src/mos_eisley/run/coding_vcs.py#L265) requires a clean exact repository and rejects ambient files, including ignored files. Source snapshots require tracked regular files. A live research workspace containing caches, uncommitted browser edits, or environment directories can therefore fail admission.

Use a private research repository for notebook source. Jarvis intentionally ignores its own `notebooks/` directory; that directory in the public platform checkout is not the intended publication target. Design an explicit creation path for a new notebook rather than assuming an existing-source selection can name a missing file.

### 4. marimo supports file-based agent edits

Native notebooks are Python files, so browser automation is unnecessary for basic authoring. [`marimo edit --watch`](https://docs.marimo.io/guides/editor_features/watching/) synchronizes external saves into the editor. By default those changes become stale cells rather than automatically executing; autorun is a separate configuration choice.

Mos must preserve marimo's cell structure and dependency model: unique global definitions, no dependency cycles, consistent cell inputs/returns, and no reliance on cross-cell mutation being tracked. Keep reusable computations in importable research modules and notebook cells focused on orchestration and display. See [reactivity](https://docs.marimo.io/guides/reactivity/).

### 5. Correct code requires runtime feedback

The existing Mos worker is an offline pure-Python execution environment, not Jarvis's scientific stack. A new notebook-capable worker needs a pinned marimo version and the relevant Jarvis/research dependencies, with synthetic inputs and no cloud credentials for its initial checks.

Use `marimo check --strict` for notebook diagnostics plus bounded clean execution and explicit result assertions. HTML export can exercise execution and presentation, but passing an export alone is not a correctness assertion. Current interfaces are documented in the [CLI reference](https://docs.marimo.io/cli/); qualify them against the selected installed version before shipping.

For richer interaction later, marimo documents [agent pairing](https://docs.marimo.io/guides/generate_with_ai/) and an experimental [MCP server](https://docs.marimo.io/guides/editor_features/mcp/). Those may supply runtime inspection, but Mos has no evidenced marimo-specific adapter. Inspect the chosen version's capabilities and authentication before designing one. Pairing or MCP is optional for the first file-authoring milestone and does not bypass Mos's coding policy.

## Recommended integration

Flow: request → Mos freezes notebook/source/tests → isolated candidate worker validates and executes → existing review/integration controls approve → approved source reaches private durable research checkout → Jarvis marimo watcher loads it → researcher runs stale cells and inspects results.

1. **Deliver Jarvis's local marimo skeleton.** Start with JPR-024/025: qualify and lock a compatible marimo release, add the entrypoint, and run a synthetic native notebook in the shared runtime. Then complete service/configuration and operational work in JPR-026–030. Current CLI docs include token-file delivery, but test support and leakage behavior in the pinned release.
2. **Add an explicit Mos notebook profile.** Proposed name: `marimo_notebook_v1`. Admit native app structure and declared dependencies; update brief/patch/worker validation, creator/child instructions, live selections, review context, and execution receipts. Keep `pure_python_v1` intact. Allowing full cell Python expands execution capability, so containment must come from the isolated worker and explicit scope rather than an assumption that the old pure-function validator still applies. A structured cell patch plus trusted serializer is another design to evaluate, not an existing feature.
3. **Separate candidate validation from the live workspace.** Validate in clean staging. Publish only reviewed source with an expected revision/content check. Keep runtime caches and generated artifacts outside the clean candidate checkout. Explicitly design and test any change to the broker's ambient-file policy; do not broadly disable its checks.
4. **Choose one authoritative file location.** Prefer Mos running on the notebook host against the private research checkout mounted into marimo. If Mos runs elsewhere, use an explicit reviewed sync/publication step. A local `mos -C` path does not acquire access to a remote Docker volume. Verify UID 50000 permissions and ownership at the host/container boundary.
5. **Define concurrent-edit behavior.** One active writer per notebook for the initial workflow. Stop publication when the browser or another editor changes the expected source. Verify watch mode and save/reopen behavior. Keep external saves in lazy/stale mode initially so edits cannot silently trigger cloud writes or duplicate submissions.
6. **Teach and verify notebook semantics.** Add concise project guidance plus a known-good native template to the research project. Include permitted imports, shared functions, storage helpers, explicit data dates, and execution commands. The actual writing route must receive this guidance; placing an `AGENTS.md` file alone is not proof that it reached the model.

## Smallest end-to-end acceptance slice

Use one private fixture repository and one notebook with a synthetic local dataset, a pure shared transform, a table/chart, and a deterministic expected result.

- Mos changes a specified cell and shared transform through the selected notebook profile.
- Notebook checks and clean execution pass in a pinned Jarvis-compatible worker; expected values are asserted.
- Duplicate definitions, dependency cycles, missing dependencies, stale source, failed execution, and an intervening browser save block publication or produce clear failures.
- Approved source reaches the exact mounted file; browser watch reflects the changed cells and execution produces the expected result.
- Restart preserves the file and revision. Host replacement/recovery and rollback join the later Jarvis operational acceptance gates.
- Cancellation or lost integration acknowledgement preserves uncertainty and does not automatically repeat a write.
- Notebook validation cannot execute health checks against arbitrary user source or run with provider credentials by default.

Retain source revision, lock identity, worker/image identity, fixture checksum, test outcome, and integration outcome. Keep private outputs and credentials out of public evidence.

## Handoff

Next smallest action: implement the synthetic Jarvis runtime skeleton and a Mos notebook-profile spike against the same fixture. Their acceptance target is the end-to-end slice above. A marimo service alone leaves Mos unable to write the notebook; a Mos policy change alone leaves Jarvis unable to serve or validate it.

No application code changed. No installed marimo, image build, browser interaction, cloud deployment, or full repository test suite was run. Open implementation choices: pinned marimo version, notebook-profile design, exact source publication mechanism, and whether runtime inspection beyond file watching is required.
