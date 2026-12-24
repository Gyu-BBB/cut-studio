# Offline runtime: static relocation and provenance gate (prospective)

Run `python3 offline_runtime_manifest.py /canonical/absolute/bundle /trusted/manifest.json` only on a deliberately supplied trusted, stable local staging directory, with existing Apple developer inspection tools. No runtime program is invoked; no download, copy, install, signing, or distribution occurs. This is stricter than `offline_dependency_audit.py`, which counts direct load declarations and executes the already trusted media binaries for version metadata.

Manifest exact shape:

```json
{
  "format": "cut-studio.arm64-runtime-manifest-v1",
  "system_roots": ["/usr/lib/", "/System/Library/"],
  "files": {
    "bin/python": {"sha256": "<64 lowercase hex>", "component": "python", "kind": "mach-o"}
  },
  "entries": {
    "python": {"path": "bin/python", "explicit_dynamic_modules": []},
    "ffmpeg": {"path": "bin/ffmpeg", "explicit_dynamic_modules": []},
    "ffprobe": {"path": "bin/ffprobe", "explicit_dynamic_modules": []}
  },
  "components": {
    "python": {
      "source_url": "https://example.invalid/pinned-source",
      "version": "pinned release",
      "license": ["licenses/python.txt"],
      "corresponding_source": ["sources/python.tar.gz"],
      "build_config": ["build/python.txt"]
    }
  }
}
```

Illustration only (not a valid complete manifest). Every regular file including all runtime data, license, source and build-config artifacts must appear exactly once with its actual SHA-256 and component/kind. Kinds: `mach-o`, `data`, `license`, `corresponding_source`, `build_config`. Component source URL/version and all three artifact categories are required; the verifier checks these declarations and bytes, not truth or adequacy of the claimed provenance. Nonfree token in Mach-O or build config is rejected, but absence is not proof of licensing status. For dynamic modules, supply each known Mach-O module with its actual executable context. Unknown/unreachable Mach-O blocks. Absolute system paths are accepted only under explicitly declared canonical system roots; system dyld cache contents are not independently verified. All local relative paths resolve within the staged tree, all candidate rpaths are searched and ambiguity rejected. Links (symbolic, hard), absolute external references, malformed/unknown load declarations/architecture, contextual cycles, unexpected files and changed bytes fail closed. Existing trusted directory access is assumed stable and not concurrently mutated by another process. Script package imports, dlopen discovery, OS deployment target, dylib install-name lookup behavior beyond this conservative subset, code-signing/notarization, source reproducibility, patents, license compliance, and actual execution on a clean Mac remain separate checks.

Actual Mac inspection without copying or executing staged programs: `/opt/homebrew/bin/python3`, `ffmpeg`, `ffprobe` are symbolic links; resolved ARM64 Python declares one nonsystem absolute dependency, each FFmpeg/FFprobe declares 57, all direct. These are not independently relocatable bundles. No replacement runtime or license/source artifact was downloaded. The pure fixtures assert three executable contexts, two-level loader/rpath closure and an explicitly declared dynamic module, external transitive load rejection, ambiguous rpath, escaping paths, symlinks, unknown ARM64 slice, missing entries and altered provenance/nonfree bytes. QA-04 remains partial; the clean-Mac installation acceptance gate is unchanged.

## Native Apple Silicon witness

Opt-in `python3 qa/check_runtime_manifest_native.py` compiles three tiny app-owned fixture executables and two ARM64 dylibs using the already-installed Apple compiler, then calls the unmodified production verifier and real `/usr/bin/lipo` and `/usr/bin/otool`. Fixture names `python`, `ffmpeg`, `ffprobe` represent the three manifest entry roles only; they are not actual language/media runtimes. The dylib install names are `@rpath/libone.dylib` and `@loader_path/libleaf.dylib`; executable rpath is `@executable_path/../lib`. Ten pinned files, five Mach-O files, four distinct local edges verified. A byte append to the leaf dylib was refused, a second correctly pinned dylib with the same install name in another actual rpath was refused, and a real absolute load declaration from the inner dylib to an app-owned library outside the bundle was refused. Both successful checks were performed through real developer tools. The synthetic source/license/build artifacts are not license certifications. All generated files lived in a temporary directory and were removed; fixture executable runs: zero; third-party downloads: zero. This proves the static check works with real Mach-O bytes, not that Cut Studio can run on a clean Mac.

## Private local assembly (not an installer or distribution package)

After independently choosing and trusting a local runtime and the exact source ZIP, an operator may assemble a private folder:

