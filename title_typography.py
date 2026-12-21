'''Allowlisted Mac title fonts and bounded, literal FFmpeg line layout.'''
import math
from pathlib import Path

FONTS = {
    'Apple SD Gothic Neo': '/System/Library/Fonts/AppleSDGothicNeo.ttc',
    'AppleGothic': '/System/Library/Fonts/Supplemental/AppleGothic.ttf',
    'AppleMyungjo': '/System/Library/Fonts/Supplemental/AppleMyungjo.ttf',
}
DEFAULT_FONT = next(iter(FONTS))
MAX_LINES = 16

def available_fonts():
    return [name for name, path in FONTS.items() if Path(path).is_file()]

def resolve_font(value):
    live = available_fonts()
    if isinstance(value, str) and value in live:
        return FONTS[value]
    return FONTS[live[0]] if live else None

def normalize(clip):
    font = clip.get('fontFamily')
    align = clip.get('textAlign')
    spacing = clip.get('lineSpacing')
    if isinstance(spacing, bool) or not isinstance(spacing, (float, int)) or not 0 <= spacing <= 120:
        spacing = 8
    return {
        'fontFamily': font if isinstance(font, str) and font in FONTS else DEFAULT_FONT,
        'textAlign': align if align in ('left', 'center', 'right') else 'center',
        'lineSpacing': math.floor(spacing + .5),
    }

def lines(text):
    # Keep empty lines as vertical spacing and expand tabs identically in both engines.
    return text.replace('\t', '    ').split('\n', MAX_LINES)[:MAX_LINES]

def filters(clip, directory, index, px, quote_path):
    prefs = normalize(clip)
    font = resolve_font(prefs['fontFamily'])
    if not font:
        raise ValueError('이 Mac에서 지원하는 제목 글꼴을 찾을 수 없어요.')
    x = {'left':'w/2', 'center':'(w-tw)/2', 'right':'w/2-tw'}[prefs['textAlign']]
    rows = lines(clip['text'])
    for row, line in enumerate(rows):
        if not line.strip():
            continue
        text = directory / f'title-{index}-{row}.txt'
        text.write_text(line, encoding='utf-8')
        y = px * .32 + (row - (len(rows)-1)/2)*(px+prefs['lineSpacing'])
        yield (f'drawtext=fontfile={quote_path(font)}:textfile={quote_path(text)}:expansion=none'
               f':fontcolor=0x{clip["color"][1:]}:fontsize={px}:x={x}:y=h/2+({y:.6f}):y_align=baseline')
