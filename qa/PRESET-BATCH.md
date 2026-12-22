# Data-only preset batch inspection (PST-12 subset)

Choose a visual clip and open **Effect presets → Inspect preset files**. Choose up to 10 native visual-preset files (2 MiB/file, 8 MiB total). Each result has its filename, and supported packages show their preset name, format version, counts, and whether a LUT is included. Same-name files are separate inspection entries. Invalid UTF-8/JSON, unsupported schema/version, and invalid embedded LUT data are reported independently using the same server-side checker as single-file import. The original per-file apply flow is unchanged; inspection itself applies or installs nothing.

On the Mac:
```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_preset_batch_browser.cjs
```
The isolated test uses a 16×16 source with a saved project and actual browser file picker input. It checks two valid files with the same internal name and a valid embedded LUT, a different format version, corrupt LUT, invalid JSON, an over-limit selection and no changes to the project, LUT store or preset library.

This is not a package manager: no batch installation, catalog updates, provenance/signature validation or Adobe preset support. PST-12 remains partially implemented.

## Explicit library import

Inspection does not save anything. For valid native version-1 presets **without an embedded LUT**, tick the desired files and choose **Save selected presets to library**; confirm the list of names. Supported presets are stored as one browser-library write, without applying them or modifying any project. Duplicate names in the selection or already in the library abort the whole operation. Names are preserved, with canonically equivalent Unicode names treated as conflicting. The existing 20-entry and storage-capacity limits apply. The secure local browser must support Web Locks so concurrent Cut Studio tabs coordinate library writes. Confirm separately before applying a saved preset to a clip. Use single-file import for LUT bundles. No plugins, external fonts, installer, or update manager are loaded.

Browser regression covers cancel, conflict within selection, conflict with saved entries, all-or-none unaffected selections, and reload. It asserts that library ingestion only runs the check API and never modifies project or LUT files.
