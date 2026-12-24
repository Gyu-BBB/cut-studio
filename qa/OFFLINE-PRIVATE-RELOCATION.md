# Private static ARM64 relocation (QA04 partial)

This is a local-only engineering candidate for a future independent offline
runtime. It is not a distribution package, general installer, permission to
redistribute installed libraries or a legal/provenance certification. Do not
add any locally copied binary or plan containing local paths to Git/GitHub.
No system path is changed, no downloaded code is installed, no copied runtime
binary is executed by this tool. Ad hoc code signing is not a publisher
signature or notarization.

## Current trusted-machine input and exact first scope

The previously inspected installed package-manager FFmpeg 7.1.1 pair has
external absolute loader references and package-level aliases; HarfBuzz,
libarchive and SDL2 have further absolute dependencies. The local build was
previously determined to have GPL/version3 enabled. Any actual copies stay
private local QA only, never a public release. Upstream source, build
settings, dependency notices and licensing analysis are still needed
separately (see `qa/OFFLINE-RUNTIME-ACQUISITION.md`).

The installed CPython 3.13.3 entry links an absolute framework library; its
framework has an absolute package-manager library rpath and the stdlib is in
its version-specific `lib/python3.13`, including `lib-dynload` extensions.
Flattening a Mach-O graph alone does **not** preserve Python home, stdlib,
imports, framework structure, site packages, data resources or runtime
dynamic module lookup. The `python` role in this tool checks only its static
loader graph; it must not be presented as a runnable Python runtime.
FFmpeg can also dynamically load data/plugins or consult configuration/fonts;
none of that is established by static relocation.

## Local plan before copying

When the Mac is quiet, in a private temporary folder with a restrictive umask:

```
umask 077
stage=$(mktemp -d /private/tmp/cut-runtime-local.XXXXXXXX)
python3 -B offline_private_relocator.py plan \
  --root /absolute/trusted-media-root \
  --entry ffmpeg=/absolute/trusted-ffmpeg \
  --entry ffprobe=/absolute/trusted-ffprobe > "$stage/plan.json"
```

Inspect the JSON before continuing; no file is copied by `plan`. It resolves
absolute and contextual Mach-O load names, never arbitrary directory contents,
pins canonical source bytes and exact aliases, verifies regular ownership and
modes, and accepts only ARM64-only slices. Caps: 512 images, 512 MiB source
bytes, 4096 contextual loader traversals, 4 MiB pinned plan. Existing
package-manager aliases are accepted only if the resolved real target is
inside the explicitly selected canonical trusted root. OS library/framework
absolute paths under `/usr/lib` or `/System/Library` remain system dependencies.
For contextual edges, the planner carries local then inherited ordered rpaths
from each executable and loader context. Both logical aliases and real-image
anchors must resolve to the same pinned physical target; every plausible
rpath hit must agree. Missing, ambiguous, conflicting cross-executable target,
outside-root or symlink-relative normalization ambiguity refuses. It does not
assume the first candidate is equivalent. Static plans from the old v1 strict
absolute-only lane are not accepted as v2 plan pins.

Actual installed pair, first old-v1 read-only probe: blocked at
the WebP mux library, after 69 metadata-tool calls (1.26 s).
Its two contextual loads are `@rpath/libwebp.7.dylib` and
`@rpath/libsharpyuv.0.dylib`, with `LC_RPATH @loader_path/../lib`.
The new v2 resolver independently accepted the current installed pair in
3.37 s: **94** ARM64 images, **79,074,272 bytes (75.41 MiB)**, 102 aliases,
216 loader contexts, 6 unique contextual edges, 20 original rpaths,
376 non-system and 293 system load edges, largest source image 10,226,704
bytes, serialized compact/default JSON plan measured 178,179 bytes. All
source caps passed. The plan was summarized in memory; no runtime binaries
were copied or executed, and no private plan was published. This is
eligibility for private copy/rewriting, not proof that `install_name_tool`
will fit every new path, code signing will succeed or the resulting media
toolchain will actually start. Those are the next quiet-session tests.

Only after reviewing successful plan JSON, and only for the local-only proof:

```
pin=$(shasum -a 256 "$stage/plan.json" | cut -d' ' -f1)
python3 -B offline_private_relocator.py relocate "$stage/plan.json" "$pin" \
  "$stage/private-runtime" --approve-private-local-relocation
```

The v2 implementation re-discovers the entire source graph against those
explicit pins, makes an exclusively new 0700 destination, copies with
exclusive regular files and rechecked hashes, then changes **only copies**
using `install_name_tool`. Non-system dependencies use unique short names
`lib/d0001.dylib` etc. and exact relative `@loader_path` references; dylib IDs
are local relative names. Old rpaths are removed only after this static
lane resolves all contextual load dependencies to exact private paths. This does not certify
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

`python3 -B -m unittest qa.test_offline_private_relocator -v`: seven mock
fixture tests pass. They ensure exact graph pinning, explicit private approval,
no replacement of an existing destination, no write tool targets originals,
absolute and contextual alias resolution inside a trusted root, local/inherited
unique rpath success, conflicting cross-executable graph and ambiguous/missing/
outside dependencies rejected, pin mismatch and failed rewrite cleanup. They do not execute
real `install_name_tool` or `codesign`.

A future small authored-only actual Mac proof is prepared but not run during
full QA: `CUT_STUDIO_QA_OFFLINE_RELOCATION_NATIVE=1 python3 -B
qa/check_offline_private_relocator_native.py`. It compiles two tiny app-owned
ARM64 C images with a deliberate `@rpath` dylib load and rpath, copies and
rewrites, verifies code signatures and static paths after a directory move,
compares original hashes, and never executes either copied image.

After that succeeds, perform the installed FFmpeg pair plan and bounded
private copy when resources are quiet. If static closure passes, independently
prepare Python home/stdlib and explicit dynamic imports, then use a private
relocated runtime root and a guard that denies legacy Homebrew paths to prove
actual execution, application import/edit/export and exact output. None of
these independent-runtime phases or redistribution rights are presently
certified. QA04 remains partial.

### Actual private static relocation confirmation

The authored two-image contextual-rpath native fixture passed. In a separate owner-private temporary stage, the pinned installed FFmpeg/FFprobe graph (94 images, 79,074,272 input bytes) was copied and rewritten; final 94-image output 79,056,512 bytes. Strict ad-hoc signature checks, exact relocated load commands, output hash inventory and full original graph re-discovery passed. The initial noncanonical temp alias was refused without a destination; the exact canonical path succeeded. No copied program was executed. No plan, receipt, installed binary or private path is published; no runtime, clean-Mac, or redistribution certification.
