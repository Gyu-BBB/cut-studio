# QA-04 declared target macOS version floor (data only)

The existing ARM64 runtime manifest checks static Mach-O dependency paths and
architecture, but intentionally has no OS deployment-version test. A runtime
containing a dylib built for a newer macOS may be unsuitable even when its
entrypoints have older deployment targets. The new pure contract computes the
maximum *declared* minimum OS across every Mach-O member, not just entrypoints.

`qa.offline_macos_deployment_floor.review` consumes only supplied manifest bytes,
independently approved manifest SHA-256, observation bytes, independently
approved observation SHA-256, and a declared destination version. The report
must contain exactly every manifest Mach-O member (including extension modules
and dependent libraries), its matching artifact SHA, and the observed
ARM64-only load-command listing. The finite parser requires a unique macOS
`LC_BUILD_VERSION` or legacy `LC_VERSION_MIN_MACOSX`, rejects missing, duplicate
or non-macOS declarations, and compares integer component tuples. No input
path, shell command, native process or runtime library is loaded by the
contract. Mismatched pins, missing/extra observations, duplicate JSON fields,
malformed target/destination versions and architecture mismatch refuse.

Pure synthetic tests:

    PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest qa.test_offline_macos_deployment_floor

## Future bounded static proof (held, no command authorized)

Only after independently approved fixed private runtime/manifest paths,
existing byte/static closure evidence and exact artifact pins, design a
one-purpose static collector restricted to the previously authorized manifest
Mach-O inventory. Verify source-byte identity and regular-file/owner/path
metadata immediately before and after each observation. Use only the existing
trusted Apple static inspector `otool -arch arm64 -l EXACT_MEMBER` and already
authorized architecture/manifest check; cap stdout and stderr, require
successful status/empty diagnostic, reject external paths and abort if the
strict existing resource/ownership boundary cannot support the exact command.
Do not launch the runtime, Python carried by the bundle, SDK or any other
program from the input. No broadening, downloads, administrator permission,
dynamic library load or fallback command.

Keep raw observations in a new private approved report with exact artifact SHA
binding and independent operator-pinned report SHA, then run this pure
contract against those exact supplied bytes and the separately declared
target version. No raw paths, full observations or binaries need be published.
Actual approved input observation acquisition and target host measurement are
not yet done.

A satisfied declared version floor is necessary, not sufficient: declarations
can be false, dependencies may require newer OS APIs, dynamic loading and
copied library/SDK behavior are separate, and the destination may not have the
declared OS/version/architecture. This data-only contract does not establish
actual artifact bytes, static closure, runtime execution, destination host,
clean Mac installation, or redistribution rights. All those flags remain
false. This projection requires a separately validated manifest and intentionally
does not revalidate component declarations, system roots or additional entry
scope. Relevant load-command field occurrences are counted before exact value
extraction, so malformed duplicates cannot hide a competing declaration. Existing editor source archive and install/assembly receipt formats,
runtime guards and product execution are unchanged; QA-04 remains partial.

## Separate fixed synthetic data witness (not executed here)

`qa/guarded_macos_deployment_floor_data.py` uses the exact pinned pure QA
source, trusted CPython3.13.3 `-I -S -B`, exact isolated worktree and
environment, no file writes, socket, subprocess, ctypes or runtime import.
The only post-startup source read is one descriptor- and SHA-pinned QA module.
The Python audit assertion refuses subsequent opens and process/network/
filesystem operations; this is not syscall-level OS containment.
All fixture inputs are authored in memory. Independent literal oracle requires
four ARM64 artifact observations, maximum 13.3.1 from a dylib rather than the
entrypoints, five destination boundaries, valid legacy/modern formats, sixteen
malformed declaration refusals and seven pin/inventory binding refusals.
The actual binary observation collector remains held.

Future fresh separately approved invocation (source-only candidate; do not
run before independent exact clean commit/worktree/source/interpreter/resource
preflight):

    cd /private/tmp/cut-hidden-ffmpeg-integrated-195
    env -i PATH=/usr/bin:/bin LC_ALL=C LANG=C CUT_STUDIO_QA_MACOS_FLOOR_DATA=1 /opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13/bin/python3.13 -I -S -B qa/guarded_macos_deployment_floor_data.py --approve-fixed-macos-floor-data

The normal pure tests exercise the fixed in-memory fixture/oracle directly,
not this startup boundary or actual witness main. An eventual pass proves
synthetic data semantics only; actual observed binaries and host remain
unverified. No SDK installation or execution permitted by this proof.
