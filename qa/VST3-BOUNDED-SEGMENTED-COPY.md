# AUD-10 limited app-owned selectable VST3 gain-copy extension

Source-only candidate based on exact v0.191.0 source
dfd977b4bfefad94fe4e7270755e9c8af6174179. Existing optional
selectable fixed host accepted exactly 24,000 frames (0.5 s). The
new app and explicitly approved MCP copy operation accepts registered
48 kHz stereo PCM16 WAV from 1 through 192,000 frames (up to four
seconds), all four existing gain selections. It creates a new PCM24
asset without changing the timeline or original. No arbitrary plugin
path, installer, generic scan, instrument, realtime host, native ABI,
vendor state or Apple EQ/HPF/compressor modification.

## Reason for narrowly permitted segmentation

The already authored and previously certified exact fixed worker
`qa/vst3-parameter-copy-proof/host.c` supplies the known discrete
parameter ID at sample zero of each fresh processor invocation, and
requires exact saved state. The fixed plugin
`qa/vst3-parameter-proof/gain.c` applies a per-sample fixed dyadic
multiplier; its only retained DSP state is the gain ordinal, and its
latency and tail callbacks are zero. The exact original host/plugin
binary SHA256, header/notice, opt-in, strict Seatbelt profile and
worker code are unchanged. There is no new ABI call or executable.

Steinberg's primary interface and developer documentation distinguish
offline process setup, parameter queues and latency/tail behavior.
General VST effects can have delay lines, reverberation, lookahead,
automation state or other temporal dependencies. Thus this
segmentation must not be used for generic plugins:
- https://steinbergmedia.github.io/vst3_doc/vstinterfaces/classSteinberg_1_1Vst_1_1IAudioProcessor.html
- https://steinbergmedia.github.io/vst3_dev_portal/pages/FAQ/Processing.html
- https://steinbergmedia.github.io/vst3_dev_portal/pages/Technical%2BDocumentation/API%2BDocumentation/Index.html
- https://steinbergmedia.github.io/vst3_dev_portal/pages/Technical%2BDocumentation/Parameters%2BAutomation/Index.html

At most eight independent fixed 24,000-frame worker invocations.
The last input is zero-padded only for the exact pinned worker, every
returned float sample (including padding) independently checked
against original signed PCM integer times the selected dyadic gain,
and only verified real frames converted to PCM24. No software
fallback substituted for actual worker output. Whole input/output PCM
SHA256 and state are recorded. The existing exact 24,000-frame v1
recipe remains unchanged; the new segmented v2 recipe explicitly
records original frame count, workerFrames, workerCalls and paddedFrames.
An exact prior replay must match source, selected step, state,
worker identities, frame count, previous PCM hash and independently
verified new output hash; forged self-consistent prior bytes refuse.

Input read caps are exact frame-derived PCM bytes plus 64 KiB of
container overhead; absolute WAV cap 1,217,536 bytes. Only one
nonblocking effect operation under the existing fixed lock, at most
eight worker processes sequentially, existing per-worker 3-second
execution timeout. The controller has a 32-second monotonic processing
deadline, checks remaining four seconds before each bounded worker
and checks after each result, including final write/readback; no
retry. This is a fail-closed deadline between bounded steps, not a
promise to interrupt a stalled filesystem syscall. The API and MCP
transaction have a further 70-second publication deadline including
the existing 30-second FFprobe registration bound; private generated
WAV registration disallows preview derivatives. No destination until
all blocks verify, exclusive owned output, readback and cleanup of
only its own inode on failure. Existing whole-file approval and
private MCP source/previous witnesses remain; the app additionally
rechecks registered source/prior identities and PCM before publishing
either asset file. Exact native frame count, duration, materialized
PCM digest and asset identity are checked before publication. Existing
project migration/dependency restrictions remain.

## Pure acceptance only

Mock worker tests independently compute expected PCM24 from signed
PCM16 integers (including extrema, negative, zero, positive). Exact
length cases 1, 23,999, 24,000, 24,001, 48,000 and 192,000 include one
and eight calls, and verify last padding and exact trim. Refuse
altered padded sample, failure on later block, source stat change,
deadline, unsupported frame count/type, destination overwrite and
forged previous output. Exact v1 receipt equality and v2 prior replay
byte equality. Approved MCP pure publisher tests a 24,001-frame
whole-source hash, two calls, exact two-stage replay, one-use approval,
unchanged source/project and old failure/refusal tests. Static API,
UI Korean/English, typed MCP new numeric frame limit and unchanged
legacy fixed 24,000-frame tool checks. Pure scoped tests 14/14 passing.
No actual app HTTP/browser, worker, SDK/MCP wire, native PCM render or
platform compatibility acceptance occurred.

## Clean disposable actual proof plan, not executed

