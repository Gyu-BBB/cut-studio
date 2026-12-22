"""Read a bounded data-only subset of Kdenlive's saved effect-group XML."""
import re
import xml.etree.ElementTree as ET

MAX_XML = 48 * 1024
MAX_BODY = 6*MAX_XML+24  # JSON may escape each input code unit.
ERROR = '지원하지 않는 Kdenlive 효과 스택이에요. 고정 좌우·상하 반전, RGB 채널 매핑, 회색조, 흑백 임계값이나 단일 볼륨만 가져올 수 있어요.'
STATIC_VISUAL = {'avfilter.hflip':'mirrorHorizontal', 'avfilter.vflip':'mirrorVertical', 'greyscale':'photoGray'}
RGB = 'avfilter.colorchannelmixer'
THRESHOLD = 'threshold'
DECIBELS = re.compile(r'(?:0=)?-?(?:0|[1-9][0-9]?)(?:\.[0-9]{1,8})?',re.ASCII)
CUT_CODE = re.compile(r'(?:0=)?(?:0|[1-9][0-9]{0,2})',re.ASCII)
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
    require(root.tag=='effectgroup' and set(root.attrib)<={'id','description','parentIn','type'} and blank(root.text))
    name=root.get('id','').strip()
    require(0<len(name)<=80 and all(c.isprintable() for c in name))
    require(len(root.get('description',''))<=1024)
    require('parentIn' not in root.attrib or NATURAL.fullmatch(root.get('parentIn','')))
    require(1<=len(root)<=9)
    is_audio=root.get('type')=='customAudio'
    require(is_audio or 'type' not in root.attrib)
    effects=[]
    gain=None

    seen_description=False
    for node in root:
        if node.tag=='description':
            require(not seen_description and not effects and gain is None and not node.attrib and plain(node) and len(node.text or '')<=1024)
            seen_description=True
            continue
        require(node.tag=='effect' and set(node.attrib)=={'id'} and blank(node.text) and blank(node.tail))
        effect_id=node.get('id')
        if is_audio:
            require(gain is None and effect_id=='volume' and len(node)==1)
            row=node[0]
            require(row.tag=='property' and row.attrib=={'name':'level'} and plain(row))
            text=(row.text or '').strip()
            require(DECIBELS.fullmatch(text))
            gain=float(text.removeprefix('0='))
            require(-36<=gain<=6)
            continue
        if effect_id in STATIC_VISUAL:
            require(not len(node))
            effects.append({'type':STATIC_VISUAL[effect_id], 'enabled':True})
        else:
            require(effect_id in (RGB,THRESHOLD) and len(node) in ((9,) if effect_id==RGB else (2,3)))
            props={}
            for row in node:
                require(row.tag=='property' and set(row.attrib)=={'name'} and plain(row))
                key=row.get('name'); val=(row.text or '').strip()
                require(key not in props)
                props[key]=val
            if effect_id==THRESHOLD:
                # The bundled stock Kdenlive UI shows only midpoint and use_alpha.
                # One position-zero key in MLT's serializer is constant, not animation.
                require({'midpoint','use_alpha'}<=set(props)<={'midpoint','use_alpha','invert'})
                raw=props['midpoint']
                require(CUT_CODE.fullmatch(raw) and int(raw.removeprefix('0='))<=255)
                alpha,invert=props['use_alpha'],props.get('invert','0')
                require(alpha in ('0','1') and invert in ('0','1'))
                effects.append({'type':'binaryThreshold','enabled':True,'binCut':int(raw.removeprefix('0=')),
                                'binAlpha':alpha=='1','binInvert':invert=='1'})
                continue
            require(set(props)==FIELDS and all(BIT.fullmatch(v) for v in props.values()))
            output={'type':'rgbChannelRoute','enabled':True}
            for color,slot in zip('rgb',('fromRed','fromGreen','fromBlue')):
                indices=[i for i,src in enumerate('rgb') if props['av.'+color+src][0]=='1']
                require(len(indices)==1)
                output[slot]=indices[0]
            effects.append(output)
    if is_audio:
        require(gain is not None)
        return {'name':name,'decibels':gain,'volume':10**(gain/20)}
    require(1<=len(effects)<=8)
    return {'name':name,'effects':effects}


EXPORT_ERROR = '지원하지 않거나 꺼진 효과는 Kdenlive 스택으로 저장할 수 없어요. 볼륨은 −36~+6 dB만 지원해요.'


def write(request):
    """Write the same deliberately narrow Save Effect Stack element subset."""
    import math

    def require(ok):
        if not ok:raise ValueError(EXPORT_ERROR)

    require(isinstance(request,dict) and request.get('purpose') in ('visual','audio'))
    audio=request['purpose']=='audio'
    require(set(request)=={'purpose','name',('volume' if audio else 'effects')})
    name=request['name']
    require(isinstance(name,str))
    name=name.strip()
    require(0<len(name)<=80 and all(c.isprintable() for c in name))
    attrs={'id':name,'parentIn':'0','description':'Cut Studio compatible stock effect stack'}
    if audio:attrs['type']='customAudio'
    root=ET.Element('effectgroup',attrs)
    ET.SubElement(root,'description').text=attrs['description']

    def effect(effect_id,fields=()):
        entry=ET.SubElement(root,'effect',{'id':effect_id})
        for key,value in fields:ET.SubElement(entry,'property',{'name':key}).text=str(value)

    if audio:
        v=request['volume']
        require(type(v) in (int,float) and 10**(-36/20)<=v<=10**(6/20))
        db=f'{20*math.log10(v):.8f}'.rstrip('0').rstrip('.')
        effect('volume',[('level','0='+('0' if db=='-0' else db))])
    else:
        effects=request['effects']
        require(isinstance(effects,list) and 1<=len(effects)<=8)
        inverse={v:k for k,v in STATIC_VISUAL.items()}
        for fx in effects:
            require(isinstance(fx,dict) and isinstance(fx.get('type'),str) and fx.get('enabled',True) is True)
            kind=fx['type']
            common={'type','enabled'}
            if kind in inverse:
                require(set(fx)<=common)
                effect(inverse[kind])
            elif kind=='rgbChannelRoute':
                keys=('fromRed','fromGreen','fromBlue')
                require(set(fx)<=common|set(keys))
                rows=[fx.get(k,i) for i,k in enumerate(keys)]
                require(all(type(v) is int and 0<=v<=2 for v in rows))
                effect(RGB,[('av.'+target+source,int(i==n)) for target,n in zip('rgb',rows)
                            for i,source in enumerate('rgb')])
            elif kind=='binaryThreshold':
                require(set(fx)<=common|{'binCut','binAlpha','binInvert'})
                cut,alpha,invert=fx.get('binCut',128),fx.get('binAlpha',False),fx.get('binInvert',False)
                require(type(cut) is int and 0<=cut<=255 and type(alpha) is bool and type(invert) is bool)
                fields=[('midpoint','0='+str(cut)),('use_alpha',int(alpha))]
                if invert:fields.append(('invert',1))
                effect(THRESHOLD,fields)
            else:raise ValueError(EXPORT_ERROR)
    ET.indent(root,space='  ')
    return ET.tostring(root,encoding='unicode',short_empty_elements=True)+'\n'
