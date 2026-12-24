# Private copied-runtime ordinary renderer proof plan (QA04 partial)

This is source-only metadata preflight. No copied Python, FFmpeg, FFprobe,
app renderer, server/listener, browser, user project, compiler or external
network is executed. It opens only explicitly operator-approved private
inputs. It does not expand an archive, write a new runtime, sign binaries,
change a local install or publish anything.

## Why another narrow proof and why it is blocked now

The private Python framework and private FFmpeg pair are separate existing
static signed receipts. A successful copied interpreter import report does
not establish application execution; a successful silent H.264 tool smoke
would not establish app rendering. Current `offline_python_framework_smoke.py`
and `offline_private_runtime_smoke.py` emit successful report metadata bound to
the exact raw plan and relocation receipt SHA-256, hash of the canonical
private runtime path, and hash of the canonical sorted legacy root denial
policy. This is **not a signature**. Operator approval of the exact report
bytes and separately pinned original inputs is essential; even then, the
planner is not an attestation of who produced the report. Reports without
this binding remain historical observations only. Do not regenerate a
binding over an earlier report or substitute a synthetic report as runtime
evidence. The previously observed copied Python execution is still a useful
separate result, but its old unbound report cannot pass this planner. A
`status: blocked` FFmpeg resource denial can never satisfy the successful
report schema, with or without manually added fields. No retries or changes
to guard limits are implied.

A valid preflight reads the already pinned exact v2 source ZIP bytes once,
validates the manifest and operator-approved Git revision and checks the
required ordinary renderer entry points. This is content consistency and
an exact operator-approved archive, not a publisher signature, nor a
complete imported-module closure proof. It verifies both exact relocation
plans and static receipts, checks exact path-root and deny-policy hashes
against operator-approved successful smoke reports, and rechecks every
copied file hash/mode/inventory without launching the files. It checks both
Python launcher reports and exact native module origins against the actual
receipt and plan. Fresh Mach-O load graph and signature verification must
still happen inside a future isolated execution workflow. Preflight always
returns `executionReady:false`, `editorExecuted:false`,
`independentEditorRuntimeVerified:false` (also false for clean Mac,
redistribution rights and publishing).

## Opt-in metadata-only command

All path arguments must be canonical absolute paths; source archive and
report files must be owner-private regular 0600 files with no links. Supply
only separately approved SHA-256 values, never hashes derived from an
unreviewed candidate to bypass a failed check:

    python3 -B offline_editor_smoke_plan.py \
      /private/source.zip SOURCE_SHA REVISION \
      /private/python-root /private/python-plan.json PY_PLAN_SHA PY_RECEIPT_SHA \
      /private/python-success.json PY_REPORT_SHA \
      /private/media-root /private/media-plan.json FF_PLAN_SHA FF_RECEIPT_SHA \
      /private/media-success.json FF_REPORT_SHA \
      --deny-original-root /opt/homebrew --approve-private-editor-plan

Use all required legacy roots where there is more than one. Success reports
must come from separately completed, explicitly approved, guarded smoke
runs. A blocked/unbound/duplicate/changed report fails closed before runtime
byte verification. Do not run a copied executable on success of this command.
Private plans, actual report artifacts, source ZIP and copied binaries are
not public deliverables.

## Future execution lane, not implemented

* **Ordinary** `server.render` with a new empty owner-private
  `CUT_STUDIO_DATA` scratch root and explicitly configured
  `CUT_STUDIO_MEDIA_BIN` set to the exact pinned copied FFmpeg/FFprobe
  pair. Use an isolated copied Python interpreter with exact private prefixes
  and verified import paths; add only exact installed app source files from
  the explicitly pinned ZIP, no package discovery or user site.
* The existing `isolated_assets` render lane is not acceptable for this
  proof. It explicitly selects `/opt/homebrew/bin/ffmpeg`, which would use
  the original, not copied binary. Do not alter that existing MCP behavior
  or silently substitute a different binary. A completely isolated ordinary
  scratch store avoids this specific implementation path.
* No HTTP server or network required. Generate two fixed opaque 1280×720
  red/blue synthetic PNG stills under scratch from known bytes, use ordinary
  local import/validate/save/reopen/render with three integer 30fps timeline
  frames per still and no audio assets. Assert actual copied FFmpeg path,
  exact 6 decoded H.264 frames (3 red then 3 blue, every RGB pixel within
  predeclared H.264 tolerances, exact integer frame timestamps and dimensions),
  independent 48 kHz stereo silent AAC duration (9,600 samples/channel
  declared; validate decoded silence and container start/trim/padding
  separately). Verify input PNG/source ZIP/runtime digests unchanged before
  and after. No UI, real user media, plugin, general rendering or codec claim.
* The existing resource guard samples only flat staging directories and
  refuses any directory entry which is not a regular file. The ordinary
  renderer creates nested temporary output/log/filter directories. The
  future runner must own its entire process group, have exact bounded
  recursive stage inventory rejecting links/special files, and retain the
  same current aggregate/per-file stage caps, RSS/CPU/free-memory/nice/disk
  thresholds, per-stage timeout and owned-descendant cleanup on failure.
  Do not point the existing guard at an empty flat dummy sibling to ignore
  actual nested render output, kill unrelated processes or weaken limits.
* Future combined default-deny Seatbelt policy must allow only exact
  app-source/runtime files and their metadata ancestors, required system
  libraries and explicitly bounded new scratch writes; no writes to
  signed/copied roots, no original package manager or unrelated user data,
  no arbitrary subprocesses or network access. Any broader privilege,
  dynamic imports, unverified children, untracked stage bytes, sandbox
  denial or policy mismatch is a blocker, not a fallback. This combined
  execution policy, recursive guard and independent complete output oracle
  must be implemented and audited separately; this plan does not implement
  any of them.

Pure Python fixture tests use synthetic report objects only and mock runtime
metadata loaders/byte checks to test orchestration and no execution. They are
not actual copied runtime or editor acceptance. Existing per-runtime fixture
tests additionally cover each real metadata validator's bounded contracts.

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_offline_editor_smoke_plan \
      qa.test_offline_private_runtime_smoke qa.test_offline_python_framework_smoke \
      qa.test_offline_source_package

## Actual bound metadata preflight (0.163.0)

The exact public 0.162.0 source-only v2 ZIP (507 files) and both independently
completed private runtime reports were supplied with explicit source revision
and SHA-256 pins. Copied CPython 3.13.3 stub and embedded import smoke (32
modules including 15 native) passed with current report binding; copied
FFmpeg/FFprobe 7.1.1 had previously passed its bound silent-video smoke.
The real combined preflight returned bound_metadata_preflight_only and
exactRuntimeBytesChecked=true. Private evidence, archives and binaries are
not published. Neither source extraction, editor execution readiness,
independent editor runtime, clean-Mac operation nor redistribution rights
was certified. The remaining combined ordinary-render proof is separate.

## Separate bounded ordinary-render proof runner (source candidate)

The preflight result and its historical blocker labels deliberately remain
unchanged, including `executionReady:false`. The exact preflight report must
be retained and independently approved; it cannot be promoted or edited.
A distinct, opt-in QA-only candidate in
`qa/offline_editor_execution.py` consumes that exact report and again
checks the original ZIP, receipts, successful smoke reports, private roots,
legacy-denial bindings, and the copied Mach-O load graph and signatures.
It adds an ordinary renderer and independent output oracle for only the
two-color synthetic fixture. See [QA proof](OFFLINE-EDITOR-EXECUTION.md).
This does not turn the metadata preflight into authorization to run the
candidate. Actual execution of the candidate has not been verified.
