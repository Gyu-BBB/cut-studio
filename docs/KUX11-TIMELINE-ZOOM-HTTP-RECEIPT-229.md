# KUX11 bounded timeline zoom native saved-graph / Node VM receipt

Original actual-run witness `8bd80765e5013bee5bb392016b875f8dedc3120a`;
reviewed product `d123ff72a514acd3077624fab7b454030056ff6c`.
Guarded session 77187 exit 0, fixture exit 0, stage
`native-timeline-zoom-http-only`, all stages entered in valid sequence,
last stage accepted. No guard evidence or HTTP mismatch, pre-cleanup status
null, ownedGroupGone / ownedTempMarkerAbsent / ownedTempRemoved all true.
Documentation-only receipt of the original run, not a new test.

Original source pins (SHA-256):

- Bootstrap `d82e90a6420f4e64506b373df65ecbc25beaf980c133df4f3c9a5f01368527ed`
- Runner `235711eb519657ef3d65204fea6a490b77461c927b8c0b20c3257a54afa62151`
- Fixture `5a14f3aa312e80cb9aab9c63df0bb57fcbc780e4772ed006953e7b7497a2f5da`
- Manifest `06738f41c8da4b75e78e1bcf7c49e6eaa0ba65db3fc098ed63dba14d80106968`
- Inventory `30171937cd282b871baaf2a129d715066343a870cf9075d9bab241dbaab347c8`

Aggregate evidence:

| Evidence | Result |
|---|---|
| actualNodeVm | true |
| nativeProjectsSavedReopened | 3 |
| nativeTitleClips | 12 |
| testedFps | 3 |
| logicalAnchorSteps | 60 |
| nativeProjectEndsExact | true |
| fitProjectAndSelection | true |
| overviewAndNarrowThresholds | true |
| offscreenPlayheadAnchor | true |
| clampsAndRulerBounded | true |
| exactStaticAssetBytes | true |
| nativeProjectBytesUnchanged | true |
| noMediaFiles | true |
| kernelLoopbackVerified | true |
| ownedServerCleanup | true |
| browserVerified | false |
| physicalAnchorVerified | false |
| pointerKeyboardImeVerified | false |
| accessibilityVerified | false |
| nativeRenderVerified | false |
| mcpVerified | false |
| qaCompleted | false |

Three fixed synthetic title-only native projects at 24/30/60fps were saved
and reopened. Each has four title clips, including one-frame and 24-frame
shorts, selected span and tail. The 600-second project end is independently
driven by marker, export range or clip ending. Pinned native HTTP-served
zoom source evaluated the actual persisted graph in a bounded Node VM.
Full and primary selection fit, 20 alternating logical anchors per project,
visible/offscreen playhead anchors, overview/short-clip thresholds, ruler and
scroll limits matched the independent literal oracle. Native saved project
bytes unchanged; media and exports directories remained empty.

This establishes bounded native saved-data and logical geometry evidence,
not measured browser scroll rounding, DPR/physical one-frame visual anchor,
DOM hitboxes, pointer/keyboard/IME, accessibility, UI undo, actual render,
MCP or all KUX11 parity. No live user project or source was accessed.
