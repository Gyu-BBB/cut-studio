# PST-04: exact native opacity manual handoff (not a Premiere preset)

A separate Korean-default/English toolbar/dialog manual handoff control sits
beside the existing PRFPSET inspector; the inspector itself is unchanged. It reads an explicitly selected `.cutpreset.json`
locally, without a server request, project mutation or Premiere host action.
Only the exact native pretty-printed v1 serializer format is accepted, with
all settings explicitly present, neutral except for static opacity and no
LUT/effects/motion/transform keys. Opacity must map exactly to an integer
percentage in 0–100; finer values and unsupported fields are refused rather
than rounded or silently omitted. Duplicate JSON fields, noncanonical
serialization, malformed UTF-8 and oversized input are refused. Exact key
counts and own-property membership also reject empty or delimiter-bearing
field names rather than treating them as neutral transform settings.

After explicit Save confirmation, the fixed `.json` handoff contains the
exact native preset, SHA256 of its original canonical bytes, and the integer
percentage to **manually** enter in a separate Premiere test clip. This is
not a Premiere SDK parameter value or raw `.prfpset` wire unit. All mapping,
standalone generation and host verification flags are false. No project,
media path, external execution or network access is used by the panel.
The original reference comparator remains a separate workflow: create the
manual and host-exported `.prfpset` files in Premiere and compare their
recorded fields there; existing comparison limitations still apply.

Adobe's [official EffectPresets example](https://github.com/AdobeDocs/uxp-premiere-pro-samples/blob/main/sample-panels/premiere-api/src/effects.ts)
and [type declarations](https://github.com/adobe/premierepro-types/blob/main/src/premierepro.d.ts)
expose host-generated `.prfpset` from actual clip components, not a standalone
XML serialization contract. [Adobe timing guidance](https://helpx.adobe.com/sg/premiere/desktop/add-video-effects/apply-video-effects/create-effect-presets.html)
explains editor behavior but does not specify the on-disk IDs/units/keyframe
encoding. Existing pinned sample files do not establish a conversion. No
host panel changes, no fake `.prfpset` writer, and **PST-04 remains missing**.

Pure Node contract test covers native canonical bytes, independent SHA,
exact percentage, unsupported/loss cases, fixed UI integration, mocked KR/EN
labels, cancellation and stale asynchronous input refusal. No actual
Premiere, browser, native conversion or application host verification.
