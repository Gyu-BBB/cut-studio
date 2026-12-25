# Local MCP SDK dependency staging plan (source-only)

This read-only QA tool describes the installed exact MCP SDK 2.4.0
dependency set for CPython 3.13 on Darwin ARM64, on public Cut Studio
0.174.0. It is not a package installer, downloader, executable SDK
probe, default-deny HTTP lane, or clean installation/redistribution
approval. The official SDK's detached stdio transport remains separately
blocked by the existing strict owned-process guard.

The pinned METADATA SHA and versions freeze an independently reviewed
positive closure of 28 distributions, including the required crypto
extra and asyncio HTTP core dependencies. Pip itself is excluded.
The exact closure cannot silently pick a different version or add a
package. Every planned file is checked against the installed wheel's
RECORD hash and declared size, except RECORD itself which is separately
hashed. License paths, wheel tags, dependency declarations and source
URL declarations are inventoried and bound by the manifest. Unhashed
bytecode and exact known console scripts are excluded; no outside-
package script is read, executed, staged or followed. Unknown files,
paths, links, startup .pth files, missing license artifacts and unknown
wheel tags refuse. Reads are bounded, descriptor-relative no-follow
and bytes/inventory are rechecked after static native inspection.

The four known native extensions are independently checked using the
existing Apple developer-tool static load-command parser. This exact
slice requires no RPATH or non-system load edge at all; it refuses a
different native closure rather than following a live Homebrew path or
implicitly copying a new library. The only accepted system roots are
the previously established macOS /usr/lib and /System/Library roots.
This does not establish dynamic imports/dlopen or OS compatibility.

## Actual read-only discovery

Final planner returned `local_record_and_native_static_plan_only`
with 28 selected distributions, 1,058 planned files, 26,474,930 bytes,
four ARM64 native extensions. Its exact canonical JSON SHA-256 was
`9d602abc47c46067a424a829426c7d5bccab2be394c1cac9b279a492f679db9e`.
All native load commands reference only libSystem.B plus libffi
(cffi) or libiconv.2 (the other three), beneath /usr/lib. No local,
external, or RPATH load edge was found. No package was imported,
copied, installed or executed. No private manifest file was created.
All broad flags, including copied-CPython binding, remain false.

Future separately approved exact operator commands:

    /opt/homebrew/bin/python3 -I -S -B /canonical/disposable-worktree/qa/offline_sdk_isolated_launcher.py plan /canonical/installed/site-packages --approve-static-plan

This emits canonical JSON bytes (no newline). Preserve and approve the
exact manifest privately before a separately authorized staging step.

    /opt/homebrew/bin/python3 -I -S -B /canonical/disposable-worktree/qa/offline_sdk_isolated_launcher.py plan /canonical/private/site-packages \
      --approve-static-plan \
      --verify-prepared-manifest /canonical/private/plan.json \
      --expected-manifest-sha256 EXACT_SHA256

The latter is a read-only static receipt verifier, not a copier. The
private prepared tree must have exactly the selected files, owner
0700 directories/0600 files, no cache, console scripts or installer,
and repeat the same record/native load closure. An independently
approved exact manifest is mandatory. It has only been tested against
tiny synthetic metadata fixtures, not an actual staged SDK.

The installed RECORD does not prove where the distributed wheel came
from or attest to its authenticity. Local METADATA URLs/license files
do not provide corresponding source or build configuration, nor legal
redistribution rights. The exact staged SDK must subsequently be
bound to the independently proved copied CPython package and its
receipt, static source/application inventory and exact approved
default-deny runtime policy. The separate exact fixed-port kernel
control and runtime import/SDK wire proof have not occurred.

Pure tests:

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_offline_sdk_dependency_plan

5 passed: exact graph; RECORD path/hash/cache refusals; external
native load/RPATH refusal; bounded synthetic manifest/private receipt
plus tamper and approval checks; extra directory/symlink denial.
No SDK imports, network, media or server startup.

## Descriptor-bound native and full-tree hardening

The initial pathname-based Apple developer-tool inspection is replaced
by the existing conservative pure Mach-O load-command parser on the
same no-follow opened file descriptor used for hashing. Device/inode,
size, ownership/mode, link count and mtime/ctime must match the initial
inventory, after hash and static parse, the name under the pinned
parent descriptor, and the current path. The parser rejects unknown
commands, RPATH/host-dependent declarations, invalid ARM64 slices and
malformed load-command bounds without invoking native tools or code.
Every directory is validated at enumeration and visit; enumeration
errors or omitted children fail closed. Directory and file stamps,
including excluded entries, are checked before and after static
closure and again after final repeated byte checks. A prepared
manifest must also match exact canonical JSON bytes.

The actual installed read-only static plan was recomputed with the
same 28 distributions, 1,058 files, 26,474,930 bytes and four native
modules. Canonical SHA unchanged:
`9d602abc47c46067a424a829426c7d5bccab2be394c1cac9b279a492f679db9e`.
Seven pure tests now include same-file-descriptor parsing, identical-
byte path replacement, RPATH, unreadable directory, enumeration
error and added empty-directory refusal. No native code load, SDK
import, installation, copy, network or server invocation occurred.
The original provenance/rights/dynamic/runtime limits remain false.


## Trusted isolated launcher boundary

The only actual QA CLI is the fixed disposable-worktree launcher with
the separately verified trusted local CPython 3.13.3 interpreter and
`-I -S -B` flags. No installed SDK venv interpreter, PYTHONPATH, site
startup, user site or pycache writes. The launcher first checks the
exact standard-library-only sys.path and executable/prefix, then
appends only its own canonical owner-owned disposable worktree under
/private/tmp; direct plan/copy CLI startup also refuses an ineligible
interpreter or path. The startup check invokes no package import:

    /opt/homebrew/bin/python3 -I -S -B /canonical/disposable-worktree/qa/offline_sdk_isolated_launcher.py --check-startup

Actual positive startup check returned only the fixed verification
message, with SDK absent. Running the same check without isolation
flags refused. The synthetic tests patch the copy startup boundary
only to use inert fixture files; this is not an actual package copy
or consumer-runtime acceptance. No private personal path is tracked.
