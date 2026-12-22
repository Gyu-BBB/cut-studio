# 제목 글꼴 및 정렬 / Title typography

Select a title clip and open **텍스트 / Text**. Choices come from an allowlist of installed macOS fonts: Apple SD Gothic Neo, AppleGothic, AppleMyungjo, Arial, Georgia and Times New Roman. Only well-defined built-in local paths are ever opened. No downloads, font embedding, or arbitrary font file loading.

If a project requests a missing family, the open check names it and offers a repair copy. Its text is visible with a temporary preview font, and the Inspector warns that line width can change. Choose a replacement explicitly before video or still export. Saving without picking a replacement preserves the requested family in the copy, and the original is not modified. The family label is data, not a file path.

Left, center and right alignment use the clip X position as the shared anchor. Line spacing adds 0–120 px to the font size (8 px default); up to 16 lines within the existing 240-character limit. This does not implement letter spacing, mixed runs or rich text. Glyph fallback and antialiasing can differ between browser Canvas and FFmpeg.

QA: python3 -B qa/test_title_typography.py and node qa/title_typography_check.cjs. Synthetic fixture tests actual Mac Chrome, Korean/English, two alternate font families, literal mixed Korean/English text, all alignments, spacing, save/reopen, and decoded PNG/MP4 downloads. In this fixture the measured text bounding edges differed by at most 2 pixels.

XCH-18 QA: `node qa/test_missing_title_font_browser.cjs` uses a synthetic project missing its original font; it checks preflight and original preservation, refused still/video exports before user choice, saved Georgia replacement, actual PNG and MP4 edges (1px difference), and Korean/English controls. Fonts outside the allowlist cannot be imported or selected, and no external interchange authoring verification was done.
