# Private CPython framework version-root staging (QA04 partial)

This is the source-only implementation of the next stage after the read-only
[framework plan](OFFLINE-PYTHON-FRAMEWORK-PLAN.md). It is not an independent
runtime installation, an executable import test, a complete signed Apple
framework package or a distribution/rights certificate. No real installed
framework files have been copied, edited, signed or executed by this review.

Use only the exact already-reviewed private source plan and its recorded
SHA-256, in a quiet and separately approved private local stage:

```
python3 -B offline_python_framework_stage.py \
  /absolute/private-framework-plan.json PLAN_SHA256 \
  /absolute/new-private-version-root --approve-private-framework-stage
```

The stage recomputes the complete source layout, selected regular-file source
hashes and contextual native graph from explicitly trusted roots. Any plan
or source change refuses before writing. It exclusively creates an owner-
private 0700 new destination outside those roots, copies only the specified
regular files with exact pinned hashes and relative directories, preserving:

- root `Python` framework library;
- `bin/python3.13` launcher stub;
- `Resources/Python.app/Contents/MacOS/Python` embedded real interpreter,
  app metadata and resource data;
- original selected `lib/python3.13` source stdlib and all 77 planned
  native extension locations for the currently inspected source;
- separate proposed private supporting dylibs under `lib/cut-private-native/`.

The generic flat FFmpeg relocation is not used for this framework: the
launcher and prefix discovery depend on the actual version-root layout.
Known external site/package aliases, caches, build metadata and old
signature resources are excluded by the read-only pinned plan. Existing
installed files, aliases, user packages and live application state are not
edited or copied outside the explicitly selected scope.

Exactly the copied native files have their load commands changed by the
existing bounded `install_name_tool` plan, with non-system edges checked to
resolve inside the copied graph. The stage signs each copied native image ad
hoc, except the embedded main executable, which is signed via the containing
`Resources/Python.app` itself, last. No `--deep`, entitlements cloning,
keychain credentials, publisher signature or notarization. The only allowed
new generated file is the embedded app's expected `_CodeSignature/CodeResources`;
its directory and regular file are checked and normalized to private modes.
Unexpected output, symlink or signer failure refuses rather than copying
unplanned content. All copied image signatures and exact after-load commands,
plus embedded-app signature, are verified again; all non-native source data
must retain exact hashes. The original source layout/graph and final copied
bytes are rechecked. The stage records only its own private
`FRAMEWORK_RELOCATION.json`; existing destinations are never replaced. On
failure it removes only the new destination it created.

The direct destination is the preserved framework *version root*, not an
installed standard `Python.framework` hierarchy with top-level aliases.
Complete framework-bundle signature/installation semantics are not certified;
the nested app signature and exact Mach-O graph are separate static checks.
The receipt reports `completeFrameworkBundleSignatureVerified:false`,
`runtimeExecuted:false`, `frameworkPathRuntimeVerified:false`,
`independentRuntimeVerified:false` and `publishingPermitted:false`.
A later actual private framework smoke must confirm launcher-to-embedded-app
handoff, Python prefix/path and native imports under a legacy-root-denying
sandbox, which is not demonstrated by this stage or by the standalone
Python-home smoke. No actual relocation/embedded code signing was performed
while the regression suite was active, and actual tool/headerpad/bundle
compatibility remains a later acceptance test.

Four synthetic tests with fixture files and a mocked developer-tool signer
pass: source hash and exact layout preserved, native command rewrites target
copies only, embedded app signed last and only expected CodeResources
accepted, original native/data files remain unchanged, approval/source-plan
mismatch rejected before writes, existing destination preserved, and rewrite,
sign, unexpected signature file or signature symlink failures clean up only
the new owned stage. Fake signer tests are not real macOS signing proof.
