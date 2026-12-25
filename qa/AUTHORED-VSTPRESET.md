# Inert authored VST3 preset file subset (AUD-10 partial)

`authored_vstpreset.py` independently implements a very narrow standard VST3
preset container for the app-authored **controller proof processor** only, not
its controller class and not arbitrary VST/AU effects. It uses only Python's
stdlib and public format facts. No SDK source, vendor preset, copyrighted media,
plug-in binary or additional dependency is copied, fetched, loaded or executed.

Primary references (read-only reviewed, no SDK clone/download):

- [Steinberg developer portal: Preset Format](https://steinbergmedia.github.io/vst3_dev_portal/pages/Technical%2BDocumentation/Locations%2BFormat/Preset%2BFormat.html).
- [Official SDK 3.8.1 preset container implementation, revision 586dc5e6c8012c3e4b01c79389375cbe96bdb1da](https://github.com/steinbergmedia/vst3_public_sdk/blob/586dc5e6c8012c3e4b01c79389375cbe96bdb1da/source/vst/vstpresetfile.cpp) and [same revision MIT license](https://github.com/steinbergmedia/vst3_public_sdk/blob/586dc5e6c8012c3e4b01c79389375cbe96bdb1da/LICENSE.txt).
- [Official PresetFile reference](https://steinbergmedia.github.io/vst3_doc/vstsdk/classSteinberg_1_1Vst_1_1PresetFile.html) identifies the processor class ID; [FUID reference](https://steinbergmedia.github.io/vst3_doc/base/classSteinberg_1_1FUID.html) and [previously approved C ABI revision 93a116f7c6c52a317ec3aaee9b13789068b5234e](https://github.com/steinbergmedia/vst3_c_api/blob/93a116f7c6c52a317ec3aaee9b13789068b5234e/vst3_c_api.h) identify the ASCII FUID/non-Windows byte representation.

The accepted exact 112-byte v1 subset has 48-byte header, component chunk
at 48 and controller chunk at 56 (both eight bytes), directory at 64, two
20-byte entries in that order. Integer fields are little-endian. The processor
ID is `91D09C91CA16480CBBA784211956D903`, from the existing app-authored
`qa/vst3-controller-proof/gain.c`; the controller ID ends in 904 and is refused.
Only matching CSG1/CSE1 states for ordinals 1–4 and three zero bytes after each
ordinal are allowed. Both records must describe the same authored gain step.
No general container parser: other class/version/count/order, unknown/duplicate
chunks, Info/XML/Prog, offsets or lengths outside exact scope, truncation, gaps,
overlap, padding, trailing bytes, unmatched controller state are refused. No
best-effort repair, fallback, XML/opaque vendor-state processing, application,
parameter edit, plug-in registration, host compatibility or approval is implied.

Explicit local bytes-only command examples (not an actual CLI witness run):

```
python3 -B authored_vstpreset.py write 1 --approve-authored-preset-write > authored-gain.vstpreset
python3 -B authored_vstpreset.py inspect EXACT_SHA256 --approve-authored-preset-inspect < authored-gain.vstpreset
```

The caller is responsible for its shell redirection destination. The codec
accepts no path, uses no file access for input/output, writes only canonical
bytes to stdout for the first command, and reports inspection JSON only for
112 exact bytes with an externally supplied expected SHA. Missing approval,
wrong digest or unsupported bytes refuse without publishing a result. The
codec does not grant permission to load or apply anything. No production
editor/MCP route or generic hosting is enabled. No external preset serializer
or external host has been run. A later explicit actual reference roundtrip
would be separate acceptance and is not necessary to claim this inert authored
subset only.

Pure tests use four independent literal fixture layouts and test strict refusal,
exact state read/write parity, and the actual CLI argument path via in-memory
streams. No actual CLI process, file writes, external vendor data, controller,
plug-in or media execution occurs during these tests:

```
PYTHONPATH=.:qa python3 -B -m unittest qa.test_authored_vstpreset
```

## Optional isolated CLI witness (source-only, not yet run)

In an explicitly approved quiet window, only the exact reviewed local codec
source SHA-256 `8a49f0f260872a3f0d871418245089526149026a6db7d65aa7c10cdb8cf959a5`
is read from a canonical owner-controlled disposable worktree. The witness
launches the fixed trusted local CPython 3.13.3 with `-I -S -B` and embeds the
verified source bytes directly, rather than reopening a script path in the
child. It supplies only bounded stdin bytes and fixed CLI arguments; stdout
and stderr are bounded and checked, no preset files are created. Each of four
independent literal fixtures must be written and inspected byte-exactly, and
six refusal cases must emit only the fixed error (missing write/inspect
approval, wrong input digest, wrong processor ID, mismatched states, trailing
byte). No SDK imports, third-party modules, plugin, host, project or media.
The parent checks the pinned source again after all children. This is an
actual CLI code-path witness, not external serializer/host acceptance.

```sh
CUT_STUDIO_QA_AUTHORED_VSTPRESET_CLI_WITNESS=1 /opt/homebrew/bin/python3 -I -S -B qa/authored_vstpreset_cli_witness.py --approve-authored-preset-cli-witness
```

Do not run without separate approval. The compact witness tests mock every
subprocess and validate exact arguments, fixed fixtures, observation checks
and approval refusal; they do not launch the CLI. No actual subprocess witness
has been performed in this source commit.

```sh
PYTHONPATH=.:qa python3 -B -m unittest qa.test_authored_vstpreset_cli_witness
```
