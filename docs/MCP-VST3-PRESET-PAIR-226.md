# AUD-10 owner-approved inert VST3 preset pair MCP preflight

The separate mutually exclusive startup mode
`--approve-vst3-preset-pair STAGED_TOKEN PAIR_SHA256` exposes exactly
`get_approved_vst3_preset_pair_preflight` with the approved token. The
owner privately stages `mcp-media-import/<token>.v3p1` under the approved
native data root with the same private permissions, exact source digest,
ordinary no-follow file and stable snapshot checks as other staged tools.
The bytes use the editor's existing V3P1 request header and two bounded v1
preset envelopes (each at most 2 MiB). An absent second preset is refused.
No new parser or expected class input: the exact native analyzer decides
all class-declaration and byte equality. Return only chunk counts/kinds,
per-kind comparison status, file equality, processor declaration equality
and opaque-state equality (null across distinct declared processors).
No IDs, paths, raw state, hashes or provider metadata returned.

This is inert serialized-data comparison, not processor identity, decoded
plugin state, vendor preset compatibility, plugin loading, effect application,
project editing, generic AU/VST3 hosting or any new approval. The existing
native HTTP analyzer and all old modes are unchanged. No ordinary project
tools in this mode. Official SDK wire acceptance, actual plugin host and
full feature completion are separate and not claimed by this source change.
