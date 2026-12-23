# OUT-03 — scoped 4K portrait output geometry and cadence

Scope an exact saved project revision and selected native format/FPS using
`--scope-portrait-output-plan PROJECT REVISION FORMAT FPS`. The official
`get_approved_portrait_output_plan(project_id,expected_revision,format,output_fps)`
tool returns the whole-program 2160 × 3840 profile's fit/padding geometry
and exact output frame count for 30 or 60 fps. It supports native MP4/H.264,
MP4/HEVC, ProRes 422 and ProRes 4444 Alpha profile metadata. A fractional
number of output frames produces an explicit inexact-duration response,
never a rounded duration. The render filter and preflight share the same
aspect-preserving fit calculation; native cadence checks are reused. The
native export dialog displays this whole-project geometry/cadence preview
when portrait 4K and 30/60 fps are selected. A partial marked range is
not estimated by this feature.

No media, encoder capabilities, resource headroom or hardware acceleration
is inspected; no actual export task is started. A compatible geometry/cadence
plan does not guarantee renderability, effect compatibility, encoding success,
quality or speed. No source names, paths or title text are returned. The
tool is read-only and exact revisions are required.

Tested in the real Mac Chrome dialog with synthetic 0.5-second portrait and
landscape titles. 30 fps MP4, 60 fps HEVC, and 60 fps alpha MOV selections
match official SDK plans; horizontal-to-portrait padding and portrait fit
are verified and saved project/media/export bytes remain unchanged. No
4K rendering was attempted in this guarded development round.

```sh
PYTHONPATH=.:qa python -B -m unittest qa.test_mcp_portrait_output_plan qa.test_output_size qa.test_output_cadence
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=/path/to/mcp/python \
  node qa/test_mcp_portrait_output_plan_browser.cjs
```