Earlier native compiler/strict bootstrap proof attempts remain
blocked and should not be repeated or relaxed. This extension needs no
new compiled worker. A real proof may proceed on a clean isolated
ARM64 Mac runner only when the exact four **already certified**
artifacts and exact license notice can be lawfully supplied through
an authorized private source and all existing pinned worker identity,
signature/closed-runtime and strict sandbox requirements are met.
Do not upload private binary or SDK files to a public GitHub repository,
fetch unverified binaries, re-pin a failed build or relax the strict
worker policy merely to make CI pass. If the exact authorized bundle
is unavailable, actual native acceptance stays held; a clean hosted
pure mock job is not a substitute. An independently reviewed build/
certification route would be a separate prerequisite, not this
feature's change.

In a fresh disposable runner with the approved exact bundle: stage
only fixed public source, exact artifact bytes/notice and independently
generated synthetic PCM; network denied during native execution
(including loopback except a separately reviewed app HTTP fixture),
no real user projects or host plugin paths, exact owned temporary
directories/cleanup, existing native worker command unchanged.
Test 24,001 and 192,000 frames under a fresh resource guard, all
returned samples independently compared to signed-integer PCM
oracle, exact frame/duration and v2 receipt, replay identical,
24,000 legacy v1 unchanged, bad output in a later segment refuses
before registration (use a separately reviewed existing disposable
worker fault branch, no binary or pin mutation). Actual HTTP,
MCP stdio and browser each require their own scope and evidence;
generic VST3/AU host remains incomplete even if this narrow proof
passes.

No install, download, native execution or push performed in this
source-only candidate.

## Scoped publication correction (source-only)

Independent review held the initial candidate because the stage WAV
was closed/reopened, a failure could unlink a replacement, the app
hardlinked stage WAV/metadata paths into the registry, and the
generic MCP pending-link publisher has a similar name-race window.
This correction is limited to the selectable app-owned VST copy
(v1 24,000-frame receipt unchanged; v2 segmentation unchanged).
The old fixed gain route, generic MCP publisher, Apple effects,
native worker, ABI, binaries, runtime policy and numeric bounds
are not changed.

- The generated private-stage WAV and final registry files use
  exclusive O_RDWR|O_CREAT|O_EXCL|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC
  at mode 0600, descriptor-relative to a checked owner directory.
  Write and fsync on the same continuously held FD, verify full
  device/inode/UID/GID/mode/link/size/time identity, exact bytes by
  pread and current name identity. No reopen for generated
  write verification, no unlink/replacement recovery.
- The registered stage WAV is captured as stable immutable bytes,
  independently checked against canonical PCM24 WAV and recipe PCM
  hash; captured sidecar must equal the actual private-registration
  return shape (only filename omitted) and contain no preview/proxy
  or prior VST provenance. Metadata with exact new recipe constructed
  in memory. No stage filename is linked into the registry.
- Dedicated VST publisher creates final WAV directly and checks the
  source/prior, directory and held WAV again before creating metadata
  last. Both final FDs remain open through post-marker source/prior,
  directory and exact byte/name verification. Native captures exact
  full source and registered sidecar hashes plus stat witnesses;
  MCP pins private root/media/projects identities and re-reads exact
  approved source/prior and sidecar bytes/stat witnesses before and
  after both creations. The private MCP staged input itself is
  bound to approved whole-file and PCM hashes, not merely its path.
- Pre-first-creation collision/refusal leaves existing files intact.
  The MCP one-use approval is consumed immediately on first final
  creation (even if output write, metadata creation, witness or
  cleanup then fails). An observed post-create failure yields fixed
  FIXED_VST3_PARAMETER_PUBLICATION_UNCERTAIN (native HTTP409 with
  exact new asset ID); no blind cleanup, no auto-retry, no success
  receipt. A detected uncertain private stage is retained with its
  own fixed status and same approval consumed; ordinary already
  owned stage cleanup only when no such uncertainty was detected.
- New segmented app calls require a 32-hex operationId generated on
  explicit user approval. A bounded process-local reservation/used
  ledger prevents simultaneous or repeated use of that operation
  ID, including uncertainty. Legacy exact 24k requests without ID
  remain an explicitly separate per-request approval contract;
  current UI supplies an ID in both cases. This is not durable
  idempotency across app restart, and no new authorization is implied
  by an operation ID. Any later attempt needs a fresh explicit
  approval after the uncertain result is reviewed.
- Since two files cannot be made atomically visible with these POSIX
  primitives, metadata-last does not hide a partially written WAV
  or JSON from a same-UID observer, and another same-UID process
  could replace names after any verification. No claim of atomic
  invisible pair, adversarial same-UID protection, or automatic
  recovery. No direct link/unlink/rename of a final name in this
  publisher; detected uncertainty leaves owner-private artifacts
  (or observed replacements) for a separate reviewed recovery.

Pure tests cover normal marker ordering, initial symlink collision,
late marker collision, WAV/metadata replacement, partial write,
stage replacement/retention, concurrent/replayed operation IDs,
MCP final marker collision and post-create source mutation with
one-shot refusal on repeated approval, exact preserved source/
existing collision bytes, legacy/v2 positive/negative frame and
receipt tests. 24/24 scoped pure tests passed. No actual native,
HTTP/browser/MCP wire, worker, installation or push.
