# MOGRT native data-level witness candidate

Source-only additional QA on public 0.171.0 b7b4cc3d9e0c7a8d339291252c18ab054897e14c
plus the isolated native sequence feature. The held browser and SDK branches
are not included; the generated manifest is self-contained.
This is **not** a substitute for the blocked browser acceptance, not an
alternate weaker retry, and not a release or feature-complete claim.

The explicit future opt-in, only in a separately approved quiet slot:

    CUT_STUDIO_QA_GUARDED_MOGRT_SEQUENCE_HTTP=1 PYTHONPATH=.:qa python3 -B \
      -m qa.guarded_mogrt_sequence_http

It inherits the existing guarded native HTTP policy unchanged: loopback
kernel control + immediate reserved-network denial in parent and child,
90-second user-idle prerequisite, existing process/CPU/RSS/disk/file and
wall limits, complete bounded private stage inventory, owned process
group/session cleanup, no fallback. The native server must be a fresh
private data directory with no seed, user media or normal app. Exact
SHA-256 pins bind product server, MOGRT inspector and JS planner bytes.
Node only calls the exact CommonJS-exported product `sequencePlan`; no
browser globals/DOM, external SDK or template execution.

The fixture is entirely generated: three exposed text declarations,
one unsupported media declaration, an opaque swatch, and inert opaque
payload with invalid CRC (never needed to obtain metadata). The native
inspect result must be read-only; its exposed control values feed the
Node planner before any title POST. Explicit reverse-order selection of
declarations 4 and 0 must yield declaration-order titles at seconds 2
and 5, each 3sec, LF-normalized Korean/English text, opaque #e68033,
requested font family, 72px size at 720p. A separate 2160×3840
portrait 4K project is data-only (never rendered): the planner must
provide the native maximum 240px before insertion and save/reopen
must keep that exact value. The independent Python expected graph verifies
native save and reopen, source input unchanged, no media/exports, old
clip and separate prior project unchanged. The same exact planner must
refuse stale playhead and the fully occupied/locked track-capacity case.
Invalid archive and incorrect content-type HTTP requests must refuse,
with all stored projects byte-identical to the accepted state.

This proves only data transformation and native persistence if ever
run successfully. It cannot establish real native UI modal behavior,
actual undo/redo, browser/CDP compatibility, rendered typography,
Adobe host/template compatibility, SDK/MCP acceptance or template
payload execution. No actual native HTTP run was performed here.

Pure checks:

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_guarded_mogrt_sequence_http

3 passed; exercised direct metadata parsing despite a deliberately
unreadable synthetic payload, the actual Node planner using that
metadata (including refusals), independent graph assertions, proof
schema/pins, guarded command and mocked idle refusal. No HTTP listener,
browser, renderer or media tool was launched.
