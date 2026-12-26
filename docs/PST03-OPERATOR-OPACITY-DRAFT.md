# PST-03: operator-entered native opacity draft (partial only)

A separate Korean-default/English dialog beside the existing read-only
PRFPSET inspector accepts an explicitly selected local `.prfpset` reference.
It reuses the bounded PremiereData v3 parser and exact lexical evidence
projection. The separate eligibility lane admits only one preset containing
one exact `AE.ADBE Opacity` video component and one recognized scalar named
`Opacity`, with an explicitly declared `%` token, explicit false bypass and
time-varying flags, zero keys, known bounded timing tokens and zero
unrepresented nodes/fields, unsupported kinds or opaque data. Unknown
parameter class, missing flags, extra records, other effects and animation
refuse. This narrow grammar is tested with independent synthetic object
records; no assertion is made that existing Adobe exports will satisfy it.

The recorded scalar token is displayed lexically; neither its numeric
meaning nor its declared unit is interpreted. The input starts empty for
each reference. The operator must type an integer 0–100 percentage and
explicitly confirm: only that chosen value becomes the native opacity
fraction. All other native v1 preset settings are explicitly neutral, with
no effects, motion, transform keys or LUT; no PRFPSET is rewritten, applied
or generated. A native `.cutpreset.json` draft is downloaded without project
mutation. This is a **full visual preset**, not an opacity-only patch:
applying it later replaces position/scale/rotation/crop and other visual
settings with defaults and clears effects, motion/transform keyframes
and LUTs. Both language versions warn about this before saving. A
separately requested local JSON receipt binds the original
reference bytes and generated native canonical bytes by SHA-256, stores the
bounded recorded evidence and explicit user-entered percent, and marks
mapping/host verification false. No network, media import, path disclosure,
or source overwrite. Stale file reads, edits, dialog closure, cancellation,
unsupported or malformed input prevent the draft/receipt generation.

The existing comparator and host panel are not changed in behavior; only
one additional read-only eligibility helper is exported from the inspector.
Adobe's [ComponentParam](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/componentparam)
and [official host export example](https://github.com/AdobeDocs/uxp-premiere-pro-samples/blob/main/sample-panels/premiere-api/src/effects.ts)
do not establish a complete standalone parameter-ID/unit/timing mapping.
The draft is an explicitly operator-authored native copy, **not** a verified
Premiere import or conversion. PST-03 remains partial and PST-04 unchanged.

Pure Node: 3 new tests covering independent synthetic reference structure,
lexical scalar, strict refusals, distinct manual value, digest/serializer
roundtrip, valid/invalid consent, Korean/English, and stale/cancel mocked UI;
8 unchanged reference comparator tests also pass. No actual browser, Adobe
host, source sample download, external data, MCP, or actual effect execution.

The pure native Python check validates the exact JavaScript-generated draft
with `visual_presets.validate_preset` and checks the data-only replacement
patch (including cleared LUT); no project or media is changed.
