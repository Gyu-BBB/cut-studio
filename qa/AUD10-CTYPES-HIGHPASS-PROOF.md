# Held compiler-free fixed Apple HighPass ARM64 proof

This separate branch is based on released 0.191.0. Only one push trigger for
`feature/aud10-ctypes-proof-199` in the existing public repository, standard
GitHub macos-26 (no paid larger runner), ten-minute limit, read-only contents,
no secrets, no persisted checkout credentials, no dependencies fetched beyond
checkout, no binary artifacts/registration. The earlier exact local and
hosted compiler lane failed with SIGABRT; this proof never invokes a compiler
or linker. It uses the existing hosted tool cache's exact CPython 3.13.17 ARM64.
No execution or push is authorized by this source-only candidate.

The sole native component identity is Apple HighPass `aufx/hpas/appl`, one
matching system manifest record (name/version exact), one exact registry
match using AudioComponentCount then a single AudioComponentFindNext with
SandboxSafe mask, AudioComponentGetDescription/GetVersion/CopyName checked,
instance factory reference matched, no wildcard enumeration, no arbitrary
component path/class/state, no network/audio devices. Triple/name/version
matching is not cryptographic component binary provenance; disposable hosted
environment with no arbitrary third-party plug-in paths and strict worker
policy is required. Apple documents sandbox-safe matching in [TN2247](https://developer.apple.com/library/archive/technotes/tn2247/_index.html),
[AudioComponentCount](https://developer.apple.com/documentation/audiotoolbox/audiocomponentcount%28_%3A%29),
[AudioComponentInstanceNew](https://developer.apple.com/documentation/audiotoolbox/audiocomponentinstancenew%28_%3A_%3A%29),
[AudioUnitSetProperty](https://developer.apple.com/documentation/audiotoolbox/audiounitsetproperty%28_%3A_%3A_%3A_%3A_%3A%29),
[InPlaceProcessing](https://developer.apple.com/documentation/AudioToolbox/AUAudioUnit/canProcessInPlace)
and [Core Audio Essentials](https://developer.apple.com/library/archive/documentation/MusicAudio/Conceptual/CoreAudioOverview/CoreAudioEssentials/CoreAudioEssentials.html).
Installed Apple SDK AUComponent.h, AudioComponent.h, AudioUnitProperties.h,
AudioUnitParameters.h and CoreAudioBaseTypes.h define the fixed selectors,
HiPass parameter IDs, ASBD, AudioBufferList, SMPTETime and AudioTimeStamp
layouts. ctypes ABI sizes are checked, no callback, no C code compilation.

The child receives only fixed staged byte-pinned worker, exact recipe and
24,000-frame synthetic stereo PCM pipe (48 kHz, noninterleaved Float32 AU
bus formats confirmed, maximum slice 512). Refuse unsupported topology,
selector, in-place processing, property status, sample range or output
buffer identity. The parent verifies independent frequency response on
both channels, repeat output in a fresh process with own serialized recipe,
nonzero rejection after output and invalid-contract rejection. It never
loads arbitrary CF ClassInfo or vendor presets; Apple [TN2157](https://developer.apple.com/library/archive/technotes/tn2157/_index.html)
describes opaque state, which is deliberately NOT part of this proof.

Separate deny-default/no-network policy allows one exact CPython executable,
exact libpython, standard library directory of that sole 3.13.17 runtime,
Apple system roots and fixed staged script only; no process forks, no file
writes, no broad home/repository reads, two exact Apple Audio registrar IPC
services as in existing worker policy, no arbitrary output execution.
Executable and four native library declarations/observed hashes are checked
on the hosted machine before/after (not independently pinned pre-certified
runtime bytes or a complete OS dyld closure); fail closed if shape differs.
No fallback on sandbox bootstrap or native failure. Pipes stream bounded
output and fixed timeout/owned process cleanup, no stdout of private input.
The strict native worker policy and production registration remain untouched.

If actual success, it proves only one fixed native Apple HighPass capability,
synthetic PCM and own recipe replay in a disposable runner. It does not prove
VST3, generic AU state/vendor hosting, editor timeline/save, local Mac binary
registration, generic AUD-10 completion, or every system dependency.

## Ownership review correction

The direct child is a new session leader (`setsid` through subprocess). Before
accepting bytes, the parent proves PID/UID/start, direct parent, PGID/SID, and
observes group/descendants. `waitid(WNOWAIT)` retains the leader across all
checks. Any observed child/escape is refused; cleanup only signals a proven
owned group or exact resampled escaped identity. An unconfirmed group is never
signaled, only the still-owned direct unreaped child may be terminated. Final
check precedes reaping, post-reap verification refuses surviving identities.
No status/acceptance if cleanup unverified. Pure mocked tests cover retained
leader order, unexpected descendants, PID reuse, unconfirmed direct-only
signal. Native ABI, explicit policy, runtime path and recipe unchanged.

## Runtime layout refusal diagnostic (no widened scope)

Exact hosted run 51907327471 failed before worker at the three-predicate
cache/prefix/canonical root check. GitHub [official cache docs](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)
state the macOS cache root; `RUNTIME.parents[2]` equals that expected
root. The [official Python builds README](https://github.com/actions/python-versions/blob/main/README.md)
explains Python >=3.11 uses Python.org universal2 macOS binaries, and
[CPython installer source](https://github.com/python/cpython/blob/main/Mac/BuildScript/build-installer.py)
describes its framework installation. That gives a plausible distinct
`sys.prefix` layout, but no confirmed exact runner path. The three gates
are unchanged; if any fails, only each closed status enum is printed,
never raw paths or environment values. An official framework shape or
other within-cache prefix is classified, not accepted. No native worker
starts when any predicate differs. No fallback or policy change.

## Exact Python.org framework correction

The closed hosted run 51907711159 confirmed the cache root and canonical
version directory exactly, and `pythonPrefix=officialFrameworkShape` (an
exact equality to `/Library/Frameworks/Python.framework/Versions/3.13`).
This is now independently supported by the official
[actions/python-versions macos installer](https://github.com/actions/python-versions/blob/main/installers/macos-pkg-setup-template.sh),
which makes the cache bin/lib symlinks point to that versioned framework.
Require those literal symlinks and all interpreter prefixes, strict exact
framework path, root-owned non-group/world-writable ancestors and runtime
files. [CPython pythonw.c](https://github.com/python/cpython/blob/main/Mac/Tools/pythonw.c)
documents the binary inside `Resources/Python.app/Contents/MacOS/Python`.
Invoke that exact real executable, not the shim that can spawn it: the worker
policy still allows ONE executable, no fork, no file writes or network. The
sole added runtime reads are the fixed framework `Python` dylib and exact
version `lib/python3.13` standard library; no arbitrary /Library, framework
root or user-home read. Pin observed bytes and validate root paths/ownership
and native ARM64 otool load declarations before/after; unknown dependency or
layout refuses. No fallback or worker/recipe/ABI/native policy privilege
expansion. The previous traditional-layout guess is replaced, not supported
in parallel. Actual future one-shot proof requires independent review.
