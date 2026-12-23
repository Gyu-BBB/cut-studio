# Declarative effect packages v1

A package is an editable recipe, not an exported snapshot of a clip. Its JSON
declares a named panel of integer controls and how those controls bind to an
ordered list of Cut Studio filters. One control can feed multiple filter
parameters; for example the [sample](../examples/soft-mono.cutfx.json) binds
Edge Softness to both horizontal and vertical blur after grayscale. Users can
choose a different value each time they apply the package.

## Using a package

1. Select an image/video clip for visual packages, or an audio clip for audio packages and expand **Effect packages (declarative)**.
2. Choose **Inspect and install manifest** and select the JSON file. Inspect the
   confirmation showing its name, ID and filters. Confirming installs it
   **disabled**, without editing any clip.
3. Select the package and click **Enable**. Adjust the controls then click
   **Append effects**. This appends the entire ordered list to the effect stack
   if it fits (maximum 8 filters); nothing is replaced. For audio packages,
   explicitly confirm replacement of the listed complete audio-effect nodes.
   Other audio nodes, volume and clip timing remain unchanged.
4. Save normally. The project persists native filter parameters, not a package
   dependency. Disabling or removing a package does not change any applied
   effects. Edit or remove the applied filters in the normal effect stack.

## Manifest contract

JSON up to 24 KiB. Exact envelope: `schema: "cut-studio.effect-package"`,
`version: 1`, lowercase dotted/hyphenated `id`, printable plain `name`,
`contract: "visual-clip"` or `"audio-clip"`, `controls`, `filters`. Unknown/duplicate fields
and invalid IDs reject the entire manifest. IDs are unique in the local
catalog (20 max). The catalog is written atomically, and actions against a
manifest replaced with different contents require reloading the panel.

Each of 1–6 integer controls has exactly `id, label, type: "integer", min, max,
default`; the complete range must fit every native parameter it feeds. Each
of 1–3 filters has exactly `type, settings`. Provide each native setting as an
integer literal or `{"control":"control-id"}`. Every control must be used.

| Filter | Settings |
| --- | --- |
| `photoGray` | none |
| `gaussianBlur` | `x, y` each 0–24 |
| `posterize` | `levels` 2–32 |
| `sharpen` | `amount` 0–200, `radius` 1–6, `threshold` 0–64 |

### Audio contract

Use the [voice presence sample](../examples/voice-presence.cutfx.json) on an
audio clip, including audio detached to an audio track. Video clips with
embedded audio retain their usual manual controls. The package may declare
one of each node, with these complete settings:

| Node | Settings |
| --- | --- |
| `eq` | Each of `low`, `mid`, and `high`: suffix `Hz` (30–16000), `Q` (1–10), `Gain` (−18…+18) |
| `compressor` | `threshold` (−48…0 dBFS), `ratio` (1–20), `attack` (1–100 ms), `release` (20–1000 ms) |
| `limiter` | `ceiling` (−18…0 dBFS) |

Audio nodes follow the existing native engine order, not declaration order.
The effect uses each named complete node after confirmation, retaining other
nodes. There is no arbitrary third-party effect code, shader runtime, external
plugin, plugin-specific I/O callback, VST/UXP compatibility, or MCP control.
Package data cannot name files, URLs, assets, executable filters, raw FFmpeg
syntax or commands. The selected local JSON manifest is the only additional file
read by this UI. Effects use the existing preview/render implementations.

## Verification

Run `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_effect_packages_browser.cjs`
on the Mac test environment. The test uses an isolated app profile, synthetic
color image and actual H.264 and PNG output; renders after reopening and
uninstalling are pixel-identical to renders before uninstall. It rejects
unknown fields, unsupported contracts, nonnative filter types/fields, invalid
ranges, duplicate keys/IDs, stale catalog references, oversize data and apply
while disabled.

Run `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_audio_effect_packages_browser.cjs`
for the audio contract. The two-tone fixture confirms the applied EQ changes
1 kHz by +10 dB relative to the existing setting, leaves the 300 Hz control
tone within 0.2 dB, and preserves an untouched limiter and clip volume. The
official FFmpeg export path produces PCM in MOV. Canceling replacement
preserves the original settings; uninstall and reopen produce bit-identical
decoded PCM. Native compressor/limiter configuration and invalid control,
wrong contract, duplicate node, path and raw-filter rejection are also checked.

## Batch inspection and atomic update

In **Effect packages (declarative)**, use **Inspect multiple packages** for up to
eight local files, with a 24 KiB UTF-8 limit per manifest. The preview is
read-only: it lists the selected local filename, contract, format version,
package ID and shortened content revision, and distinguishes new installs,
updates, identical installed entries, invalid rows and duplicate IDs in the
selection. An invalid or colliding row cannot be selected; other valid rows
are still reviewable. No source location is persisted and no link is fetched.

Selection and explicit confirmation commit the eligible changes in one catalog
replacement. For updates, the old revision and enable state must still match;
stale/colliding selections or a write failure leave the previous catalog
untouched. A committed new or updated package starts disabled. Existing edits
and project files are not changed. No remote package manager, external source
tracking, generic template dependency checks, or executable plugin host.

