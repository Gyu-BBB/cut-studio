# MED-11: Original source metadata

Import a MOV or MXF, click its entry in the media bin, and expand **원본 미디어 정보 / Original media information** in the source monitor. The displayed timecode is the embedded **start** timecode, not the current playhead or a timestamp derived from the preview. A semicolon in the source is preserved. Reel and camera make/model use selected film and QuickTime tags only. MXF material package names are separately labeled, not inferred to be reel names. The original per-stream audio channels, layout (when known), and codec are inspected; preview conversion can differ. Only a bounded set of tags and the first 32 eligible audio tracks are shown.

The original bytes are unchanged. The native project stores the metadata captured for each asset and validates against the local asset record on reopen. Older media entries without captured metadata do not get silently re-probed; reimport the source if needed. This does not edit embedded metadata, implement timecode-based synchronization, preserve source timecode in interchange formats or rendered output, or guarantee all MOV/MXF dialects, camera-vendor fields, or audio streams in output. The verified MXF fixture is MPEG-2/PCM, not camera-native RAW.

Run `node qa/test_source_metadata_browser.cjs` for the isolated app test on Mac Chrome with FFmpeg.