```sh
python3 offline_local_assembler.py /canonical/source.zip SOURCE_SHA256 \
  /canonical/runtime /canonical/runtime-manifest.json MANIFEST_SHA256 \
  /canonical/new-private-folder --approve-private-local-assembly
```

No URL is fetched and no runtime program is executed. The operator supplies both expected SHA-256 digests from their trusted provenance process; the input manifest is not generated for them. The source ZIP is verified by the existing v2 source-deployment checker and extracted to `app/`; the exact archive stays in `SOURCE.zip`. The runtime is statically checked both before and after copying the pinned files and preserving empty loader directories. License, corresponding-source, build-config and all other declared data are retained byte-for-byte under `runtime/`, with the exact `RUNTIME_MANIFEST.json` alongside. The output directory is exclusive mode 0700, files private, Mach-O files executable, ordinary data nonexecutable. Runtime paths must meet the existing launcher requirements (separate Python and adjacent exact `ffmpeg` and `ffprobe` filenames). A deterministic `ASSEMBLY.json` records source revision, both approved digests, relative launcher paths, and static receipt. It explicitly denies claims of independent installation, license verification or authorization to publish. Nothing launches automatically. If a separately authorized operator later validates the actual supplied runtime, the existing app source launcher provides the explicit offline toolchain/workspace commands; this assembler is not that validation and cannot certify absent runtime dependencies, unsupported script permissions, or OS compatibility.

`qa/check_offline_local_assembler.py` is opt-in, reusing the native fixture above and a real committed app source ZIP. It verified two exclusive new private outputs, byte-exact preserved source ZIP, runtime manifest and each runtime artifact, deterministic receipts, and refusal of missing approval, wrong pinned digests, invalid archive, existing output and altered runtime artifact. It never ran the fixture binaries, fetched external files, published, or modified the live editor. QA-04 remains partial.

## Before-runtime check on a stock macOS destination

The private assembly receipt and MCP checker previously required an existing
Python to inspect anything. To transfer a verified assembly to a destination
without a prepared Python, a trusted preparation host can make a separate
integrity index. This rechecks the exact pinned receipt, source ZIP and
runtime manifest, repeats the static closure audit, and compares the installed
source/runtime bytes, private file modes and complete inventory. It does not
execute any staged program. The existing receipt pins files, not otherwise-unused empty runtime directories; the new index captures the full current directory inventory, including empty loader directories. The index is an exclusively created private file
**outside** the assembly; the existing assembly/MCP receipt layout is unchanged.

```sh
python3 -B offline_bootstrap_index.py /canonical/private-assembly \
  APPROVED_ASSEMBLY_JSON_SHA256 /canonical/private/bootstrap.tsv
```

Keep the reported `index_sha256` through your separate trusted operator
channel. Save a trusted copy of the release's
`offline_bootstrap_verify.sh` separately from the assembly; never run a
verifier supplied by an untrusted archive. On the destination, keep the
assembly private (0700 directories, 0700 executable files, 0600 other
files) and the index at 0600. Preserve empty loader directories. Copying
to a new owner is supported, as all entries must belong to the current user.
Use canonical absolute paths, including the real path of temporary folders.

```sh
/bin/zsh -f /trusted/offline_bootstrap_verify.sh \
  /canonical/private-assembly /canonical/private/bootstrap.tsv TRUSTED_INDEX_SHA256
```

The stock-system verifier uses zsh, stat and shasum; no Homebrew, Python/Node,
network, package install or runtime invocation is used. It checks the exact
approved index hash, canonical relative paths, owner/mode, single-link ordinary
files, each SHA-256/size, and the complete file and directory inventory
(including hidden and empty directories). Additional entries, symlinks,
hardlinks, changed bytes, incorrect modes and index substitutions are refused.
The assembly directory is never written. This is intended for trusted local,
stable files, not adversarial concurrent modification, publisher authorization,
licensing proof, notarization, or dynamic dependency validation. It does not
launch the app automatically. After a separate operator decision on actual
runtime provenance and compatibility, the existing explicit offline
toolchain/workspace launcher remains the way to execute the supplied runtime.

`qa/test_offline_bootstrap_index.py` uses actual stock zsh and system tools
for positive and negative integrity tests. The opt-in
`qa/check_offline_bootstrap_native.py` assembles a real committed source ZIP
plus the existing synthetic tiny Apple Silicon fixture, makes the index and
checks it using the system-only verifier; no fixture binary is executed.
Actual native witness: 491 files and eight directories verified, same-size receipt tamper
and wrong approved receipt SHA both refused.
QA-04 remains partial until actual independently relocatable Python and media
runtimes and a clean-host workflow are validated.
