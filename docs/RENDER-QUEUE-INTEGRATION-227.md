# Scoped render queue integration on developer head
 
Base `eb339e1f95449369154b6b0fb562c411c0c19f2b` (specification 226).
Approved queue product `fa7549af972efc6eb0052e687a27c52d91644ee4`,
accepted actual receipt `91cb349087f873ec45adefacdb3ed82dd4bc3490`.
 
Exact approved queue blobs: session docs, pure controller test, locale and
queue module. Exact receipt doc from accepted witness (no runner or
manifest adopted). Four shared files are combined, not byte-identical to
the isolated queue product:
 
- server.py: retain exact existing clip-batch-move.js static allowlist entry
  and add exact queue allowlist entry; no backend changes.
- editor.js: exact queue product plus prior batch mount block (13 lines);
  no change to batch planner, mutation or queue controller.
- index.html: retain prior batch script and button plus queue script/footer/
  nonmodal list. Both modules load before editor.js.
- styles.css: exact prior batch CSS then exact queue CSS; disjoint selectors.
 
No other feature, batch receipt, static scope test, or prior proof changed.
Specification 226 byte-identical SHA256
fb506e7ca513ad620421c191d4bd6082f8aeb15e556277134e043f3c4fb28fe8;
next canonical status update separate pending evidence 227.
 
Source/syntax checks only. Accepted isolated native witness proves two
explicit jobs/outputs, exact submitted edit snapshots, native polling and
adapter-lost GET explicit resume without POST retry, output downloads and
independent PNG colors/transparency. Not actual concurrent workers, cancel
race, real browser/UI, durable reload, MCP, full QA or Kdenlive parity.
No new integrated runtime, full regression, release or deployment claimed.
