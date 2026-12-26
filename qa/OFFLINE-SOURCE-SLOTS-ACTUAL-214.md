# Held actual private source-only installation slot acceptance

This is a distinct, source-only QA04 witness, not a retry of the previously
blocked nested runtime launch, Homebrew install, browser, or FFmpeg proof.
It must not be executed until the exact source and commands are independently
reviewed and the fresh Mac resource check is permitted. No dependency install,
runtime launch, live app, user project, port, media or redistribution.

Two fixed source directories from reviewed Git revisions supply the captured members:
public dfd977b4bfefad94fe4e7270755e9c8af6174179 (.191.0), and the reviewed
developer source-slot product e293e33f812f5d615679754f0f45a90a973da150 (.192.0,
not a new public release). Their complete source inventory/manifest SHA256 and
compressed archive sizes/SHA256 were independently calculated in memory from
immutable Git blobs and the existing deterministic documented ZIP spelling.
No product packager or installer was called to calculate those pins. The
calculation used exact CPython 3.13.3/ARM64 and zlib 1.2.12, pinned zipfile
stdlib source and local executable hashes, without writing archives.

On approval, invoke once, with the exact reviewed witness commit and
source SHA256, from the witness's isolated worktree, under the existing
Mac process/idle/resource thresholds, nice 15 and one **network-only** outer
Seatbelt for trusted source operations (not the previous strict runtime
bootstrap that was refused). For example, fill the two reviewed pins:

```sh
env -i HOME=/var/empty PATH=/usr/bin:/bin LC_ALL=C CUT_QA_SOURCE_SLOTS_ACTUAL=1 \
  /usr/bin/nice -n 15 /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' \
  /opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13/bin/python3.13 \
  -I -S -B qa/held_offline_source_slots_acceptance.py \
  --approve-fixed-source-slot-proof <reviewed-witness-commit> <reviewed-witness-sha256>
```

Refuse on a missing or changed exact Python/zipfile/source/hash/version,
worktree, resource/idle check or actual kernel loopback denial. No retry,
guard relaxation, interpreter fallback or runtime path. No Git executable, config, index, filters, hooks or product packager is
invoked at actual proof time. The reviewed witness commit is the external
operator's approval reference; this program verifies its own exact SHA,
not a live Git HEAD or a clean checkout. Only the three existing fixed OS
resource/idle probe commands may spawn, with a scrubbed environment,
hard-capped streamed pipes, time bounds and WNOWAIT ownership of the
unreaped direct session. No signal after reaping. A failed probe halts;
this is not a general arbitrary-descendant or OS filesystem-sandbox
claim. The source-slot app itself is never started.

Capture only the source files named by the two exact predeclared immutable
manifest hashes (generated from reviewed Git objects in the source-only
planning phase). Verify the captured bytes and their directory identity,
independently construct the deterministic ZIP in memory, and require the
exact predeclared archive SHA/size BEFORE writing the private archive and
calling prepare. No actual product packager or Git acquisition is tested.
Independently verify all ZIP member/manifest digests.
Use the actual new prepare/verify operations to create and check both
private slots, compare the app file inventories/modes/hashes against the
independent archive oracle, verify the earlier slot again without any
active pointer, and ensure nine wrong SHA/mode/extra/source-tamper/duplicate/
interrupted-slot refusals. The interrupted case is a controlled injected
write failure in a separate private slot root, not a real installation
failure. Restore only the witness's owned synthetic mutations and check
both original archive/app inventories and the captured named source bytes
unchanged. This is not whole-worktree inventory or cleanliness evidence. Owned private marker and scratch removal must succeed
for acceptance. Closed aggregate receipt only; no paths, media, source code
or private errors in output.

This proves only the actual private source slot install/verify/reselection
capability from two pinned source archives with already installed local
Python. Native editor/runtime, browser, 3 representative interactive
workflows, clean dependency-free Mac and redistribution rights remain
unverified. No completion status promotion.

Pure tests check the held exact fixture/contract and mocked refusal paths only.
No actual witness command, application, package installation, media tool,
browser, SDK, public push or output upload has run.

## Actual corrected source-slot attempt — refused, held

Exact reviewed source witness `0c269eddd15c1e04b1fcc56f21f6d50fac368fd6`
(SHA256 `32622252617fe893ec76b41b876d0fed0c48b13a2538426f99d2c14998f4fe2d`)
received one authorized fresh-guard invocation. It exited 1 after
0.01053 seconds with the only output `HELD_SOURCE_SLOTS_REFUSED`.
There was no phase marker, proof JSON, accepted installation-slot result,
or observed stage/cleanup evidence. The closed refusal does not identify
which condition failed. It establishes neither actual slot installation,
archive recreation, re-selection, runtime/host readiness nor QA04 completion.
The prior product and three pure fixture/mock checks remain source-only.
No rerun, guard relaxation, or fallback is authorized by this result.

Static source review shows the same generic refusal can originate from
multiple independent bootstrap, source/runtime pin, kernel network denial,
resource/ownership, capture, archive or slot conditions. A short exit
without an acceptance record is not sufficient to identify any one of
them. Do not infer the failure cause or claim an installer defect. A
potential separately reviewed diagnostic would need finite stage labels
at existing gates, without exposing paths, data or raw exceptions, and
without changing any predicate; no such execution is authorized here.
