# KDL-MED-05 / MED-04 / CUT-01 bounded native asset usage HTTP receipt

Exact original actual-run witness: `5b06badb920772b2900a04a4adb511dbb1cd8fcd`.
Reviewed product: `d0942837e3f94e005f294f1b0c1d8003ec98ef03`.
Original guarded session 93542: exit 0, fixture exit 0, all prescribed stages
accepted, no guard block or HTTP mismatch. Owned process group, temporary
marker and private-directory cleanup verified. This documentation revision
records original evidence only; no rerun was performed.

Original source pins:

- Bootstrap SHA256 `0dac6ca059762836fe054bc09b288c0db9d6728030fcb03a6012e464b8e50b47`
- Runner SHA256 `c2c12446acca6aaa8bea53b3489c229494c3bfd32f4cac0a7efaeed20e47f7e5`
- Fixture SHA256 `20b1331fe9beec87a424bf9d56a0b75e3c3a9fc2c4a974b6ddb3fbff4cdf88bf`
- Manifest SHA256 `85c18c8aa9155f873a0fa90e742e65703250c420eea3de335a40761fd093d042`
- Inventory SHA256 `a9ad7cf086af6faa29c45fb828dc1535a5f8e28baed3e991621526f20faa8f76`

Verified aggregate evidence for the fixed, private synthetic test:

| Evidence | Result |
|---|---|
| `actualNodeVm` | true |
| `nativeRegisteredSources` | 3 |
| `initialUses` | 3 |
| `usedTracks` | 2 |
| `zeroUseAssets` | 2 |
| `exactTimelineAndSourceRanges` | true |
| `exactSequenceTimecodes` | true |
| `nativeSaveReopen` | true |
| `removedUseCount` | 2 |
| `staleRemovedRefused` | true |
| `mismatchedGeometryRefused` | true |
| `foreignProjectRefused` | true |
| `readOnlyProjectionUnchanged` | true |
| `priorProjectAndSourceBytesUnchanged` | true |
| `exactStaticAssetBytes` | true |
| `kernelLoopbackVerified` | true |
| `ownedServerCleanup` | true |
| `browserVerified` | false |
| `keyboardFocusVerified` | false |
| `uiUndoRedoVerified` | false |
| `nativeRenderVerified` | false |
| `mcpVerified` | false |
| `qaCompleted` | false |

The actual native server registered a tiny synthetic 24-frame video with
silent audio and two generated still images. Three clip references to the
video on two ordinary tracks, including tied starts, were saved/reopened.
The exact HTTP-served usage and retime JS source bytes ran in the pinned
Node VM against the persisted graph. Counts, timecodes, source and timeline
half-open ranges (sequence frame clock), deterministic order, zero-use
assets and stable row resolution matched the independent literal oracle.
A fixture-authorized native save removed one reference; rereading the saved
project produced two uses and rejected the removed row, mismatched geometry
and foreign-project reference. No UI deletion, movement or undo claim.
Independent inventory verified prior project and synthetic source bytes
unchanged and no native render output. No live user files were involved.

This is bounded native saved-data and actual Node VM evidence, not actual
browser/keyboard/focus/seek/scroll/locale or undo/redo acceptance. No MCP,
render, full Kdenlive parity or completion claim.
