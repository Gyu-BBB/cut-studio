# Held QA-04 hosted source-install proof

This one dedicated public feature-branch workflow is source only until reviewed
and actually run on the disposable standard GitHub macOS-26 ARM64 runner. It
never runs on a user Mac. No user assets, login credentials, secret inputs,
artifact upload, binary redistribution, or main/release update.

The official runner image's 20261215 inventory lists cached Python 3.13.17,
Node 24.24.0 and Chrome 159.0.8154.59. The proof refuses if those exact versions
or known paths are absent. The official Puppeteer supported-browser table
maps 26.1.0 to Chrome 159.0.8154.59. npm lock v3 contains 25 exact registry
package integrity hashes and zero marked install scripts; npm ci uses only
that lock in a private home/cache with scripts/audit/fund disabled.

Homebrew metadata was read from official Formulae API; all 15 formulae share
exact core commit 4af646e22d734b60d93e5442e8086077b38d924b. The raw source text
from that exact revision matched each formula SHA and bottle checksum,
recorded in the formula-source receipt. The workflow independently verifies
raw immutable source bytes, current brew metadata equality, declared runtime
graph, installed versions and poured-bottle receipts. It fetches the locked
bottles through the official brew cache and verifies their exact SHA256
before use; any changed metadata, absent bottle, alternate dependency,
changed installed version, or unavailable specified tool refuses the proof.
No binary has been fetched locally for preparation. Existing runner dependencies
are accepted only if their exact installed version and poured status match;
this is not a byte certification of previously installed runner dependencies.

The network phase is limited to official source verification, pinned Homebrew
cache provisioning and exact npm dependency installation (no scripts). After
that, Homebrew installation from the verified cache, source package build,
check, installation, app launch, Node/FFmpeg/Chrome workflow processes are all
under the process-local macOS network policy: deny external networking, allow
loopback. Direct reserved IPv4 TCP controls require immediate EPERM/EACCES;
this is not a claim that the whole runner network is disabled. If an OS
sandbox, Chrome native sandbox or cache-only installation fails, refuse;
never fall back to an unconstrained run.

The actual source-only package is built from the pushed committed tree,
checked, installed to a new path, and launched with its explicit
`--offline-workspace` command and the verified local media pair. Four distinct
fixed non-live ports 23160-23163 are bound exclusively by the app. New
browser profiles, app stores and homes are private. The three original historical assertion scripts are copied byte-exact and
preserved separately. Their executable derivatives replace only one exact,
hash-pinned terminal catch with a session-drain success/failure wrapper. All
preceding assertion bytes are unchanged and derivative SHA256 is fixed. The
old shared launch helper is **not** executed. A new adapter limits page requests to the exact own origin, verifies
own launcher/store identity and initial empty project list, retains Chrome's
native sandbox, and confirms its Chrome and server child exits. The idempotent session
registry drains earlier contexts if a second launch or a fixture fails before
the witness finally. The parent retains its exact direct leader with WNOWAIT,
observes PID/UID/start-time and ancestry, verifies group and observed escaping
children, and signals only known session/child identities on failure. Final
marker absence is an additional orphan check, never a kill selector. Abort if
cleanup is unverified; VM disposal is not a verified cleanup receipt. No
global deletion or kill. The disposable runner disposes scratch outputs.

Actual work witnesses: local effect preset, two cuts, save/reopen, decoded
60-frame H.264/AAC and independent 421/733Hz samples; transparent PNG/PSD
alpha and editable layer import/save/reopen; portable ZIP restoration into
a second empty store, malformed archive refusal and real video+audio export.
Success is only **prepared dependency + fresh hosted source install + three
actual offline browser workflows**. Not dependency-free install, supported
minimum macOS, SDK installation, full current kegs byte provenance,
redistribution rights, or all QA-04 completion. No result claimed until run.

Official references:
https://github.com/actions/runner-images/blob/main/images/macos/macos-26-arm64-Readme.md
https://pptr.dev/supported-browsers
https://formulae.brew.sh/formula/ffmpeg
https://docs.brew.sh/Manpage

## Closed command diagnostics

The initial hosted attempt failed with generic `command failed` 1.8 seconds
after entering the proof. This is insufficient to identify whether Node
version, Chrome version/signature or another command failed. No input, lock,
policy, command argv or cleanup behavior is changed. Future command failure
reports use a fixed phase and reason enum only (including nonzero vs signaled
exit, timeout, output cap, ownership failure or unverified cleanup). The raw
error, process output, command path and environment are never printed. No
retry is made by the proof.
