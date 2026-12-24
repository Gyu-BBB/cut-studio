# Private signed CPython framework smoke (opt-in QA only)

This checker never stages or installs Python. It accepts exactly the separately
approved private version-root and its adjacent, pinned v2 stage receipt, plus
the pinned original source plan. It rechecks the exact inventory, all file
bytes and ownership/modes, native after-rewrite graph, strict individual and
embedded app signatures, and the version-root/library resource slot -3
binding before and after execution.

Only in an explicitly authorized quiet ARM64 Mac session, run:

```sh
CUT_STUDIO_QA_PRIVATE_PYTHON_FRAMEWORK_SMOKE=1 /absolute/trusted/host/python3 -B \
  offline_python_framework_smoke.py /private/path/version-root \
  /private/path/plan.json PLAN_SHA256 RECEIPT_SHA256 \
  --deny-original-root /opt/homebrew --approve-private-framework-smoke
```

The operator supplies exact canonical owner-private paths, external plan and
receipt SHA-256 pins, and every distinct legacy source/alias root. The
actual command needs a separately reviewed exact invocation. No defaults,
retries, silent fallback, downloads or unsandboxed execution are provided.

Both recorded launch paths (stub and embedded app executable) are tried under a
default-deny Seatbelt profile, with exact pinned files, ancestor metadata,
system library paths, and no arbitrary executable, user data, write, or
network allowance. The large exact profile is parent-generated outside the
signed root, not loosened to a recursive private path. The child is run with
only sanitized environment and CPython isolation/no-site/no-bytecode flags.
Its four prefix values and both executable values must point to the verified
private version-root and specified launcher paths; its three search paths must
be the private stdlib, lib-dynload and absent optional zip location. A fixed
set of stdlib modules and 15 native extensions are imported; native module
paths are matched by exact receipt record and expected basename. Both
interpreters must report the same Python version and module origins. In-memory
compression, hash, SQLite, SSL metadata, decimal, ctypes and socket checks are
included. Only owned synthetic read/write witnesses and a test-owned loopback
listener are used to verify denial, never unrelated user files or external
hosts. Resource guard refusal continues to terminate only the owned child
and reports only aggregate stage/phase/violated field/sample.

A copied framework may be rejected by macOS Seatbelt policy compilation,
dynamic loader, resource limits or Python's path computation. Such failures
remain failures; they are not a reason to loosen any scope or fabricate
success. The fixture tests exercise validation only and never launch a copied
interpreter. Even success proves a bounded private CPython import test on this
Mac, not a complete conventional framework bundle, editor function, all
stdlib facilities, independent clean-Mac deployment, redistribution license
or public binary publication.

## Actual owned Mac QA (0.160.0)

The exact private framework smoke invocation failed closed during the embedded child phase because outside CPU was 202, above the unchanged guard. No private runtime, independent editor, clean Mac or redistribution certification is asserted.

## Separate quiet-window owned Mac acceptance (0.161.0)

Both the copied stub and copied embedded executable completed with Python
3.13.3, the exact private prefixes and search paths, and identical origins
for 32 modules (15 native extensions). In-memory checks and denial of
owned unrelated file reads, writes and loopback connection all passed.
All pinned copied files were unchanged. This verifies only the private
copied framework import path on the tested Mac, not the independent
editor, conventional full bundle, clean Mac installation or redistribution rights.
The separate copied FFmpeg attempt remained blocked at version-primary
child-active with outside CPU 201 under the unchanged resource guard.
