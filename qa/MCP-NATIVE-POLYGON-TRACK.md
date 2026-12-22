# MSK-06: approved native first-frame polygon translation

`--approve-native-polygon-track SOURCE_ID CLIP_ID TRACK_ID REVISION SOURCE_SHA256 POINTS_JSON`
enables one `apply_approved_native_polygon_track` call for the exact ordered
3–6 integer percentage vertices (1–99), saved clip/revision and registered
source digest. Points must describe a simple nondegenerate polygon with an
interior native tracking seed. The action only adds a mask to a previously
unmasked, neutral ordinary clip. It saves the original points and position
keys into a new private project; it never replaces existing masks, edits
original files, reveals masked content, accepts a path, or creates new
media. It shares the same fixed private staging and input bound as the
rectangle action: neutral native integer-CFR silent H.264, max 640×360 and
2 MiB, clip between .5 and 2 seconds, no linked/retimed/graded/effected
inputs. The polygon uses the native first-frame anchor and translation
algorithm, not a scale or rotation tracker. Real people or sensitive
redaction footage are not part of the workflow or verification.

The loopback-only Mac Chrome check draws a synthetic moving concave
polygon through the native point-editor UI, presses the native tracking
button, reopens both projects, compares the exact stored points and
position keys and checks three decoded RGBA PNG frames byte for byte.
It independently checks the expected (+.18,+.06) translation and
samples visible interior and transparent notch/exterior positions. A
separately registered flat chart, wrong source SHA and reordered points
are refused; original project, source and sidecar files remain unchanged.

```sh
PYTHONPATH=.:qa "$SDK" -B -m unittest test_mcp_native_polygon_track -v
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_PYTHON="$SDK" \
  nice -n 12 node qa/test_mcp_native_polygon_track_browser.cjs
```
