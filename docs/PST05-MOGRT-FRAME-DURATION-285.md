# PST-05 native title draft duration in frames
The native title draft workflow can now explicitly author each new title's
duration in seconds (the existing default) or integer frames at the captured
native project FPS (24/25/30/50/60). Frame lengths from one frame to 30 seconds
are allowed. Switching units clears the field and revokes consent; it does
not reinterpret a previous duration. Mixed seconds/frame lengths accumulate
in integer frames, in declaration order, then convert to native seconds.
Both duration fields, invalid/fractional/out-of-range lengths, stale context
and timeline overflow are refused. The existing ordinary title and 3-second
sequence behavior remain unchanged. No Adobe time/animation conversion,
source mutation, template execution, or AE layout fidelity is implied.

The independent bounded pure test covers five native frame rates,
single-frame and maximum lengths, mixed units, stale/unsupported input,
last valid frame and overflow, immutability, legacy sequence duration and
static UI routing/consent. Browser interactions, actual native save/reopen,
rendering, host comparison, MCP and full acceptance remain unverified.
