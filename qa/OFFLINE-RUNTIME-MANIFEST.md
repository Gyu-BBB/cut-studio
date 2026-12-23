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
