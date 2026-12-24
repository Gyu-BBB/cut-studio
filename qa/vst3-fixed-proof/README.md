# AUD-10: fixed synthetic VST3 native ABI proof (not an editor plugin host)

This is a disposable build and strict macOS process test for one app-owned
synthetic gain plug-in and one fixed host. It does not install an effect, scan
registered plug-in directories, execute existing/vendor plug-ins or modify
editor projects. It does not implement an edit controller, real-time audio,
GUI, arbitrary plugin loading, or vendor compatibility.

## Provenance and license

Use only Steinberg's official generated VST 3 C ABI header, pinned to commit
`93a116f7c6c52a317ec3aaee9b13789068b5234e` (VST 3.8.1), from
[the official repository](https://github.com/steinbergmedia/vst3_c_api/tree/93a116f7c6c52a317ec3aaee9b13789068b5234e).
The header SHA-256 is `9f2069dea71abdd49b4b3233e90c7c485f682d1130f8bfa4c51d9fbe26797b6b`.
Its actual pinned [LICENSE.txt](https://github.com/steinbergmedia/vst3_c_api/blob/93a116f7c6c52a317ec3aaee9b13789068b5234e/LICENSE.txt)
is a three-clause BSD-style notice (copyright 2025 Steinberg Media Technologies GmbH),
SHA-256 `facf3001018f7b873c04f24e41d903a3cd85154ed53206d74ef044d612bbfe54`.
The full unmodified notice is retained in SDK-NOTICE.txt. This is the license
of this generated C API repository; the separate full SDK 3.8+ is MIT.
Neither official header nor SDK/plugin binaries are published or bundled here.

The actual macOS module symbols are documented in the official
[VST Module Architecture](https://steinbergmedia.github.io/vst3_dev_portal/pages/Technical%2BDocumentation/VST%2BModule%2BArchitecture/Index.html)
and [module_mac reference](https://steinbergmedia.github.io/vst3_doc/vstsdk/module__mac_8mm.html).
The app-owned C files call the actual generated factory/component/processor
and stream interface, not home-grown ABI declarations. The host opens only
its own fixed bundle and invokes bundleEntry/GetPluginFactory/bundleExit.

## Local-only test

With the pinned header and license already available in a chosen private local
directory, and the existing macOS Clang tools, run:

    python3 -B qa/vst3-fixed-proof/build_and_prove.py --sdk-dir /path/to/pinned/vst3_c_api --repeat

No downloader, installer, SDK build script, submodule, package manager, or
prebuilt external plug-in is invoked. The script checks exact source hashes,
builds the fixed own sources in a fresh private temporary directory, performs
local ad-hoc signing and verifies the result. The artifact digests are pinned
for this invocation, rechecked before every strict-only execution. An optional
separate build checks reproducibility on the same compiler/toolchain; do not
treat it as a cross-machine binary reproducibility guarantee.

A fixed deny-default Seatbelt policy limits the host and bundle to their exact
read-only stage files and system bootstrap roots, no network and no file writes.
The proof checks read/write/loopback refusals on disposable test-owned targets,
3 x 24,000 frames of 48 kHz stereo PCM byte-for-byte (unity, half gain, newly
created component restored from eight bytes of saved state at half gain),
nonzero exit and timeout after valid output rejected, pinned-binary tamper
refused before start, retry same output, sentinel untouched. Native project
state and broader third-party compatibility are separate work, not claimed here.

## Optional native fixed WAV sample

On a full trusted checkout only, the already pinned source/header can be
built and explicitly certified with:

    python3 -B qa/vst3-fixed-proof/build_and_prove.py --sdk-dir /path/to/pinned/vst3_c_api --repeat --register-fixed-copy

Registration requires the exact certified artifact hashes in fixed_vst3_local.py;
a different toolchain/build is refused, even if the standalone proof passed.
The private app-local registration is not included in source archives or releases.
Launch the local app with `CUT_STUDIO_FIXED_VST3_ENABLE=1`. Without that opt-in,
a valid receipt, or strict macOS sandbox prerequisites the UI is unavailable.

Under **Fixed VST3 gain test copy**, explicitly select and approve one existing
48 kHz stereo PCM16 WAV of 24,000 frames, and add a separate PCM24 copy at
half gain. Playback/export uses the derived WAV, not background plug-in
execution. Replaying a saved prior copy explicitly verifies its original PCM,
derived PCM, eight-byte state and exact build identity and runs the fixed
worker again from the original. The native saved asset sidecar stores the
whole recipe; portable native package and editable external exchange are
refused rather than silently losing it. The source and existing timeline
are never replaced by the copy action.

The disposable real browser test verifies the native UI, actual browser audio
decode, saved recipe after native save/reopen, repeat copy byte identity,
native timeline WAV output, source/receipt tamper refusal, and actual native
HTTP worker nonzero exit/timeout after valid PCM without publishing anything.
It does not establish host compatibility of any other plug-in or realtime
VST3 rendering.


MCP: start a dedicated stdio server with `--approve-fixed-vst3-copy ASSET_ID WAV_SHA256 - -`
only for an operator-owned synthetic registered canonical 48 kHz stereo PCM16 WAV
with 24,000 frames. Replay requires the prior registered derived asset ID and its
whole WAV SHA-256 instead of the two dashes; its stored exact native recipe and
PCM digest must agree. Call `apply_approved_fixed_vst3_copy` with the exact
source ID and `previous_id: null` (or the approved prior ID). This one-use mode
returns bounded technical metadata and a new registration ID, not PCM, paths or
project contents. The same pinned native strict worker and native media
registration run on private staging; no timeline/project is changed. The prior
recipe is not applied twice. Requires the separately certified local fixed worker
and explicit environment opt-in; not a generic VST3 host.

## Static parameter declaration/plan contract (no host or execution)

The fixed synthetic C worker's controller is absent: `getControllerClassId`
returns false and `process()` rejects input/output parameter change queues.
Its authored `CSG1` component state accepts gain ordinal 1–4 (linear
0.25/0.50/0.75/1.00). The actual registered editor/MCP host still always
selects ordinal 2. No previously pinned host source, binary, recipe or
registration is changed by the following pure adapter.

For future parameter adapters, `audio_plugin_parameter_contract.py` accepts
one **operator-provided** bounded, global-only proposed declaration and a
prior selected-package inventory SHA-256 (see the separate bundle inventory
receipt). These are claims supplied by the operator, not discovered ABI
metadata. It compares the supplied digest and canonicalizes an exact
numeric parameter-ID table (at most 128 unique uint32 IDs). Labels, plugin
paths, opaque states, per-channel/per-bus parameter addresses and arbitrary
strings are intentionally excluded. An AU declaration is restricted to
one explicit global parameter context (element 0); no generic AU
addressing or discovery is claimed.

An illustrative data-only declaration (the digest and ID here are fictitious
example values, not actual ABI declarations):

```json
{
  "schema": "cut-studio.audio-parameter-declaration.v1",
  "format": "vst3",
  "addressScope": "global-only",
  "inventorySHA256": "0000000000000000000000000000000000000000000000000000000000000000",
  "parameters": [
    {"id": 7, "discreteSteps": 3, "defaultIndex": 3, "readOnly": false, "automatable": false}
  ]
}
```

`discreteSteps` 1–1024 means legal indexes 0 through that number (inclusive,
steps+1 possible values). Zero means the v1 continuous normalized grid
0–1,000,000 (a deliberate bounded subset of a floating-point adapter).
`defaultIndex` uses that same domain. Read-only and automatable flags are
operator declarations, not host evidence. Read-only edits are refused;
automation flags do **not** enable automation or any timed edits.

Prepare from explicitly supplied JSON via stdin, then retain the returned
canonical declaration SHA. Plan an exact change list of at most 32
distinct known writable IDs using `{"declaration": ..., "edits":
[{"id":7,"valueIndex":1}]}` via stdin (the ellipsis stands for the actual
complete original declaration):

```sh
python3 -B audio_plugin_parameter_contract.py prepare INVENTORY_SHA256 < declaration.json
python3 -B audio_plugin_parameter_contract.py plan INVENTORY_SHA256 DECLARATION_SHA256 < plan-input.json
python3 -B audio_plugin_parameter_contract.py fixture-gain 1
```

The static plan binds the two expected hashes, sorted exact parameter IDs,
and integer value indexes to its own canonical SHA-256. Each normalized
value is an exact reduced numerator/denominator, not an implicitly rounded
float. Changed declarations/inventory references, unknown/duplicate IDs,
read-only values, out-of-domain values, noninteger inputs, duplicate JSON
keys and additional fields are refused. The inventory **is not reread** by
this planner; a future adapter would need to independently recheck the
selected package receipt and actual controller schema before any approved
application. There is no host authorizer, ABI enumeration, state loading,
project write or automation. The plan is an artifact for validation, not
an executable request.

`fixture-gain` is a separate authored-fixture source-state preview only.
An index 0–3 maps to existing gain.c CSG1 ordinals 1–4. Index 1 matches the
actual previously pinned Python fixed-copy state. Other values have not
been run through the certified editor/MCP host; no claim is made of
controller enumeration, PCM results or a working general parameter editor.
The existing compiled host still has no parameter queues or controller.

Pure tests verify stable ordering/digests, exact ratios (including 1/3 for
steps=3), stale declarations and invalid data rejection, all four authored
fixture state bytes and equality of the half-gain state with the existing
fixed Python state. The actual lightweight CLI prepare/plan/refusal and
fixture-gain commands are exercised using only synthetic JSON. No media,
vendor package, worker, compiler, linker or sandbox execution is involved.

```sh
PYTHONPATH=.:qa python3 -B -m unittest qa.test_audio_plugin_parameter_contract -v
```

AUD-10 remains partial; dynamic parameter discovery, real third-party
plugin execution, real-time processing, state replay outside the one
certified fixed fixture and protected host validation are outstanding.
