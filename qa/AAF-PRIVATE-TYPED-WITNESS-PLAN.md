# Private copied-runtime AAF typed witness -- static design only

The existing AAF HTTP QA runner inherits a loopback-only network filter
with `allow default`. That is not a deny-by-default filesystem/execution
boundary. The optional direct typed unittest is not an approved strict
launch path either. Do not run either as a substitute for this plan.

## Fixed local source closure (read-only inspection)

The already installed, owner-private AAF QA environment contains precisely
the intended pyaaf2 1.7.1 distribution at its CPython 3.13 site-packages.
No package import, worker execution, copy, download or installation was
performed. The source descriptor was inspected using file metadata and
ordinary byte hashing only; the operator must separately bind the exact
canonical existing environment path and permissions in any future
approved staging command.

The distribution's whole original RECORD is SHA256
`e232fa433360120aa22cd67baa312e8e7ec9c10487f59911152dc451569960a3`.
All 38 hashed RECORD rows (501,084 bytes total) matched their declared
base64url SHA256 digests and byte sizes in this read-only inspection.
The 32 compiled-cache rows are explicitly unhashed and excluded.
RECORD itself has no self-hash; bind its entire bytes using the above
independent pin. No symlink was listed in either selected source tree.
These are static local observations, not a wheel provenance certificate.

METADATA identifies Name pyaaf2, Version 1.7.1, MIT, zero
Requires-Dist declarations; WHEEL declares Root-Is-Purelib true,
py2-none-any and py3-none-any. The MIT license text credits Mark Reid
(2017). Retain it in the private stage. No native package extension,
installer, executable script, external SDK or media dependency is selected.
The exact stage selection is 36 files and 501,080 bytes, not the entire
existing site-packages:

* All 32 hashed `aaf2/*.py` and nested model source rows (496,961 bytes),
  identified by the pinned RECORD; no `__pycache__`, pyc or alternate
  files. The directory closure is aaf2, aaf2/model and aaf2/model/ext.
* Four original distribution files under pyaaf2-1.7.1.dist-info:

| File | SHA256 |
| --- | --- |
| METADATA | 3974d23d929e8ba4de0ec22bbc13d90295fe17a6e22a5420dcf4b0a54cce1e7f |
| WHEEL | 89896fe5f5f7e7b3d0c914f6a3ab70d5b37e61c2851472aa07f2f01cee703fe8 |
| LICENSE | 23a346d51ba7bef5d9a25fce340670126671c2ee31a0c3d26ad11ec8446600f7 |
| top_level.txt | 54c8feb252afd874bd6e6ea697a7fec0ca5cb139c3adcd5da79a0bf085c8a500 |

Exclude INSTALLER, REQUESTED, original RECORD from staged site-packages
(the original RECORD is pinned provenance input, not a claim that all
installed files were copied). Exclude pip, site startup hooks, other
distributions and all interpreter/venv files. Static source imports
appear package-relative or standard library only; this is not proof of
runtime module availability or arbitrary import behavior.

## Future stage contract (not implemented or authorized by this document)

Follow the existing offline_sdk_dependency_plan / offline_sdk_private_stage
mechanisms for canonical path, owner-only directory, no-follow FD-relative
open, bounded exact RECORD parsing, per-file digest/size/link/mode/inode
checks before and after, repeated original inventory binding and
exclusive private directory publication. A new *AAF-specific* source
plan should freeze only the paths/counts above and exact RECORD bytes.
Do not expand the existing MCP SDK plan or use its approved pin for a
different distribution. A future separate approval must pin the exact
source plan, output site-packages receipt, source/proof script manifest
and their SHA256. No source or copied executable has been staged here.

