# Data-only preset batch inspection (PST-12 subset)

Choose a visual clip and open **Effect presets → Inspect preset files**. Choose up to 10 native visual-preset files (2 MiB/file, 8 MiB total). Each result has its filename, and supported packages show their preset name, format version, counts, and whether a LUT is included. Same-name files are separate inspection entries. Invalid UTF-8/JSON, unsupported schema/version, and invalid embedded LUT data are reported independently using the same server-side checker as single-file import. The original per-file apply flow is unchanged; inspection itself applies or installs nothing.

On the Mac:
```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_preset_batch_browser.cjs
```
The isolated test uses a 16×16 source with a saved project and actual browser file picker input. It checks two valid files with the same internal name and a valid embedded LUT, a different format version, corrupt LUT, invalid JSON, an over-limit selection and no changes to the project, LUT store or preset library.

This is not a package manager: no batch installation, catalog updates, provenance/signature validation or Adobe preset support. PST-12 remains partially implemented.
