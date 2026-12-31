# Staging recovery image-signature access

The frozen maintenance integration [run52890311095](https://github.com/qtrpartners/jarvis/actions/runs/52890311095)
passes its actual success/failure probes, output and remote-log checks, trusted
qualification validation and independent cleanup. Both probes used the immutable
Airflow3.3.2/PyArrow26.0.1 image `sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`.

The dependent physical-recovery [run52892826109](https://github.com/qtrpartners/jarvis/actions/runs/52892826109/job/163748752683)
fails at its fresh Cosign image-signature check: the existing staging recovery
identity is denied `artifactregistry.repositories.downloadArtifacts` on the
staging `research` repository. Restore exercises are skipped. No SQL clone,
snapshot or replacement VM is created. Independent cleanup passes, and the
original staging notebook's RUNNING state is restored. No physical restore is
qualified by this failed run.

Declare one `roles/artifactregistry.reader` membership for the existing recovery
service account on the staging image repository, matching the existing
integration-reader pattern. Create no such membership in development or
production. Keep project-wide recovery roles unchanged and report the scoped
membership in the IAM contract. Image/source/dependency versions, signature and
approval checks, application/runtime code and resource limits are unchanged.

All34 mocked Terraform identity tests pass, including the exact staging
principal/repository, absence of a project-wide registry grant, and development/
production exclusions. The new staging case gives recovery a distinct mock
identity so an accidental integration-account grant cannot satisfy it. Terraform
formatting and whitespace checks pass. No live backend or IAM apply is used by
these mock tests. Full exact-head CI remains required for source merge review.

This is a source proposal. No reader grant or new qualification start is applied
or authorized by it. Source integration, a reviewed staging Terraform plan/apply
and a fresh bounded execution lease remain separate gates. The previous starts
are consumed. Before another attempt, correct the operator's instance-scoped SQL
operation read and resolve the observed dispatch/pause ordering race. Retain the
observer read failure and its independent cleanup evidence; no signature bypass,
blind workflow retry, production restart or full DASH-006 acceptance is included.
