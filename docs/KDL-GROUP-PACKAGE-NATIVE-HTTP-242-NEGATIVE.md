# Group/package boundary native witness: negative receipt only

Exact integrated product d2920489db7a6e2a5800ba2bff965b46404f44c2, exact original witness 49d64e77bb059bc75710663897952e6a2526526c; original docs-only receipt commit 670d8d21165315434bdfc3c7200b5f321f131180. The following receipt is copied verbatim from that commit.

## Actual first attempt — refused, no combined acceptance
Exact witness 49d64e77bb059bc75710663897952e6a2526526c, owned session 57574, EXIT1; fixtureExit1, last entered stage ordinaryCopy, valid but incomplete stage sequence. No HTTP mismatch, proof or guard evidence. All owned cleanup indicators true. No combined boundary acceptance or later profile/guide/package roundtrip is established. No runtime retry or guard change.

Source-only forensic inspection of the very next profile/guide stage identifies a deterministic witness defect: PROFILE_GUIDE_CODE compares Object.keys(req).sort() against an unsorted literal. The six exact fixture keys sort to active, declaration, empty, guide, ordinary, profile; the literal is active, empty, ordinary, profile, guide, declaration. Any such request that reaches this assertion must fail before either served module executes. This proves a fixture defect, not the precise runtime failure (stderr was not reported), and does not establish a product bug or successful profile/guide output. A future separately reviewed correction may change only that literal and rebind the exact fixture/test/receipt hashes; the planner oracle, product, guards, prior failure and all other assertions remain unchanged.

Separate source-only correction 35f08a4238f0ec22694f962483825791037d2589 directly follows 670d8d2: sorted literal only, prepared static assertion and precise fixture/test/receipt/manifest/bootstrap re-pins; prior product/guard/oracle unchanged. Independent source review approved one prospective fresh guarded attempt, not executed. No re-test, adoption, completion or new feature-status claim.
