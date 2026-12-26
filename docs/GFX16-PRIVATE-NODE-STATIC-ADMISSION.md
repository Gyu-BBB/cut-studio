# GFX-16: separate private Node archive admission, execution held

The existing approved read-only brush geometry tool uses the original fixed
Homebrew Node path. Actual hosted SDK attempt bb887136, run 51934095615/job
160569541831, refused the private-parent ownership/mode prerequisite before
Node or MCP tests. This candidate does not change that path, permissions,
guard, tool arguments, default or approval route.

A distinct owner-private Node option could avoid relying on a shared package
manager installation. Public official Node.js v24.24.0 LTS release metadata
was separately verified with raw GPGv, exit 0, fingerprint
5BE8A3F6C8A5C01D106C0AD820B1A390B168D356 and signature date 2026-12-09. Exact
signed checksum metadata SHA c72c1756262c6a8e044c73da5773727c8a693a5d30122216afd2e13ffee52e18,
archive name node-v24.24.0-darwin-arm64.tar.gz SHA
a729e07b7a04780eaf657544ab0a6d6c25a64a06f835cbc4caf50d9fe4126e14.
The preceding browser-rendered BADSIG and subsequent raw verification are
recorded on the separate evidence branch (8db124e). This is metadata trust
only, not executable trust. No runtime payload was retrieved.

## Reusable static admission tool

`brush_private_node_admission.py /absolute/owner-private/node-v24.24.0-darwin-arm64.tar.gz --approve-static-node-archive`
is an explicit prospective **read-only inspection** command for a separately
authorized existing local archive. It does not download, create a file,
extract a runtime, launch a command or alter a project. It refuses any archive
whose complete bytes do not match the exact authenticated SHA, not a caller-
supplied pin or arbitrary runtime. Source file is canonical, owner0600 in an owner0700 directory,
regular nlink1, parent-dirfd nonblocking/nofollow with stable parent, entry and FD stamps. One gzip
member, 96 MiB compressed and 256 MiB expanded caps, ≤25,000 entries,
bounded individual data and metadata, explicit portable path/inventory
validation, exact root/bin directories, no traversal, case aliases, duplicate
names, special entries, hardlinks, sparse or unknown PAX metadata. Any
unsafe or unexpected declarations refuse the entire candidate.

The source release's [official install script at v24.24.0](https://github.com/nodejs/node/blob/v24.24.0/tools/install.py)
documents three npm/npx/corepack symbolic links to internal package files.
The static parser recognizes only those exact **inert non-target declarations**
and requires their targets be ordinary internal archive members with
directory-only ancestors. These links are never followed, extracted, passed
to a loader, or used to select data; link descendants, arbitrary link targets,
all other links and any link on the fixed executable path are refused. No
Node companion package/script is copied. If actual archive structure differs,
hold rather than relax the parser.

The only selected data slice is the exact short ordinary executable header
node-v24.24.0-darwin-arm64/bin/node, with no PAX/GNU longname override,
bounded size, ordinary executable mode and unambiguous bounds. Read the
member directly as bytes, never via tar extraction, compute exact binary
SHA/size and static thin ARM64 Mach-O declarations. The limited standalone
profile rejects unknown load-command types, non-absolute/suspicious dylib
paths, external rpath/environment/re-export/upward/lazy commands, wrong CPU
or missing macOS/dyld/main/signature declarations. Report the direct
system-library declarations and signature-blob hash, **not** their
authenticity, system dependency closure, actual code-signing validity or
runtime readiness. This static admission intentionally does not create an
executable even on success. Pure tests use a tiny synthetic inert USTAR/gzip
and structural Mach-O with an intentionally non-authentic signature blob.

## Explicit owner-private runtime design (not activated)

Only after a separately reviewed static actual archive admission establishes
the extracted size/SHA and exact declarations may a new owned stage be
prepared. A future stage may exclusively publish only the fixed selected
binary bytes under canonical owner0700 root, exact archive digest subslot
and fixed regular file names, no symlink/hardlink, no tar extraction or
package scripts, no npm, no global installation, no cleanup of existing
paths. Initially write private non-executable 0600, bind FD/entry/content
identity, recheck exact SHA and archive membership. Independently verify
its Apple code signature with trusted static OS tooling under network-deny;
record exact signer/team/identifier and designated requirement (unknown
here), not merely signature-blob presence. Record full transitive dependency
identity for that exact hosted OS build, including dyld shared cache where
needed, not just load-command names. Any unverified, non-system, dynamic,
relative, unavailable or ambiguous dependency holds. A later peer must
review exact binary digest, signature result, dependency/cache identities
and sealed stage receipt before any executable permission or runtime use.
If exact closure cannot be verified, stop at static admission.

A future explicit startup option of the form
`--approve-brush-private-node-slot SLOT_ROOT BINARY_SHA256 RECEIPT_SHA256`
would be valid **only** alongside exactly one existing
`--approve-brush-pressure` (same project/clip/track/stroke/revision approval).
It is not yet accepted by the product CLI. The exact reviewed archive,
binary and receipt identities would be pinned; a caller cannot supply a
different executable or an arbitrary command or request-time path. Only
the fixed private staged binary and fixed reviewed brush geometry JS
adapter may run. No fallback to/from the existing default, no general
Node override, no other MCP tools changed, no PATH/env search, no external
media, closed synthetic read-only output. Before/after stable directory,
FD/file, hash and dependency identity under the same network-denied guard
are required; no unsupported same-UID adversarial race guarantee. The
original preinstalled Node path and approval remain unchanged.

Static tests only. No archive download, extraction, code-sign verification
of a real binary, private runtime slot installation, SDK test, real tablet,
browser, host or QA completion claim.

## Exact inert declaration mode compatibility, not runtime trust

The prior exact signed archive acquisition passed but its static admission
refused a combined symlink predicate (source 67b132b, actual run
51936896608/job 160578405654; failure receipt f2f453e). The separate
metadata-only diagnostic 8d12d42 succeeded in actual run 51937303013/job
160579677140 (receipt 699c862), identifying the first mismatch: the
exact known corepack name and fixed relative target, wire SYMTYPE, and size
zero passed, but authored tar-header mode was 0755 instead of 0777.

The v24.24.0 official tools/install.py authoring declarations for npm/npx/
corepack already bound those three exact names and targets. Only that
exact corepack declaration now recognizes 0755 in addition to its
existing 0777. The exact npm/npx declarations still require 0777; their
0755 modes are explicitly rejected. This mode rule does not authorize
any new link, path, target, special bit, other write/permission pattern,
or absent/nonordinary target. No 0755 permission is inferred for other links. No link is followed or
extracted; no permission is applied to a filesystem object. The immutable
GPG-authenticated archive SHA and all source/capture/member/guard bounds
remain unchanged. Admission is still only static, not verified macOS
code signature, transitive dependency closure, executable installation,
runtime/SDK use, or GFX completion. A new actual witness requires review.
