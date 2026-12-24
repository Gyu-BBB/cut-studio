# Private static ARM64 relocation (QA04 partial)

This is a local-only engineering candidate for a future independent offline
runtime. It is not a distribution package, general installer, permission to
redistribute installed libraries or a legal/provenance certification. Do not
add any locally copied binary or plan containing local paths to Git/GitHub.
No system path is changed, no downloaded code is installed, no copied runtime
binary is executed by this tool. Ad hoc code signing is not a publisher
signature or notarization.

## Current trusted-machine input and exact first scope

The existing `/opt/homebrew/bin/ffmpeg` and `ffprobe` resolve into
`/opt/homebrew/Cellar/ffmpeg/7.1.1_2/bin/`; direct external library references
include `/opt/homebrew/Cellar/ffmpeg/7.1.1_2/lib/libavcodec.61.dylib` and
`/opt/homebrew/opt/harfbuzz/lib/libharfbuzz.0.dylib`. HarfBuzz, libarchive and
SDL2 were inspected read-only and have further absolute Homebrew load paths.
The installed FFmpeg was previously determined to have GPL/version3 enabled;
its copies are restricted to private local QA, never a public release.
Upstream source, build settings, dependency notices and licensing analysis
are still needed separately (see `qa/OFFLINE-RUNTIME-ACQUISITION.md`).

The installed CPython 3.13.3 entry links an absolute framework at
`/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13/Python`.
That framework includes absolute `/opt/homebrew/lib` rpath, and the actual
stdlib is in the framework version's `lib/python3.13`, including `lib-dynload`
extensions. Flattening a Mach-O graph alone does **not** preserve Python home,
stdlib, imports, framework structure, site packages, data resources or
runtime dynamic module lookup. The `python` role in this tool checks only its
static loader graph; it must not be presented as a runnable Python runtime.
FFmpeg can also dynamically load data/plugins or consult configuration/fonts;
none of that is established by static relocation.

## Local plan before copying

When the Mac is quiet, in a private temporary folder with a restrictive umask:

```
umask 077
stage=$(mktemp -d /private/tmp/cut-runtime-local.XXXXXXXX)
python3 -B offline_private_relocator.py plan \
  --root /opt/homebrew/Cellar \
  --entry ffmpeg=/opt/homebrew/bin/ffmpeg \
  --entry ffprobe=/opt/homebrew/bin/ffprobe > "$stage/plan.json"
```

Inspect the JSON before continuing; no file is copied by `plan`. It resolves
only absolute Mach-O load names, never arbitrary directory contents, pins the
canonical source bytes and exact dependency aliases, verifies each source is
regular owned by root/current user and not group/world writable, accepts only
ARM64-only slices, and limits the graph to 512 images / 512 MiB. Existing
`/opt/homebrew/opt` symlinks are accepted only when the resolved real target is
inside the explicitly selected canonical trusted root. OS library/framework
absolute paths under `/usr/lib` or `/System/Library` remain system dependencies.
Non-system absolute loads outside the approved roots, contextual `@rpath` or
`@loader_path` load dependencies, unknown loader commands, missing images or
budget violations fail before a destination is created. No complete installed
Homebrew graph was inspected or hashed during the concurrent full test suite.
This strict plan may reveal a blocker in the actual graph, rather than guess
how dyld resolves an ambiguous contextual dependency.

Only after reviewing successful plan JSON, and only for the local-only proof:

```
pin=$(shasum -a 256 "$stage/plan.json" | cut -d' ' -f1)
python3 -B offline_private_relocator.py relocate "$stage/plan.json" "$pin" \
  "$stage/private-runtime" --approve-private-local-relocation
```

The implementation re-discovers the entire source graph against those
explicit pins, makes an exclusively new 0700 destination, copies with
exclusive regular files and rechecked hashes, then changes **only copies**
using `install_name_tool`. Non-system dependencies use unique short names
`lib/d0001.dylib` etc. and exact relative `@loader_path` references; dylib IDs
are local relative names. Old rpaths are removed only because this narrow
static lane accepts no contextual load dependency. This does not certify
future `dlopen`. If install-name growth exceeds available header space or
any tool fails, the private destination is removed; the plan and trusted
originals remain untouched, no alternate binary is selected.

The copied images are individually ad-hoc signed, checked with `codesign
--verify --strict`, re-inspected for identical expected load command types,
IDs and exact path rewrites, then every edge is confirmed inside the copied
closure or explicit system location. File inventory, copied hashes and the
entire original graph are rechecked. `RELOCATION.json` records output hashes,
source hashes, canonical plan digest and `publishingPermitted:false`. It
cannot be supplied to `offline_local_assembler` as a licensed runtime manifest;
that separate workflow requires real source/license/build artifacts and a
qualified runtime layout. Do not use it as a clean-Mac completion claim.

## Verification and next step

`python3 -B -m unittest qa.test_offline_private_relocator -v`: four mock
fixture tests pass. They ensure exact graph pinning, explicit private approval,
no replacement of an existing destination, no write tool targets originals,
absolute alias resolution inside a trusted root, pin mismatch and contextual/
external edges rejected, failed header rewrite cleanup. They do not execute
real `install_name_tool` or `codesign`.

A future small authored-only actual Mac proof is prepared but not run during
full QA: `CUT_STUDIO_QA_OFFLINE_RELOCATION_NATIVE=1 python3 -B
qa/check_offline_private_relocator_native.py`. It compiles two tiny app-owned
ARM64 C images with a deliberate absolute dylib load and rpath, copies and
rewrites, verifies code signatures and static paths after a directory move,
compares original hashes, and never executes either copied image.

After that succeeds, perform the installed FFmpeg pair plan and bounded
private copy when resources are quiet. If static closure passes, independently
prepare Python home/stdlib and explicit dynamic imports, then use a private
relocated runtime root and a guard that denies legacy Homebrew paths to prove
actual execution, application import/edit/export and exact output. None of
these independent-runtime phases or redistribution rights are presently
certified. QA04 remains partial.
