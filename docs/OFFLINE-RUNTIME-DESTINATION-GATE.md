# QA-04: combined static closure and declared macOS floor

Before private assembly, a local operator can inspect an already-authorized
runtime bundle and exact manifest with a proposed macOS destination version:

```sh
python3 offline_runtime_manifest.py /absolute/runtime /absolute/manifest.json \
  --manifest-sha256 <approved-64-character-sha256> --destination-macos 13.3.1
```

The new optional gate binds the supplied manifest bytes, verifies the existing
static artifact/provenance/closure contract, and reads the minimum macOS target
from the same ARM64 load-command listing for each checked Mach-O. The highest
declared minimum includes libraries and explicitly reached modules, not just
three executable entrypoints. A destination below that floor exits with status
1. The original two-argument closure command remains unchanged.

A successful gate means the **declared** destination version is at least the
static combined floor. It does not inspect the destination computer, execute
the runtime, prove actual independent installation, verify dynamic loading, or
grant redistribution rights. No installer, download, signing, or publication
is involved. Existing developer inspection tools and authorized runtime input
remain prerequisites. Synthetic tests with a mock inspection runner are not
proof of real Mac compatibility.
