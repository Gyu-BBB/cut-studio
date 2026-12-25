# Installed macOS AU / VST3 bundle metadata

Cut Studio can inspect one explicitly named bundle in the machine-wide macOS
audio plug-in location. Run locally only after selecting the installed bundle:

```sh
python3 -I -B audio_plugin_preflight.py au 'Chosen.component'
python3 -I -B audio_plugin_preflight.py vst3 'Chosen.vst3'
```

This reads only the selected bundle's Info.plist and main Mach-O headers in
the standard Components or VST3 folder under /Library/Audio/Plug-Ins. It reports
the relative location, short/build version fields if recognized, main binary
size in bytes (not total bundle size), and arm64/x86_64 architecture families.
It rejects absent and unsupported formats, without listing installed bundles or
searching the account's Library. It does not follow symbolic links or read
resources, preset state, plug-in factories or other binaries.

**Not** a hosting, preset-import, scan-on-launch, signature, ABI, component
availability, Rosetta, or security validation feature. A metadata match is
neither an authorization nor evidence that the bundle can load, process audio
or restore state. AUv3 app extensions, other architectures, encrypted/protected
contents and arbitrary user-selected paths are outside this scope. This command
does not load a plug-in, save an allowlist, mutate project configuration, or
contact a service.

Primary references: [Apple bundle structure](https://developer.apple.com/go/?id=bundle-structure),
[Apple CFBundleExecutable](https://developer.apple.com/documentation/bundleresources/information-property-list/cfbundleexecutable),
[Apple XNU Mach-O loader](https://github.com/apple-oss-distributions/xnu/blob/main/EXTERNAL_HEADERS/mach-o/loader.h),
[Apple XNU fat wrapper](https://github.com/apple-oss-distributions/xnu/blob/main/EXTERNAL_HEADERS/mach-o/fat.h),
and [Steinberg VST3 bundle format](https://steinbergmedia.github.io/vst3_dev_portal/pages/Technical%2BDocumentation/Locations%2BFormat/Plugin%2BFormat.html).

Opt-in test compiles non-plugin, ordinary test objects in a temporary directory,
places them in disposable AU and VST3 bundle layouts and verifies arm64 and
universal architecture reads against the installed lipo utility. It neither
installs a fixture nor reads or loads any vendor bundle.

```sh
PYTHONPATH=. CUT_STUDIO_QA_COMPILE_PLUGIN_HEADERS=1 \
  nice -n 18 python3 -B qa/test_audio_plugin_preflight.py -v
```


## Optional explicit selection receipt (bounded inventory)

The narrower metadata command above remains unchanged. To prepare a repeatable
selection before a future host/adapter approval, use the separate read-only
inventory command for one explicitly selected bundle:

```sh
python3 -B audio_plugin_selection.py vst3 'Chosen.vst3'
python3 -B audio_plugin_selection.py vst3 'Chosen.vst3' --expect PREVIOUS_64_LOWERCASE_HEX_SHA256
```

The first invocation reports a `prepared` state, an `inventorySHA256`, and
aggregate counts, static versions and header architecture families. Retain the
digest locally. The second reports `matched` (exit 0), `changed` (exit 1), or
`refused` (exit 2). It binds the explicitly named bundle's relative directory
topology, regular-file SHA-256 values, permission bits, and format/name to one
deterministic digest. Renaming, adding or replacing a resource, a binary, or a
manifest invalidates the prepared selection even if byte sizes and versions
remain equal. Interior filenames and individual files' hashes/content are not
returned. Neither command persists trust, approval, or project state.

The inventory follows descriptors only within the selected machine-wide bundle;
it rejects symlinks, multiply-linked and special files, unstable inventory,
more than 1024 total entries (including directories), nesting deeper than
12 directory levels, and more than 64 MiB of regular-file data. Stable
descriptor/stat checks before/after hashing and metadata parsing detect normal
changes during inspection. This is **not** an atomic snapshot, signature
verification, runtime dependency closure, code authenticity, sandbox
enforcement, a Rosetta/ABI readiness test or evidence a vendor plugin can be
loaded. Extended attributes, ACLs, and ownership are not content-pinned;
do not treat a matched digest as execution permission. Packages outside these
bounds remain unsupported. Large real vendor bundles and general third-party
audio-unit/VST3 hosting remain unverified (AUD10 partial).

The fixture tests run in temporary folders only:

```sh
PYTHONPATH=.:qa python3 -B -m unittest qa.test_audio_plugin_selection -v
```

Six tests cover AU/VST3 separation and repeat matching, same-size resource
changes, manifest/header/mode/directory changes, renamed/added files,
scope/link/budget refusals, mutation during inspection, and CLI status/error
mapping. The fixture's header bytes are not executable. No vendor bundle,
plugin worker, installer, host, media, or network is used.

## Exact private staged receipt through MCP

A separate read-only MCP startup mode accepts only an operator-staged
selection that matches the earlier native inventory digest:

```sh
python3 -B cutstudio_mcp.py --data-root /absolute/private/data \
  --approve-audio-plugin-selection STAGED_32_LOWERCASE_HEX_TOKEN vst3 Chosen.vst3 NATIVE_INVENTORY_SHA256
```

The owner must first choose the package, independently obtain its exact native
receipt above, and privately stage a byte- and permission-preserving copy at
`mcp-media-import/<token>.plugin-selection/VST3/Chosen.vst3` in that data root
(or `Components/Chosen.component` for AU). The import directory, token
directory, and format directory must be owner-only mode 0700. The token
directory contains only the approved format and bundle; all entries inside
the package must be owner-controlled and not writable by group or others.
No code copies installed packages or creates an approval.

Only `get_approved_audio_plugin_selection(approval_id)` is exposed by that
exclusive startup mode; the ordinary MCP server has no such tool. The request
may supply the exact token only, never a path, format, name, digest or additional
arguments. The route reuses the native bounded inventory parser, then checks
the digest against prior operator approval. Its response contains format,
aggregate counts, header architecture families, and explicit static-only
booleans; no token, digest, basename, path, version, individual entries or
package bytes are exposed. A changed digest, link, unapproved token,
unexpected sibling package, writable package entry or stale/invalid
inventory is refused with a fixed error. It never reads installed
plug-in directories, starts a worker, enables a host, registers a package or
changes a project. Generic hosting and runtime validation remain outstanding.

Actual SDK stdio verification used one synthetic, non-executable package in
a temporary private token directory. The redacted aggregate fields matched
the native receipt; the wrong token, extra arguments, same-size byte
tampering, group/other-writable resource, unexpected sibling, and symlink
replacement were rejected. Restoring the exact staged package returned the
same aggregate receipt. No vendor bundle, installer, media or network was used.

```sh
PYTHONPATH=.:qa python3 -B -m unittest qa.test_mcp_audio_plugin_selection -v
```

## Optional exact staged VST3 static loader declarations (AUD-10)

A separate local command checks a prerequisite the selection receipt cannot
establish: whether the **declared** ARM64 load commands of an exact privately
staged VST3 inventory fit the original fixed-worker's file-only/system-root
scope. It does not enable or prepare an actual host, load the bundle, execute
any Mach-O, inspect the installed plug-in tree, or invoke lipo, otool, dyld,
the component registry, signing, or a network service.

After the same explicit operator selection and private exact inventory staging
described above, the owner may run:

```sh
python3 -B audio_plugin_static_loader.py /absolute/private/data \
  APPROVED_32_LOWERCASE_HEX_TOKEN Chosen.vst3 NATIVE_INVENTORY_SHA256
```

Only the existing `mcp-media-import/<token>.plugin-selection/VST3/<bundle>`
private shape is accepted. The pre-existing metadata/approval parser checks
the exact token, digest, ownership, permission bits, complete selected
inventory and absence of sibling packages. Additional loader reads are not
dispatched before the approved SHA matches. Existing MCP startup mode/tool
and static selection response are unchanged; the new command is local only,
not a host or MCP execution route. The metadata-only adapter does not import
the optional diagnostic during its normal path. The offline source archive
whitelist includes the new top-level Python module; v2 validates its direct
source closure when the optional CLI is present, preserving older metadata-only
archives.

The descriptor-relative verifier reuses the current bounded Mach-O slice
parser and the offline runtime verifier's existing lexical `@loader_path`
resolution and `/System/Library/`, `/usr/lib/` system roots. It reads the
selected package's pinned main executable and binary members, checks entire
binary SHA bytes for parsed files and exact stat identity before/after,
then requires the selected generic ARM64 slice's bounded load-command table
to use known framed declarations. It reads no actual declared dependency
path outside the selected bundle. Only the existing system-root path
declarations and a uniquely pinned bundle-local `@loader_path` dependency
graph are supported. Each raw intermediate component must be an existing
pinned directory; a normalized endpoint cannot hide a missing directory,
non-directory intermediate or temporary package escape/reentry. Every
recognized Mach-O member must be reached from the
main image; missing/nonbinary targets, cycles, additional images, `LC_RPATH`,
`@rpath`, `@executable_path`, external or escaping paths, unexpected commands,
alternate dylib command flags, non-generic ARM64 and inconsistent fat-slice
subtype declarations fail closed. The latter host-context cases are
deliberately not resolved against a hypothetical executable.

The result reports aggregate counts of reached Mach-O images, bundle-local
edges and allowed system path *declarations*. It exposes fixed refusal codes
rather than paths, individual binary names/digests, or private content.
`declaredArm64DependencyClosureMatched:true` is limited to these static
declarations. `runtimeDependenciesVerified`, `dynamicLoadingVerified`,
`hostContextVerified`, `signatureVerified`, `workerExecuted`,
`hostingEnabled` and `projectWritten` remain false. Unsupported legal
Mach-O layouts may be refused intentionally. No actual system dependency is
resolved, no dynamic loading or initializer/imported symbol/segment
correctness is certified, and stable descriptor checks are not an atomic
snapshot against concurrent malicious mutation. This is neither rights,
security, compatibility nor permission-to-execute validation.

Load command constants and sizes follow the existing Apple SDK
`mach-o/loader.h`. No SDK file or fixture binary is added to the repository.
The new temporary synthetic non-executable metadata tests cover a selected
pair, universal slice, exact approval pin, stale/mutated records, external
and host-context paths, malformed commands, unrelated binary, cycles and
local CLI refusal. Existing narrow metadata tests run independently:

```sh
PYTHONPATH=.:qa python3 -B -m unittest qa.test_audio_plugin_static_loader qa.test_audio_plugin_selection -v
```

A separate tiny read-only parser check used only the previously pinned
app-owned GainProof bundle's main binary, with exact previously certified
SHA and before/after file identity; it reported one Mach-O image, one
system-load declaration and zero bundle-local edges. No package registration,
execution, IPC, media, vendor path or host was involved. Actual generic
hosting remains blocked: it still requires an explicitly rights-cleared
selected plug-in corpus, independently verified ABI/parameter/state handling
and unchanged actual worker/host isolation and resource/approval/output
guarantees. This static check does not bypass the prior nested Seatbelt
controller backend blocker and is not AUD-10 completion.

An optional **authored-only QA witness** is separate from the product command.
It requires the exact previous private fixed proof package with the original
three certified file pins, sizes, modes and complete selected-bundle directory
inventory; if unavailable it refuses without searching or rebuilding:

```sh
CUT_STUDIO_QA_APPROVED_VST3_STATIC_WITNESS=1 PYTHONPATH=.:qa \
  python3 -B -m qa.approved_vst3_static_witness
```

The harness copies only that literal package into a fresh owner-private
selection staging root, preserving the pinned inventory and modes; calls the
actual local CLI argument entrypoint in-process (no subprocess/IPC); requires
the exact bounded 1-image/1-system-declaration result; verifies same-size
tamper refusal and exact restored copy acceptance; and checks original
contents/identity, private copy inventory, empty project directory and private
temporary cleanup. It never executes the copied Mach-O or searches a plugin
directory. No commands, arbitrary source path, worker, media, or runtime
registration are accepted. This source witness is **not an actual run**
following the pure contract tests below. A successful future run still
certifies only this exact authored static declaration scope.

```sh
PYTHONPATH=.:qa python3 -B -m unittest qa.test_approved_vst3_static_witness -v
```
