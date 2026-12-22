# Data-only preset batch inspection (PST-12 subset)

Choose a visual clip and open **Effect presets → Inspect preset files**. Choose up to 10 native visual-preset files (2 MiB/file, 8 MiB total). Each result has its filename, and supported packages show their preset name, format version, counts, and whether a LUT is included. Same-name files are separate inspection entries. Invalid UTF-8/JSON, unsupported schema/version, and invalid embedded LUT data are reported independently using the same server-side checker as single-file import. The original per-file apply flow is unchanged; inspection itself applies or installs nothing.

On the Mac:
```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_preset_batch_browser.cjs
```
The isolated test uses a 16×16 source with a saved project and actual browser file picker input. It checks two valid files with the same internal name and a valid embedded LUT, a different format version, corrupt LUT, invalid JSON, an over-limit selection and no changes to the project, LUT store or preset library.

This is the local, native visual preset workflow, not a trusted-publisher catalog or Adobe preset importer.

## Explicit library import

Inspection does not save anything. For valid native version-1 presets, tick the desired files and choose **Save selected presets to library**; confirm the list of names. Supported presets are stored as one browser-library write, without applying them or modifying any project. Duplicate names in the selection or already in the library abort the whole operation. Names are preserved, with canonically equivalent Unicode names treated as conflicting. The existing 20-entry and storage-capacity limits apply. The secure local browser must support Web Locks so concurrent Cut Studio tabs coordinate library writes. Confirm separately before applying a saved preset to a clip. Embedded LUT resources are staged as described below. No plugins, external fonts, installer, or update manager are loaded.

Browser regression covers cancel, conflict within selection, conflict with saved entries, all-or-none unaffected selections, and reload. It asserts that library ingestion only runs the check API and never modifies project or LUT files.

## Same-name native revisions

Visual presets can add an optional integer `release` (1–9999). This is the
recipe's release number, not its file schema `version: 1`. The native save form
can assign it; filenames include the release when supplied. Batch inspection
shows the chosen local filename, schema/release, and LUT status. Different
releases of a matching normalized name stay separately selectable, including
existing unversioned entries. An already saved name+release still conflicts
and no selected conflicting batch silently overwrites data. Invalid records are
excluded individually; explicitly selecting valid independent files saves them.
Embedded LUTs are verified as local numeric data and never fetched remotely.

Mac Chrome tested an unversioned preset and two numbered same-name revisions,
with a malformed intervening entry skipped. Inspection and library save did not
change the project or LUT directory. After reopening, selecting release 2
changed only the intended native effect; the saved/reopened clip's rendered PNG
decoded to neutral RGB via the stored grayscale effect.


## Embedded numeric LUT packages and portable restoration

The batch checker validates supported embedded 2–33 size 3D RGB LUT cubes
before they are eligible. Its row displays the canonical cube SHA-256 digest,
not a publisher identity or a signature. The confirmed batch stores the chosen
preset documents and their embedded data atomically in the same bounded,
browser-local catalog. Nothing is published to the server LUT directory and
no clip changes during browser-library save. Files with invalid/missing cube
data remain individual rejected rows. An installed catalog preset can be backed
up as a complete native JSON file, restored in a clean browser library, and
still carries the data without locating a separate file.

An explicit confirmed application validates the preset and cube again, makes
a canonical numeric cube under its content digest and attaches only that ID to
the normal native clip state. Publishing one validated cube uses a temporary
synced file and exclusive atomic link; an existing name is reused only when
its ordinary file content exactly matches, and an unexpected file is not
overwritten or followed. No outside path, external dependency, script, plugin,
remote update or signed provenance is evaluated. This is not a cross-store
batch copy; the library save and each clip application are distinct actions.

The Mac browser test verifies valid/failed rows with digest, actual full local
backup, restore after clearing the browser library while the app LUT directory
is still empty, successful explicit installation with matching SHA-256,
save/reopen, and actual PNG decoded blue after the RGB channel swap. Unit
`python3 -B -m unittest qa.test_visual_preset_lut_integrity` additionally verifies
identical content reuse, refusal of unexpected same-name bytes and cleanup on
a failed sync.
