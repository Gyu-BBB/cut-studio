# Held QA04 independent hosted backend proof

Separate disposable standard GitHub-hosted macOS-26 ARM64 branch
`feature/qa04-ci-backend-199` only. No Chrome, Puppeteer, npm, Node acquisition,
browser launch, UI or GUI claim. Previous browser workflow never triggers on
this branch. No user files, secrets, artifacts, normal ports, normal project
store or user Mac installation. Browser-specific refusals remain unresolved.

The same exact reviewed source pins, Python 3.13.17 cached runner entry,
official Homebrew immutable formula revision/receipt/bottle hashes and
15-formula runtime closure are reused. Fresh private cache/home; metadata
must match and every cached bottle digest must match before offline install.
No source build, alternate dependency fallback, or unpinned download. Existing
runner dependencies are accepted only by exact version and poured receipt,
not asserted byte certification. Installation from the verified cache and
all source archive/application/fixture children use the unchanged process-local
network policy, immediate EPERM/EACCES external TCP negative control with
working loopback positive control, and previously reviewed process ownership,
bounded parent output/time, exact observed child exit and orphan marker check.
No network-policy relaxation, no browser signature/OS security bypass, no
runtime redistribution.

The exact committed source archive is built, checked and installed into a
fresh path using its own package implementation, with runtimeBundled false
and matching GITHUB_SHA. Each backend workflow runs a separately bounded
worker with actual installed `컷 스튜디오 열기.command --offline-workspace`
and explicit verified local Python/FFmpeg pair. Four fixed exclusive loopback
ports 23160–23163, fresh private store/home; no client request until exact
owned launcher ready message, media paths, owner/private store and process
liveness are checked. Direct loopback HTTP client rejects nonlocal/unrecognized
routes, redirects, mismatched response/length and oversized content. Capture
logs stay private, capped. Each direct server child is terminated by its own
SIGINT and confirmed exited; the outer reviewed process group verifies all
observed descendants. No global or by-name kill, no deletion, no claim of
cleanup merely from VM disposal.

1. **Edit, preset, actual video/audio**: same synthetic 1280x720/30fps one-second
   gray and blue videos / 421 and 733Hz sources as the previous benchmark.
   Raw source bytes must match actual media HTTP roundtrip. Native visual
   preset +25% brightness is validated by `/api/preset/apply`; the client uses
   returned settings and constructs exact three-cut representation. Save and
   GET reopen via installed server, then queue and retrieve actual ordinary
   MP4 render. FFprobe verifies H.264/AAC, 60 decoded frames and resolution;
   exact same prior benchmark RGB ranges and 421/733Hz tone/crosstalk
   thresholds. No claim the UI split operation, preview or file chooser was
   verified.
2. **Transparent still, layered PSD, native reopen**: same 1280x720 synthetic
   RGBA rectangle (560:720,300:420; 32,144,224,128). Upload and save; actual
   server range PNG sequence one frame, decode and verify same six benchmark
   pixel locations at exact alpha and RGB tolerance ±1. Supply this actual
   rendered RGBA to the ordinary layered PSD export endpoint (client-supplied
   snapshot, not a verified Canvas). Independent strict RAW PSD single-layer
   reader verifies exact bounds, four channel sizes and every stored layer
   pixel, alpha and section boundary. Actual editable layered import,
   registered PNG source check, save/reopen and actual PNG re-export at
   same samples. Unexpected PSD import notices/refusal are not pre-approved.
3. **Portable package, new store**: same red 320x180/30fps one-second
   source with 719Hz tone. New project, actual package export, expected
   manifest and byte-exact source member. A separate synthetic bad ZIP with
   traversal member is refused (no extraction by witness). Second empty
   store inventory of project, media and export files must be unchanged;
   valid package restores fresh linked IDs, source exact bytes, GET reopen
   and actual MP4 via installed server. Same original red pixel and
   nonzero decoded audio criteria, plus independent 719Hz tone/30 frame
   checks.

This is a new source-install **backend API** proof, not identical to the prior
browser witnesses. Success would still leave browser/native sandbox,
interactive editing, fully dependency-free clean Mac install, broader runtime
coverage, independent runtime redistribution rights and QA04 completion
**unverified**. No result claimed before actual hosted execution.

Pure tests exercise exact source pins, four fixed ports, alpha PNG sample
checks, PSD snapshot and independent layer reader, PCM frequency separation,
HTTP route refusal and client cut representation. They do not start a server,
create actual media, install or run dependencies.

Follow-up source review: verifier media stdout/stderr are streamed under hard
per-pipe bounds and a deadline (not capped after capture); optional stdin is
written incrementally. Failure closes only its exact direct child, verifies
exit and retains the outer group check. Portable archive member count/order,
ZIP stored method, encryption, regular-file type and exact compressed and
uncompressed lengths (manifest <=2MiB and source exact original length) are
checked before any member read. Mocked cap and pre-read refusal tests cover
these boundaries; no new execution or acceptance claim.


## Global core commit drift is not formula drift

Hosted job 160491541457 refused at immutable Homebrew metadata comparison.
Independent official metadata from every one of the 15 exact formulae
showed only global `tap_git_head` moving from original
4af646e22d734b60d93e5442e8086077b38d924b to
cd48aced257a14dcfba6edeace0dad33bd9c8773. All pinned formula versions,
revisions, source checksums, dependency graph, bottle tag/cellar/URL/hash,
manifest hash/rebuild, license and locked requirements matched. All 15
immutable raw sources at the second exact revision also matched the
original exact sizes, SHA256 and embedded bottle hash.

