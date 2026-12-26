# Independent typed audio-only two-source witness (prospective)

This source-only candidate reuses the exact successful Linux ARM64 OCI guard
of 650d53c (run 51913987581); only branch/entrypoint/staged source pins differ.
No new software installation, package version, container policy, file scope,
resource cap, network/exec/fork policy, or uploaded artifact. The official
pyaaf2 1.7.1 wheel is verified byte-for-byte with its prior pin and RECORD,
then only 32 source files and associated dist-info are staged. The identical
Linux isolation module must prove Landlock, seccomp, network syscall, process,
execution and outside file denial before SDK import. The guard is unchanged.

The candidate exercises reviewed product a452d0553c34233a58fdf37d5b1bab34024e1180.
It authors a real typed synthetic AAF via the public SDK, independently of
product writer, with two ImportDescriptor offline SourceMob→MasterMob chains
(one each, no essence), distinct full extents 86400 and 53760 samples at
48000Hz, reverse authoring order vs first timeline use, four cuts with gaps,
25fps timecode and NDF origin513. An independent oracle checks exact typed
slot relationships, component lengths, source handles, Mob identities,
metadata and timecode. Product inspection must return the exact canonical
first-use source keys and no hidden reference binding. The witness constructs
explicit synthetic registry metadata (not actual registered media), calls the
product `ready` planner against this injected validator, edits the three
specified cuts and writes via real product writer. It reopens through the SDK
and product inspector, repeats the independent oracle and re-plans the
reopened canonical metadata. Nineteen independently typed mutations must be
refused: authored slot state on composition sound/timecode and second master/
source, second source extent/slot violations, nonzero master link start.
Wrong SourceMobSlotID is read back by direct typed property, not dereferencing
an invalid slot. No original bytes may change. Only closed aggregate JSON and
bounded logs; neither AAF is uploaded or persisted beyond the disposable VM.

The `ImportDescriptor` graph does not store PCM sample encoding; the injected
registry facts model a pair of mono PCM16 originals but do not prove WAV
registration, physical PCM sample content or media relink. This is not native
macOS, app HTTP/UI, MCP, Avid/Adobe host exchange, or QA completion; XCH12
remains partial. No actual proof has run at creation time. A separate actual
Mac witness would be needed for registered original WAVs/relink, independent
source media, and native save/reopen; actual host exchange requires the host.

## Actual isolated typed result

GitHub Actions run 51920921434, job 160527710014, exact proof commit
`8c7bcfd92961d1ff6b97726713c90a8e5dcdb01e`, succeeded. The closed result
reported two audio sources, four audio cuts, NDF origin 513, sample extents
86400 and 53760, independent authored audio-only two-source graph, exact
native planning with the synthetic metadata registry and exact typed edited
re-export/reparse. All nineteen typed unsupported cases were refused.
Landlock, seccomp, execution, fork, network and outside read/write denial
controls passed. This proves the bounded metadata interchange only; real
source media registration and relink, server validation, native Mac worker,
HTTP, MCP and Adobe/Avid host exchange were not verified. XCH12 remains
partial and QA has not completed.
