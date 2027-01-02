# Approved synthetic durable runs

TEAM-003 adapter **1.3.0** adds separately approved durable submission using the
existing versioned `ResearchRequest` and GCP Cloud Run Jobs backend. Development
uses typed synthetic provider fixtures. No cloud job or live model is invoked by
this implementation's qualification. Real research/model access stays disabled.
Other provider brokers and live operating qualification remain separate work.

Deploy matching schema/controller/client artifacts. Upgrade an existing kernel
installation once, as the existing schema owner:

```sh
python -m jobs.common.agents.admin runs
python -m jobs.common.agents.admin controller REGISTERED_CONTROLLER_LOGIN
```

Fresh installation includes the schema, with execution capabilities off by
default. The migration retains existing immutable policies and receipts. It adds
a globally unique run-ID binding so an unknown submission cannot be retried under
a new proposal or grant. Create a new run ID and new owner approval only after
reviewing the previous outcome; never use that as automatic recovery.

The trusted controller requires `RP_AGENT_RUN_PROFILES_FILE`, an owned private
regular JSON file in a private directory. Its `schema_version: 1` body contains
`profiles`, keyed by an explicit profile name. Each GCP profile requires:

- `provider: gcp`, `classification: synthetic`, project ID, region and job name.
- Exact submitter email, absolute private `credential_file`, and worker service
  account. Credentials are read only on the controller. Ambient ADC and caller
  credentials are not fallback mechanisms; the API endpoint is fixed.
- `template_sha256`: SHA-256 of canonical JSON for the frozen SDK's
  `run_v2.Job.to_dict(job)["template"]`, observed from the approved deployed job.
- An explicit dedicated `gs://BUCKET/PREFIX` storage URI.

Provision a new immutable agent policy selecting adapter 1.3.0, `run.submit`,
active project retention and at most four `runs` approvals. Each approval has
`id`, profile name, `profile_sha256` (canonical complete `RunProfile` model JSON)
and a complete exact `ResearchRequest`, including its fixed run ID, image,
source commit/tree/lock, input snapshots, parameters, seed and resource class.
The first broker supports small/medium resources. The owner must verify all
source, inputs, images and outputs as synthetic. The request's environment,
project and individual identity must match current native authority. All input
and report-disclosure rights are rechecked before proposal, approval, submission
and human review; revocation hides the retained request body.

```sh
ctl projects agents prepare-run CONNECTION APPROVAL /private/run-intent.json
ctl projects agents propose-run CONNECTION /private/run-intent.json
ctl projects agents review-action PROJECT ACTION_ID
ctl projects agents approve-action PROJECT ACTION_ID --request-sha256 REVIEWED_SHA256
ctl projects agents perform-run CONNECTION ACTION_ID
ctl projects agents action-receipt CONNECTION ACTION_ID
```

Review the full exact request before approval. Reuse the saved private intent
and operation ID. Native state claims the submission once; the protected profile,
current dataset rights, native job template, image/resources and service identity
are checked before provider I/O. SDK mutation retries are explicitly disabled.

A complete action means **submission confirmed**, with exact run/request/provider
execution references. It does not claim that computation succeeded. The durable
run continues independently of workspace stop or agent expiry. Use existing
governed run/report publication interfaces for results, with current permissions.

If submission is uncertain, do not retry or cancel it. The human may inspect the
provider independently and provide one exact candidate execution for readback:

```sh
ctl projects agents resolve-run PROJECT ACTION_ID --request-sha256 REVIEWED_SHA256 --execution EXACT_EXECUTION_NAME
```

This route only reads the exact scoped provider execution and validates its
identity, service account, image, resource bounds, arguments and complete request.
It rechecks current human disclosure/project rights before retaining confirmation.
An absent or mismatching execution leaves the action and retention hold unresolved.
The agent has no recovery/approval tool or provider credential. See the
[verification record](team003-runs-verification.md). Matching staging artifacts,
deployed login/proxy/client and full environment backup/restore remain pending.
