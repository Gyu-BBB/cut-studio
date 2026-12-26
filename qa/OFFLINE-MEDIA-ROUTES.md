# Opt-in offline media route inventory (QA-04 partial)

The ordinary Finder launcher and workspace startup decisions remain unchanged:
`launcher_preflight.evaluate()` requires **libx264 and aac**. The explicit
H.264 VideoToolbox ordinary MP4 export introduced in the separate encode policy
does not replace that requirement. This diagnostic deliberately does not
launch a hardware-only editor or alter any encoding path.

The explicit Finder dependency check and `--offline-toolchain-check` now
show the same route catalog in Korean, separately identifying basic
requirements, optional routes, missing exact names, unknown queries and the
existing 32×32 H.264/AAC smoke outcome. The report adds VideoToolbox HEVC,
ProRes MOV, 24-bit WAV, float PCM audio stems with 24-bit master, and PNG/TIFF sequence component floors. These diagnostic
queries do not change the existing startup/check exit decision; a listed
optional route is not verified as executable.

For an already prepared, trusted local ffmpeg/ffprobe pair, run:

```
/absolute/python3 -B offline_media_routes.py /absolute/media-tools/bin
```

The folder must contain the two explicitly selected executable files. No PATH
fallback, installation, compilation, network request, test media, project
access or media encoding occurs. The diagnostic executes those trusted tools
only for versions and native inventory lists (encoders, decoders, filters,
demuxers/muxers, input devices and input/output protocols). Same-version
responses are mandatory. The JSON provides exact named components and a
per-route `namedComponentsListed`, `blockedByUnlistedComponent`, or
`inventoryUnknown` result. A failed list is unknown, not proof of absence.
Exit 0 means inventory acquisition succeeded, **not** that the app can launch.
A route's components are a first floor, not exhaustive dependency or parameter
validation, media acceptance, actual hardware execution, independent runtime,
license or redistribution proof. Actual FFprobe demuxing is not proven here.

Known source paths at the time of writing:

- `launcher_preflight.py` quick check: software x264/AAC; detailed check
  additionally makes a tiny in-memory MP4 with color/sine and probes it.
- `server.py:EXPORT_PROFILES`: default native ordinary MP4 is x264 even after
  the explicit ordinary SDR 720/1080p30 VideoToolbox choice. That choice uses
  `encode_policy.py` and rejects unsupported cases, does not fallback.
- `server.py:standard_proxy_codec_args` is shared by native and approved MCP
  short H.264 proxy routes: x264, ultrafast, CRF24, scaled and audio AAC.
  Current standard MP4 proxy, exact-long clock paths and native WebM timing
  still use this helper. The new report names only the standard MP4 H264/AAC
  case; it does not mark WebM/long-source clock support or hardware proxies.
- `server.py:store_media/browser_video_preview_args` imports and generates a
  derivative for formats not directly browser playable (e.g. ProRes/PCM MOV),
  using x264/ultrafast and AAC-LC. Native H264/AAC MP4 normally skips that
  particular derivative; this is not blanket import compatibility.
- Other special paths remain x264 (`fractional_project.py`, `hdr_color.py`,
  `rec709_hard_cuts.py`, `rec709_trim_crop.py`, `frei0r_video.py`), or x265
  (`hdr10_crop.py`, software HEVC policy). Rendered titles need drawtext, and
  HDR conversion needs zscale/tonemap. Packages, MCP, additional native or
  plug-in operations are not certified by this diagnostic.

A minimal x264-free build may list VideoToolbox and still be refused by the
existing launcher. A future hardware proxy/preview option requires distinct
user consent and persistent provenance for the proxy's encoder, a bounded
input profile, AV clock/source parity, quality evidence, and no silent reuse
of a differently encoded existing proxy. Do not change the shared
`standard_proxy_codec_args` globally: it would change long-clock and MCP
approved outputs. Native import derivatives have transactional cleanup and
must not publish a different preview as equivalent without proof. The next
real hardware-only launcher lane needs all automatic derivatives either
explicitly supported or safely refused, not merely a bypassed quick check.

Earlier read-only actual Mac inventory check (previous catalog): installed FFmpeg/FFprobe 7.1.1, seven
named inventory queries and two versions all returned successfully, 204
encoders, 519 decoders, 492 filters, 363 demuxers, 180 muxers, three input
devices, 38 input and 30 output protocols. All named route floors were listed.
This installed Homebrew pair is **not** the portable runtime candidate.
Synthetic inventory tests distinguish an x264-free hardware build, an unknown
query, exact names and failure handling. No heavy compile, render, download,
installation or live editor change was performed. See
`qa/OFFLINE-RUNTIME-ACQUISITION.md` for separate source and license preparation.

Update: the explicit short native hardware proxy lane is now implemented (see
`qa/H264-HARDWARE-PROXY.md`). It is a separate opt-in cache and route, not an
x264 replacement for standard proxy or automatic browser-import preview.


The strict diagnostic table parser follows the official FFmpeg
[n7.1.6](https://github.com/FFmpeg/FFmpeg/blob/n7.1.6/fftools/opt_common.c)
and [n9.1](https://github.com/FFmpeg/FFmpeg/blob/n9.1/fftools/opt_common.c)
listing formats. A malformed/oversized/unrecognized table is unknown.
Source-only mocked checks cover these cases; the new report has not been
executed against actual tools or a clean macOS installation.

QA-04 remains partial: the dependency-free clean-runner backend proof did not
reach its workflows (hosted run 51914768345, job 160507976801, offline Brew
install rejected with nestedSandbox/permission). This report does not bypass
that isolation or change it. FFmpeg's official [download page](https://ffmpeg.org/download.html)
provides source and links to separately distributed binaries; its linked
macOS build does not establish a complete native Apple Silicon distribution
for this application. `libx264` is part of the current default route; FFmpeg's
[licensing guidance](https://ffmpeg.org/legal.html) requires separate scrutiny
of enabled components and corresponding source redistribution. An independent
verified runtime and distribution rights remain distinct acceptance work.

## Installed-pair guarded diagnostic: bounded refusal (not acceptance)

At exact reviewed commit `26510c1829bc6ae69b7b855650fd1505e52c8ea5`,
the explicit installed-pair diagnostic exited 1 in approximately 0.188 s.
The bounded result was `status=proofRefused`, `parentPhase=childExit`,
`childExitClass=nonzero`, `childExitObservedBeforeCleanup=true`,
`childStageEvidence={complete:false,lastChildStage:null,sequenceValid:true}`,
and `proof=null`. The owned process group was gone and the owned temporary
marker and directory were removed. The first child bootstrap marker was
never reached. This locates the refusal before that marker (sandbox,
execution or Python startup), but does not establish the precise cause.
There is no verified actual FFmpeg route listing or 32×32 output from this
new diagnostic.

Do not repeat this Mac lane or weaken the existing Seatbelt/ownership,
resource, source, or interpreter guards to make it pass. The earlier
disposable Mac runner offline Homebrew installation refusal is a separate
blocked lane; neither is an independent dependency-free Mac installation.
The source-only capability matrix remains useful, but QA-04 remains partial.
