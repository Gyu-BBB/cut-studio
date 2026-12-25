# Class-bound data-only VST3 parameter snapshot interchange (AUD-10 partial)

The existing `audio_plugin_parameter_contract.py` supports operator-declared
normalized parameter metadata and bounded change lists. The new independent
`audio_plugin_parameter_snapshot.py` adds portable canonical **complete declared
value snapshots** and a change-only transfer plan, explicitly bound to a
processor class so two classes in one VST3 bundle cannot be treated as the
same merely because their parameter IDs coincide. No existing declaration,
planner, plugin route, project or previously supported state is changed.

The exact uppercase 32-hex processor FUID follows the previously reviewed
[Steinberg FUID representation](https://steinbergmedia.github.io/vst3_doc/base/classSteinberg_1_1FUID.html)
and [official VST3 interface reference, SDK 3.8](https://steinbergmedia.github.io/vst3_doc/base/group__pluginBase.html).
The processor (not controller) class selection follows the
[official PresetFile reference](https://steinbergmedia.github.io/vst3_doc/vstsdk/classSteinberg_1_1Vst_1_1PresetFile.html).
The previously approved public C ABI header revision
[93a116f7c6c52a317ec3aaee9b13789068b5234e](https://github.com/steinbergmedia/vst3_c_api/blob/93a116f7c6c52a317ec3aaee9b13789068b5234e/vst3_c_api.h)
remains reference-only; no copied SDK code, vendor bytes or new downloads.
The snapshot JSON is Cut Studio-specific, not a VST3 standard preset format.

All input is explicitly **operator-declared**, not discovery or actual
plug-in state. Supply exact inventory and declaration SHA-256 pins, and the
selected processor FUID. Export canonical bytes with complete normalized
integer values, including read-only declarations; one value for every
parameter ID, no extra or duplicate rows. A separate external snapshot SHA
is required for import. Canonical bytes, class, inventory, declaration,
provenance and all values must match the validated input exactly. Wrong scope,
missing/duplicate/unknown IDs, floats, coercion, invalid values, unknown
fields, noncanonical data and unapproved input refuse without repair.

Comparison requires *both* independently pinned current and desired snapshot
bytes for the same selected class, inventory and declaration. Read-only value
differences refuse; writable changes are limited to the existing at most 32
exact normalized rational edits, no truncation or silent coercion. Equal
snapshots produce a no-op plan. The outer transfer digest includes the
processor FUID, class-bound current/desired snapshot pins and existing exact
planner changes. This does not authorize applying those edits. The class ID
and inventory are operator-provided pins, not verified against a bundle or
factory here. Actual parameter discovery, host compatibility, actual plugin
state, opaque program data, vendor preset import/export, AU, per-channel,
automation, worker execution and project mutation are not supported.

Bytes-only CLI uses explicit approval and stdin/stdout; no filesystem path or
plugin execution. `export` input is JSON `{declaration,values}`; `compare`
input is JSON `{declaration,current,desired}`, where `current` and `desired`
are the exact exported canonical ASCII JSON strings, not parsed/reserialized
objects. The operator supplies each external digest and the same scope pins:

```
python3 -B audio_plugin_parameter_snapshot.py export INVENTORY_SHA DECLARATION_SHA PROCESSOR_FUID --approve-data-only-parameter-snapshot
python3 -B audio_plugin_parameter_snapshot.py compare INVENTORY_SHA DECLARATION_SHA PROCESSOR_FUID CURRENT_SHA DESIRED_SHA --approve-data-only-parameter-snapshot
```

Only the new pure component is tested with synthetic declaration/value arrays
and in-memory CLI input/output, including canonical order, exact pins,
class/inventory/declaration mismatch, read-only refusal, bounds/coverage,
no-op and input immutability. No actual CLI process, host, SDK, plugin,
network, filesystem output, downloaded artifact or user data was exercised.

```
PYTHONPATH=.:qa python3 -B -m unittest qa.test_audio_plugin_parameter_snapshot
```

## Optional isolated CLI witness candidate (not yet executed)

Separate explicit quiet-window check uses only the exact trusted local CPython
3.13.3 isolated `-I -S -B` parent and child. The app-owned declaration planner
and new snapshot source SHA pins are checked before and after; embedded verified
source bytes compile in the child without adding a source or SDK directory to
its import path. No file output or caller path is supplied, all input is fixed
synthetic declaration/class/value JSON, not actual plug-in metadata. Independent
canonical expectations bind both snapshot digests, transfer hash and exact
rational edits. Two writes, two comparisons (including no-op) and nine refusal
cases (approval, class, coverage, stale digest, read-only, noncanonical bytes,
edit cap) require exact exit code, stdout and stderr.

```
CUT_STUDIO_QA_VST3_SNAPSHOT_CLI_WITNESS=1 /opt/homebrew/bin/python3 -I -S -B qa/vst3_parameter_snapshot_cli_witness.py --approve-vst3-snapshot-cli-witness
```

Thirteen tiny serial subprocesses with 3-second individual deadlines; run only
in a separate approved resource slot. The source-only tests mock all subprocess
calls; no actual process witness, plugin, host, network or media activity has
been performed in this commit.

```
PYTHONPATH=.:qa python3 -B -m unittest qa.test_vst3_parameter_snapshot_cli_witness qa.test_audio_plugin_parameter_snapshot
```
