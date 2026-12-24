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
