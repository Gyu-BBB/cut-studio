# WebP first-full: exact RGBA equality refused

Actual guarded session 26889 at exact diagnostic commit `4562b0820edf51cf7edcce0c80ac3026ac0fe6e6` exited 1 (fixture exit 1). Last entered admitted, valid incomplete sequence, terminal failed/sequenceVerification, packagingObserved true, sequenceVerificationSubgate rgbaEquality. Diagnostic receipt and HTTP mismatch/guard evidence null; fullSuiteAccepted false. Owned group gone, marker absent, temporary directory removed all true.

This narrows prior session84214 to the existing decoded-byte equality predicate. At least one native packaging frame reached PNG header/decode/expected PNG decoded size, WebP encode, canonical VP8L header and WebP decode, then decoded WebP bytes did not equal native PNG RGBA bytes. No frame index, decoded length, actual pixel values or channel difference category was recorded. No specific hidden RGB loss, visible RGB change, alpha change or length mismatch can be inferred. No accepted archive, download or independent WebP output oracle was reached.

The original product, fixtures, prior witnesses, guards and strict every-byte acceptance are retained. No actual browser/MCP/host/full/range acceptance or full QA is established. No same-wake retry, threshold relaxation or product adoption.
