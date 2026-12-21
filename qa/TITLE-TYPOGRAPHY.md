# 제목 글꼴 및 정렬 / Title typography

Select a title clip and open **텍스트 / Text**. Choices come from an allowlist of installed macOS fonts: Apple SD Gothic Neo, AppleGothic and AppleMyungjo. No downloads or arbitrary font paths. A missing approved font uses the first available option.

Left, center and right alignment use the clip X position as the shared anchor. Line spacing adds 0–120 px to the font size (8 px default); up to 16 lines within the existing 240-character limit. This does not implement letter spacing, mixed runs or rich text. Glyph fallback and antialiasing can differ between browser Canvas and FFmpeg.

QA: python3 -B qa/test_title_typography.py and node qa/title_typography_check.cjs. Synthetic fixture tests actual Mac Chrome, Korean/English, two alternate font families, literal mixed Korean/English text, all alignments, spacing, save/reopen, and decoded PNG/MP4 downloads. In this fixture the measured text bounding edges differed by at most 2 pixels.
