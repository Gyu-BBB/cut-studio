# MOT-03 partial MCP: split a linear still-position path

The local preview accepts the exact saved ordinary clip and track, project
revision and an interior timeline frame. Separate operator approval makes
exactly one new private project and a new right-clip ID. Neither the source
asset nor the original project is modified. The normal MCP split remains
unchanged.

Only an ordinary short still with two existing, full-duration canonical
linear position keys and no other visual layers or automation is eligible.
Each side uses native normalized key times and the same interpolated
junction, following the existing native still-split rule that the two source
offsets remain zero. Nonlinear, previously remapped or Bezier segments,
layered composites, existing effects and transitions are out of scope.

The underlying opaque plain-still renderer now keeps integer-frame cut
boundaries for this two-linear-key path and stabilizes only its subpixel
coordinate rounding. Other nonlinear paths and transparent/sequence export
routes are unchanged. The browser regression verifies *opaque* ProRes
output, not split/unsplit transparent output parity.

Run qa.test_mcp_approved_motion_split_copy for targeted official SDK checks.
qa/test_mcp_motion_split_browser.cjs compares the native manual split and the
approved copy after reopening, checks both previews, and compares all 18
full decoded RGB hashes to the unsplit native render. It independently checks
the sprite centroid of each output frame. Set CUT_STUDIO_QA_LOOPBACK_ONLY=1,
CUT_STUDIO_MCP_PYTHON to the official SDK Python, and run with
CUT_STUDIO_QA_MOTION_SPLIT_FRAME=7 and 9 for the noncentral and central split.
