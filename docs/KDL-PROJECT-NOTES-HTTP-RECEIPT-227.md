# KDL-PRJ-04 / KUX49 bounded native notes HTTP receipt

Exact actual-run witness: `85b753fa4c9beb5852e3e7f5a737e9e4eec44681`.
Reviewed product: `06b10ea159ca44f696e6ca7872a87092361e4339`.
Actual guarded session 8886: exit 0, fixture exit 0, all prescribed stages
accepted, no guard block or HTTP mismatch; owned process-group, temporary
marker and private-directory cleanup verified. This receipt records the
original run only. No rerun on this documentation revision took place.

Original source pins:

- Bootstrap SHA256 `57b5102514c5e2ca97e48d231f1cf8ee64bd4b1dd7b6186bcbc2b939ba4ec4d6`
- Runner SHA256 `1df384433696ea0f27cf8b490881ee2b7b70ad555e5aee54f02b2de10828c7d9`
- Fixture SHA256 `936fb6a32458950b722ce07f64d44a1b7eeb9e9a6e5dc5afcb6027e5b14af4bd`
- Manifest SHA256 `e9ce295830ae28a17a0ac3f70d2ec58eca13710e6788aec31becda26415d7e6d`
- Inventory SHA256 `71a190e6684f1b614076175548db0533352535b2629268358577abcb5ec089f9`

Verified aggregate evidence from private synthetic data only:

| Evidence | Result |
|---|---|
| `legacyAbsent` | true |
| `threeExactNotesSavedReopened` | true |
| `updatedNoteExact` | true |
| `removedNotePlanExact` | true |
| `markerPlanExact` | true |
| `markedCopySavedReopened` | true |
| `readOnlyPlansUnchanged` | true |
| `priorProjectsUnchanged` | true |
| `invalidRequestsRefused` | 8 |
| `invalidSaveRefused` | true |
| `staticAssetBytesExact` | true |
| `noMediaFiles` | true |
| `kernelLoopbackVerified` | true |
| `ownedServerCleanup` | true |
| `browserVerified` | false |
| `uiUndoRedoVerified` | false |
| `staleUiRevisionRuntimeVerified` | false |
| `mcpVerified` | false |

Three synthetic notes at 25fps frames 75, 149 and 250 were planned, saved
and reopened with one updated note. The separate deletion **plan** was
verified read-only; a deletion was not applied or persisted. Selected saved
phrase `Take 1` yielded a marker at 3.0 seconds, then saved and reopened in a
separate synthetic project. Prior project and file hashes were unchanged
by all read-only plans and refused requests. The exact allowlisted static
source was actually served; this is not a browser or locale interaction
proof. No real media or user content was accessed.

The evidence is limited to native HTTP data, persisted note rows and a
native marker copy, not general project notes/Kdenlive UX parity. In
particular, UI undo/redo, stale editor revision behavior, keyboard/focus,
actual temporal seek and MCP exposure remain unverified at runtime.
