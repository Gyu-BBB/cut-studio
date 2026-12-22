'''Allowlisted Mac title fonts and bounded, literal FFmpeg line layout.'''
import math
import re
from pathlib import Path

FONTS = {
    'Apple SD Gothic Neo': '/System/Library/Fonts/AppleSDGothicNeo.ttc',
    'AppleGothic': '/System/Library/Fonts/Supplemental/AppleGothic.ttf',
    'AppleMyungjo': '/System/Library/Fonts/Supplemental/AppleMyungjo.ttf',
    'Arial': '/System/Library/Fonts/Supplemental/Arial.ttf',
    'Georgia': '/System/Library/Fonts/Supplemental/Georgia.ttf',
    'Times New Roman': '/System/Library/Fonts/Supplemental/Times New Roman.ttf',
}
DEFAULT_FONT = next(iter(FONTS))
MAX_LINES = 16

def available_fonts():
    return [name for name, path in FONTS.items() if Path(path).is_file()]

def family_name(value):
    # A requested font is a family label, never a filename or a path.
    if isinstance(value, str) and len(value)<=80 and re.fullmatch(r"[^\W_][\w .,'()+\-]{0,79}", value.strip()):
        return value.strip()
    return DEFAULT_FONT

def resolve_font(value):
    family = family_name(value)
    return FONTS.get(family) if family in available_fonts() else None

def normalize(clip):
    font = clip.get('fontFamily')
    align = clip.get('textAlign')
    spacing = clip.get('lineSpacing')
    if isinstance(spacing, bool) or not isinstance(spacing, (float, int)) or not 0 <= spacing <= 120:
        spacing = 8
    return {
        'fontFamily': family_name(font),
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
        raise ValueError('내보내기 전에 누락 글꼴을 선택해 교체하세요.')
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
