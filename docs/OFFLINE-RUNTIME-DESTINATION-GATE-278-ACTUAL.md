# QA-04 destination floor: actual scoped synthetic receipt

- Date: 2026-12-28, 14:30 KST.
- Product source: `9942bb856e648865b5c25315e8876195308d2d64`.
- Independently reviewed held candidate: `d5297fdd300d50be453157e8852ad3f1aca7e820`.
- Actual local command chunk `522f48`: exit 0; child exit 0.
- Verified pinned source SHA-256: `offline_runtime_manifest.py`
  `e8f1cae86aebf9a0ba0ee57fcbe7736ac22cdade91f2022a63eac80268ff0016`;
  `qa/test_offline_runtime_manifest.py`
  `b9a2295c40d40a5b01b71b8b9c71b3ec829185e070adb785605e59b50867e65e`;
  `offline_dependency_audit.py`
  `fc176bb28606052bfc8192d8013d0b67a0341dabb385f8731634e7a9b64d65f0`;
  `media_toolchain.py`
  `a77d91282065de8e42ff9d08dd704f2b52d26999d1179472c22d63729c62b291`.
- Held wrapper SHA-256:
  `6a1d58a2269cb2ff0a2195e71d0c6fd175b5b451253603927c9dfa539b182bc8`.

Three exact named tests passed using a mock static-inspection runner and
small synthetic files only:

1. `test_destination_combines_closure_and_floor`
2. `test_destination_refuses_wrong_pin_before_inspection`
3. `test_destination_refuses_bad_declaration_and_failed_closure`

The exact accepted result was:

```json
{"actualDestinationHostMeasured": false, "actualEditorBootstrapped": false, "actualInspectionToolsExecuted": false, "actualRuntimeExecuted": false, "actualUserMediaRead": false, "browserVerified": false, "childExit": 0, "cleanMacInstallVerified": false, "fullRegressionVerified": false, "guardEvidence": null, "lastCompletedStage": "invariant", "mcpVerified": false, "namedChecksPassed": true, "namedTestsPassed": 3, "nativeSaveReopenVerified": false, "ownedGroupGone": true, "ownedTempMarkerAbsent": true, "ownedTempRemoved": true, "redistributionRightsVerified": false, "renderVerified": false, "stageSequenceValid": true, "status": "passed", "stderrIndicators": []}
```

This verifies the bounded combined closure and declared deployment floor gate,
wrong-pin refusal before inspection, and malformed/failed-closure refusals for
the fixed mock fixtures. The held wrapper changed only the isolated child's
exact interpreter path (direct embedded interpreter, substituting the launcher)
and bounded stderr indicators; existing resource/policy/acceptance gates stayed
in force. No broader regression or actual Apple inspection tool was run.
This is not actual host compatibility, runtime execution, redistribution-rights
or clean-Mac installation proof. The next acceptance requires an authorized
runtime manifest with actual static inspection, then clean independent Mac
installation evidence. QA-04 remains at the existing partial milestone (50%).
