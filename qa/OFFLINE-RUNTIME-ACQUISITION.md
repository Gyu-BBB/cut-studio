# ARM64 portable runtime acquisition and migration plan (QA04, 2026-12-24)

This is a proposed private acquisition/build plan from upstream release metadata.
No source or binary archive was downloaded, no compiler was invoked, no
redistribution rights were certified, and no current editor launch or renderer
policy is altered. QA04 remains partial.

## Concrete inputs

The previously tested Homebrew FFmpeg is 7.1.1 with GPL/version3 and numerous
external libraries enabled, and is not an independently relocatable build.
Do not copy it into a distribution.

### Python

Start with the non-free-threaded Astral CPython 3.13.18,
`aarch64-apple-darwin`, immutable release tag `20261215` (the published
release metadata associates it with signed commit `e71e642`). Choose
the complete archive for the exact build metadata, not only the smaller
installer payload. The asset page publishes the following SHA-256 values
(checked as metadata, not downloaded bytes):

| Artifact | Published SHA-256 |
|---|---|
| [install-only archive](https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.13.18%2B20261215-aarch64-apple-darwin-install_only.tar.gz) | `181427362c2020b901e316118aecf7f1c8960a5cba34981c597e2dde35b01793` |
| [full pgo+lto archive](https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.13.18%2B20261215-aarch64-apple-darwin-pgo%2Blto-full.tar.zst) | `6ad47cac88184b0b23167ac7554c3a11f73f455c0df8420f4c32ec18a992759a` |

