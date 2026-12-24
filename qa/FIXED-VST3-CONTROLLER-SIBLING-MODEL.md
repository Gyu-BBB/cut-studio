# Fixed authored VST3 controller sibling model (QA source only)

**No runtime, product route, controller UI, or generic VST3 acceptance.**
No child processes, sandbox, pipes, server, filesystem, media I/O or network
are started by these modules or their tests. There is intentionally no command
to launch a sibling supervisor.

## Why this model exists

A previous exact authored-controller probe succeeded with the pinned
controller/component state and synthetic PCM acceptance. The subsequent
native backend HTTP attempt reached certified source/artifact and approval
validation, staged the worker, then got the allowlisted
`worker-sandbox-apply-denied` error applying the nested Seatbelt policy. The
backend's outer localhost-only policy and the worker's original strict
file-read-only/no-network profile **must both remain**. An ordinary
unsandboxed app or plugin, relaxed policy, general IPC service, or generic
launch broker is not a solution.

A possible future design is one separately reviewed fixed launch authority
inside one new externally guarded owned session. It independently launches
the unchanged local-server and authored-worker profiles as siblings. This
authority is not an app, HTTP service, privileged daemon or PCM proxy. Whether
the real OS can provide this exact launch/descriptor isolation remains
unverified. Existing product changes are withheld.

## Pure control protocol

`qa/fixed_vst3_sibling_protocol.py` pins the previous exact authored receipt
SHA, exact step 2/parameter/state, synthetic PCM16 SHA and independently
expected synthetic PCM24 SHA. Its `approval_pin` reproduces the held native
selection & approval digest for an exact synthetic registered source and
prior output ID; the reference test hashes were compared to the earlier
canonical native approval-data format. Never accept a caller-selected
command, plugin path, asset bytes, profile, file descriptor or environment.

The four slots are fixed, ordered: normal copy, exact replay, injected exit,
injected timeout. The trusted *fixture* setup must independently bind the
exact uploaded synthetic source and expected registered identity; the replay
requires the exact independently verified normal copy identity/PCM digest.
The pure model does not prove that a supplied ID or digest is trustworthy.
Future actual fixture code must establish that provenance separately;
neither IDs nor a checksum constitute a person's authorization. Native
approval validation and source/recipe/previous-copy verification must occur
before signalling the slot and again before exclusive publication.

Each slot uses a distinct nonzero 32-byte secret and 32-byte challenge, a
fixed-size request and fixed-size terminal frame, HMAC with separate magic
domains, exact slot nonce, receipt and approval binding, no dynamic data
selector. Malformed/replayed/wrong-slot frames cannot grant another slot.
The actual direction-specific inherited anonymous FD capability is essential:
HMAC alone does not authenticate a compromised process possessing the key.
Future setup must generate unpredictable unique keys/challenges privately,
transfer only the correct endpoint and close all unused descriptor copies.
No secret, nonce, FD, path or executable selector enters HTTP, env, logs,
argv or a shared path. No pathname sockets or TCP IPC transport are introduced.

An exact request consumes its launch slot once. The existing 3-second/1-second
deadline starts conservatively at acceptance (not later at launch), includes
handoff and successful terminal delivery, and cannot be extended. An outer
75-second QA wall applies; timeout failure-terminal cleanup/delivery has an
additional conservative 2-second cap and never permits publication. Missing,
late, inconsistent or unverified results close the sequence. There is no
worker retry. The injected exit/timeout cases cannot reach verification.
The supervisor only provides fixed terminal status, after exact process exit,
empty stderr, unchanged artifact pins and verified private cleanup. It
does not read PCM or output sample data.

A successful terminal means **verify-only**, not publish. The native server
must independently read precisely 192,016 output bytes (16-state header and
192,000 processed float PCM bytes), enforce EOF, compare both states and
exact expected PCM independently, reverify the source/prior/approval and
perform the existing exclusive copy publication. The pure
`ServerVerification` contains assertions from that hypothetical trusted
verification; it does not implement or replace actual verification. Only
after exact normal-copy verification does the model permit the next test
slot. The model is not wired to any HTTP route.

Still required before any actual launch: reviewed fixed process argv and
original profile pins, stage ownership and exact artifact pin/mode checks,
close-on-exec private one-way pipes and bounded nonblocking read/write/EOF
with backpressure, launch/terminal control isolation, trustworthy fixture
identity/approval provenance, and observed operation under both independent
original sandbox profiles. All of these must be independently established;
unit tests on this model do not establish them.

    PYTHONPATH=. python3 -B -m unittest qa.test_fixed_vst3_sibling_protocol

The focused tests cover canonical approval pins, fixed framing, invalid MAC,
slot/nonce/receipt/approval tamper, duplicate/replay/timing denial, expected
failure-only terminal modes, cleanup/exit/EOF/state/input-output evidence
refusal, and one-shot ordering using synthetic metadata. No actual controller
worker or PCM is generated, parsed, transmitted or rendered.

## Pure owned-session aggregate model

`qa/fixed_vst3_sibling_accounting.py` is a separate pure model for the
externally guarded single owned session. The supervisor must be its own
group/session leader, and the two declared sibling roots must be exact
observed children of that leader. Each live process is bound by PID, UID and
trusted generation/start pin. A server descendant must retain exact ancestry
within that session; the strict worker must have no descendant. Unexpected
direct roots, lost ancestry, PID reuse, UID/session changes, duplicate rows,
escaped processes and missing/retired roots refuse the sample. A prior root
may be retired only after all its observed members are absent; this model
never signals a process or guesses identity by command-name substring.

One reconciled snapshot accounts for the supervisor, server, worker and all
verified server descendants together. Their RSS sum and minimum nice are
checked by the unchanged active `chunk_export_resource_guard.enforce` using
its exact existing thresholds. Outside CPU includes all other sampled rows;
outside FFmpeg/FFprobe are still a guard refusal. Memory pressure, disk and
private stage metrics must be sampled by the trusted outer authority, not by
the HTTP request. Before-start/after-exit guards, user-idle gate and real
wall/log/byte limits must also remain independently enforced.

No operating-system sampler or cleanup/signal authority is provided here.
Before real execution, the trusted outside owner must demonstrate actual
one-session launch with both independent profiles, non-reused exact identities
and reliable aggregate identity/resource sampling from the same observation.
It must reject detachment, detect descendants not represented in a sample,
keep the leader pinned until descendants are drained, verify final marker
absence and owned cleanup. A pure snapshot model cannot observe an unobserved
escape, establish kernel ownership, prove trusted PID generation, or authorize
terminating another process. If equivalent supervision cannot be established
under the existing guard, this design stays blocked.

    PYTHONPATH=. python3 -B -m unittest qa.test_fixed_vst3_sibling_accounting

The model tests exercise aggregate RSS cap (siblings individually under cap
but jointly over), outside CPU/media processes, minimum nice, existing
free/disk/stage caps, missing/unknown roots, wrong identity or UID/session,
detachment/escape, duplicate rows and exact retirement. They use synthetic
rows only, without process inspection or launch.
