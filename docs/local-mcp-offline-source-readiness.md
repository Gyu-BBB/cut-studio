# QA-04 · local approved offline source readiness

This opt-in, mutually exclusive local stdio mode inspects **one** exact native
v2 offline source ZIP (maximum 8 MiB compressed, native limits on entry and
expanded size). The operator first builds and checks an archive from the
committed checkout with the existing `offline_source_package.py` CLI.
Stage it in the owner-private `mcp-media-import` directory with mode 0600 as
`<32 lowercase hex token>.zip`; approve the exact SHA-256 at startup.

```
cutstudio_mcp.py --data-root <private root> \
  --approve-offline-source-readiness <staged token> <source SHA256>
```

Call `get_approved_offline_source_readiness` with the approved token only.
The shared private staging boundary checks ordinary owner files, rejects
symlinks and changed bytes, and compares the approved SHA-256. The existing
native source archive validator checks format, manifest, launcher guard,
limits, exact archive member names and source digests. v1 is not accepted
by this new mode. A valid self-consistent manifest alone is not sufficient:
the exact source member set and Git blob fingerprints must match the
**current committed app checkout**, including the native generated guide.
The tool refuses unknown or outdated committed source rather than accepting
an arbitrary ZIP. A local committed Git checkout is required for this
specific matching mode. It does not inspect another repository or any caller
path.

Return only typed file/helper/adapter counts, verification booleans and
requirement flags for already prepared Python 3.10+, FFmpeg/FFprobe, optional
Node or Apple developer tools. No member names, archive bytes, path, token,
hash, named revision, source code or user project data are returned. The
archive is never extracted, installed, compiled, launched or registered.
Source integrity and exact committed-tree match are **not publisher
signature verification, a binary/runtime bundle, a redistribution license
check, or a new clean Mac runtime test**. QA-04 remains incomplete until the
independent-runtime requirement is met.
