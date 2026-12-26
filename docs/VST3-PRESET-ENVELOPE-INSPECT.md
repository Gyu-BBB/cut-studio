# Explicit VST3 component preset envelope / A-B comparison (AUD-10 partial)

This distinct local read-only editor feature is not the existing fixed
authored 112-byte fixture codec, parameter snapshot, package static loader
or third-party processor host. It lets a user select one or two local
.vstpreset files and inspect the processor class declaration, exact known
chunk inventory, byte sizes and SHA256, and compare matching-class opaque
state bytes. No plug-in selection, scanning, loading, state interpretation,
preset application, media output, registry/project mutation or approval.

Primary references reviewed read-only:

- [Steinberg developer portal preset format](https://steinbergmedia.github.io/vst3_dev_portal/pages/Technical%2BDocumentation/Locations%2BFormat/Preset%2BFormat.html):
  48-byte header and terminal chunk directory with bounded integer offsets.
- [Official SDK preset file implementation at immutable
  586dc5e6c8012c3e4b01c79389375cbe96bdb1da](https://github.com/steinbergmedia/vst3_public_sdk/blob/586dc5e6c8012c3e4b01c79389375cbe96bdb1da/source/vst/vstpresetfile.cpp):
  v1, little-endian sizes, component/controller/metadata chunk IDs, ordinary
  component-preset serialization order; empty controller state can occur.
- [Official PresetFile class reference](https://steinbergmedia.github.io/vst3_doc/vstsdk/classSteinberg_1_1Vst_1_1PresetFile.html):
  header class is processor part, not controller ID. No third-party SDK
  code, external vendor preset or runtime is imported or redistributed.

The closed subset accepts nonzero ASCII uppercase 32-hex processor class
declaration; v1, one mandatory nonempty Comp, optional Cont (including
zero bytes), optional nonempty Info, in ordinary contiguous serialization
order. Strict exact list EOF, no unknown/duplicate kinds, absent component,
program data, gaps/overlaps, negative or invalid size, trailing bytes or
alternative format. This intentionally refuses some potentially valid SDK
variants rather than speculate. All opaque bodies, including Info XML, remain
uninterpreted bytes. Exact byte comparison, not matching hash alone, decides
server per-chunk status; opaque state match excludes Info, and differing
declared classes are not comparable as state. Processor class declaration
is not verification of actual plugin identity or vendor/host compatibility.

POST /api/exchange/vst3-preset-envelope is local existing authority scoped,
single bounded request (2MiB/file, <=4MiB+12 framing, no file paths), strict
octet-stream binary V3P1 frame with little endian unsigned A and B lengths;
B length zero means absent. Optional exact expected-processor header is
the operator's declaration only, reports match or mismatch, no authorization.
Closed result shows only IDs, fixed kinds, lengths, SHA256, closed comparison
status and explicit false capability flags. No path/name/raw state/body
or XML serialized in response, no persistent output or state. Bad request
reports generic refusal, concurrent request refused. The prior plugin and
preset routes are unchanged.

Separate localized details panel beside media toolbar: explicitly choose A
(and optional B), optional expected class, click inspect/compare. Browser
captures exact selected File bytes in memory and local SHA, sends to local
endpoint, rejects stale selection, malformed response/chunk totals and
file hash or closed flag mismatch. Render only text, no markup from state
or file names, no writes. No automatic application or open of a preset.
No actual generic VST3/AU runtime, external preset compatibility, worker or
host execution is claimed; AUD-10 remains incomplete.

Pure independent synthetic wire/dispatch tests 4/4 and mocked mounted UI
tests 3/3 passed. Positive component/empty controller/Info, exact state and
metadata comparisons, different class, omitted chunks, wrong expected ID,
malformed lengths/offset/IDs/chunks/EOF, refusal/gate and no file access;
UI explicit file and bilingual action, closed response and stale refusal.
No live HTTP, browser, installation, plugin/host or media processing run.
