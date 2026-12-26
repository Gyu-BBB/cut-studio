# XCH-12: actual fixed Linux typed AAF proof (bounded evidence)

## Recorded execution

* GitHub Actions run [51912529560](https://github.com/Gyu-BBB/cut-studio/actions/runs/51912529560), [job 160500917074](https://github.com/Gyu-BBB/cut-studio/actions/runs/51912529560/job/160500917074): success.
* Executed commit `eff28f48243341654b6cac2c73ce9c64546568e3` on the disposable `feature/aaf-typed-linux-proof-199` branch, based on v0.191 source `dfd977b4bfefad94fe4e7270755e9c8af6174179`. Product AAF module digests are explicitly frozen in the witness and stage scripts.
* Verified exact Docker Official Image platform digest for CPython 3.13.17, Linux ARM64 and exact PyPI pyaaf2 1.7.1 wheel SHA256. Static member/RECORD verification preceded package import. No package installation, private user input, production worker change or local Mac SDK execution in this run.
* Actual reported schema: `cut-studio.aaf-linux-typed-proof.v1`. Exact result flags: `independentAuthoredAudioOnly=true`, `typedReexportExact=true`, `typedRefusals=16`.
* Actual guard flags all true: `landlock`, `seccomp`, `networkSyscallsDenied`, `executeDenied`, `forkDenied`, `outsideReadWriteDenied`. The kernel negative controls and scratch positive control happened before SDK import. These are runtime observations for this fixed disposable container, not independent security certification or a proof of every attack path.
* Explicit false flags: `hostVerified`, `httpVerified`, `nativeMacWorkerVerified`, `mcpVerified`, `qaCompleted`.

## What was proved

The actual pinned pyaaf2 SDK authored a metadata-only mono offline AAF with 25 fps composition, 48 kHz source/edit rate, nonzero 375-frame NDF origin and two exact cut spans. The typed graph included explicit source/master link slots and fillers; no media or essence was embedded. An independently authored typed oracle and the exact Cut Studio inspector agreed. The exact product writer then exported a modified second cut, which was read again through both the independent typed oracle and the product inspector. For each of record/master/source/timecode, the test separately serialized and reopened four authored optional slot properties (PhysicalTrackNumber, MarkIn, MarkOut, UserPos): 16 actual typed cases were refused by the product inspector. The fixed fixture files were destroyed after use.

This is genuine typed serialization/inspection and refusal evidence, not a mock graph. It is limited to one authored synthetic audio-only metadata profile. It does not verify source-media import, relinking, timeline UI, export media, arbitrary AAF structures/SDK versions, Adobe/Avid interoperability, actual host roundtrip, HTTP, Mac worker, or MCP.

## Workbook recommendation

XCH-12 is the existing offline AAF cuts/interchange row. Add this run, exact commit and bounded typed evidence to its validation/evidence notes (including the explicit negative/unsupported flags). Retain the existing partial status and MCP status. No unrelated row should be promoted, no full acceptance or new product release may be inferred solely from this verification. This run also does not replace the previously held local native worker lane.

First two disposable runs halted before worker execution: 51911572197 (exact empty package initializers rejected by old positive-size condition) and 51911829954 (Docker single-log-file compression conflict). These were deterministic staging/adapter corrections; the final successful run uses the unchanged strict worker guards. No further actual run was performed for this evidence-only documentation.
