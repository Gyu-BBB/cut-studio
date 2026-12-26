# PST03 explicit operator-authored opacity keyframe draft

Separate bilingual dialog beside the existing static Opacity draft and
the read-only PRFPSET inspector/comparator. Existing static eligibility,
draft, output schema and UI remain unchanged. This lane accepts only
the same strict bounded graph with one explicitly enabled animated
single AE.ADBE Opacity scalar named Opacity, recorded % token,
and 2–16 strictly increasing lexical eight-field scalar key records.
Explicit bypass false/time-varying true, timing code and anchors required;
unknown class/data/effect/parameter/structure, missing declarations,
invalid/duplicate/nonmonotonic records or out-of-range key count refused.
All eight stored tokens per recognized key and timing metadata are
retained as lexical evidence with no meaning inferred for the six
additional numeric fields or interpolation. No Adobe units, parameter
mapping, interpolation code, absolute timing or host compatibility verified.

The operator must choose their **own** normalized native positions and
opacity percent for each reference key in declaration order. Blank fields
do not prefill from the source. Position is an integer 0–10000 representing
1/10000 of the applied clip's duration; first must be 0, last 10000 and every
position strictly increasing. This deliberately scales with whichever clip
the preset is later applied to; not source ticks, absolute output frames,
or seconds. Opacity is integer 0–100%, independent of stored value. The
operator must explicitly choose native **linear** interpolation; all
other, missing or unknown requested native interpolation is refused.
Adobe interpolation is never interpreted/imported even if the stored
opaque tokens happen to look like known values. This is authored
replacement, not native Premiere preset conversion.

Consent displays each exact chosen position and percent, and explains the
full native visual preset replacement: later applying this file replaces
position/scale/rotation/crop/other supported visual settings with defaults,
clears effects, motion and existing transform keys and LUTs, and installs
the editable opacity keys. Generating the file changes neither the source
nor a project; no network, server, host or plugin call. The file is the
existing .cutpreset.json format with ordinary transformKeys.opacity
entries t=position/10000, v=percent/100, ease=linear, base opacity
equal to the first key. Separate optional receipt binds exact original
source bytes SHA-256 and exact native serialized draft SHA-256, immutable
recorded tokens and explicit choices, with source rewriting, project
mutation, automatic timing/interpolation conversion and mapping/host
verification all false.

Pure tests exercise the strict reference and invalid graph/token/ordering
cases, immutable evidence, explicit consent, invalid/unsupported native
timing and interpolation, source/draft identity and stale UI, bilingual
warnings, existing native transform normalization and interpolation
sampling, and the actual native Python preset validation/application data
patch. No browser, actual render, Premiere host, native .prfpset import
or export claim; PST03 is still partial.
