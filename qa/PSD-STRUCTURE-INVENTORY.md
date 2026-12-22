# XCH-10: PSD source structure inventory before import

The existing PSD report already blocked editable import when it found a
text, smart-object or mask-related warning. This increments a separate
count for each layer record bearing recognizable layer-local markers:
modern type-tool text, placed smart object, raster mask, vector mask.
Repeated compatible placement tags in one layer count once; a layer
can count in both mask categories. The inventory is independent of the
64 displayed issue limit. The UI explicitly labels these as **source
structures, not editable imports**, and retains the existing warnings,
ICC information and separate composite confirmation.

The marker/header checks follow the [Adobe Photoshop File Formats
Specification](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)
(Layer and Mask Information, Type Tool Object Setting, Placed Layer and
Vector Mask Setting). Recognition requires bounded headers/channels, but
does not validate or decode editable payloads. The report does not parse
the Photoshop descriptors, reconstruct type/paths/masks, distinguish
embedded vs externally linked assets or access linked files. A global
mask, global linked-resource block, or a filter-mask tag is not counted
as a layer raster mask or smart-object layer. Unknown text/placed/mask
markers still lead to limited reporting and the pre-existing blockers.
A partially scanned report exposes only positive marker counts and says
other structures may exist. PSD 16/32-bit and PSB (or uninspected files)
do not fabricate a zero inventory. A fully checked primary PSD layer
section with no recognized markers is not a declaration of editability.

## Fixture provenance and Mac reproduction

Binary files are not vendored. Use the following benign, authored test
fixtures at [psd-tools pinned revision d817358](https://github.com/psd-tools/psd-tools/tree/d81735834b00eac7a6bcc631c404ca97cbaff02c/tests/psd_files).
They are covered by the upstream [MIT license (Kota Yamaguchi)](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/LICENSE)
and [test fixture licensing policy](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/docs/contributing.rst).
Only those data files were retrieved; no upstream code, plug-in,
external object, executable or Adobe application was installed or run.

| Pinned path under tests/psd_files | Local name used by test | SHA-256 | Verified source count |
| --- | --- | --- | --- |
| text.psd | text.psd | eb40ec54a5f270913463bcc847be65672ce6fff0d0d56288725f58e299e00f1c | 1 text layer, partial document scan |
| masks/mask-feather-user-21-vector-10.psd | masks.psd | 52e1273b413ac43eab48581e8c1da0bd9c1d4e44eb8dce78be15325aefadb0d3 | 1 raster and 1 vector mask record in the same layer, partial document scan |
| layers-minimal/smartobject-layer.psd | smart.psd | f451b816bb5292564eaad9a29eb7543c3b2ad6b5dc35d1babc0a4c799502ee01 | 1 smart-object layer despite two placement markers, primary checked |

Run the existing Mac loopback app harness with Chrome/FFmpeg and the
temporary fixture directory (each fixture hash is asserted in the test):

```sh
export PATH="/opt/homebrew/bin:/usr/bin:/bin:$PATH"
export CUT_STUDIO_QA_LOOPBACK_ONLY=1
export CUT_STUDIO_PSD_STRUCTURE_FIXTURES=/path/to/pinned/psd-fixtures
PYTHONPATH=. python3 -B -m unittest qa.test_psd_structure_inventory
node qa/test_psd_structure_inventory_browser.cjs
node qa/test_psd_icc_browser.cjs
PYTHONPATH=. python3 -B qa/psd_layers_check.py
```

The structural browser test uses the real import panel in Korean and
English. Each fixture refuses editable import; Cancel preserves files
and project/media/export inventory. Explicit confirmation on the smart
object imports only the existing composite as one PNG. Synthetic checks
cover counts beyond the displayed warning cap, no count fabricated for
precision-blocked input, and no false smart object from document-level
resources. Adobe also was not involved in these tests.

**Verdict:** structural preflight improvement only. Editable text,
editable masks, smart-object layer preservation and Adobe application
round trips are not implemented/verified by this change.
