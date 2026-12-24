# QA-04 guarded copied interactive pre-bind candidate

This is source-only candidate code. It has not executed the copied worker.
It is not an independent interactive editor, clean-Mac install, HTTP,
browser, media, or distribution acceptance result.

The separately approved future command is:

    CUT_STUDIO_QA_PRIVATE_BOOTSTRAP_PREBIND=1 PYTHONPATH=.:qa python3 -B \
      -m qa.offline_editor_prebind_execution \
      [same exact 23 prior bootstrap planner positional pin arguments] \
      --deny-original-root /opt/homebrew --approve-private-prebind-proof

No automatic execution or retry. Both explicit approval and the fixed
ARM64 macOS/environment gate are required. The planner recomputes the
full original metadata output and compares exact previously observed
stdout SHA, canonical contract SHA and generated worker source SHA.
No arbitrary source/script, new fixture, alternative plan or loosening
of the metadata pin is accepted. Runtime static signatures and all
files are checked independently before staging and after the worker.
The original private reports, source ZIP and runtimes are not changed.

Only a newly created owner-private 0700 root directly below
`/private/tmp` with fixed prefix is used. The parent stages exact 0600
source bytes and six named empty scratch directories before the child.
It checks the full bounded tree, including exact empty directories, and
policy/source files before and after. The child uses the exact verified
embedded CPython executable with isolated, no-site/no-bytecode flags.
Unlike the ordinary renderer, this policy allows no process-fork, no
FFmpeg/FFprobe execution or data reads, no file writes and no network.
The two fixed media entries have only metadata permission for the
native server's configured local pair existence/access check; any
kernel refusal remains a blocker, without fallback. Only exact source,
copied interpreter files and approved directory reads are permitted,
apart from the previously verified macOS system-library exceptions.
The source launcher is not invoked: its absolute temporary allocation
remains outside the policy.

Existing resource guards, idle gate, recursive stage byte caps, nice
level, closed process ownership and cleanup rules are reused; timeout
is 30 seconds (copied Python smoke bound). The child is a single owned
session with fixed stdout/stderr caps and clean stderr requirement.
Unverified process cleanup retains the private stage; no unrelated
process is killed and no directory outside the fresh owned root is
removed. A fully verified stage is removed before a success result is
returned. No private paths, raw logs or source bytes are emitted.

The sole worker validates native import, initialized private empty
store, exact direct static bytes, and fixed marker-only metadata in
memory. No HTTP listener, socket attempt, browser, native app launch,
media processing, actual project writes, or media executable is used.
Any failure is redacted and must not be treated as positive evidence.
Future HTTP loopback policy, actual save/reopen and interactive browser
acceptance remain separate.

Pure tests:

    PYTHONPATH=.:qa python3 -B -m unittest \
      qa.test_offline_editor_prebind_execution qa.test_offline_editor_bootstrap_plan

12 passed. These tested exact bound plan and worker tampering, false flag
types, no approval refusal, single-executable and no-write/no-network
profile, metadata-only media access, extra empty directory/file/link/mode
refusal, and strict worker report shape. No proof child, server or media
execution occurred.

## Actual one-time guarded attempt

The exact candidate 4b0035df7d4c687ff8bf433556bb1c37cd12a410
was invoked once with the separate explicit mode/approval and all prior
23 exact pinned positional arguments. It exited 1 with status
`blocked`, reason `private prebind proof refused`, and
`completionUnverified: true`. Listener, HTTP, independent editor,
clean-Mac, redistribution and publication flags were all false.
The emitted sanitized JSON stdout (including terminal newline) has
SHA-256 `0f93d487e1649e62658e074acf19c0e1197fcc42fb5de64b199e0f9b026b2f22`.

Immediately afterward a read-only count of the fixed private prebind
stage prefix was zero. The closed refusal does not reveal which
prerequisite or guard stopped the attempt, whether the worker reached
launch, or whether it ran; no positive prebind or runtime acceptance
is claimed. The result does not justify relaxing the guard, allowing
broader metadata or filesystem access, or retrying. No retry was made.
No private path, log or user data is recorded here.

## Closed refusal diagnostics (source-only)

The blocked attempt above cannot be retrospectively classified from its
redacted result. The next source revision distinguishes approval, plan
pin, runtime pin, private staging, resource guard, child launch, child
ownership/monitor/exit/output, worker proof, final inventory/pin, and
cleanup. It emits only the fixed phase and failure-category enumerations.
For a resource stop it additionally emits only the already accepted guard
phase and violated field (or sample unavailable), never the raw sample.
Unverified ownership/root cleanup takes precedence and retains the existing
private stage retention rule. The successful result schema, source/contract/
worker pins, sandbox profile, writable permissions, guard thresholds and
timeout are unchanged. No further actual prebind attempt has been made.

16 focused pure/mocked tests passed; no external proof, server, network,
media or copied-interpreter worker was launched. This is diagnostic
instrumentation for a separately authorized future attempt, not evidence
of the cause of the previous refusal or a new acceptance claim.
