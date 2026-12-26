# Private SHA-pinned offline source installation slots (QA-04 partial)

A portable source archive has always required separately prepared local
Python, FFmpeg/FFprobe and a browser. The original source-only installer
still accepts a self-consistent archive and installs it into a new folder.
The separate `offline_source_slots.py` tool adds private, version-independent
installation slots with an exact operator-supplied SHA256 of the whole
v2 archive, post-copy byte/mode/inventory verification, an exclusive
completion marker, and a manual rollback selection. It does not install,
redistribute, sign or execute runtimes or verify a publisher signature.

Using an existing trusted Python 3.10+ and the trusted installer script,
choose a new dedicated existing owner-private folder (mode 0700), and
an absolute canonical regular source archive owned by you (mode 0600).
Obtain the archive SHA256 independently from the source you trust. Do not
derive trust solely from a self-consistent archive. For example:

```sh
/absolute/python3 -I -B /trusted/source/offline_source_slots.py prepare \
  /absolute/private/source-slots /absolute/source.zip \
  <approved-archive-sha256> --approve-private-source-install
/absolute/python3 -I -B /trusted/source/offline_source_slots.py verify \
  /absolute/private/source-slots <approved-archive-sha256>
```

The first command captures the pinned source bytes once, validates the
existing exact v2 format and source closure, and creates only a new
`source-<sha256>` child. Each directory is owner-private, the app files
are created exclusively with private mode (0700 for its launcher, 0600
for other files), including exact manifest and generated guide. The
original archive is stored beside the app, and all app bytes/inventory/
modes are rechecked against that exact archive. Only then is the
`READY.json` completion marker written and the complete slot rechecked.
Archive and tree reads use nonblocking nofollow opens and regular owner
FD/path checks; Unicode normalization-equivalent directory labels are
accepted, not case aliases, duplicate, unexpected, or symlink entries.

The tool never changes an existing slot, live app, normal editor port,
user project, installed runtime, or an active-version pointer. A failed
or interrupted creation may leave an incomplete private folder, which
verification refuses; it is deliberately retained rather than recursively
deleting a path after an error. No automatic retry or cleanup. Use a
different dedicated slot root for any replacement after inspecting the
failed slot; do not modify a previously verified source folder. To return
to an older version, verify the exact older independently retained archive
SHA and manually choose that slot's printed launcher. No data migration or
automatic switching of a running application is attempted. Verification
is a point-in-time check, not an adversarial same-user race guarantee or
an atomic power-loss-safe installation transaction.

On successful verify, only a local launcher path and closed receipt
are printed; no path is opened or executed. Follow the slot's
`app/OFFLINE_START.md` instructions to supply already-prepared local
runtime prerequisites and an unused private port. This specific tool
does not run the launcher, prove output/interactive workflows, or lock
the app tree after verification. Its source-only slots are distinct
from the existing private source+runtime assembler and bootstrap index.
The test fixtures contain only inert synthetic source bytes; no real app
installation, external dependencies, browser, network or host execution
is performed. Full independent clean-Mac runtime, redistribution rights,
and QA-04 completion remain unverified.
