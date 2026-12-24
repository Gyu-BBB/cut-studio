# Private CPython 3.13 framework-layout source planning (QA04 partial)

This read-only plan is for an existing trusted package-manager framework
source, not an installer, runtime relocation, or source/licensing certificate.
It does not copy, rewrite, sign, install or execute any framework binary.
The plan JSON contains local paths and hashes: keep it private, never commit
it to the repository or publish third-party runtime artifacts.

## Why preserving framework layout is necessary

The actual installed CPython 3.13.3 framework version root contains:

- `Python`: the framework library itself;
- `bin/python3.13`: launcher stub, which links the framework library;
- `Resources/Python.app/Contents/MacOS/Python`: the embedded real interpreter,
  also linking the framework library;
- `Resources/Info.plist`, embedded app metadata and resource icons;
- `lib/python3.13`: source stdlib, data and 77 `lib-dynload/*.so` images.

This was confirmed read-only by inspecting real file layout and Mach-O
load declarations. The stock stub contains the embedded app relative path.
The upstream CPython 3.13.3 [framework launcher source](https://github.com/python/cpython/blob/v3.13.3/Mac/Tools/pythonw.c#L53-L81)
locates the library holding Python initialization and derives the adjacent
embedded executable path. The [path-discovery source](https://github.com/python/cpython/blob/v3.13.3/Modules/getpath.py#L269-L275)
and [stdlib landmark discovery](https://github.com/python/cpython/blob/v3.13.3/Modules/getpath.py#L497-L551)
likewise show why the library, entry and stdlib layout matters. Therefore
moving this specific framework library into the flat private relocator's
`lib/dNNNN.dylib` layout is not an equivalent Python installation. Keep the
real framework version-root relative paths, including root `Python` and
embedded `Resources/Python.app`; exact runtime path behavior still needs
actual execution in an isolated prepared copy.

The existing `offline_python_home.py` intentionally verifies an already
normalized standalone `bin/python3.13 + lib/python3.13` home. This separate
framework plan is not an input to that standalone-home proof and does not
introduce a silent change in its native layout acceptance.

## Exact private source plan

When resources permit read-only inspection, choose a canonical trusted
framework `Python.framework/Versions/3.13` version directory and trusted
package root(s). No source aliases are followed within the selected layout.

```
umask 077
stage=$(mktemp -d /private/tmp/cut-framework-plan.XXXXXXXX)
python3 -B offline_python_framework_plan.py \
  /absolute/trusted-root/Python.framework/Versions/3.13 \
  --trusted-root /absolute/trusted-root > "$stage/framework-plan.json"
```

The planner selects the fixed root native library/stub, the actual `Resources`
app tree, and regular stdlib files, preserving exact relative directories and
source hashes. It records known exclusions instead of dereferencing them:
site/dist packages, bytecode caches, development configuration and the old
embedded-app code-signature folder. Root headers/include/share, other bin/lib
entries and old framework signature are outside the selected walk. An
unexpected selected symlink, hardlink, external import `.pth`, untrusted
owner/mode, missing runtime/stdlib landmark or unexpected native executable
refuses. No personal site package or configuration target is traversed.

The native graph roots are the launcher and embedded app separately, plus
all explicit `lib-dynload` extensions in the embedded-interpreter context.
The extension plan conservatively evaluates both app-only and possible
framework-inherited rpaths; each contextual hit must be exact, unique and
consistent under the v2 private relocator rules. The fixed framework-native
paths remain fixed in the proposed destination (`Python`, `bin/python3.13`,
`Resources/Python.app/Contents/MacOS/Python`, every `lib-dynload/*.so`).
External native supporting images have unique proposed names under
`lib/cut-private-native/`. Planned changes rewrite native loads to exact
relative targets only, and remove old rpaths after contextual resolution.
No plan command performs those changes. All selected and external source
hashes and input layout are checked again after graph inspection.

Actual read-only installed plan accepted in 3.51 s: **2,381** selected
files, 197 directories, 56,847,074 selected bytes, 7,361,488 external native
bytes, **64,208,562 combined bytes (61.23 MiB)** under 256 MiB cap; 77 explicit
native extensions, **85** native images (3 framework roots +77 extensions +5 supporting
images), 87 contexts, zero contextual load edges, seven resolved aliases,
39 excluded path records, serialized plan 428,558 bytes. Caps: 10,000
selected files/folders/exclusions (individual caps), combined 256 MiB,
512 native images, 4096 loader contexts. The summary was computed in memory;
no actual source plan, binary, site data or install path was published.

Four pure fixture tests pass: preserved root/stub/embedded-app/extension
paths and corresponding relative rewrites, external dependency pins,
explicit excluded site alias not followed, unexpected selected symlink and
`.pth` refused, conflicting app-vs-framework contextual search refused,
missing embedded executable and source mutation refused. Actual native
inspection was read-only, not a relocation or execution test.

## Next separately guarded phases

A future framework-specific private staging/rewrite operation must recompute
this pinned plan, copy only exact regular-file entries into a separate
owner-private version-root layout, rewrite copies using exact planned native
load paths, verify all hashes/closure, and sign native binaries and the
embedded app bundle in the correct nested order without reusing stale
framework/app signature data. Then a framework-specific isolated import
smoke must allow the stub to launch its colocated real interpreter, deny old
package-manager paths and external network/writes, and prove `sys.executable`,
`sys.base_executable`, prefix, paths and actual stdlib/native imports from
that relocated version root. The standalone smoke cannot be assumed to
verify this framework lane without adaptation. Neither stage exists as an
actual copied framework runtime proof yet; no clean-host or editor-runtime
certification and no redistribution rights have been established.

The source-only framework stage implementation and synthetic signer tests are
now described in `qa/OFFLINE-PYTHON-FRAMEWORK-STAGE.md`; the actual installed
framework has still not been copied, rewritten, signed or executed by it.
