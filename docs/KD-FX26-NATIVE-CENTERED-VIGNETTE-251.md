# KD-FX-26 native centered vignette (source candidate)
Original FX-13/FX-21 filter-family supplement. Kdenlive catalog entries
frei0r.vignette, movit.vignette and vignette are not mapped and no foreign
plugin or parameter equivalence is claimed. New native ordinary SDR RGB8/RGBA8 single PNG still clip effect only: centered elliptical darkening following the layer
rectangle; strength integer 0–100 (default60), zero or disabled exact bypass.
At pixel center x,y for layer W,H the gain is
1 - strength/200 * (((2*x+1-W)/W)^2 + ((2*y+1-H)/H)^2).
RGB channels round half up, alpha is unchanged. Center approaches unchanged,
edges progressively darken, each corner tends to darkest. The existing GPU
preview uses the same normalized geometry (preview may be reduced-resolution;
actual browser/output parity is not yet verified). FFmpeg uses RGB geq and the
existing explicit split/alphaextract/alphamerge route. Separate 150M pixel-frame budget: one pass only when the actual static path
is active; animated soft-focus stills charge the looped sequence cadence plus
rounding margin. Explicitly refuse all video (including verified registration
clocks, without current source identity proof), JPEG/other stills, animated
PNG, derived/HDR/special sources and 16-bit working color. Before FFmpeg reads
a source: exact bounded owner regular original PNG, nofollow/nonblock FD and
stable stamps, complete CRC/chunk/one zlib frame/decoded-size/8-bit ordinary
shape and own private exact staged bytes; FFmpeg consumes only this captured
PNG. Per-source 8MiB/4,194,304 pixels, aggregate stage32MiB. No ordinary
JPEG, generic ICC, palette or interlaced PNG claim. Native validation and actual
render-task terminal preflight, inspector/command picker boundaries;
existing effects untouched. Native
effect ordering and bypass use the existing stack and Korean/English editor.

Prepared independent rational 5x5 center/edge/corner/alpha/zero reference,
exact generated filter contract and registry/preview source checks. No actual
FFmpeg/browser/host/MCP/foreign preset test or full KD-FX-26 parity claim.
Future guarded exact synthetic output must establish actual channels, alpha,
ordering, bypass and save/reopen; browser GPU remains separate.
