# Held official OTIO SDK nonzero origin ARM64 CI proof

Distinct gap: prior browser/SDK 0.18.1 proof checked ordinary zero-origin
cuts/independent SDK writer; the newer native NDF origin data-only proof
explicitly lacks real SDK involvement. This branch adds an independent SDK
object-authoring/read/write path at 25fps start frame 91357. Three fixed
cuts (record 2,10,23 / source 12,53,93 / lengths 5,9,7), preceding gaps
2,3,4, exactly 30 relative frames. One synthetic registered picture metadata
adapter, no media file exists; no actual registration/probe or project disk
save. The fictional string source URL is matched only. SDK authors timeline
objects and writes them to a string, SDK rereads, native import/validator/
in-memory revalidation/export, actual SDK read/rewrite/re-read of native
string, native reimport/revalidation. Independently check SDK object's
relative source ranges, duration, URI, available range, NDF origin and
native project fields; the new imported project ID must differ, while
other native data is equal. SDK authors four unsupported metadata variants
(timeline, track, clip, reference) and a beyond-end NDF clock; native
import refuses all five before any registry/probe/validator reads. No
external editor, real media, rendering, browser, MCP or full-row completion.

Pinned official PyPI release metadata:
<https://pypi.org/pypi/OpenTimelineIO/0.18.1/json>
<https://pypi.org/project/OpenTimelineIO/0.18.1/>.
Metadata-only query confirmed filename
`opentimelineio-0.18.1-cp313-cp313-macosx_11_0_arm64.whl`, 1236643 bytes,
SHA256 `ae5677b6864bd48879f77d2b5fe141a7674664b9f43c87b3e0b6d3c49b5f62a9`,
exact official files.pythonhosted.org URL in workflow. Apache 2.0, not
yanked, no mandatory runtime dependencies (four requires_dist entries only
dev extras); PyPI provenance does not claim trusted publishing. Standard
disposable public macos-26 ARM64 runner and cached exact CPython 3.13.17
according to official runner image:
<https://github.com/actions/runner-images/blob/main/images/macos/macos-26-arm64-Readme.md>.
Missing or mismatched runtime/download refuses; no source build or substitute.

Workflow is branch/repository/event-specific, pinned checkout action SHA,
read-only contents permission, no persisted checkout credentials/secrets/
artifact uploads, 10-minute fixed run. Only initial official wheel fetch
with exact size/digest is permitted, then offline hash-locked pip install,
`pip check` and actual SDK proof using the same network-denied disposable
CI profile as the earlier successful official MCP SDK proof. No fallback to
network-enabled execution. Minimal env, isolated interpreter, SDK import
must resolve within isolated venv. Python audit hook refuses socket,
subprocess and synthetic media open operations. The CI profile denies
network; it is *not* whole-filesystem/process containment, and Python audit
is not native extension sandbox proof. Public synthetic data and disposable
VM only, no access to owner's Mac or private media. Output summary no raw
OTIO payload or binary. No SDK downloaded/installed/imported locally, no
actual CI or push in source preparation. Pure three tests cover native
data-only oracle, exact refusal callbacks and static workflow/lock checks.
Actual one exact approved feature-branch push held until independent review.
