# QA-05 / FCP 7 XML import: exact source-time and relink loss guard

The existing local FCP 7 XML importer accepts an ordinary supported integer
project FPS, registered media name/path-basename hints and straight cuts. It
does not import Premiere .prproj or certify a Premiere/Final Cut host.

A concrete loss case was found by inspecting that shared importer:
`<out>` was not used for ordinary moving clips. An input could declare source
IN/OUT inconsistent with its timeline duration, yet be returned as a
straight cut with another source end. When both relink hints matched
different registrations, the path basename was tried before the name
without reporting the contradiction. Finally, the ordinary project validator
can clamp source positions or lengths to a shorter media duration, but its
returned timeline was not checked against the parsed cuts.

## Scope of the guard

- For video/audio clips with an explicit OUT, the shared importer verifies
  that (OUT − IN) divided by the clip's declared source rate equals the
  timeline (end − start) divided by sequence FPS. It compares exact rational
  seconds. Invalid, duplicate, nonpositive, or mismatching OUT fails; ambiguous numeric/rate declarations also fail. A
  known explicit `timeremap` effect ID also fails rather than treating it as a
  straight cut. Mixed source/sequence FPS are not categorically forbidden;
  source start must be exactly representable on the integer project frame
  grid and the explicit spans must match. This is not a new retime importer.
- Existing stored `reverseSource` / `rgbVideoSource` frame metadata, linked
  `reverseAudioSamples`, standalone zero-origin WAV `nativeWavSamples` and
  `aafPcmSource` constrain the exact rational source end if present. Counts
  are registration facts, not proof of media identity or all CFR timing.
  Legacy unknown metadata retains the old duration-based admission subject
  to the no-normalization-loss check. XML rate units need not equal a
  physical source FPS (the native FCP7 exporter uses the sequence rate for
  source coordinate units); known bounds are therefore compared as seconds.
- When the path basename and display/file-name hints identify disjoint sets
  of registered IDs, import fails before returning a project. A single
  known hint and a nonmatching unknown path remain supported; the existing
  ambiguous-name refusal is preserved. No referenced XML path is opened.
- The final ordinary validator must retain clip count, identity, asset,
  track, kind and exact start/duration/sourceIn, plus the project
  width/height/FPS. The expected values are captured before validation,
  including when a validator mutates its input in place. A clamp, rounding
  loss or clip removal is refused instead of being returned as a successful
  import. Transparent scope warnings for other unsupported effects remain
  unchanged.
- Still images retain their existing source-time convention (sourceIn zero),
  and ordinary legacy clips without an OUT can still use the established
  inferred straight-cut end. That path is not independent OUT evidence.
  Disabled clips, supported titles, linked-pair verification, native export,
  and existing exactly approved MCP canonical import semantics are not
  expanded.

## Data-only acceptance

```sh
/opt/homebrew/bin/python3 -B -m unittest \
  qa.test_fcp7_loss_guards qa.test_exchange qa.test_exchange_preflight
```

The new tests use native-exported synthetic metadata and the actual
canonical reserialization helper used by the exact-approved FCP7 MCP
import. They check mismatch/invalid/duplicate OUT refusal, standalone and
generated embedded audio, a recognized retime marker, rational mixed-rate
numbers, nonintegral source start, exact stored bounds and no-metadata
fallback, conflicting/unknown relink names, unchanged still/legacy import,
and in-place validator truncation/removal/reassignment. Canonical
one-source linked A/V cut output reimports with exact two-cut geometry;
tampered canonical bytes remain refused. No media read/reconstruction,
Adobe host, SDK, or actual browser/render was run for these data-only tests.

