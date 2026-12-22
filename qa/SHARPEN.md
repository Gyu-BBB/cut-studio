# FX-09: Sharpen / unsharp mask

- Select an image or video clip, then **Effect stack → Sharpen (unsharp mask)**.
- Amount 0–200%, radius 1–6 output pixels, per-channel threshold 0–64 (8-bit levels). At zero amount the effect is skipped. It compares the center against four nearby samples, boosts differences above the threshold, and preserves center alpha. The threshold can suppress low-contrast noise; this is not a denoiser.
- Parameters can be reordered, individually bypassed, saved and reopened, and included in Cut Studio visual presets. This is not an Adobe-compatible preset or Adobe-identical filter.
- The renderer processes static image effects once per clip, then repeats the result before time-dependent transforms, masks and fades. Video still needs per-frame calculation, so this effect can slow export; long and 4K performance have not been measured.
- Automated FFmpeg test covers bounded parameters, alpha, radius, threshold and flat/edge pixels. Mac Chrome test changed edge luminance from 60/140 to 40/160, kept the distant flat pixels unchanged, reverted with bypass and high threshold, and retained settings after opening the saved project. The 720p exported image clip measured 38/158 at the same edge after video compression.
- Run: `PYTHONPATH=. python3 -B -m unittest discover -s qa -v`

## Local MCP: native sharpen amount (FX-09 partial)

`--enable-sharpen-amount-preview` exposes read-only
`preview_sharpen_amount` for one ordinary saved image/video clip. Supply
project/clip/track IDs, an exact saved revision, and integer `amount` 0–200.
The receipt shows the zero-based effect row and exact before/after amount.
It opens no media and does not expose names, labels, or paths.

In `--approve-sharpen-amount-copy SOURCE_ID CLIP_ID TRACK_ID AMOUNT REVISION`
mode a separately approved exact call can create one new private project
copy only. `apply_approved_sharpen_amount_copy` requires identical terms;
source changes invalidate approval. The original project, media, and existing
effect radius/threshold are unchanged. One canonical existing enabled sharpen
row is required. Supported fixed companion rows (posterize, horizontal or
vertical mirror, black and white) remain unchanged and in their original
order, including enabled state. Unknown or multiple sharpen rows, known HDR,
masks/composites, linked, retimed, or transitioned clips are refused. This mode
does not add, remove or reorder effects or imply media verification.

Isolated Mac Chrome compared the approved amount 160 to the same manual
inspector edit from 30, with an enabled preceding mirror row. Their decoded
RGBA was byte-identical in PNG and ProRes 4444. The baseline without the
amount increase differed by at least four RGB code values at 5,152 pixels,
and alpha was unchanged. The original and the non-amount fields were
preserved. This is one native image and rendered-video fixture, not generalized
plugin/HDR parity.

```sh
PYTHONPATH=.:qa "$CUT_STUDIO_MCP_TEST_PYTHON" -B \
  -m unittest qa.test_mcp_sharpen_amount qa.test_mcp_capability_report
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_sharpen_amount_browser.cjs
```
