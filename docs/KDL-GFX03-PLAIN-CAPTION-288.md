# KDL-GFX-03 plain timed caption import
Adds a separate KR/EN VTT and SBV import action, leaving existing SRT
import, serialization, and the approved MCP SRT path untouched. Bounded
UTF-8 up to 1 MiB, 180 cues, 16 lines/240 UTF-16 code units per cue,
24/25/30/50/60 fps, duration within 1800s. VTT plain header and optional
simple cue identifier (identifier discarded), or SBV time pairs. BOM and
line endings normalized, cue outer whitespace trimmed. Unsupported
layout annotations, styling, header metadata, tags, encoded entities,
format/control characters, overlap or collapsed frame ranges refused.
Reject the entire input; no partial cue insertion. Captured project
reference, identity, fps and file selection generation checked after
read. Uses existing single new caption track insertion with capacity
checks. Does not implement ASS, VTT/SBV export or styled caption parity.
The fixed pure fixture verifies multilingual parsing, exact frames at five
rates, strict SRT roundtrip and malformed refusal plus static UI routing.
Browser interaction, persistence, output rendering, MCP and full QA remain
unverified. Actual result recorded separately only after execution.
