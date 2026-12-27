# WebP first-full: hidden RGB equality refusal classified

Actual guarded session 18627 at exact diagnostic commit `4e8a87146188959ba92318216884822a0e5cf9f1` exited 1. Last admitted, terminal failed/sequenceVerification, packagingObserved true, exact fixed category rgbaMismatch:hiddenRgb; fullSuiteAccepted false, all owned cleanup true. No accepted WebP output, download or independent output oracle.

The bounded completed classification on the first failing packaging comparison establishes equal-length native PNG RGBA and decoded WebP RGBA with at least one RGB difference where both corresponding alpha values were zero. No visible RGB or alpha difference category was present in that completed failing-frame scan. It does not reveal any pixel values, positions, counts, frame index or whether other frames would pass. Prior sessions44377/84214/26889 progressively narrowed this refusal; the category matches the independently documented risk of default libwebp transparent RGB handling without exact preservation.

The strict every-byte equality, original source/oracle, output and resource limits remain unchanged. This failure establishes neither successful WebP export nor browser/MCP/host/full/range QA. No same-wake retry, threshold relaxation or diagnostic adoption.
