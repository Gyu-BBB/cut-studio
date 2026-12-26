# Held QA-04 hosted source-install proof

This one dedicated public feature-branch workflow is source only until reviewed
and actually run on the disposable standard GitHub macOS-26 ARM64 runner. It
never runs on a user Mac. No user assets, login credentials, secret inputs,
artifact upload, binary redistribution, or main/release update.

The official runner image's 20261215 inventory lists cached Python 3.13.17,
Node 24.24.0. The proof refuses if those exact versions or known paths are absent.
Runner-installed Chrome is deliberately unused: a prior strict signature check
failed and no bypass or retry of that bundled app is allowed. The official Puppeteer supported-browser table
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
cache provisioning, authenticated immutable normal Chrome payload download/copy,
and exact npm dependency installation (no scripts). After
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

## Independently pinned ordinary Chrome stable distribution

The hosted run 51903387513 refused the runner's bundled Chrome at
`phase=chromeSignature reason=nonzeroExit`. No bundled-browser retry and no
native sandbox, code-signature, quarantine or Gatekeeper bypass is allowed.

Official Google updater metadata, queried using a fixed synthetic macOS/ARM64
request for the stable app com.google.Chrome and exact target version, returned
159.0.8154.59 (matching Puppeteer 26.1.0), size 290811689 bytes, and SHA256
083b0fd33525dcbc5a695da315cbe83586798da6e80779547dc7a2a601da864a.
Exact official payload URL:

https://dl.google.com/release2/chrome/acsnmcfjbwohrn4nfhkyvfjnlwza_159.0.8154.59/GoogleChrome-159.0.8154.59.dmg

No binary was downloaded to prepare this source. The future disposable runner
must independently match length and SHA256, with HTTPS and no redirects.
Only a normal full root-level Google Chrome.app is accepted; updater
scripts/packages or unfamiliar payload layouts are not executed. Mount
read-only at a fresh private mountpoint, confirm actual read-only filesystem,
and copy the intact application using ditto. Both source and copied app must
have exact plist app ID, executable and version; strict all-architectures
Apple Developer ID validation (Google Team EQHXZ8M8AV, outer identifier
com.google.Chrome and exact Developer ID certificate OIDs); strict deep
all-architectures seal verification; and an ARM64 executable. No executable
invocation before these checks or external-network denial. No changes to
preinstalled Chrome, user Mac, xattrs or signature. Only the positively
matched image at its exact private mountpoint may be detached, and cleanup
must be confirmed even on a failed/partial attach. Unknown ownership or
failed detach is refusal, not a verified cleanup receipt.

Google Chrome use is subject to Google's terms; the normal browser is a
temporary test dependency, not a distributed Cut Studio runtime. Payload
format, actual signature, basic executable invocation, native sandbox and
three real workflows remain unverified until the hosted proof actually runs.

Official sources:
https://chromium.googlesource.com/chromium/src/+/master/docs/updater/protocol_3_1.md
https://chromium.googlesource.com/chromium/src/+/014ce716f91d9c223e043606d2982ff47bfaa983/chrome/updater/branding.gni
https://chromium.googlesource.com/chromium/src/+/refs/heads/main/chrome/browser/safe_browsing/incident_reporting/binary_integrity_analyzer_mac.cc
https://support.google.com/chrome/a/answer/9915669

## No-helper mount alternative

Hosted run 51904086461 refused normal image attachment at
`phase=chromeImageAttach reason=descendantRemained`. The installed Apple
hdiutil(1) manual documents default attachment with a helper process and
termination of associated processes when detaching. This does not establish
the actual descendant identity in that run, and no helper exception is
allowed.

Apple documents its built-in `-kernel` attach mode as requiring no helper,
with failure if unsupported. Before attempting that mode, independently
query the already byte-pinned image through `hdiutil imageinfo -format`
and accept only a single exact supported code (UDRW, UDRO, UDZO, ULFO, UDSP)
with optional one LF. Reject unknown output and unsupported formats before
mounting. This is a narrowly distinct built-in mount route, not a fallback
after failure, and requires no installation of a kernel extension. Retain
the unchanged generic process ownership/descendant guard, read-only mount,
exact image/mountpoint identity and ordinary detach confirmation. If the
runner or the particular image does not support this route, refuse without
alternate mount, process exception or signature bypass. The actual format
and availability of this route on the disposable runner are not verified.

Reference: Apple macOS installed hdiutil(1) documentation, attach
`-nokernel` / `-kernel`, detach, and imageinfo `-format`.
https://keith.github.io/xcode-man-pages/hdiutil.1.html
