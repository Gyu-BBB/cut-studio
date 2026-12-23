# Protected extent PNG sequence download
With the existing experimental flag enabled, the standalone protected
workbench offers a transparent PNG-sequence ZIP download only for its
saved revision. Unsaved edits disable the button until explicitly saved.
The local POST `/api/mask-extent/export-sequence` accepts only the exact
protected project ID, expected latest revision and `approve:true`.
It applies the same exclusive render semaphore and private source binding
as the frame preview. It copies the separately registered fresh media to
owner-private scratch, passes its exact SHA-256, and invokes the existing
bounded native sequence helper. No ordinary assets or timeline are read.
It validates the returned receipt, size, exact ordered fixed filenames,
stored PNG entry bounds, checksums and signatures, then rechecks the
saved revision and protected source token before returning the ZIP.
Scratch is cleaned; no persistent export record, arbitrary path or
overwrite. Limits remain <=60 PNGs and <=64 MiB ZIP, 640x360 and 30fps.

Actual isolated Mac Chrome clicked both Korean UI downloads: 32x24 static
alpha-gradient rectangle and selected 3-frame silent H.264 ellipse
(source offset 2). Both entire ZIP archives independently decoded to
exact expected foreground RGBA and zero outside; source unchanged,
latest saved revisions unchanged, ordinary projects unchanged, no scratch
left behind. Stale revision, approval false and arbitrary path rejected;
store tests also rejected shared-render concurrency and in-flight source
modification. No user assets or existing privacy masks used.
