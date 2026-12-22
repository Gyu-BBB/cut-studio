# MSK-08: approved rotation and scale tracking

`--approve-native-similarity-track SOURCE_ID CLIP_ID TRACK_ID REVISION SOURCE_SHA256`
enables one successful `apply_approved_native_similarity_track` call for the
exact saved clip/revision and registered original SHA-256. The action
adds a non-inverted zero-feather rectangle with fixed seed center
49%/49%, width 42% and height 23%. It saves the existing native similarity
tracker's synchronized position, angle and scale keys in a new private
project, leaving the original project, source bytes and sidecar unchanged.
Unknown or ambiguous geometry does not bypass the native tracker; refusals
do not create a copy. It does not edit existing masks or reverse redactions.
No caller-supplied paths or extra programs are used.

Scope: one plain, previously unmasked short silent registered native integer-CFR
H.264 MP4, no proxy/effects/retime/compositing; up to 2 MiB and 640×360 source,
between .67 and 2 seconds, supported source aspect .5–2.4, and a neutral
project no larger than 1280×720 in pixel area (or its portrait orientation).
This is not a general tracking-accuracy, ellipse, scale-only or rotation-only
claim.

Mac Chrome loopback QA manually enters the seed and presses the native
rotation/scale button using a generated 320×240 geometric textured target
with known +35° rotation and 1.43× growth. The manual and SDK projects are
saved and reopened, exact trace and three whole decoded RGBA frames are
compared, and the matte's principal-axis angle and growth estimated
independently from its opaque pixels. Interior/exterior alpha and a
separately registered weak-seed negative fixture are checked as well.

```sh
PYTHONPATH=.:qa "$SDK" -B -m unittest test_mcp_native_similarity_track -v
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_PYTHON="$SDK" \
  nice -n 12 node qa/test_mcp_native_similarity_track_browser.cjs
```
