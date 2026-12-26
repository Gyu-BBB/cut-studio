# Prospective real WAV + actual AAF relink function proof

This isolated source-only candidate extends the successful typed two-source
proof 8c7bcfd (run 51920921434/job 160527710014), using byte-identical isolation,
OCI and official pyaaf2 wheel policy; the static contracts reconstruct the
prior successful stage/workflow byte-for-byte except the named staged source
pins, branch, entrypoint and workspace names. No artifacts are uploaded.

The witness authors deterministic nonmusical mono PCM16 WAVs of 86400 and
53760 samples in owned scratch. Both physical files are checked with strict
canonical RIFF structure and Python's independent wave decoder. The product's
PCM and native WAV clock eligibility predicates consume the measured header
and sample metadata. It uses the actual product AAF `relink` function with
explicit source IDs and mapping, a narrow injected registry validator and
an exact same-process SDK parser adapter bound to the active AAF bytes;
the normal subprocess parser cannot execute under the unchanged guard. This
is not the fixture's previous metadata-only plan: actual source WAV bytes
must remain immutable and the actual relink function must return the correct
source assignments, frame offsets, duration, sample extents and clock.
The edited product plan is written as real AAF, inspected and reopened and
relinked with identical source mappings. A witness-only PCM slicer reads the
actual WAV samples using the native relink cut plan; an independent formula
constructs expected samples including all gaps. Original and edited sample
continuity must be exact, with different checksums and equal timeline length.
Wrong swapped, duplicate, missing, incorrect and unused source mappings,
stale revision and an overrun of the shorter source are refused (exact reason).
No AAF or WAV leaves owned scratch; cleanup must verify it is empty.

The registry records and native validation are witness-injected; this proof
is not actual FFprobe registration, native server.validate, subprocess worker,
app audio render, live HTTP/UI, MCP, native macOS, or Adobe/Avid host exchange.
PCM sample continuity is independently checked by witness code, not by the
application render engine. XCH12 remains partial; QA completion is not claimed.
No actual run has been performed at candidate creation.

## Actual isolated typed/WAV relink result

GitHub Actions run 51921473217, job 160529469384, exact proof commit
`7116e1f3cac92d638b88ea25988a54cbbac61b10`, succeeded. Its closed result
confirmed real physical fixture WAV verification, actual product relink
function using the fixed injected parser/registry, exact typed edited
re-export, unchanged source bytes, and exact independent witness PCM
continuity: 49920 samples per original/edited timeline, four cuts, source
extents 86400 and 53760. Six source-map/revision refusals and the second
source overrun refusal passed. All unchanged Landlock/seccomp, execution,
fork, network and outside read/write isolation controls passed.
The result does not verify native registration/FFprobe or `server.validate`,
subprocess AAF worker, application PCM render, native macOS worker,
Adobe/Avid host, HTTP or MCP; QA completion remains false and XCH12 partial.
