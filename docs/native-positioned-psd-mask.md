# Exact authored positioned PSD bitmap mask

**Import exact positioned PSD mask** stores the original full-canvas source
RGBA, a separate full-canvas black-RGB alpha matte, and the original PSD
absolute mask rectangle and outside default on the muted matte track. Unlike
the older positioned mask import, it does not discard the authored rectangle.
The ordinary layer opacity remains a separate editable clip value; a same-size
replacement matte can be used through the existing track-matte controls.
The Layers panel displays the stored rectangle/default. **Positioned bitmap
mask PSD** writes the cropped mask plane and exact original rectangle/default,
not a silently expanded full-canvas mask.

Scope: one visible full-canvas normal trusted local sRGB RGB8+A PSD layer,
absolute within-canvas non-full-canvas user mask, known 20-byte mask header,
-2 channel with original width/height and default 0 or 255, flags zero,
RAW, PackBits RLE, exact bounded ZIP or ZIP prediction input (per-channel
compression may differ; merged RGB has its own planar stream); canonical output
is RAW, not byte-preserving compression,
no profile/warp/effect/group/unknown metadata; one megapixel and 16 MiB input.
Source opacity must correspond to an exact positive PSD byte. Every stored
merged RGB byte must agree with the native data-only opaque-black reference:
nearest effective alpha from source alpha × mask × layer opacity, then nearest
RGB×effective alpha. To prevent revealing concealed pixels, source RGB beneath
zero effective alpha must already be zero, and any nonzero source alpha with
zero effective mask is refused. Accordingly, default-0 masked-out source
pixels must already be transparent zero. No hidden or inferred pixels.

Import preview is read-only, SHA-bound consent is required to register two
exact PNGs atomically. Export only accepts the neutral same-size linked matte
with complete span, black matte RGB, exact authored rectangle/default, and the
original outside alpha value at every exterior pixel. Changed outside alpha,
alias, incompatible effects, missing bounds or unrelated metadata are refused.
The old full-canvas mask exporter explicitly refuses this new positioned
metadata instead of silently discarding original bounds. Existing legacy
imports and exports remain unchanged for their previous profiles.

No generalized Photoshop host, browser pixel parity, arbitrary PSD masks,
mask pixel painting, or expanded MCP coverage are claimed. Replacement of the
matte can be verified via native project data before a later actual browser
interaction test.

Approved quiet isolated native HTTP witness (exact disposable worktree only):

    CUT_STUDIO_QA_GUARDED_PSD_POSITIONED_MASK_HTTP=1 PYTHONPATH=. /opt/homebrew/bin/python3 -B -m qa.guarded_psd_positioned_mask_http

The independent 720p source is authored for both outside defaults, with exact
original source and cropped mask data, three input documents including a changed
matte, and independently computed opaque RGB. The native witness saves and
reopens the two defaults and a project-data replacement matte/opacity/target-name
edit; checks actual native PSD output with a separate wire parser and reimports
the edited export. Printable punctuation/dot labels are checked separately from
safe display-derived registered PNG names. Malformed untrimmed and control
labels, contradictory label encodings, mask extents, hidden source and invalid
exports must leave the owned inventory unchanged. There is no browser UI or
general Photoshop host assertion.


Explicit independent compressed-input acceptance candidate (same guarded
policy, time and resource bounds, not an already executed test):

    CUT_STUDIO_QA_GUARDED_PSD_POSITIONED_MASK_HTTP=1 PYTHONPATH=. /opt/homebrew/bin/python3 -B -m qa.guarded_psd_positioned_mask_http --compressed

This mode separately authors three 720p stills with PackBits, ZIP, and mixed
RAW/RLE/ZIP/prediction layer channels. The cropped -2 mask uses RLE, ZIP, and
prediction respectively; the merged planar stream uses each compressed form.
An independent framing parser verifies the input codes before registration.
The existing native exact source/matte/opacity/label/rectangle/default,
save/reopen, replacement, canonical RAW re-export/reimport and immutable
inventory checks all remain. The compressed proof adds 12 malformed stream
cases (wrong length/table/row, incomplete or extra ZIP data, invalid
compression, invalid merged prediction) refused at both preview and
digest-confirmed import, plus both phases of the original nine malformed
conditions. The original RAW mode and proof schema remain distinct. No
Photoshop host, browser, rendered pixel or MCP acceptance is asserted.
