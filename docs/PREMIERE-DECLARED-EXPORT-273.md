# Explicit declared picture interchange export (XCH15 partial, source only)

A new Korean/English exchange action for simple native silent-video hard
cuts, one through four populated ordinary visible tracks, maximum 64 cuts
and eight explicitly mapped registered sources. Selected source count is
explicitly acknowledged at native origin zero; the existing held-FD source
registration/packet/clock checks reverify each source before confirmation.
Unrepresented authored fields (markers, effects, groups, transforms,
non-neutral audio settings, unknown metadata, locked/muted tracks, etc.)
are refused before any media access. Same-track overlap refused; across-track
overlap and gaps retained. Only strict native silent video profile. No arbitrary
file lookup. Project and clip identities/names are explicitly omitted.

Output is a ZIP, not an Adobe-ready project: deterministic anonymous strict
synthetic revision45 `.prproj` for the **limited Cut Studio declared importer**,
plus `declared-source-clocks.json` with canvas, profile, track order, exact
source frame counts/origins and source SHA-256/byte count for explicit relink.
No native/Adobe object identities, private names, registry IDs, source paths
or source media binaries are included. XML is checked by the existing strict
planner and confirmation uses existing native draft validation. UI shows
selected source ordinals locally, confirms limitations and the digest, verifies
archive SHA before download, changed project/source refused. No native save or
project alteration. User can extract the two entries and manually declare
source order/clocks in the already supported limited import workflow.

Prepared independent synthetic registry/probe-double tests verify parser
roundtrip, single/multi profile, exact relative timing/stack, path and identity
omission, stale confirmation and source refusal, unrepresented edit refusal.
No execution yet: actual native HTTP, download, source clock, render, browser,
Adobe import/reverse-save host compatibility, MCP and general XCH15 remain
unverified. No core-count promotion.

Ordinary native registration descriptors are validated inside the held source
FD/clock gate: known technical container/codec/profile/rate and zero audio,
explicit BT.709 SDR color, recomputed reverse capability and bounded RGB
capability, optional exact re-probed reel/camera labels. Browser core
projection may omit these read-only fields because captured registry data is
revalidated, but any supplied fields must exactly match registry. Unknown
registry fields, proxy references, color-conversion, timecode, HDR/rotation
or unsupported color/clock profiles refuse. Export sidecar explicitly omits
read-only source descriptors and labels. Prepared native-shaped mocks cover
metadata/preview/reverse facts, forged and unsupported fields, core projection;
not yet executed.
