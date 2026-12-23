# QA-03 · bounded hard-cut render preflight (read-only)

Operator startup: `--approve-bounded-cut-preflight PROJECT_ID REVISION`.
Call `inspect_approved_bounded_cut_preflight` with the exact approved
`project_id`, `expected_revision`, and explicit `output_profile`.
The profiles are:

- `hevc_full_native`: full opaque HEVC output, no output size/FPS or
  loudness or metering overrides;
- `hevc_range`: range output;
- `hevc_custom_output`: resized/re-timed or loudness-customized output;
- `other`: any other profile.

Only the first profile can be a candidate. The tool uses the **existing**
`bounded_cut_mix.candidate` structural predicate on the owner-approved saved
native project metadata. It reports a narrow reason (`none`,
`output_profile` or `saved_structure`), candidate source count and duration
in 30fps frames, candidate single full-size video composite and single
contiguous audio branch versus ordinary per-clip branches. Zero counts for
ineligible cases mean no branch estimates are made, not no project media.

The report never opens media, validates source packets, decodes or submits a
render, or measures resources. It does not return project/source names,
paths, IDs or revision. A positive structural result means the native
renderer **still needs to certify all original media files** and apply its
normal fallback and resource checks. It does not establish 10-minute 4K
completion, memory budget, original-file parity or physical synchronization.
QA-03 remains partial.

The targeted SDK test exercises the metadata predicate with no media folder.
The isolated Mac browser test creates three small synthetic source clips,
saves a native 720p30 project, compares MCP report to the actual native
`boundedHardCutConcat` HEVC marker and ordinary fallback after a non-neutral
opacity edit, and checks 90 output frames each. It does not perform long or
4K output.
