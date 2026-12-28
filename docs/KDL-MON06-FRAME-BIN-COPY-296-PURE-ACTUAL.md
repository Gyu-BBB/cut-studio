# KDL-MON06 frame-to-bin saved copy — fixed pure witness

Status: passed for the bounded pure helper suite only (actual Python
execution, not actual application/native HTTP execution).

Held candidate `cbb3bdda5410130246d9dd19e792e1d52c7fd58b`
tested product `c06bd93a89d9247e4715307929ca49ba1cd6c332`.
Execution receipt chunk `448c0b`: exit 0, child exit 0, all eight named
tests passed, invariant and stage sequence true, owned-resource cleanup
verified. No native application, actual media registration, project save,
render, browser or MCP was exercised.

Pinned source:
- Product `frame_bin_copy.py`: `364c25f93fe2c0330865c04b1b93f62a7cd4264e375277a2a2e2b3e5215155ba`.
- Product `server.py`: `d37d032cd656a0dfa952c047f58aab8eca1337d57048a33d280cd5fa0614e1d6`.
- Product `static/editor.js`: `d13ad35e27fa36168ed6824f66c61922a54f9532ed7942ccbad7de8fe90666fd`.
- Held `qa/guarded_frame_bin_copy.py`: `d5b1fe2b5674bd0e9027b9670c792b627ef1a027fdc700fd9faaedbb3871fdcb`.
- Held `qa/test_frame_bin_copy.py`: `d20c2a07d2360c690b27425170668370a98592821146b0ff1c6524b9e2f57eda`.

Eight tests:
1. `test_png`: strict synthetic profile/container and malformed PNG refusal.
2. `test_composite_pixels`: small synthetic RGBA oracle with mocked layer
   planner and actual pure source-over arithmetic.
3. `test_links`: mocked exclusive-link identity, collision and rollback.
4. `test_rollback_uncertain`: mocked partial rollback failure; uncertainty.
5. `test_read`: bounded stable ordinary read; mocked hostile path/mode.
6. `test_request_and_scope`: strict request, scope, numeric and JSON contract.
7. `test_offer_consumed`: process-local one-use token, mismatch, expiry/replay.
8. `test_snapshot_transaction_recovery_stale`: isolated synthetic bytes,
   mocked planner/compose/publication; success/copy invariants, exact
   process-local recovery, stale/replay and modified-file refusal.

The pure witness never performs real publication hardlinks, does not
import the actual server or launch native editor/renderer, and has no
actual browser/UI, general media, interop, external-host or MCP claims.
The independent native HTTP witness `115016120a52591186903934c20270ac991d8d81`
is held separately and remains NOT RUN as of this receipt. It must pass
its own exact guard and independent RGBA oracle before any candidate
integration. This receipt does not implement or integrate runtime source
into the combined developer or canonical branches. KDL-MON06 remains
scoped supplemental evidence; no change to core 173/188 or full
Kdenlive acceptance is implied.
