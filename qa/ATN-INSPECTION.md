# PST-07 partial: Photoshop ATN inspection and bounded image effects

Choose **Inspect ATN** from the timeline. Opening a file starts a read-only
inspection of set/action names, event identifiers, dialog/enabled flags and
whether parameters exist; it does not upload or write the file. Opaque
descriptors and aliases are length-checked and skipped, never surfaced or
resolved. Names render as text, not markup.

If a selected, unlocked raster image clip can receive a **complete** mapping,
the action also offers a before/after image preview and **Append translated
effects**. The preview only shows the clip image and the native effect stack,
not transforms, grading outside the stack or the full timeline composite.
The chosen clip/project must still be unchanged when applied. After explicit
confirmation the entire translated stack is appended as one native edit; save
as usual. No Photoshop commands ever run, and existing effects are retained.
The preview uses the app’s existing local registered media, capped at 4 Mi
pixels. With an unsupported action, there is no apply control.

The [Adobe Photoshop File Formats, Actions](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/),
[Adobe event codes](https://developer.adobe.com/photoshop/uxp/2022/ps-reference/media/eventcodes),
and [Adobe Action Events Guide](https://community.adobe.com/havfw69955/attachments/havfw69955/photoshop/570578/1/Adobe%20Action%20Events%20Guide.pdf)
describe the binary format and parameter types. Only 1–3 fully enabled,
noninteractive steps from the following subset translate, with exact expected
properties and no explicit targets:

| Photoshop step | Accepted field | Cut Studio equivalent |
| --- | --- | --- |
| Desaturate `Dstt` | no descriptor or empty `null` descriptor | native black and white |
| Gaussian Blur `GsnB` | `Rds `, double or `#Pxl` unit double, 0.1–24 px | native Gaussian blur on both axes |
| Posterize `Pstr` | `Lvls`, integer 2–32 | native posterize |

Only v16, up to 512 KiB, 64 actions and 2,048 inspector steps with bounded
nested data. Unsupported, malformed, disabled or dialog steps cannot be
partially applied. No layer/selection editing, scripts, external filter code,
file or URL steps, batch Photoshop playback, or Photoshop pixel parity. No
Adobe application is exercised by these tests.

## Reproduce

On Mac, run:
```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_atn_inspection_browser.cjs
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_atn_native_plan_browser.cjs
```

The old independent [Cross Processing source](https://raw.githubusercontent.com/Investigamer/json-photoshop-scripting/616412475633340eeb01840bdabcdea9b6c1d084/JSON-Action-Manager/tests/resources/Cross%20Processing.atn)
(SHA-256 `26f64007e489b221e24a67db9205faaddd668878d305f5dd57d98dcfa08fc1de`)
may be passed as `CUT_STUDIO_EXTERNAL_ATN` for the first test: all 13 steps
in its two untranslatable actions remain read-only.

The second test uses a spec-authored three-step fixture. It verifies rejected
mixed/malformed plans, actual canvas preview, cancellation, native project
save/reopen, and matching decoded PNG. Optionally use
`CUT_STUDIO_ATN_GHOSTY` to add the independent [atntools sample](https://github.com/mrijk/atntools/blob/master/test.atn)
(SHA-256 `6421c4001e6fc0f3593f55a523c5ec973eff56521cfeb2943c45a2e79ec584bf`).
The genuine seven-step action stays inspection-only; a *separate synthetic*
three-step fixture includes the exact independently recorded five-pixel
Gaussian step from that file and translates as expected. Neither external
binary nor source code is vendored.