Next actual isolated acceptance, only in a quiet guarded window: use the
existing rights-cleared synthetic media workflow
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_fcp7_import_browser.cjs`
to confirm existing Mac Chrome import + exactly approved SDK project
save/reopen and decoded video/audio parity. In the same isolated fixture,
an independently edited XML with mismatched moving-media OUT and
contradictory registered basenames should return the refusal without
creating a project; compare the source/registered and saved-project bytes
unchanged. Manually compare a legitimate mixed-rate exact start against
the corresponding ordinary edited timeline. Those real browser/SDK/host
checks are **not** claimed by this source-only change. QA-05 remains partial;
XCH-03 / XCH-04 / XCH-15 / PST-04 completion or MCP route assignments are
unchanged.


## Fixed guarded HTTP-only acceptance candidate

The actual native HTTP check is prepared as a separate source-only QA
fixture and does not launch Chrome or render a timeline:

    cd /tmp/cut-interchange-163
    CUT_STUDIO_QA_GUARDED_FCP7_HTTP=1 PYTHONPATH=. \
      /opt/homebrew/bin/python3 -B -m qa.guarded_fcp7_http

Run from an owned clean isolated worktree directly under `/private/tmp`,
only at a distinct quiet window. The runner fixes the executable/profile/
fixture command and rejects non-Mac ARM64, missing opt-in, unavailable
exact tools or unknown/active user idle. It retains the released resource
limits, starts a dedicated owned process session under the existing
kernel loopback-only Seatbelt filter, and requires verified process-group
and scratch cleanup. Parent/child reserved non-loopback denial and own
local socket exchange are checked before starting the server. Raw logs and
private paths are not emitted; proof requires all ordered fixed stages and
exact typed evidence. No unattended retries or policy relaxation.

The fixture creates two short owned 1280×720 30fps H.264/AAC silent test
clips (different synthetic colors/visuals, no music or protected media),
registers them via the actual native HTTP API and uses the already-local
canonical FCP7 XML helper. The server is bound to a new loopback port with
an empty private application data folder, no demo seed. It verifies:

* Native canonical linked A/V import is read-only, four reciprocal clips
  have the exact two source/record ranges per lane, and explicit save plus
  HTTP reopen returns the same exact graph. Saving adds only that project.
* Actual negative ordinary and editable-linked HTTP import requests with
  mismatched OUT each return HTTP 400 and the exact intended reason.
  Another request names two distinct registered assets through conflicting
  path-basename and display-name hints; it returns HTTP 400 conflict.
  Whole bounded private data inventory and file digests remain unchanged.
* Owned server exits, and parent guard independently drains the owned
  process session before removing scratch.

An actual pass is **native HTTP-only**, not SDK, Chrome, rendered-frame,
or Adobe-host evidence. The installed official SDK's local POSIX stdio
launcher (source inspected in existing environment) explicitly creates a
new subprocess session using `start_new_session=True`. The released outer
ownership guard refuses escaped process groups, as intended. This proof
therefore does not invoke the SDK under that ownership contract, patch the
SDK, weaken the guard, or substitute a simulated SDK result. Existing
separate MCP/browser acceptance commands remain unchanged. The result
always has `nativeMcpGraphExact:false`, `sdkSaveReopen:false`,
`renderVerified:false`, and `adobeHostVerified:false`.

Only the pure guard/result schema, mutation and exact graph helpers have
been tested here. No actual media generation, server, renderer, Mac
sandbox, SDK or browser run was performed by this candidate preparation.

Actual isolated native HTTP (0.163.0): four exact reciprocal A/V clips
saved/reopened, native preview read-only, two moving OUT mismatches and one
opposed registered alias refused with no change to original or old project
files. Strict loopback and own process/temp cleanup passed. No new SDK,
render or Adobe-host claim.

## Native FCP7 sequence NDF origin and format consistency

The ordinary native XML interchange now retains a positive 24/25/30fps
non-drop-frame sequence start timecode using the existing project
`aafTimecode` metadata field shared with the validated offline AAF path.
A documented complete timecode block must have a matching sequence rate,
decimal frame count, exactly corresponding HH:MM:SS:FF string and NDF
display format. The relative cut positions, source ranges and marker
coordinates are **not shifted**. The native save/reopen path retains this
metadata; the ordinary FCP7 serializer repeats the exact start frame and
label instead of resetting them to midnight. An otherwise supported AAF
export plan can use the same original NDF start frame.

Absent sequence clock/format/timecode fields still use the existing
legacy defaults. Explicit malformed, duplicated or opposing sequence
rate/format values, anamorphic/non-square/interlaced declarations,
inconsistent timecode string/frame/rate or DF format, nonzero 50/60fps
origin (outside the existing project clock model), and timecode that
would extend beyond the 24-hour NDF day are refused, not silently reset.
A declared sequence duration shorter than the retained cuts is refused.
A longer explicit duration at zero origin is reported as an omitted
sequence tail (markers outside the retained end are not accepted).
For a positive retained origin, an unequal declared duration is refused
because the ordinary timeline cannot retain an independent trailing gap
length. The exact-approved MCP canonical FCP7 import/export retains its
existing zero-origin scope; no new remote application is enabled. Native
other-format interchange gates reject a stored NDF origin instead of
silently writing a new origin. The project/AAF and FCP7 XML paths still
preserve it. These are file-time metadata semantics, not a claim that the
native timeline displays absolute timecode during editing. Import consent
and native XML output status identify the stored clock in Korean and English.

Pure metadata tests use the real ordinary project validator with explicitly
isolated synthetic media metadata at 24, 25 and 30fps; they check exact
relative A/V clips, native normalization/reopen representation, the
re-exported XML frame and text, and the actual AAF preflight plan.
Malformed/unsupported declarations are refused before media relink.
The existing exact MCP canonical zero-origin reserialization is unchanged.
No actual browser, media file, external AAF worker, Premiere host,
render or generic format compatibility is verified by these tests.

    PYTHONPATH=.:qa python -B -m unittest qa.test_fcp7_sequence_origin qa.test_fcp7_loss_guards qa.test_exchange qa.test_exchange_preflight

### Metadata-only native HTTP acceptance candidate for the NDF origin

    cd /private/tmp/cut-fcp7-ndf-166
    CUT_STUDIO_QA_GUARDED_FCP7_NDF_HTTP=1 PYTHONPATH=. \
      /opt/homebrew/bin/python3 -B -m qa.guarded_fcp7_ndf_http

A separate fixed guard, using the existing unchanged native HTTP runner
resource and owned-group policy, requires a quiet Mac ARM64 window and
explicit opt-in. Child and parent process loopback policy proofs, a new
private root, fixed command, isolated server port, bounded response/stage
evidence, process cleanup and temp cleanup are mandatory. Unlike the
earlier media fixture, this one writes exactly two deliberately
non-playable metadata sentinels and their synthetic registered metadata
in the fresh private folder only. It never uploads, probes or decodes
media, launches a browser, starts the normal app, or uses an SDK.

The independently authored XML has a 25fps NDF start of 01:02:03:07
(93082), two video and two independent audio cuts on different relative
source and record ranges. Verify exact cut frame positions on native
HTTP read-only preview, explicit save, HTTP reopen, XML re-export and
read-only reimport, preserving the exact frame/string/rate. Five
contradictory timecode declarations and unsupported interchange
conversion are refused. Whole bounded fixture inventory and digests are
unchanged by read-only operations/refusals, and explicitly saved prior
project and input XML are not modified. This candidate only proves
native metadata handling if it passes. It cannot verify media
registration, A/V decoded output, linked audio, SDK, external host,
or renderer support. Preparation used only pure metadata and result
schema tests; do not claim actual guarded HTTP acceptance until run
successfully in an exclusive quiet slot.

### Actual guarded native NDF metadata acceptance

The isolated HTTP acceptance completed successfully on Apple Silicon. The
independently authored 25 fps sequence start at frame 93082 (`01:02:03:07`)
was retained through native read-only preview, save, reopen and XML re-export;
four A/V cuts retained exact relative and source positions. Five contradictory
inputs and an incompatible interchange export were refused without altering the
input, prior project or owned inventory. Kernel loopback and owned server and
temporary-directory cleanup were verified. This is synthetic metadata-only
acceptance: no media decoding/render, SDK save/reopen or Adobe host was tested.