The original lock and revision remain unchanged and verified. The hosted
backend proof may bind a different globally-identical lower-case 40-hex
live core revision only after every existing strict package field matches
and independent raw Ruby source retrieval from that exact immutable revision
also matches the original exact source SHA, size and pinned bottle digest.
The old strict comparator is reused after independently enforcing the actual
head field against the bound live revision, projecting only that already-checked
field to the original hardcoded revision; added lock checks cover exact
license, requirements and source path. The bound head may not change within
a run, including before each fetch and immediately before/after offline
bottle-only install; stale, mixed or changed metadata/source refuses.
No source Ruby downloaded for verification is executed, no mutable-source
fallback, no source-build fallback and no bottle/hash change is allowed.
Official bottle-only install and original provenance protections remain.
Mocked tests cover full 15-source binding, source mismatch, mixed/invalid
head, version/metadata/graph/bottle/requirement drift and later head changes.
No actual dependency installation or hosted execution occurred in preparing
this correction.

## Homebrew 7.0.21 CLI index-digest omission

Hosted run 51910338864 / job 160493920596 refused with a closed KeyError.
The official runner inventory lists Homebrew 7.0.21. At that exact upstream
version the API formula struct generator (lines47–58) loads per-file
manifest checksums, not the top-level bottle index manifest; the CLI
serializer (Formula#bottle_hash lines3432–3436) emits the top-level key
only when set. Thus the prior strict lookup can fail for legitimate CLI
metadata even when the full official Formula API and immutable source
agree. The actual runner field is not independently logged.

Read-only independent confirmation at the exact current common immutable
core head found all 15 full official public Formula API records match
every original lock field; the 15 immutable Ruby sources match original
size/SHA and explicit manifest literal. All 15 locked official GHCR OCI
index documents were fetched by exact SHA256 digest (metadata only, no
bottle blobs), matched the bytes and Docker-Content-Digest header, and
bound the exact package version/platform/rebuild annotation to the
original bottle payload SHA. Index metadata sizes 8095–183050 bytes.

The source correction requires exact runner CLI version 7.0.21; full public
API strict comparison against the same observed frozen common head; each
immutable source byte/literal pin; and all 15 official exact OCI index
metadata receipts before accepting any CLI output. The CLI comparison
still requires all previously checked package, dependency, source,
license, requirement, tag, cellar, manifest, rebuild and hash fields.
The sole documented omission is the top-level manifest digest: if present,
it must equal independent validated evidence; if absent, the independent
index evidence is required without inserting or fabricating a CLI key.
Unknown CLI version, other absent fields, any present mismatch, public
API missing manifest, mixed/future head, unknown archive tag, changed
OCI digest/body or source refuse. The same frozen head and exact fields
are rechecked before every fetch and before/after offline installation.
The anonymous registry token is transient, bounded, not logged or
persisted; exact read-only metadata origin and no redirects. No source
fallback, actual runtime package acquisition or security relaxation.

Official sources:
https://github.com/actions/runner-images/blob/main/images/macos/macos-26-arm64-Readme.md
https://github.com/Homebrew/brew/blob/7.0.21/Library/Homebrew/api/formula/formula_struct_generator.rb
https://github.com/Homebrew/brew/blob/7.0.21/Library/Homebrew/formula.rb
https://docs.brew.sh/Bottles

Thirteen pure contracts verify exact-source binding, complete independent
manifest evidence and only this CLI omission, including present/missing/
different digest, other missing fields, wrong CLI version and OCI body/
digest/tag/refusal. No actual hosted, application or runtime execution
during this preparation.


## Closed offline bottle installation diagnostics (held)

Actual job 160501997260 refused at `phase=brewInstallOffline reason=nonzeroExit`
after the earlier exact public/immutable/OCI metadata and bottle cache checks,
before any backend workflow. That closed diagnostic does not identify the
failure. Official Homebrew 7.0.21 source documents that nested macOS sandbox
operations may not proceed and that bottle unpacking uses a separate sandbox
operation. This is a plausible cause, not a confirmed diagnosis; no Homebrew
sandbox flag, policy or fallback is altered. In particular, the official
locked FFmpeg, mpg123 and openssl@4 bottles declare a fixed
`/opt/homebrew/Cellar` location, so a privately extracted relocatable closure
cannot be assumed and is not attempted.

One narrowly scoped diagnostic correction retains already aggregate-capped
private stdout/stderr only for the exact previous offline install command.
Only a nonzero direct leader exit after descendant check may be classified.
Fixed public categories: nestedSandbox, manifest, attestation, checksum,
networkOrCache, bottleUnavailable, dependency, relocationOrExtract,
permission, or unknown. Multiple matched categories can be reported as a
closed list. Categories are based on fixed known error phrases, not proof
of a causal chain. No raw output, arbitrary strings, paths, command args or
credentials are printed; cleanup failure overrides any category. Existing
guard, exact command/policy, timeout, cap, package pins, provenance, count
criteria and no-network/no-source-fallback constraints remain unchanged.
No automatic retry or unrestricted execution is added. Fourteen backend
pure contracts and thirteen unchanged hosted contracts pass. No actual
installation, runtime execution or hosted run during correction preparation.

Official source:
https://github.com/Homebrew/brew/blob/7.0.21/Library/Homebrew/sandbox.rb
https://github.com/Homebrew/brew/blob/7.0.21/Library/Homebrew/bottle.rb
https://github.com/Homebrew/brew/blob/7.0.21/Library/Homebrew/resource.rb
https://github.com/Homebrew/brew/blob/7.0.21/Library/Homebrew/formula_installer.rb
https://github.com/Homebrew/brew/blob/7.0.21/Library/Homebrew/attestation.rb
