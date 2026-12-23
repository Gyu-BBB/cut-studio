# OUT-02 approved horizontal 4K MP4 output plan (metadata only)
`--approve-4k-output-plan PROJECT REVISION` exposes
`inspect_approved_4k_output_plan` on an exact private saved timeline.
Choose whole timeline or saved marked in/out bounds, source cadence or
one existing MP4 cadence. Returns 3840x2160 fit/content/padding geometry
and exact output frame count with rational output FPS. Uses native
output_size and output_cadence functions; rejects noninteger output
duration and unsupported matte-dependent timeline ends. Source video,
clips, fonts, effects and resource availability are not checked. No
render submission, file access beyond saved project metadata, or
settings change. A valid plan is not an export eligibility guarantee.

The unchanged strict full-4K resource readiness check declined at quiet
sample 1 (telemetry unavailable, exit 75, priority operation not
permitted; retryScheduled:false). No 4K render ran, no relaxation or
retry. This is deliberately a planning fallback, not a 4K export claim.
Official SDK exact approval, stale revision, invalid cadence, source
immutability and cheap catalog passed; native size/cadence unit regressions
passed. Actual isolated Mac Chrome on a 720x1280 synthetic title project
selected horizontal 4K H.264 MP4 / 60fps, saved/reopened those format
choices in the private test profile; SDK returned 60 output frames
for one second marked and 60 for two-second whole at 30fps, with
1212x2160 content and 1314px padding on both sides. No render requests
occurred, original project bytes unchanged. OUT-02 MCP remains partial.
