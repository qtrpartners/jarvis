# Native notebook readiness failure capture

Merged main `8e34518dfb93214b8da446a6d3f9bb9853af945f` has 49 passing checks
and one failed Linux notebook check. Both inspected attempts failed after HTTP
kernel creation: HTTP remained 200/idle with one connection and IOPub status
messages, but no matching shell reply arrived within 45 seconds. The first failed
before the PID-limit probe; the targeted repeat failed earlier at Bob's availability
probe. Both retained artifacts report complete task cleanup. Nearby proxy EPIPE
messages do not establish the cause.

Twelve direct local creation/execution/deletion cycles passed with the installed
frozen Jupyter packages. That does not reproduce or qualify the Linux Hub path.

This test-only diagnostic observes a failure before its owned kernel is deleted:

- Match exactly one running synthetic backend by Hub, kind and user labels.
- Read numeric cgroup counters and aggregate process/thread/FD/state counts;
  the snapshot process has a three-second alarm. No command lines, environments,
  connection-file contents, credentials, notebook contents or raw messages leave it.
- Compare fresh authenticated Hub and direct-backend connections with four-second
  metadata-only shell/control probes. Keep the original Host and Origin and disable
  proxies only for these task calls. No user code is sent by the observer.
- Retain counts, channel reply flags, elapsed time and exception class only.

Observation cannot qualify the failed kernel or retry the failed user operation.
The original 45-second readiness failure, resource limits, authentication, quotas,
TTL and cleanup remain required. No application, workflow, release verifier or
promotion code changes. The diagnostic may not reproduce; no repair is claimed.

The owner-approved PR167 merge is complete. Its one protected evidence-verification
invocation remains unused and blocked on successful exact-main CI. This branch
does not change that gate or authorize another commit, protected invocation,
publication, GCP start, deployment or full DASH-006 acceptance.
