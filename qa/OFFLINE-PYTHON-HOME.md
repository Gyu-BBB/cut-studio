# Private normalized CPython 3.13 home preservation (QA04 partial)

The private Mach-O relocator can rewrite an absolute-load graph, but its
flat `bin` / `lib/dNNNN.dylib` layout is **not** a Python installation. A
real Python home also needs an intact stdlib and every explicit native
extension in the expected layout. This tool accepts a separately prepared,
already-relocatable CPython 3.13 home. It does not manufacture one by copying
or repairing the installed Homebrew tree.

## Verified existing local blocker, not speculation

The Mac's existing source is Homebrew Python 3.13.3:

- The `/opt/homebrew/bin/python3` chain points to
  `/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13/bin/python3.13`.
  The actual entry is regular executable; the `python3` aliases are symlinks.
- Framework-level static link uses the absolute `.../Versions/3.13/Python`
  library. This framework has an absolute `/opt/homebrew/lib` rpath.
- Stdlib is the framework version's `lib/python3.13`, including 77 actual
  `.so` native files in `lib-dynload` (read-only count, no imports performed).
- Native `_ssl` / `_hashlib` have absolute OpenSSL under
  `/opt/homebrew/opt/openssl@3/lib/`; `_sqlite3` has absolute
  `/opt/homebrew/opt/sqlite/lib/libsqlite3.dylib`; `_lzma` has absolute
  `/opt/homebrew/opt/xz/lib/liblzma.5.dylib`. `_ctypes` and `_bz2` use system
  `/usr/lib` dependencies. This is direct static metadata only, not a
  complete native extension closure scan.
- `Headers -> include/python3.13`,
  `lib/python3.13/config-3.13-darwin/libpython3.13.dylib -> ../../../Python`,
  `lib/python3.13/site-packages -> ../../../../../../lib/python3.13/site-packages`
  and other aliases make blind copying unsafe. Existing `__pycache__` is
  not an authoritative stdlib source.

The actual command below was run read-only and returned a deterministic
refusal before copying or hashing the full tree:

```
python3 -B offline_python_home.py inspect \
 /opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13
```

`status: blocked`, `reason: Python home symbolic link not permitted: Headers`.
No existing local file, Python configuration or application was changed.

## Exact separately prepared local-home contract

Prepare an owner-trusted regular-file tree with the actual executable at
`bin/python3.13`, source stdlib at `lib/python3.13`, native extension images
at `lib/python3.13/lib-dynload/*.so`, and any native supporting dylibs within
`lib/`. Use the separately researched pinned upstream standalone CPython
runtime/build metadata where possible (`qa/OFFLINE-RUNTIME-ACQUISITION.md`);
acquisition still needs explicit approval, artifact and license verification.
Keep a separate exact source/license/build archive. Do not flatten a
framework or blindly dereference a symlink to site packages. Remove excluded
cache/site/development aliases only in a new, explicitly prepared private
copy, never in Homebrew. Preserve a real executable and original stdlib
landmarks, not a shell wrapper; no installer, pip or MCP SDK is bundled here.

The preservation tool validates exact file inventory including empty
folders, rejects links/hardlinks, untrusted modes/owners, site packages,
bytecode caches and `.pth`, non-Mach-O `.so`/`.dylib`, unexpected native
executables, and missing stdlib landmarks. Budget 10,000 files / 256 MiB.
It checks ARM64 Mach-O static load commands from the stable Python entry
and each native extension as its own explicit dynamic-loader root. Exact
`@loader_path`, `@executable_path` and unique contextual `@rpath` edges must
resolve within the same pinned home; absolute paths are allowed only in
`/usr/lib` and `/System/Library`. An external absolute Homebrew link,
missing/escaping/ambiguous target or unreachable native image refuses.
No path or native executable is repaired by this tool.

In a new private temporary folder, after preparation and review:

```
umask 077
stage=$(mktemp -d /private/tmp/cut-python-local.XXXXXXXX)
python3 -B offline_python_home.py inspect /absolute/prepared-python-home > "$stage/home.json"
pin=$(shasum -a 256 "$stage/home.json" | cut -d' ' -f1)
python3 -B offline_python_home.py verify /absolute/prepared-python-home "$stage/home.json" "$pin"
python3 -B offline_python_home.py preserve /absolute/prepared-python-home \
 "$stage/home.json" "$pin" "$stage/private-home" --approve-private-python-home
```

The final operation creates a new 0700 destination, copies only the pinned
files into their exact relative layout with restrictive modes, then
re-verifies both copied and source trees against the same manifest. Existing
output is never replaced, and a failed operation removes only its new
private output. Neither operation executes the prepared interpreter, imports
its modules, claims redistribution rights, or produces a licensed product
runtime manifest. Store the private JSON outside the home root, not in Git.

Four pure tests with synthetic home and mock `otool/lipo` pass: exact native
extension graph, copy/recheck preserving the same inventory and data, refusal
for absolute/escaping/missing dependencies, symlink/site-package/unreachable
native refusal, manifest pin and source mutation refusal. No full installed
Python was copied or hashed.

## Next actual import proof, deliberately not run now

After a prepared private home really passes static verification, an explicit
isolated smoke script is ready:

```
CUT_STUDIO_QA_OFFLINE_PYTHON_SMOKE=1 python3 -B qa/check_offline_python_home_native.py \
 "$stage/private-home" "$stage/home.json" "$pin" \
 --deny-original-root /opt/homebrew --deny-witness /opt/homebrew/bin/python3 \
 --approve-private-local-import-smoke
```

The smoke requires a separately prepared owner-private home and exact pin;
verifies native code signatures; uses actual copied interpreter only inside a
sandbox denying original root reads/exec, network and writes, with minimal
environment, `-I -S -B`, and no `PYTHONHOME` or `PYTHONPATH`. It checks real
`sys.executable`, prefix and all sys.path locations, a denied legacy-file read,
32 fixed stdlib/native module imports and their origins, and in-memory
compression, SQLite, SHA-256, decimal, ctypes and socket-address checks.
It rechecks home bytes afterward. This is a planned isolated test, not an
actual passing runtime proof, and still does not prove FFmpeg, editor imports,
actual independent fresh Mac behavior, all dynamic loading or rights.
The static and dynamic Python steps are prerequisites to that wider QA04
acceptance, not a reason to mark QA04 complete.
