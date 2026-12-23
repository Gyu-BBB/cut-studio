# QA-04: private offline assembly readiness over local MCP

The existing source-only readiness tool is unchanged. This separate read-only mode checks a small, previously assembled private package produced by `offline_local_assembler.py` and explicitly approved by its owner. It never assembles, installs, runs or publishes a runtime.

The local operator places the exact already-assembled directory under the fixed existing private staging root `DATA_ROOT/mcp-media-import/<32-lowercase-hex-token>.assembly`, retains its 0700 permissions (ordinary files owner-only), and independently obtains the SHA-256 of `ASSEMBLY.json`. Start the local stdio MCP host with:

```
python3 -B cutstudio_mcp.py --data-root /absolute/private/data \
  --approve-offline-assembly-readiness TOKEN RECEIPT_SHA256
```

Call `get_approved_offline_assembly_readiness` with only `{"approval_id":"TOKEN"}`. This exclusive mode exposes no ordinary project tools. It checks exact receipt digest, pinned source ZIP and runtime manifest digests, the current committed allowlisted v2 source ZIP and exact extracted app bytes, and all declared runtime file hashes. The fixed package's actual files must match that inventory; symlinks, hard links, nonprivate entries, changed identities and extra files are refused. It uses descriptor-relative traversal with no links, a maximum of 32 MiB total and 1,200 directory entries including a maximum depth of 16, and returns aggregate counts only. Runtime artifacts are read solely for hashes, never executed or decoded; no executable paths, bytes or digest values returned. The native assembler's static Mach-O receipt is pinned and its counts checked against the inventory, but static closure is not independently rerun by MCP, nor are authenticity, licensing or actual clean-Mac compatibility claimed. Empty runtime directories are not part of the file inventory.

Actual Apple Silicon SDK validation used the app-owned native compiler fixture (three tiny role executables and two dylibs, never executed), real committed app source ZIP and native private assembler. The SDK returned the same receipt counts for five Mach-O files, ten runtime files and four static edges. Unapproved token/path, modified runtime binary, app source or receipt, extra file and symlink were rejected. No source or runtime was published or installed on a clean Mac. QA-04 remains partial.
