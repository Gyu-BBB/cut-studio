# Experimental multi-region forward/backward cycle verification

New explicit rectangle/ellipse video mask mode multiPatchCycle
(0.67–3 seconds, exact 6fps sample count). Existing translation, similarity
and seven-patch multiPatchSimilarity defaults and threshold semantics
remain unchanged. This is a stricter optional evidence check, not a
new learned model or a claim that more real-camera targets track.

After the existing immutable-seed forward match, spatially distributed
similarity consensus and accepted-pose patch recheck, the new mode
resamples each actually verified current anchor at the newly fitted pose,
using the current frame's own local appearance as its independent reverse
template. For anchors actually forward-observed in the previous frame,
it searches a bounded ±6 pixel square around the preceding pose's anchor,
using that frame's own rotation and scale. It refuses reverse matches
below 0.82 correlation, competing sufficiently distant matches with
the existing 0.70/0.08 quality gap, and matches returning more than 1.5
aspect-correct pixels from the preceding anchor. At least the original
same two-thirds/four-anchor minimum with broad 2D distribution must
pass, otherwise the entire request fails with cycleInconsistent at the
observed frame. No hold, predicted continuation, partial result or fallback
to the weaker mode. Current anchors not forward-verified in the previous
observation cannot be counted as cycle evidence. Newly visible anchors
may participate only on a following transition after actual observation.
No mutable template is used for the original forward tracking.

Both directions charge the same existing exact patch-sample budget
(9,000,000), deadline (up to 12 seconds analysis/30 seconds total), and
one nonblocking gate shared with the existing multi-patch mode. Preflight
bounds, full decoded frame coverage, resource refusal and original
mode are preserved. The new route requires explicit finite non-boolean
sourceIn and duration, sourceIn >= 0, duration 0.67–3 seconds, and the entire
requested interval within the registered source (1ns floating-point boundary
tolerance only). It passes the original requested values unchanged; no
clamp, duration truncation, or shortened terminal coverage. Existing modes
retain their inherited normalization behavior. No network, model installation, new media acquisition,
or unbounded search. The explicit Korean/English UI exposes the short-clip
mode only with an eligible rectangular/elliptical mask and highlights
the sample of a cycle inconsistency without applying changes.

Pure independent synthetic tests preserve exact old output on a clean
translated/rotated/scaled trajectory, retain a partial-occlusion case,
reject complete occlusion and a cut, and demonstrate a fixed low-contrast
observation where the old forward-only mode emits keys but the stricter
cycle mode refuses the whole request at sample 2. Independent reverse
matcher pixel fixtures reject a displaced and a duplicated matching
pattern; a simulated reverse failure checks no partial result and
shared observation eligibility. Bounds, full decoded coverage, deadline
budget and old-route preservation tested without invoking FFmpeg or a
real clip. No actual camera, native HTTP, browser, or full MSK05 acceptance.
The previous resource-denied factorial lane was not run or retried.
