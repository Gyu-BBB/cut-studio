# PLG-02 / PLG-03: Adobe UXP compatibility assessment

**Baseline (ATN behavior described here is the baseline, not later native mappings):** Cut Studio 0.68.0, `d744139601d0f8e9285a9c08febb3177b52c93b5`.
**Scope:** Three Adobe-published tutorial/API workflows; official HTML and
manifest excerpts only. Adobe hosts, Adobe accounts, SDK installation,
sample plug-in bundles, and user files were not used. This is an assessment
and native substitute test, not an Adobe host qualification or a loader.

| Workbook (`기능 명세`, H/I acceptance) | This assessment |
| --- | --- |
| PLG-02 — Premiere UXP 플러그인 호환 평가 | Has the required per-sample direct / alternative / unsupported classification for Adobe's documented Premiere starter. No runtime interoperability result. |
| PLG-03 — Photoshop UXP 플러그인 호환 평가 | Checks one Photoshop panel and one action flow, their required layer model and unsupported API surface. No Photoshop execution result. |

## Checked compatibility matrix

| Adobe sample and prerequisites documented by Adobe | Host APIs and behavior to preserve | Direct in Cut Studio | Verified native alternative and what remains unsupported |
| --- | --- | --- | --- |
| **Premiere quick starter: Application Info panel.** [Starter tutorial](https://developer.adobe.com/premiere/uxp/plugins/), [manifest](https://developer.adobe.com/premiere/uxp/plugins/concepts/manifest/), [Premiere API entry and active sequence](https://developer.adobe.com/premiere/uxp/ppro-reference/). Premiere ≥25.6 and UDT ≥2.2 for the tutorial, Developer Mode/restart, matching Premiere host/manifest v5 panel entry and an open project/sequence. | Premiere injects the `premierepro` module and exposes `Project.getActiveProject()` and the project's `getActiveSequence()`. The panel is hosted and populated on demand. Active focus and sequence identity are host state. | **Unsupported.** No Premiere UXP runtime, panel lifecycle, module, live Premiere Project or Sequence objects. | **Partial read-only substitute:** the native timeline and loopback stdio MCP use an explicitly selected, revisioned **saved Cut Studio** project. A one-frame range query against an ordinary local project returned timing/dimensions and created no job. Does not report unsaved Adobe focus, sequence changes/events, Premiere project GUID, bin import or undoable `executeTransaction`. That write surface is a separate Premiere host requirement, not covered by read-only MCP. |
| **Photoshop Rename Layers panel.** [Starter/manifest excerpt](https://developer.adobe.com/photoshop/uxp/2022/guides/getting-started/creating-your-first-plugin/), [editing tutorial](https://developer.adobe.com/photoshop/uxp/2022/guides/getting-started/editing-the-document/). Photoshop ≥23 for this tutorial, UDT in Developer Mode, Photoshop host and active sample document with layers. This historical starter shows manifest **v4**; API v2 modal rules are distinct from the manifest revision. | Uses `photoshop.app.activeDocument.layers`, reads `Layer.name` and `Layer.opacity`, and writes names inside `core.executeAsModal`. The corrected example avoids appending the opacity suffix repeatedly. | **Unsupported.** No Photoshop DOM, UXP panel, active document object, host-managed modal/history context or writable Photoshop layer object. | **Manual bounded substitute:** native Layers pane renames an explicit Cut Studio visual track and persists it; raster PSD reader preserves supported layer names/opacity/order/visibility/offsets. No advertised batch opacity-suffix rename, recursive Photoshop layer updates, text/vector/adjustment object API or Adobe save-back. Native project save and Photoshop DOM mutations are different operations. |
| **Photoshop API example: hide active layer.** [Action descriptors and hide example](https://developer.adobe.com/photoshop/uxp/ps_reference/media/batchplay/), [modal scope](https://developer.adobe.com/photoshop/uxp/2022/ps-reference/media/executeasmodal). A compatible Photoshop UXP/API-v2 runtime and open document with a selected layer; state-changing execution requires `executeAsModal`. Using the documented developer-panel setup above also requires UDT. | `photoshop.action.batchPlay` dispatches actionJSON, resolves current document/layer references in the Photoshop DOM, and reports command success or failure. No active document is an error. | **Unsupported.** No actionJSON dispatcher, selected Photoshop-layer resolver, modal history or general ATN playback, including file/URL steps. | **Manual bounded substitute:** hide a selected native visual group via the Layers pane. Preview and decoded H.264 reveal the lower track and the hidden state survives save/reopen. Separately, ATN inspection displays bounded metadata only: no application, execution, file/URL resolving or native command translation. ATN inspection is not required to hide a Cut Studio track. |

**Prerequisite distinction.** The version floors above are for the linked
examples, not blanket cross-version support. A host-side test would need the
named Adobe application and compatible UDT/Developer Mode, the matching
host and actual sample manifest, isolated owned media/documents, and measured
opening, selection, errors, undo, document save/reopen and output. For
third-party claims one representative bundle, version, license and exact
extension points would need approval and individual host-side verification.
An inert manifest or the visual similarity of HTML is insufficient. Adobe's
[packaging guide](https://developer.adobe.com/uxp/guides/how-to/distribution/package/)
also distinguishes a host-targeted CCX installer from normal media/data.

## What was inspected in Cut Studio

- `server.py`: fixed static asset routes, explicit media suffixes,
  built-in effect allowlist, native project validation and FFmpeg rendering.
  No Adobe package/manifest/entrypoint loader. External effect markers can
  be reported by native project inspection; the normalizer is not a
  promise to preserve arbitrary foreign plug-in properties.
- `project_package.py` dependency gate rejects plug-in references in
  portable packaging. `visual_presets.py` accepts its own data-only,
  versioned schema; the strict preset-check path rejects foreign settings
  and effects. No general claim that any possible foreign byte stream is
  validated by every app endpoint.
- `static/editor.js` layer rows act on native tracks/clips; the PSD
  reader and layered export touch only the tested raster subset. Browser
  `static/atn-inspect.js` is a bounded read-only inspector.
- `cutstudio_mcp.py` and `mcp_read_store.py` operate on validated local
  project snapshots, not Adobe DOM/UXP. Preview plans are not edit actions.

## Reproduce the local evidence

Use an isolated checkout at the baseline or this docs/test commit having
local Chrome, bundled QA demo fixtures, Node, Python, FFmpeg and the
existing optional MCP test venv. Point `CUT_MCP_TEST_PYTHON` at that venv
(the project documents the opt-in SDK requirements). Tests use temporary
loopback stores. Unset `CUT_STUDIO_EXTERNAL_ATN` so no external sample is
read. No change to Adobe versions or test installs is required.

```sh
export PATH="/opt/homebrew/bin:/usr/bin:/bin:$PATH"
export CUT_STUDIO_QA_LOOPBACK_ONLY=1
export CUT_MCP_TEST_PYTHON=/path/to/existing/mcp/venv/bin/python
unset CUT_STUDIO_EXTERNAL_ATN
node qa/test_mcp_range_plan_browser.cjs
node qa/test_layer_groups_browser.cjs
node qa/test_atn_inspection_browser.cjs
PYTHONPATH=. python3 -B qa/psd_layers_check.py
node qa/test_adobe_uxp_boundary_browser.cjs
```

The latter uses plain inert labels named with several foreign extensions,
a test-only manifest shape (no entry code), an unsupported preset effect,
and a plug-in reference marker on a temporary project copy. The tested
ingress routes reject them, and the temporary project/media/export
inventory is unchanged. Tests run neither Adobe nor foreign plug-in code.

**Verdict:** Analysis-only for external host interoperability; the
matrix's alternatives are verified only through native Cut Studio
primitives and synthetic data. Direct Adobe execution is unsupported.
Do not count the assessed native substitutes as a Photoshop/Premiere
runtime, or expand these three cases to CEP, ExtendScript, native binary
effects, or all third-party UXP packages.

## Premiere manifest-only checker

The Exchange menu's **Inspect Premiere UXP manifest** accepts one small JSON declaration using the simple Premiere v5 shape in the [Adobe manifest reference](https://developer.adobe.com/premiere/uxp/plugins/concepts/manifest/). It counts panels and commands and describes the declared local-file/network permission categories without exposing names, entry files or domains. It does not validate installability, availability of Adobe APIs or safety. The displayed saved Cut Studio timeline reader is a separate partial alternative for reading timeline data, not a plugin replacement. Multi-host, Photoshop, addon, archive, and extended manifest shapes are not inspected by this checker. No Adobe host is used.

## Photoshop manifest-only checker

A separate **Inspect Photoshop UXP manifest** choice accepts one small single-host `PS` v4 or v5 declaration, following the [Photoshop manifest documentation](https://developer.adobe.com/photoshop/uxp/2022/guides/uxp-guide/uxp-misc/manifest-v4/photoshop-manifest/) and the [Adobe migration reference](https://developer.adobe.com/uxp/migration-center/uxp-for-cep-devs/technical-migration-guide/). It reports counts, explicit manifest/API version declarations (never an inferred API default), and bounded v5 permission categories only. The shown manual native Layers alternative is not a Photoshop DOM or batchPlay implementation. Extended shapes, multiple hosts, permission declarations in v4, arbitrary host data, archive and addon declarations are refused. Neither checker opens an entry file, grants permissions, installs or executes a plugin.
