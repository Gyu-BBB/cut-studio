# QA04: combined pre-assembly readiness

A trusted operator with existing Apple inspection tools can check one
explicit local v2 source ZIP, exact revision, runtime manifest, runtime
directory and declared destination version before private assembly.

```sh
python3 -B offline_install_preflight.py /absolute/source.zip SOURCE_SHA REVISION \
  /absolute/runtime /absolute/manifest.json MANIFEST_SHA 13.3.1
```

This read-only command ties together the existing exact source archive,
static runtime closure/provenance and combined deployment floor checks.
It checks the launcher's distinct adjacent FFmpeg/FFprobe role paths and
refuses case/Unicode collisions in declared runtime files and their parent
prefixes. Unreferenced empty directories are not checked for portability.
Below-floor and blocked results exit 1. The normal assembler and receipt
schema are unchanged; this is an optional pre-assembly decision aid, not
an installer or a mandatory enforcement gate. No runtime, source extraction,
installation, license certification, publication or destination-host
measurement is performed. A clean destination and independent editing
workflows still require separate evidence.

Synthetic unit fixture prepared: exact source/manifest/revision binding,
above/below floor, role adjacency, portable-path refusal, no output creation.
No actual run or runtime/host installation is claimed.