Test the batch with `python3 -B -m unittest qa.test_effect_package_batch` and
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_effect_package_batch_browser.cjs`.
Coverage includes a synthetic filesystem rename failure on an existing
catalog, cleanup of its uncommitted temporary file, subsequent successful
retry, simultaneous stale commit rejection, real mixed-format browser review,
cancellation, stale-state retry and unchanged saved project bytes. There is
no per-package worker to watch: package data compiles synchronously to at most
three bounded built-in nodes and no imported program is ever run.

### Batch availability checks

Batch inspection of a native v1 manifest reports short built-in filter identifiers
that are not available for its declared video or audio contract. The row cannot
be selected; there is no automatic fetching or installation of a dependency.
Malformed identifiers, formats, and schema versions still fail validation.
For a selectable package update, the inspector and confirmation show the
installed filter list before → the selected file's filter list after.
Inspection does not change the installed list, the clip, or any asset files.
A missing row does not block separate checked, valid rows; stale revision checks
and all-or-nothing storage of the chosen valid rows remain in force.
The filename is the local input name, not an authenticated publisher.
This does not cover external presets, templates, plugins, or a package catalog.

### Staged catalog write failure

Install, enable/disable, removal and batch commit now flush and synchronize
the staged registry file before atomically replacing the visible registry.
If the staged-file write or synchronization fails, the action fails, the
temporary file is cleaned up and the old catalog remains readable. Other
project and media data are not part of that operation.

`python3 -B -m unittest qa.test_effect_package_batch` additionally injects
a synchronization error after a complete staged catalog is visible to the
test but before replacement. It verifies that the replacement is never
called, old catalog/project/media bytes are unchanged, the registered package
stays enabled, and a retry succeeds. A previous test separately covers failed
rename. This is not a historical backup or a guarantee across sudden power
loss: directory metadata is not separately synced and forced process
termination can leave an uncommitted temporary file. It does not provide a
crash-isolated executable plug-in host.

## Back up and restore a selected recipe

Select an installed package and choose **Back up selected manifest**. This
downloads one bounded `<id>.cutfx.json`, preserving its exact structured recipe
and catalog revision. The backup does not include clip contents, applied values,
catalog installation state, or any executable code. The catalog and project
are not modified. A stale selection must be refreshed before it can be exported.

To restore an older recipe after updating, inspect that saved file through
**Inspect multiple packages**, select the revision change and confirm. The same
guarded update validates the current/backup revisions; the restored recipe is
disabled until explicitly enabled. Clips with effects already applied still
render using their stored native settings, not whichever recipe is installed.

The Mac browser test downloads a real backup, compares it against the original
recipe, rejects a stale revision, replaces then restores the recipe by explicit
confirmation, checks the original catalog revision is restored disabled, and
checks identical decoded RGBA and unchanged saved project bytes before/after.

## Compare package releases before updating

Recipe authors can include an optional integer `release` (1–9999); this is
independent of the envelope's fixed `version: 1`. Older packages stay readable
and are labelled Unversioned. Inspection distinguishes schema, recipe release,
local filename, before/after built-in filters, and short content revision. A
filename is source context, not trusted publisher information. For an installed
ID, identical bytes by canonical revision are unchanged; a different payload
claiming the same release or a changed contract is not eligible for install.
A higher release is an update; an older release or an unversioned recipe
replacing a numbered one is an explicitly labelled rollback. Such rollback
requires an additional affirmative flag derived from the operator's explicit
confirmation, checked together with the inspected source/destination revisions.
An invalid entry does not prevent unrelated explicitly selected valid entries
from proceeding. Updates and rollbacks still leave applied project effects and
saved clips untouched. The manifest does not auto-fetch resources or run code.

## Permission and execution-declaration preflight (PLG-05, bounded)

Before showing an install confirmation, the native single-manifest picker
runs the same data-only policy preflight exposed by the local MCP mode
`--approve-effect-package-policy STAGED_TOKEN SOURCE_SHA256`.
Stage the one explicitly approved, private, at-most-24-KiB
`<token>.cutfx.json` in the owner-private MCP staging directory. Call
`get_approved_effect_package_policy` with its approval token. There is no
file selector, permissive fallback, batch installation, or update by MCP.

The typed report accepts only the current native declarative recipe
validator. Known top-level permission, execution and external-reference
claims receive distinct rejection categories; missing built-in filters
and other invalid recipes also fail closed. The report does **not** echo
field values, package identity, script text, paths or network endpoints.
A malformed or unknown claim is not an assurance that the manifest is
safe. A corrected valid data-only recipe can be inspected anew; native
installation still requires separate confirmation.

Neither this preflight nor the MCP tool reads or changes the installed
registry, grants permissions, invokes plugin binaries or executes any code
from the manifest. It does not certify OS sandbox enforcement, actual
plugin-process crash recovery, or Adobe/native executable plugin support.
Disposable QA compares six official SDK reports with actual Mac Chrome
picker and native endpoint responses (five refused, one corrected valid
recipe whose install confirmation is dismissed), preserving source media,
project and registry.
