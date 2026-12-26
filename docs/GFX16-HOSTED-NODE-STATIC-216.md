# GFX-16 held hosted signed Node archive static witness

This is a separate source-only candidate. The only prospective execution is
the approved Python byte parser under the already used fixed ARM64 Linux
OCI/kernel confinement, not the macOS archive's executable.

The official release is Node v24.24.0. The exact public clear-signed archive
checksum block and release key were independently raw-GPG-verified previously
(see 8db124e1839ebbd546d11204f44ecac082fc9bdd); an earlier browse-rendered
BADSIG remains recorded in that branch's receipt. This hosted candidate
independently checks exact previously authenticated raw metadata bytes and
the unique selected checksum line, not a second GPG signature operation.
Signer fingerprint: 5BE8A3F6C8A5C01D106C0AD820B1A390B168D356.
The exact SHA256 of node-v24.24.0-darwin-arm64.tar.gz is
a729e07b7a04780eaf657544ab0a6d6c25a64a06f835cbc4caf50d9fe4126e14.

Only the three literal public HTTPS URLs are eligible, no redirects, no
credential/proxy configuration, no alternate release, architecture,
package, mirrored archive or automatic retry. Body caps are 3449, 924 and
100663296 bytes, with exact metadata sizes, hashes and archive digest.
Acquisition happens in a new disposable hosted owner-0700 directory;
archive and metadata files remain ordinary mode-0600 single links.
The online step never invokes any downloaded code. The exact immutable OCI
CPython 3.13.17 ARM64 image and unchanged Landlock/seccomp guard used in
external PSB witnesses run in a read-only root, no network, no capabilities,
one PID, 512MiB RAM and a 120s bounded deadline. The three source files and
archive directory are mounted read-only. Only the approved static archive
parser reads the selected member in memory. No extracted member, chmod of
a Node executable, subprocess invocation, installation, MCP SDK, code
signature verification, dependency closure, or activation takes place.
The kernel guard has independent read/write/execute/fork/network denial
controls. Guard and parser failure stop the case with no retry or fallback.

If accepted the receipt includes the archive and inventory digest, selected
member SHA/size, declared thin ARM64 Mach-O version and direct dylib names,
and structural embedded code signature blob SHA, not verified signature or
dependency closure. No member bytes/files/archive artifacts are published.
There is no Mac download, no client data, no project, no product-path
change, no runtime or MCP test, no GFX completion claim. The hosted working
files are not uploaded: ordinary runner disposal removes them, not verified
for fatal/cancel paths. The prior default runtime path remains unchanged.
Actual acquisition or workflow dispatch is held pending independent review.
If the official archive is rejected, record the failure; do not weaken the
parser or rerun this case to obtain a favorable result.

## Actual hosted outcome — refused

The exact source 67b132b3152137788ae05f9a001f163494059868 ran in GitHub
Actions run 51936896608, job 160578405654. The exact public metadata and
archive acquisition/hash step passed. The unchanged static parser refused
at brush_private_node_admission.py line 191 (combined symlink predicate:
wire type, zero size, mode 0777, exact allowed name and exact target).
The failure did not disambiguate those properties. No accepted selected
executable SHA/size/declaration report exists. No extraction, execution,
installation, SDK or GFX completion occurred. This is a failed witness,
not runtime readiness. No retry or whitelist/guard adjustment was made.
