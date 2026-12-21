# FX-09: Sharpen / unsharp mask

- Select an image or video clip, then **Effect stack → Sharpen (unsharp mask)**.
- Amount 0–200%, radius 1–6 output pixels, per-channel threshold 0–64 (8-bit levels). At zero amount the effect is skipped. It compares the center against four nearby samples, boosts differences above the threshold, and preserves center alpha. The threshold can suppress low-contrast noise; this is not a denoiser.
- Parameters can be reordered, individually bypassed, saved and reopened, and included in Cut Studio visual presets. This is not an Adobe-compatible preset or Adobe-identical filter.
- The renderer processes static image effects once per clip, then repeats the result before time-dependent transforms, masks and fades. Video still needs per-frame calculation, so this effect can slow export; long and 4K performance have not been measured.
- Automated FFmpeg test covers bounded parameters, alpha, radius, threshold and flat/edge pixels. Mac Chrome test changed edge luminance from 60/140 to 40/160, kept the distant flat pixels unchanged, reverted with bypass and high threshold, and retained settings after opening the saved project. The 720p exported image clip measured 38/158 at the same edge after video compression.
- Run: `PYTHONPATH=. python3 -B -m unittest discover -s qa -v`