The existing verified private CPython framework 3.13.3 stub and embedded
executable have prior bounded synthetic import acceptance (see
OFFLINE-PYTHON-FRAMEWORK-SMOKE.md). Reuse its exact approved version-root,
source plan, adjacent stage receipt and actual successful report; rebind
every exact SHA, all inventory and signature checks and deny-original-root
list. This design does not identify an unverified alternate CPython
location or change anything inside the signed root. Keep the AAF stage
separate. Invoke one exact copied interpreter under `-I -S -B`, no site,
PYTHONPATH, Homebrew fallback or installed venv interpreter. Following
the existing strict startup profile, prove the exact private stdlib,
lib-dynload and absent zip entries; append only the verified package
stage and exact manifest-controlled app/fixture directory. Assert
actual module origins, version, expected package source-file inventory
and lack of unexpected paths; no package discovery across other roots.

Generate the kernel policy from the approved manifests using the existing
offline framework/prebind methodology, default-deny, deny network and
writes, process-exec only the exact copied interpreter (not shell,
FFmpeg, Adobe, Kdenlive, original Python or venv). Allow data reads only
for every verified copied runtime file, exact selected staged package
file, fixed app-owned AAF module/fixture file and narrowly necessary
system runtime paths; ancestor metadata only. Author small synthetic
AAF in an exact owner-private scratch directory with no private input
or existing project. Allow writes only to the test-owned scratch files
and needed private stage directory entries, never source/runtime/package.
Do not import unrelated app/server code; no browser, no socket listener,
no native HTTP, no media registration or decode.

A single child can exercise the actual pinned pyaaf2 package and exact
product writer/reader functions directly: aaf_export.write,
aaf_inspect.container_bounds and aaf_inspect.offline_document (including
the exact aaf_gain and aaf_stereo sibling modules). Independent fixture
code authors and mutates small, metadata-only AAF bytes; compare expected
clock/slot state and canonical PCM16/24 declarations, ordinary and
audio-only MarkIn/MarkOut/UserPos/PhysicalTrackNumber, Rendering,
Locator/SubDescriptors and paired optional descriptor refusals. Use
separate positive/negative case identifiers, strict refusal reason,
exact typed property presence before parser entry, and no replacement
of real typed objects by fake graph tests. This single-child architecture
would establish typed product parser/writer acceptance only, NOT transport
or relink route acceptance; an actual subprocess/HTTP proof would need
separately approved exact launcher binding and a distinct acceptance
contract, not an unsafe inferred worker shim. No package code may launch
a subprocess or access real media; the kernel policy must enforce this.

Bind the existing strict guard: unchanged idle >=90s, CPU/free/RSS/disk/
nice/wall/output checks, owned-process identity and termination; no
automatic retry. A parent-created unrelated synthetic file outside
scratch must fail kernel read and write in the child; network must fail
immediately, using only an owned test witness / reserved documentation
address per existing policy, not external endpoints. Whole stage/source/
runtime bytes must be unchanged; report fixed sanitized aggregate
evidence only after exact owned cleanup is confirmed. Any unresolved
loader/import/policy restriction is a failure, never a reason to widen
the allowlist or use an installed interpreter.

## Current evidence

Only read-only package RECORD/SHA/size/license and static import inventory
were examined. No copied-package manifest, stage receipt, binding, strict
policy compilation, actual typed acceptance, worker/host/media/SDK
execution or deployment is claimed. The 0.177-based AAF slot/descriptor
source candidate remains held until a separately authorized guarded
typed witness is completed. No feature-completion count change.

## Separate static staging implementation (source candidate)

`offline_aaf_private_stage.py` and the fixed
`qa/offline_aaf_isolated_launcher.py` now implement only this exact
package prerequisite. No generic distribution resolver or SDK installation.
The immutable canonical source-root string SHA256 is
`79b6d893e5ca25d6395b32c2e8bfd8a72f745d0960f58b9f2bef6df300fb9d37`;
the deterministic canonical 36-file plan SHA256 computed solely from the
pinned RECORD is
`47fef1464e53094482fd01ffb380c182bd8b3304ed0a4e5808715fd67d884989`.
The source path itself is not returned by the plan or receipt.
Recheck the exact selected package and distribution inventories (including
excluded cache files) and all hashed source rows, canonical plan and
exact staged selection. Use existing no-follow FD-relative file reads,
private write-at and exclusive Darwin publication; reject hardlinks,
symlinks, unexpected directories/files, wrong roots, wrong pins and
pre-existing destinations. Recheck original byte/stamp inventory before
and after publication. The receipt cannot establish execution readiness.

