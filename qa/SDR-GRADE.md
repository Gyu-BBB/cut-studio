# COL-06: basic SDR color correction

A reorderable visual clip stack effect with exposure ±3 EV (steps of 0.1), relative temperature and tint ±100, and highlight strength ±100. Zero or unchecked is a bypass. On the rendered display RGB, the effect uses the sRGB transfer curve, gains normalized by relative Rec.709-weighted luminance, exposure multiplication, and a smooth highlight weighting. Positive temperature favors warm colors, positive tint favors magenta. SD/HD camera profiles are not interpreted; these are relative colors, not camera white-balance / Kelvin settings or HDR controls.

Source .cube LUT runs before the user effect stack (as before); the SDR grade can be reordered against color and blur effects in the stack. Existing clip transform/color controls retain their pipeline position. Alpha is unchanged by the grade. Preview and frame PNG calculate the local WebGL expression; the FFmpeg export uses an ephemeral deterministic 33³ RGB LUT with trilinear interpolation. Small code-value differences are expected, especially near clipping/strong settings. Export aborts with a clear localized message if more than 64 distinct active SDR grades would require different generated tables. A still is graded once before timed options; moving video remains per-frame.

Verification on Mac:
- `PUPPETEER_CORE=/path/to/puppeteer-core node qa/sdr_grade_browser.cjs`: actual Mac Chrome app, colored and gray patches, disabled/zero byte-equal PNG, +1 EV using independent standard sRGB transfer math, warm/tint and selective highlight changes, ProRes 4444 alpha, noncommuting effect order, existing LUT before grade, project save/reopen, and English UI. Gray 128 and alpha 180 at +1 EV decoded as PNG [176,176,176,180] and MOV [175,175,175,181]. The swap-LUT + warmth patch was PNG [180,127,67] and MOV [179,126,66]; existing LUT was demonstrably first.
- `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 -m unittest discover -s qa -p 'test_sdr_grade.py' -v`: actual FFmpeg tested exposure, warm/cool, green/magenta, highlight selectivity and exact RGBA alpha passthrough before container encoding; malformed setting normalization, preset round-trip and same-grade cache. Existing sampled-blur and chroma-key tests passed.

Long 4K performance and HDR, ICC-managed, or camera raw workflows were not tested.

## Local MCP: existing SDR exposure (COL-06 partial)

`--enable-sdr-exposure-preview` adds read-only `preview_sdr_exposure`.
It takes a saved project/clip/track ID, exact saved revision and
`exposure_tenths` as an integer from −30 through +30. For example, 12 means
+1.2 EV. Before/after exposure is returned, but neither project content,
media names/paths nor evidence of a media probe is included.

After checking the preview, a local operator can instead start the server
with `--approve-sdr-exposure-copy SOURCE_ID CLIP_ID TRACK_ID TENTHS_EV REVISION`
and call `apply_approved_sdr_exposure_copy` with the identical terms. Only
one private new project is allowed; the existing project and originals are
not written. A stale revision, repeated apply or mismatched term is rejected.
These mutually exclusive modes are not in the default inventory.

This supports one existing enabled, canonical `sdrGrade` row on an ordinary
image/video clip. It sets only its `exposure`. There is no adding or reordering
effects. Existing clip brightness/contrast/saturation and grade temperature,
tint and highlights remain untouched. The mode declines multiple effects,
recognized HDR source metadata, complex masks/composites, transitions, retimed
or linked media, and unsupported tracks. The approval does not open, render,
or guarantee the availability or color of original media.

On the Mac, SDK approval converted a synthetic native grade from -0.3 to
+1.2 EV. Opening that new copy and doing the same edit manually in a separately
saved project produced identical decoded RGBA in both browser PNG and actual
ProRes 4444 MOV. This is not a proof for generalized color automation or HDR.

```sh
PYTHONPATH=.:qa "$CUT_STUDIO_MCP_TEST_PYTHON" -B \
  -m unittest qa.test_mcp_sdr_exposure qa.test_mcp_capability_report
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_sdr_exposure_browser.cjs
```

### Local MCP: relative SDR white balance pair

`--enable-sdr-white-balance-preview` adds `preview_sdr_white_balance`.
The arguments are the same saved project/clip/track and revision plus both
`temperature` and `tint`, integers from −100 through +100. These are the
native relative SDR controls, not color temperature in kelvin or camera
metadata. The response shows both saved and planned numbers, and explicitly
does not claim that media was verified.

The separate operator mode
`--approve-sdr-white-balance-copy SOURCE_ID CLIP_ID TRACK_ID TEMPERATURE TINT REVISION`
enables exactly one use of `apply_approved_sdr_white_balance_copy` for the
confirmed pair. A wrong term, stale source revision, or repeat cannot write a
file. The saved original and original media don't change. Only the two fields
of the existing single, enabled, canonical SDR grade change. Exposure,
highlights, clip brightness/contrast/saturation and every other field are
preserved. The same ordinary visual/HDR/complex-stack safety checks apply as
for the exposure mode.

The isolated Mac Chrome check used one synthetic four-patch image and compared
relative temperature +48/tint −32 from the approved SDK copy to the same
native inspector edits, after both were saved/reopened. The PNG and ProRes
4444 decoded RGBA were identical for each pair of outputs; the original
baseline differed by 9/15/7/22 code values in the selected RGB patches, with
alpha preserved. This is a tested case, not general color accuracy or
HDR/camera white-balance support.

```sh
PYTHONPATH=.:qa "$CUT_STUDIO_MCP_TEST_PYTHON" -B -m unittest \
  qa.test_mcp_sdr_white_balance qa.test_mcp_sdr_exposure qa.test_mcp_capability_report
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_sdr_white_balance_browser.cjs
```