Sources: [upstream release assets](https://github.com/astral-sh/python-build-standalone/releases/expanded_assets/20261215),
[full archive schema and metadata](https://gregoryszorc.com/docs/python-build-standalone/stable/distributions.html),
[runtime/licensing notes](https://gregoryszorc.com/docs/python-build-standalone/stable/running.html),
[CPython 3.13.18 source release](https://www.python.org/downloads/release/python-31318/),
[Python license](https://docs.python.org/3.13/license.html).
Retain notices, PSF license, changes summary if applicable, and license,
source/build recipes for identified dependent components from `PYTHON.json`
and the pinned build scripts. Do not treat Astral's MPL source-repository
license as the entire binary's license. Astral documents that 3.10+ avoids
GDBM/readline GPL linkages, but dependency/extension licensing still needs
individual review. Corresponding source for this runtime is CPython **plus**
actual dependency sources, exact build recipe/patches and metadata, not a
generic CPython tarball alone.

The full archive contains a `python/install/` tree, `PYTHON.json` and build
objects. Only select the install tree and verified provenance files for the
runtime. Do not pass build object files as executable dynamic modules to
the current ARM64 closure checker. Independently inspect archive members
before extraction, keep staging owner-private, reject path escapes/special
files, and explicitly review symlink targets. The current manifest checker
rejects symlinks/hardlinks: select the real `python3.13` entry and normalize
only necessary in-tree aliases (no arbitrary dereference). Record exact
changed paths and hashes. Importing extensions and checking relative install
locations on a relocated tree remains essential.

### FFmpeg

Select patch release **7.1.6** (December 1, 2026, same 7.1 family as the
existing functional QA, to reduce compatibility variables). The official
[download page](https://www.ffmpeg.org/download.html) describes its
authentication procedure. Prospective operator inputs:
- [source tarball](https://ffmpeg.org/releases/ffmpeg-7.1.6.tar.xz)
- [PGP signature](https://ffmpeg.org/releases/ffmpeg-7.1.6.tar.xz.asc)
- [additional PQ signature](https://ffmpeg.org/releases/ffmpeg-7.1.6.tar.xz.pq.asc)

Use an isolated keyring and validate the official signing fingerprints
(PGP `FCF986EA15E6E293A5644F10B4322F04D67658D8`; for the additional signature:
`99669C49693683D51F174FE0D9E84915F5C2A536F5C0DA70FB8DCBD8AA8C4B3D` and
`547721479F80449E77748C0235116A1F8A73D9ECA98673B90E4E39347D229989`).
The official download page gives verification commands; do not assume an
unsigned hash from a mirror is equivalent. Record exact source archive SHA-256
**after** signature verification; that binary-byte evidence is not available today.

Choose dynamic shared FFmpeg libraries. Building static FFmpeg for ease of
copying does not by itself satisfy LGPL conditions; the project's own
[licensing checklist](https://ffmpeg.org/legal.html) recommends dynamic
linkage and avoiding GPL/nonfree additions, providing matching source and build
configuration, proper public attribution and permissions. For a different
static/linking approach, obtain specialist license review and supply any
required relinking materials. Neither this plan nor a positive header
diagnostic is legal advice or patent clearance. H.264/HEVC patent conditions,
platform SDK terms and every additional dependency must be considered.

The [n7.1.6 configure source](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n7.1.6/configure)
defines the generated config-header contract and controls for the initial
build. This source-only command prints the proposed argument list; it does
not run configure:

```sh
python3 -B offline_ffmpeg_candidate.py plan
```

On a separately approved Apple Silicon build host with existing Xcode/SDK,
pin compiler/SDK version, deployment target, locale and source archive hash.
Use an isolated empty workspace, a network-disabled build environment without
Homebrew discovery, and exact recorded configure arguments from the plan.
The proposed dynamic library install names use `@rpath`; the executable
search path is relative to its directory. Use a private DESTDIR for installation
and never install into the nominal fixed prefix. Before compiling, inspect the
generated headers:

```sh
python3 -B offline_ffmpeg_candidate.py check-headers \
  /canonical/build/config.h /canonical/build/config_components.h
```

The diagnostic is **read-only/no executable invocation**. It checks literal
generated macro declarations for ARM64, LGPL-oriented configuration,
shared/not static, no network or autodiscovery, core native codecs and
VideoToolbox, and no external lib* enabled in this narrow initial candidate.
It explicitly reports legacy editor capability gaps. A match does not
authenticate the headers or prove resulting binary behavior; a missing,
unknown or incompatible key is refused. The source recipe is not yet
configured/compiled, so compiler feasibility remains untested. Go to
`make -j2` only when the host is genuinely idle and the operator approves
the build; retain exact configure output, build log, patch diff and source
archive. Run static closure after private installation. Confirm load commands
do not contain the build path. FFmpeg's usual versioned dylib aliases are
not automatically portable: audit and materialize only exact load-target
filenames without symlinks/duplicate candidates, then recheck signatures
after any install-name changes. Do not suppress resource guards.

## Current editor blockers and exact next functional work

A positive minimal candidate cannot launch the current application unchanged.
The default required H.264 software encoder is GPL `libx264` in
`launcher_preflight.py`. The initial profile instead targets
`h264_videotoolbox` plus native AAC, explicitly not an interchangeable
software-encoder claim. No fallback is permitted. Audit these paths separately:

| Current code path | Migration/validation needed |
|---|---|
| `launcher_preflight.py`, `server.py` | Explicit opt-in local profile for basic H.264/AAC and proxy creation; actual native VideoToolbox smoke test plus render/decode/PTS/PCM verification. Never change default x264 behavior. |
| `fractional_project.py`, `rec709_hard_cuts.py`, `rec709_trim_crop.py`, `hdr_color.py`, `frei0r_video.py` | Specific x264 options (CRF, presets, lossless QP, color tags) are not directly equivalent. Keep them unavailable in the new profile until independent replacement proofs pass. |
| `mcp_approved_output_preset.py`, `cutstudio_mcp.py`, `hardware_diagnostics.py` | Existing approved codec contract explicitly identifies libx264. Introduce distinct validated capability rather than changing an approved encoder silently. |
| `encode_policy.py`, `hdr10_crop.py` | Software HEVC requires libx265; hardware HEVC is separate. No automatic fallback when software path is unavailable. |
| `title_typography.py` | drawtext needs external FreeType/HarfBuzz in upstream configure. Separate pinned/legally reviewed builds for text; no claim minimal profile supports it. |
| `hdr_color.py` | zscale requires libzimg. Native tonemap alone does not substitute the entire verified PQ/HLG graph. Source and license review for libzimg remains separate. |

These are known blockers from current code, not a complete codec/filter matrix.
No future capability is considered verified until an explicit actual
runtime test succeeds.

After both real inputs are reviewed and built, prepare a private runtime
tree: include actual Python installation and media tools, dependency and
license artifacts, exact build configuration and corresponding sources.
Create the complete existing ARM64 manifest including every explicit Python
extension context; verify transitive Mach-O closure with
`offline_runtime_manifest.py`, then private assembly and stock-Mac bootstrap
verification. Finally use a **different clean Apple Silicon macOS test
environment without Homebrew/Xcode or user files**: restore the immutable
assembly into a distinct absolute directory, use a clean environment and
system-only PATH, deny external network, validate Python stdlib imports and
runtime origin, actual tool loading/smoke, user-facing launch, project
save/reload, real imported media and exported PNG/PSD/video in every
supported profile. Report every blocked path; license/patent/signing review
and actual clean-host test gates remain independent.
