# AUD-10: separate authored VST3 parameter queue QA candidate (not compiled/verified yet)

This is separate source and an explicit next-window QA recipe, **not** a
product worker, host implementation or actual ABI result. The previously
certified `qa/vst3-fixed-proof` host/source/registration remains byte-identical.
The new app-owned fixture has a distinct factory CID and bundle identifier and
is never registered, installed, routed through native UI/MCP or used on media.

The C source uses the existing official VST3 C ABI header pin
`93a116f7c6c52a317ec3aaee9b13789068b5234e` (3.8.1). No header/SDK binary is
bundled and the same original SDK notice is retained in the fixed QA directory.
The new builder checks exact header, license and authored source hashes; copies
only those bytes into a fresh private disposable workspace; builds with local
Apple Clang/adhoc signs; pins artifacts and uses the existing deny-default
Seatbelt host profile. It cannot register a native copy, accept a vendor path
or start an unconfined fallback.

The new C processor consumes one authored parameter ID `0x01020304` using
real ABI `IParameterChanges` / `IParamValueQueue` function tables: up to four
strictly ordered in-range sample offsets, exact four normalized values
0, 1/3, 2/3, 1 mapped to discrete gains .25, .50, .75, 1.0. Full queue and
buffer validation occurs before output/state changes; a final valid gain
persists across blocks. There is no controller or ABI enumeration.
Host-side read-only test queues deliver six points over 4x256-sample blocks;
the proposed oracle compares 1,024 stereo float sample frames at 48kHz,
then a second newly instantiated component restored from saved eight-byte
CSG1 ordinal3 state, with 1,024 more synthetic frames at .75. The host
checks fourteen invalid queue shapes (unknown ID, order, duplicates,
offset bounds, non-grid/NaN/infinite/out-of-range values, bad queue/point
counts, null queue and getPoint failure) without output writes or gain
mutation, before processing the valid proof. This is one fixed synthetic
discrete schedule, not general automation, interpolation, editable
parameter discovery, real-time or vendor compatibility.

Run only at the next authorized quiet window, on Apple Silicon, after
obtaining the exact header/license locally (no download is performed):

```sh
nice -n 15 python3 -B qa/vst3-parameter-proof/build_and_probe.py --sdk-dir /path/to/already-local/pinned/vst3_c_api
```

A passed actual proof must include byte-exact independent PCM, exact final
state and restore, all invalid queue checks, strict read/write/loopback
denials against test-owned sentinels, changed-artifact rejection, and
valid output from a failing/timed-out worker refused. Until that separate
run succeeds this is source scaffolding only. No actual build, code signing,
plugin execution, sandbox proof, or PCM results are claimed in this source
commit. A pure source-pin/oracle acceptance test may be run without a compiler:

```sh
PYTHONPATH=.:qa python3 -B -m unittest qa.test_vst3_parameter_proof -v
```

Even a passed fixture proof would not verify generic third-party
AU/VST3 runtime, IEditController, actual editor timeline parameter changes,
untrusted plugin isolation/capability, or real-time hosting. AUD-10 remains partial.


### Actual isolated Mac proof (2026-12-24)

Pinned official SDK header and notice, fresh app-owned compile and ad-hoc verification succeeded in the integrated checkout. Strict isolated fixture proof returned two 1,024-frame stereo runs at 48 kHz, independent exact float PCM, discrete sample-offset queue points, retained gain across no-queue blocks, 14 malformed queues refused without mutation, exact state replay, tamper/error/timeout refusal, strict read/write/network denials. No arbitrary vendor load, controller discovery, native app modification, install, or published binary.
