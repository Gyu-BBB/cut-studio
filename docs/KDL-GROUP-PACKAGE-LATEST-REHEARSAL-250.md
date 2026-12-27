# Held latest group/package integration rehearsal (source-only)
Exact base a14b6fcbfa3fd9ad684392629e6074b0cd5efe3c (spec250).
Reviewed incoming d2920489db7a6e2a5800ba2bff965b46404f44c2.
Only conflict was the single server UI_ASSETS line: union retains the
latest region-lift.js and region-extract.js, adds clip-groups.js, retains
every prior item and render-queue.js first. All other server added/removed
lines match the previous reviewed patch. Editor/index/styles added/removed
line multisets exactly match incoming patch; 17 other incoming files match
exact bytes. Both region modules and their sibling-refresh/sequence-marks
mount block unchanged. Both independently refuse non-v1 graphs; grouped v2
does not silently run Lift or Extract. No new group-aware region-edit claim.
Private note and existing used-package/source-profile implementation unchanged;
generic MCP requires v1 and now also explicitly rejects adulterated v1 groups.
Used/default package v2 and adulterated group refusal inherited unchanged.
Prior group receipts retain original exact source scope; no failed witness
or runtime helper adopted. This is not a latest combined native acceptance.
No runtime, browser, SDK, host, deployment or release. Static syntax only.

**HOLD adoption** pending exact corrected35f08a4 group/package native receipt,
then separate isolated cross-feature acceptance against this latest tree if
source overlap remains material. Proposed focused proof: fixed synthetic
group v2 active/empty/dissolve and explicit v1 copy; old default/used package
v2/adulterated refusal and ordinary v1 used archive verified unchanged;
both real served Lift/Extract planners refuse v2/no change while ordinary
v1 retains independent exact half-open lift vs ripple-extract geometry;
native save/reopen and unchanged prior/project notes/metadata/markers;
separate source-only UI checks of sibling refresh and stale modal scope.
No live app or data, no browser/renders/SDK/full claims, and no guard changes.
