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
resolve inside the copied graph. The v2 stage follows inside-out signing:
all copied native extensions/helpers/supporting images first, excluding the
embedded main executable and root `Python`; sign the embedded app bundle next.
The app-only inventory is checked before any root signing. No pre-existing
root signature file or directory is accepted. Root `Python` is signed last
so later nested signatures cannot invalidate its resource envelope. No
`--deep`, entitlements cloning, keychain credentials, publisher signature or
notarization.

The actual previous stage diagnostic revealed precisely the additional root
`_CodeSignature/CodeResources` and its directory, with no other difference
(expected 199 directories/2,387 files, observed 200/2,388). Apple's
[TN2206 Signing Frameworks](https://developer.apple.com/library/archive/technotes/tn2206/_index.html)
recommends inside-out signing and separate framework-version signing;
[TN3126 Resources](https://developer.apple.com/documentation/technotes/tn3126-inside-code-signing-hashes)
describes the resource-envelope hash in CodeDirectory slot -3. Read-only
metadata on the installed framework root/library showed an ad-hoc ARM64
bundle, a v2 sealed-resource record, and a 64-hex slot -3 matching the
existing root resource envelope (517,927 bytes). Read-only strict
verification of that existing installed bundle reported an invalid/missing
sealed resource; its files were not touched, and that is not grounds to
relax copied verification.

V2 admits only the observed additional **exact** root signature path, in
addition to the embedded app signature path. Both are newly created owned,
regular single-link non-Mach-O files, bounded to 4 MiB each, with safe relative
private modes; no pre-existing or other new signature files are admitted.
All copied image signatures and exact after-load commands, plus embedded
app signature, must pass strict verification. Both root library and its
preserved version-root directory must independently pass `codesign --verify
--strict`; the actual `codesign --display --verbose=6` evidence for both
must show the expected ad-hoc ARM64 bundle, v2 resource seal and unique
SHA-256 slot -3 exactly matching the generated root CodeResources hash.
All non-native selected source data must retain exact hashes. The original
source layout/native graph and final copied bytes are rechecked. Any missing,
extra, symlink, changed or unbound signature, native or root verification
failure refuses the stage and removes only its newly created destination.

The proof receipt must **not** be written inside the signed version root;
that would add unsealed data after signing. V2 requires an owner-private
0700 parent and creates exclusively the adjacent 0600
`NEW_PRIVATE_VERSION_ROOT.FRAMEWORK_RELOCATION.json`, only after successful
strict signature and hash proof. It binds the exact plan canonical digest,
relative version-root and receipt names, and final file hashes including
both signature envelopes. Root/library strict verification and resource
hash binding are repeated after the adjacent receipt write; final root
inventory/hashes must remain unchanged. If a failure occurs after an owned
receipt is created, only that newly created receipt and new stage are
removed; neither existing roots nor receipts are overwritten.

The direct destination is the preserved framework **version root**, not an
installed standard `Python.framework` hierarchy with top-level aliases.
Complete framework-bundle signature/installation semantics remain explicitly
uncertified even if both version-root strict checks succeed. The adjacent
receipt reports `completeFrameworkBundleSignatureVerified:false`,
`runtimeExecuted:false`, `frameworkPathRuntimeVerified:false`,
`independentRuntimeVerified:false` and `publishingPermitted:false`.
A later actual private framework smoke must confirm launcher-to-embedded-app
handoff, Python prefix/path and native imports under a legacy-root-denying
sandbox, which is not demonstrated by this stage or by the standalone
Python-home smoke. The stage-v2 actual signer and code loading have not been
run or accepted while preparing these changes; no actual private runtime
copy/execute or licensing claim is made.

Eight synthetic stage tests plus four source-planner tests pass. They cover
preserved paths/bytes, nested app then root signer ordering, exact generated
signature paths only, strict/root display hash-bound proof, missing/extra/
preexisting/link/tampered/false-slot/false-format/strict-failure refusal,
receipt never inside the sealed root, failure after adjacent receipt creation
removing only that owned receipt, existing destination/receipt protection,
source mutation and no original tool write/execute. Mock signatures are not
actual macOS signing evidence.

## Inventory mismatch diagnostics (no acceptance change)

The first real private stage returned the generic post-sign inventory failure
and cleaned the new destination. A subsequent diagnostic attempt identified
exactly the root `_CodeSignature` directory and `CodeResources` file above,
with no missing expected paths. The new v2 proof is narrow to that observed
root signature envelope and refuses every other difference.

The stage now reports `inventoryDiagnostic` on an exact inventory mismatch,
with fixed phase (`copied-before-signing`, `signed-framework-inventory`, or
`final-inventory`), expected/observed directory and file counts, and separate
unexpected/missing path groups. Each path group is bounded to 12 sorted
safe relative names (at most 160 characters each); unknown root members,
unusual characters, invalid/absolute paths and long names are redacted,
additional counts retained. No file contents, original source path or
private destination prefix is returned. The exact inventory equality, strict member owner/mode/link checks and
signing verification remain fail closed. An item other than the two exact
root/app signature artifacts blocks the stage and receipt creation. No
automatic retry or actual copied stage was performed while preparing v2.

The focused mock tests now include exact extra/missing signed-artifact
comparison, path redaction/caps, unchanged exit1 outcome, owned private stage
cleanup and source byte preservation. These mock results do not establish
that an additional real signer artifact is safe or valid.

### Actual private version-root static confirmation

An actual installed CPython 3.13.3 plan selected 2,381 files, 85 native images including 77 extension modules, and 64,208,562 input bytes. The first stage failed closed on the exact root code-signature resources. The corrected inside-out signer produced an owner-private version root with 2,388 output files, 85 native images, 64,568,940 output bytes. Strict native, embedded app, detached version-root and root library verification plus slot -3 binding and adjacent private receipt verification passed. The copied interpreter was not executed; complete standard framework bundle, runtime/imports, clean-Mac installation and redistribution rights remain unverified. No copied files or receipt are published.
