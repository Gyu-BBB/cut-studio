# MED11 AAC-LC extension: guarded pure witness

Status: PASS for the fixed pure helper suite only, 2026-12-29 04:00 KST.
Product candidate b82622b30a1ae108d069aaea96e19b37b19df2d6.
Held witness 9537602d029136758cbb7324c8371ba2fbda86f7;
wrapper SHA-256 58c2f0a151744c8248a2055f8156ebe0759a7f19e76109e196b9475b39efa3d5.
Execution receipt chunk 28d107, EXIT 0, childExit 0, namedTestsPassed 8,
namedChecksPassed true, stageSequenceValid true, lastCompletedStage invariant,
guardEvidence null, stderrIndicators empty. Owned group gone, owned temporary
marker absent, owned temporary directory removed.

The eight exact tests cover:
- request normalization for 24/25/30/50/60 fps and invalid request refusals;
- PCM WAV header and payload; exact contiguous PCM packet clock;
- one-use approval, digest and expiry refusals; recovery refusal before path;
- AAC-LC MOV 48 kHz mono/stereo stream metadata, unsupported profile/rate/origin/
  channel/time-base/side-data refusal and preserved PCM stream recognition;
- leading -1024 PTS/1024 Skip Samples, contiguous packet clock, declared
  96000 samples and padded extent 96256, malformed and oversized refusal;
- exact declared and padded decoded prefixes, malformed-length refusals.

No actual FFmpeg, runtime, editor, user media, native save/reopen, rendering,
browser, MCP, or full regression was exercised. This is metadata/byte arithmetic
and refusal logic, not an actual AAC decode or extraction/output verification.
Real AAC packet and decoded frame clock, WAV bytes against independently decoded
AAC reference, native registration/save/reopen and cleanup remain to be proven.
The actual PCM witness is separate; this extension does not establish AAC
original-source lossless recovery or full Kdenlive MED11 acceptance.
No completion/status/count promotion. Product stays local pending guarded native
AAC proof; developer and canonical branches receive evidence only, not runtime
integration. Stable public release is unchanged.
