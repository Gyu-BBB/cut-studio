# FX-05 / PLG-04 · Scoped real Frei0r compatibility: Invert0r

This optional path uses **one real third-party Frei0r module**: the exact
Invert0r arm64 bundle of the preinstalled Homebrew core Frei0r 2.3.3
build listed below. It is not the app-owned C neutral/monochrome/contrast
worker, does not install software, and ships neither a third-party binary
nor its source. It does not load other plugin names or accept paths.

An operator in a trusted Cut Studio checkout can register the already
installed fixed build explicitly by running:

    python3 -B frei0r_local.py --register

The registration validates the fixed Homebrew Cellar package version,
arm64 bottled receipt, Mach-O type, size, and exact bundle digest:
a0f99fa9004a7d50ff7b6c34805c6efdb199179d0e9330b266dd8f6d48b25dff.
A missing, newer/different, or modified package is deliberately unavailable.
Only a private local receipt is created; the Homebrew bundle is not
modified or copied into the project. Registration is separate from the
browser and will not overwrite a prior receipt. This checksum identifies
this tested local build; it is not a system or vendor signature.

Open the PNG in the Media source monitor, expand **Native image copy**,
choose **Frei0r Invert0r · Invert RGB**, then **Add a copy to Media**.
The independent Invert0r registration does not require the optional
app-owned tone worker build. Input must meet the strict local RGB/RGBA
8-bit PNG reader’s requirements, with both sides divisible by eight,
8–512 pixels, and no conflicting ICC/format signal. The resulting PNG
is separate, can be inserted and edited on the timeline, and preserves
every alpha value and the standard sRGB marker when present. The
original and project disk file are untouched until the person saves
their own project. It is not a reversible timeline effect instance.

The parent validates the local registration, snapshots the fixed bundle
bytes and app-owned worker code, and invokes its own child in a private
directory with a minimally set environment and bounded raw RGBA streams.
The child uses one absolute-library load, verifies the exact ABI, plugin
name, version, zero parameters and RGBA format, and allocates properly
aligned distinct input/output frame buffers. It does not use FFmpeg's
Frei0r loader: FFmpeg's source includes fallback searches in other
locations. The parent adopts output only on a clean exit, zero stderr,
the expected byte length, exact RGB complement, and unchanged alpha.
Crash, timeout, missing/corrupt receipt or output contract failure
produces no asset. This is a process boundary, **not an operating-system
sandbox**, generic plugin scanner, Adobe ABI, or arbitrary code runner.
The operator and local checkout share the same OS account; this path
trusts that account, the explicitly reviewed ABI and its pinned bundle.
The receipt is not a defense against an attacker who controls the app source.

Primary implementation references:
- [Frei0r v2.3.3 API header](https://github.com/dyne/frei0r/blob/v2.3.3/include/frei0r.h)
- [Frei0r v2.3.3 Invert0r source](https://github.com/dyne/frei0r/blob/v2.3.3/src/filter/invert0r/invert0r.c)
- [FFmpeg Frei0r lookup implementation](https://www.ffmpeg.org/doxygen/trunk/vf__frei0r_8c_source.html)

Mac validation in a disposable checkout with this exact already installed
bundle:

    PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin nice -n 12 python3 -B -m unittest qa.test_frei0r_local qa.test_native_tone
    PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 nice -n 12 node qa/test_frei0r_invert_browser.cjs

The actual test loads the installed third-party effect only after explicit
registration and independently decodes all 64 RGBA pixels, including
opaque, partial and transparent alpha. It checks source/project bytes,
reopen and insertion, missing and mismatched registration, inappropriate
dimensions, and rejection of an extra plugin path field. Unit-injected
nonzero/signal exits with complete output, truncated output, stderr,
changed alpha and wrong colors are rejected. No third-party code is
downloaded or installed by these tests.
