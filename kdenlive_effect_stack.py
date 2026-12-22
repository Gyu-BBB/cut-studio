"""Read a bounded data-only subset of Kdenlive's saved effect-group XML."""
import re
import xml.etree.ElementTree as ET

MAX_XML = 48 * 1024
MAX_BODY = 6*MAX_XML+24  # JSON may escape each input code unit.
ERROR = '지원하지 않는 Kdenlive 효과 스택이에요. 고정 좌우·상하 반전과 RGB 채널 매핑만 가져올 수 있어요.'
MIRROR = {'avfilter.hflip':'mirrorHorizontal', 'avfilter.vflip':'mirrorVertical'}
RGB = 'avfilter.colorchannelmixer'
FIELDS = {'av.'+o+c for o in 'rgb' for c in 'rgb'}
DECL = re.compile(r"""^<\?xml version=['"]1\.0['"](?: encoding=['"]UTF-8['"])?\s*\?>""", re.I)
NATURAL = re.compile(r'[0-9]{1,12}',re.ASCII)
BIT = re.compile(r'[01](?:\.0{1,6})?',re.ASCII)


def parse(request):
    def require(ok):
        if not ok:raise ValueError(ERROR)
    def blank(s):return not s or not s.strip()
    def plain(node):return len(node)==0 and blank(node.tail)
    require(isinstance(request,dict) and set(request)=={'xml'} and isinstance(request['xml'],str))
    source=request['xml']
    try:payload_size=len(source.encode('utf-8'))
    except UnicodeError as exc:raise ValueError(ERROR) from exc
    require(0<payload_size<=MAX_XML)
    xml=DECL.sub('',source.removeprefix('\ufeff'),count=1)
    # No DTD, entity definitions, includes, processing instructions or comments.
    require('<!' not in xml and '<?' not in xml)
    try:root=ET.fromstring(xml)
    except (ET.ParseError,ValueError) as exc:raise ValueError(ERROR) from exc
    require(root.tag=='effectgroup' and set(root.attrib)<={'id','description','parentIn'} and blank(root.text))
    name=root.get('id','').strip()
    require(0<len(name)<=80 and all(c.isprintable() for c in name))
    require(len(root.get('description',''))<=1024)
    require('parentIn' not in root.attrib or NATURAL.fullmatch(root.get('parentIn','')))
    require(1<=len(root)<=9)
    effects=[]
    seen_description=False
    for node in root:
        if node.tag=='description':
            require(not seen_description and not effects and not node.attrib and plain(node) and len(node.text or '')<=1024)
            seen_description=True
            continue
        require(node.tag=='effect' and set(node.attrib)=={'id'} and blank(node.text) and blank(node.tail))
        effect_id=node.get('id')
        if effect_id in MIRROR:
            require(not len(node))
            effects.append({'type':MIRROR[effect_id], 'enabled':True})
        else:
            require(effect_id==RGB and len(node)==9)
            props={}
            for row in node:
                require(row.tag=='property' and set(row.attrib)=={'name'} and plain(row))
                key=row.get('name'); val=(row.text or '').strip()
                require(key in FIELDS and key not in props and BIT.fullmatch(val))
                props[key]=val[0]=='1'
            output={'type':'rgbChannelRoute','enabled':True}
            for color,slot in zip('rgb',('fromRed','fromGreen','fromBlue')):
                indices=[i for i,src in enumerate('rgb') if props['av.'+color+src]]
                require(len(indices)==1)
                output[slot]=indices[0]
            effects.append(output)
    require(1<=len(effects)<=8)
    return {'name':name,'effects':effects}
