# GFX-14 · Bounded routed adjustment

Open **Lower-track adjustment** with at least two visual, non-caption tracks. Choose the higher control track and one or more selected lower visual groups (hold Command or Ctrl to select multiple). The selection is explicit; unrelated groups below the control track are not touched. Set brightness and a rectangular source-relative mask. The native project stores one full-sequence adjustment recipe; target stills up to 1920 px on each side are adjusted in both preview and output. Video, text, neighboring tracks, and pixels outside the rectangle are unmodified. The mask follows the source clip's existing transform. Source alpha is carried through the adjustment. The operation runs before the target's own effects and geometry.

The enabled switch or hiding the control track disables the adjustment without deleting its color/brightness parameters or mask. If tracks are reordered so that the a configured target is not lower, that target is inert while any other valid targets continue to work. Existing version-1 documents retain their one-target behavior. The multi-target recipe is validated as a list of at most eight distinct non-caption visual tracks. Source files are unchanged. MP4 and still exports bake the result; active native adjustment recipes cannot be silently omitted by XML/EDL/FCPXML interchange. This is one full-sequence brightness adjustment, not a timed general-purpose adjustment clip, nested/composited group correction, HDR/large sources, or native Adobe adjustment-layer exchange. The render guard bounds accumulated adjusted source pixels to 24 million.

Mac Chrome: `node qa/test_adjustment_layer_browser.cjs`. The test routes one masked gray image, leaves an upper green peer alone, switches off/on with the same mask and numeric settings, saves and reopens the native project, and decodes a short MP4 for independent interior/exterior/peer pixel checks. Add `--groups` to the browser test for two explicitly selected groups and an unchanged unselected group between them.

## Independently routed RGB adjustment

**Lower-track RGB adjustment** is independent of the existing brightness
slot. Choose its own control track and target group(s), source-relative
rectangle, and red/green/blue offsets (integer −64 to +64 in 8-bit SDR).
The two recipes can be edited, toggled, or removed separately. When
both affect a pixel, brightness is applied first and RGB second, with
a clamp to 0–255 after each. RGB offsets leave alpha unchanged. The
original media, clips, and track states are unmodified.

Both slots are native, and native reopen or portable package preserves
each selection and mask. Any nonzero enabled route must have an unmuted
control track above the target. This is a static full-sequence source-local
effect on supported still images (1,920 px maximum per source side);
it does not adjust video frames by default (see the optional video
path below), text, a nested/composited layer group, or HDR. Native preview, standalone frame PNG, and the normal video
renderer use the same ordering. The shared render input budget is still
24 million adjusted source pixels, counting each enabled pass separately.
Exchange and restricted styled-PNG renders retain their explicit
limitations and cannot silently discard active group color.

Mac Chrome: `node qa/test_rgb_group_adjustment_browser.cjs`
checks independent edits and enable switches, original-byte and outside-
mask/group equality, an untouched video on a routed track, save/reopen
and portable preservation, and actual PNG and decoded MP4.

### Optional RGB on certified moving-video sources

Check **Also apply RGB to compatible video** on the RGB slot. Existing
projects remain still-only without that explicit flag. Video import
certifies newly imported MP4/M4V H.264 8-bit 4:2:0, limited-range BT.709,
square-pixel progressive originals up to 15 seconds. Verification uses
actual monotonically indexed **presentation** timestamps and constant
packet durations rather than trusting only nominal/average FPS;
24/25/30 fps must match the project. Older imports lacking this evidence
need re-importing. Qualified video uses the original instead of its proxy
while the route is active.

Only plain opaque forward 1× cuts of up to 180 frames, with source in-point
zero, fixed even raster size and integer placement, are covered. Source and
fitted rasters are limited to 640 px on either side and 307,200 total
pixels, with a 48-million-pixel-frame render budget. Retimed/reversed or
frozen video, transitions, multicam, linked/detached sound, rotation,
crops/fades, tracking, additional clip effects, HDR, alpha video and VFR
are excluded. The independent brightness adjustment remains still-only.
Unsupported targeted clips block saving the proposed RGB route or prevent
export if a later edit made that route ineligible.

The moving RGB pass operates after the normal resize-to-RGBA, touching
only mask pixels. Mac Chrome `node qa/test_rgb_video_adjustment_browser.cjs`
checks live playback and actual frame samples from start through the last
frame, independently compares decoded H.264 and exported PNG sequence,
checks bit-exact outside-mask, other-video, and artwork RGB with the route
on/off, and verifies save/reopen, portable re-certification, and untouched
source bytes.
