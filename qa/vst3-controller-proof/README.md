# AUD-10: separate app-owned VST3 component/controller ABI proof candidate

**Source only until the separate real Mac proof runs.** This is a third
independently authored, disposable fixture with a different component CID,
controller CID and bundle identifier. It uses the exact already-local
official C ABI 3.8.1 header pin (93a116f7c6c52a317ec3aaee9b13789068b5234e)
and original license notice, with authored source pins. The previous
fixed, normalized queue, selectable copy, and native/MCP certified workers
are unchanged. No vendor source or binary is loaded, no generic host or
discovery is added, and nothing is registered or installed.

The proposed native host checks the factory's two declared classes, calls
the component's actual getControllerClassId, creates that separate
IEditController and initializes its lifecycle using the official pinned
ABI. The controller exposes one authored ParameterInfo: ID 0x01020304,
Gain / Gain / x, 3 discrete steps, default 1.0, root unit, list/automatable
flags for this specific discrete fixture. It supplies exact normalized
0, 1/3, 2/3, 1 and physical .25/.5/.75/1 mappings; display strings 0.25,
0.50, 0.75, 1.00 and exact UTF16 parse are explicit. Invalid ID, invalid
index, off-grid float, NaN, infinity, negative, over-range and malformed
display/state input must refuse without mutating the controller's prior
value. The fixture intentionally supports no GUI, nonnull component handler,
arbitrary string parser, other parameter IDs, interpolation or generic
controller/ABI behavior.

The prior 14 malformed queue cases are also checked. Three separate
1,024-frame stereo 48kHz synthetic float processor runs are required:
- Valid queue schedule from the previous proof, final CSG1 ordinal3 state.
- Controller explicitly accepts that component state; then sets normalized
  1/3 in the separate authored editor. Replaying the old processor state
  alone must still output .75, proving separate state.
- Host forwards the actual controller readback through the official
  parameter-queue ABI at sample 0; a fresh component restored from the
  earlier state now outputs .5, final CSG1 ordinal2. The controller receives
  that final state, stores its own distinct CSE1 ordinal2, and a separately
  created controller restores it. The independent oracle checks all three
  state records and every float PCM sample, not only equality within host.

The separate builder uses only pinned owned C sources and already-local
official header/notice, existing Apple Clang and local ad-hoc signing in a
disposable directory, exact artifact pinning and the existing deny-default
Seatbelt proof helper. No vendor path, scan, download, persistent binaries,
registration or application route. Strict test-owned read/write/loopback
denials, tamper rejection, error/timeout after valid output refusal and
retry exactness must pass. Do not run while another job is using the Mac.

Next authorized quiet-window native proof command:

    nice -n 15 python3 -B qa/vst3-controller-proof/build_and_probe.py --sdk-dir /path/to/already-local/pinned/vst3_c_api

Source-only tests check old and new source pins, distinct fixture files,
all three independent PCM/state oracle segments, exact acceptance, and
negative output/state/error rejection, without compilation or worker run:

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_vst3_controller_proof -v

No actual compile, sign, sandbox, controller invocation or PCM validation
has been performed by this source commit. Even a passed native proof
would be for this one deterministic authored controller, not general
IEditController discovery for vendor classes, generic third-party
AU/VST3 hosting, native editor UI/timeline parameter application, runtime
state from arbitrary plugins or real-time hosting. AUD-10 remains partial.

## Actual owned Mac QA (0.160.0)

The pinned C ABI 3.8.1 builder/probe completed on Apple Silicon with two factory classes, one parameter, three 1,024-frame stereo PCM runs, exact independent PCM/state, 14 invalid queues rejected without mutation, strict read/write/network denial, and error/timeout/tamper refusal. The proof is a disposable authored fixture only; no generic vendor discovery, UI application, or real-time host is claimed.