Only after separate actual approval and quiet resource verification,
the trusted isolated static launcher may be invoked with the exact
canonical source path and owner-private manifest. This is not an actual
typed execution command. Plan emits canonical bytes; any operator
file used to hold it must be 0600 (no trailing newline). Stage destination
is exactly `pyaaf2-static` beneath a newly existing canonical mode-0700
owner-private `/private/tmp/cut-aaf-private-package.<id>` parent; no existing
destination can be overwritten.

    /opt/homebrew/bin/python3 -I -S -B /canonical/disposable-worktree/qa/offline_aaf_isolated_launcher.py plan EXACT_SOURCE --approve-pinned-source-read

    /opt/homebrew/bin/python3 -I -S -B /canonical/disposable-worktree/qa/offline_aaf_isolated_launcher.py stage EXACT_SOURCE REVIEWED_PLAN_JSON 47fef1464e53094482fd01ffb380c182bd8b3304ed0a4e5808715fd67d884989 EXACT_PRIVATE_DESTINATION --approve-private-aaf-copy

Four compact tests passed on inert synthetic bytes only, with mock
source-root, private output and startup boundaries and mocked exclusive
publication. Tests prove static exact receipt and changed staged bytes
refusal, unexpected source inventory/links/content refusal, wrong
approval/digest/roots and existing output refusal, no retry on simulated
publication failure, source mutation refusal before publication. No actual
launcher, installed package copy or native rename was executed.

### Static launcher hardening

The implemented staging candidate now has a deliberately narrow application
closure: `offline_aaf_stage_fs.py` (descriptor-bound filesystem primitives)
and `offline_aaf_private_stage.py` only. All other imports are standard
library. The CLI checks exact SHA256 for both source files before executing
either, from bounded nonblocking no-follow directory-relative descriptors;
it compiles the checked bytes directly, loads only those two modules in
dependency order and never adds the worktree to sys.path. A modified helper,
source symlink/FIFO, existing module-name collision, import cache or shadow
path cannot replace the verified code. No generic SDK/plug-in helper is
imported. The operator still separately approves the exact entrypoint and
source closure. File reads also use O_NONBLOCK before fstat so a race
substituting a FIFO cannot wait at open.

A successful exclusive rename followed by incomplete final revalidation
is reported as `published_unverified_pending`: the owner-private destination
is retained and no receipt success is asserted. No automatic deletion or
retry is permitted; the operator must revalidate separately. Additional
synthetic tests exercise source closure verification before any source body
executes, a positive inert dependency load without sys.path injection,
source FIFO/symlink refusal and retained destination after simulated
post-publication verification failure. No real package or stage launch.

The AAF-specific inventory scanner now opens every directory relative to
its pinned parent descriptor (O_NOFOLLOW), enumerates names through the
opened directory descriptor, verifies the child identity before descent,
and rechecks directory stamps, names and immediate entry stamps before
return. No os.walk/path-based directory descent. Outer stage inventory
and plan/receipt verification use the same scanner; manifest mode0600 is
required on the actual opened FD, not merely the earlier pathname stat.
The two exact source-body pins have been updated. Eleven synthetic tests
now pass, including a swapped directory symlink at the pre-open boundary
and a replaced manifest with mode0644 at the actual open boundary.
Revalidation detects observed changes but does not establish protection
against every deliberately coordinated same-owner concurrent mutation
between verified snapshots. No actual installed package copy or launcher
execution was performed.
