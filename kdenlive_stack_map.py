"""Documented mapping between a Cut Studio effect chain and a Kdenlive "Save effect stack" file.

``kdenlive_effect_stack`` refuses a file as soon as one effect is unknown.  This module reads every
effect it can keep exactly, in order and with its own values, and names each one it would lose, so
the user can decide before anything is saved or applied.  ``SERVICES`` is the whole mapping.
"""
from __future__ import annotations
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
import audio_fx
from kdenlive_effect_stack import DECL, MAX_XML

MAX_ITEMS=64
MAX_VIDEO=8
BAD='Kdenlive 효과 스택 파일을 읽지 못했어요.'
NUMBER=re.compile(r'(?:(?:0+|00:00:00[.:,]0+)[|~]?=)?(-?[0-9]{1,9}(?:\.[0-9]{1,15})?(?:e-?[0-9]{1,2})?)\Z',re.ASCII|re.IGNORECASE)
# Bookkeeping that Kdenlive and MLT write next to the real parameters.
IGNORED=re.compile(r'(?:kdenlive[:_].*|_.*|tag|id|version|mlt_type|mlt_service|in|out|av\.(?:precision|r|blocksize|b|transform|a))\Z',re.ASCII)


class Lost(Exception):
    """The effect cannot be kept.  The message is the Korean reason."""


@dataclass(frozen=True)
class Field:
    """One value: MLT property names (the first one is written), our key, our range and the unit conversion."""
    names: tuple
    key: str
    low: float
    high: float
    default: float
    unit: str='same'

    def ours(self,value):
        if self.unit=='same':return value
        if value<=0:raise Lost('0인 문턱값은 표현할 수 없어요.')
        level=round(20*math.log10(value),5)
        return level if self.unit=='level' else -level

    def theirs(self,value):
        return value if self.unit=='same' else 10**((value if self.unit=='level' else -value)/20)


@dataclass(frozen=True)
class Service:
    kind: str
    target: str
    fields: tuple=()
    fixed: tuple=()
    note: str=''


def _names(*short):return tuple('av.'+name for name in short)


@dataclass(frozen=True)
class Fixed:
    """A property without a control here.  ``written`` is our value, ``omitted`` what Kdenlive means without it.

    Another value loses the effect, or only changes the result a little when ``soft``."""
    names: tuple
    accepted: tuple
    written: str|None=None
    omitted: str|None=None
    soft: bool=False


def _plain(*names):return tuple(Fixed(_names(name),('1',)) for name in names)


# Kdenlive effect ID -> what it is here.
SERVICES={
    'avfilter.hflip':Service('video','mirrorHorizontal'),
    'avfilter.vflip':Service('video','mirrorVertical'),
    'greyscale':Service('video','photoGray'),
    'avfilter.colorchannelmixer':Service('video','rgbChannelRoute',note='채널 하나를 그대로 옮기는 값만 지원해요.'),
    'threshold':Service('video','binaryThreshold'),
    'avfilter.gblur':Service('video','gaussianBlur',(
        Field(_names('sigma'),'x',0,24,.5),Field(_names('sigmaV'),'y',0,24,-1)),
        (Fixed(_names('steps'),('3',),'3','1',True),Fixed(_names('planes'),('15',),'15')),'반경은 픽셀 단위 시그마예요.'),
    'avfilter.lenscorrection':Service('video','lensWarp',(Field(_names('k1'),'lensAmount',-30,30,0),),
        (Fixed(_names('k2'),('0',),'0'),Fixed(_names('cx'),('0.5',),'0.5'),Fixed(_names('cy'),('0.5',),'0.5'),
         Fixed(_names('i'),('0','nearest'),'0',soft=True),Fixed(_names('fc'),('black@0','0x00000000'),'black@0')),
        '계수 1%가 k1 0.01이에요. 위치는 최대 1픽셀 다를 수 있어요.'),
    'avfilter.bandreject':Service('audio','dehum',(Field(_names('frequency','f'),'frequency',50,60,3000),),
        (Fixed(_names('width_type','t'),('q','3'),'q'),Fixed(_names('width','w'),('12',),'12','0.5'),Fixed(_names('mix','m'),('1',))),
        '50Hz와 60Hz만 지원해요.'),
    'avfilter.agate':Service('audio','noiseReduction',(
        Field(_names('threshold'),'threshold',-55,-20,.125,'level'),Field(_names('range'),'depth',3,24,.06125,'cut')),
        (Fixed(_names('ratio'),('2',),'2'),Fixed(_names('attack'),('8',),'8','20',True),Fixed(_names('release'),('100',),'100','250',True),
         Fixed(_names('knee'),('2',),'2','2.82843',True),Fixed(_names('detection'),('1','rms'),'1',soft=True),
         Fixed(_names('link'),('1','maximum'),'1','0',True),Fixed(_names('mode'),('0','downward')),*_plain('makeup','level_in','level_sc'))),
    'avfilter.equalizer':Service('audio','eq',(
        Field(_names('frequency','f'),'frequency',30,16000,0),Field(_names('width','w'),'q',.2,10,1),Field(_names('gain','g'),'gain',-18,18,0)),
        (Fixed(_names('width_type','t'),('q','3'),'q'),Fixed(_names('mix','m'),('1',))),'최대 세 개까지 밴드가 돼요.'),
    'avfilter.acompressor':Service('audio','compressor',(
        Field(_names('threshold'),'threshold',-48,0,.125,'level'),Field(_names('ratio'),'ratio',1,20,2),
        Field(_names('attack'),'attack',1,100,20),Field(_names('release'),'release',20,1000,250)),
        (Fixed(_names('knee'),('2.828427','2.82843'),'2.828427',soft=True),Fixed(_names('detection'),('0','peak'),'0','1',True),
         Fixed(_names('link'),('1','maximum'),'1','0',True),Fixed(_names('mode'),('0','downward')),*_plain('makeup','mix','level_in','level_sc'))),
    'volume':Service('audio','volume',(Field(('level',),'level',-36,6,0),),note='클립 볼륨으로 들어와요.'),
}
BY_TARGET={service.target:(name,service) for name,service in SERVICES.items()}
UNIT_ORDER=('dehum','deesser','noiseReduction','eq','compressor','limiter','volume')

def documentation():
    """The mapping as data for the help panel."""
    return [{'kdenlive':name,'kind':service.kind,'type':service.target,'note':service.note,
             'values':[{'property':field.names[0],'key':field.key} for field in service.fields]} for name,service in SERVICES.items()]


# -- Reading -----------------------------------------------------------------
def _constant(text,what):
    match=NUMBER.match(text)
    if match is None:raise Lost(f'{what} 값에 키프레임이나 지원하지 않는 식이 있어요.')
    return float(match[1])


def _take(props,names):
    found=[name for name in names if name in props]
    if len(found)>1:raise Lost(f'{names[0]} 값이 두 번 있어요.')
    return props.pop(found[0]) if found else None


def _same(value,accepted):
    if value in accepted:return True
    match=NUMBER.match(value)
    return match is not None and any(NUMBER.match(item) and math.isclose(float(match[1]),float(item),abs_tol=1e-6) for item in accepted)


def _values(name,service,props,changed):
    """Our values of one effect.  Raises Lost when a property cannot be kept."""
    values={}
    for field in service.fields:
        text=_take(props,field.names)
        values[field.key]=field.default if text is None else _constant(text,field.names[0])
    if name=='avfilter.gblur' and values['y']==-1:values['y']=values['x']
    if name=='avfilter.lenscorrection':values['lensAmount']=round(values['lensAmount']*100,6)
    for field in service.fields:
        value=field.ours(values[field.key])
        if not field.low<=value<=field.high:raise Lost(f'{field.names[0]} 값이 지원 범위를 벗어나요.')
        values[field.key]=value
    for fixed in service.fixed:
        text=_take(props,fixed.names) or fixed.omitted or fixed.accepted[0]
        if _same(text,fixed.accepted):continue
        if not fixed.soft:raise Lost(f'{fixed.names[0]} 값 {text[:24]}은(는) 컷 스튜디오에 없어요.')
        changed.append(f'{fixed.names[0]} {text[:24]} → {fixed.accepted[0]}')
    return values


def _route(props):
    values={}
    for target,key in zip('rgb',('fromRed','fromGreen','fromBlue')):
        row=[_constant(props.pop(f'av.{target}{source}','1' if target==source else '0'),f'av.{target}{source}') for source in 'rgb']
        if sorted(row)!=[0,0,1]:raise Lost('색을 섞는 채널 값은 지원하지 않아요.')
        values[key]=row.index(1)
    for name in [key for key in props if re.fullmatch('av\\.(?:a[rgba]|[rgb]a|pc|pa)',key)]:
        if _constant(props.pop(name),name)!=(1 if name=='av.aa' else 0):raise Lost(f'{name} 값은 지원하지 않아요.')
    return values


def _threshold(props):
    cut=_constant(props.pop('midpoint','128'),'midpoint')
    if cut!=int(cut) or not 0<=cut<=255:raise Lost('midpoint 값이 지원 범위를 벗어나요.')
    flags={}
    for name,key in (('use_alpha','binAlpha'),('invert','binInvert')):
        value=_constant(props.pop(name,'0'),name)
        if value not in (0,1):raise Lost(f'{name} 값은 지원하지 않아요.')
        flags[key]=value==1
    return {'binCut':int(cut),**flags}


def _properties(node):
    props={}
    for row in node:
        name=row.get('name')
        if row.tag!='property' or not name or len(name)>64 or name in props:raise Lost('속성을 읽지 못했어요.')
        props[name]=(row.text or '').strip()
    return props


def _item(node):
    """``(service, enabled, values, changed settings)`` of one ``<effect>``."""
    name=node.get('id') or ''
    service=SERVICES.get(name)
    if service is None:raise Lost('컷 스튜디오에 같은 효과가 없어요.')
    props=_properties(node)
    enabled=not _constant(props.pop('disable','0'),'disable');changed=[]
    values=(_route(props) if service.target=='rgbChannelRoute' else _threshold(props) if service.target=='binaryThreshold'
            else _values(name,service,props,changed))
    rest=[key for key in props if not IGNORED.match(key)]
    if rest:raise Lost(f'{rest[0][:40]} 값은 컷 스튜디오에 없어요.')
    return service,enabled,values,changed


def _root(xml):
    if type(xml) is not str or not 0<len(xml.encode('utf-8','surrogatepass'))<=MAX_XML:raise ValueError(BAD)
    text=DECL.sub('',xml.removeprefix('\ufeff'),count=1)
    # No DTD, entity, comment or processing instruction.
    if '<!' in text or '<?' in text:raise ValueError(BAD)
    try:root=ET.fromstring(text)
    except (ET.ParseError,ValueError):raise ValueError(BAD) from None
    name=(root.get('id') or '').strip()
    if root.tag!='effectgroup' or not 0<len(name)<=80 or not name.isprintable():raise ValueError(BAD)
    nodes=[node for node in root if node.tag!='description']
    if not 1<=len(nodes)<=MAX_ITEMS or any(node.tag!='effect' for node in nodes):raise ValueError(BAD)
    return root,name,nodes


def read(xml):
    """Effects, audio stack and clip volume of a Kdenlive stack, plus every effect that is lost or changed."""
    root,name,nodes=_root(xml)
    effects=[];units={};bands=[];volume=None;lost=[];changed=[];rank=0
    for index,node in enumerate(nodes):
        label=(node.get('id') or '')[:80]
        try:
            service,enabled,values,notes=_item(node)
            if service.kind=='video':
                if len(effects)==MAX_VIDEO:raise Lost(f'효과는 {MAX_VIDEO}개까지 넣을 수 있어요.')
                effects.append({'type':service.target,'enabled':enabled,**values})
                changed+=[{'index':index,'id':label,'reason':note} for note in notes]
                continue
            unit=service.target;place=UNIT_ORDER.index(unit)
            if place<rank:raise Lost('컷 스튜디오의 소리 처리 순서와 달라요.')
            if unit=='eq':
                if len(bands)==len(audio_fx.DEFAULT_FREQUENCIES):raise Lost('EQ 밴드는 세 개까지 넣을 수 있어요.')
                if bands and enabled!=units['eq']['enabled']:raise Lost('켜진 밴드와 꺼진 밴드를 섞을 수 없어요.')
                bands.append(values);units['eq']={'enabled':enabled,'bands':bands}
            elif unit=='volume':
                if volume is not None or not enabled:raise Lost('켜져 있는 볼륨 하나만 지원해요.')
                volume=10**(values['level']/20)
            else:
                if unit in units:raise Lost('같은 소리 효과는 한 번만 넣을 수 있어요.')
                if unit=='dehum' and values['frequency'] not in (50,60):raise Lost('50Hz와 60Hz만 지원해요.')
                units[unit]={'enabled':enabled,**values}
            rank=place
            changed+=[{'index':index,'id':label,'reason':note} for note in notes]
        except Lost as reason:lost.append({'index':index,'id':label,'reason':str(reason)})
    return {'name':name,'kind':'audio' if root.get('type')=='customAudio' else 'video','effects':effects,
            'audioFX':audio_fx.normalize(units) if units else None,'volume':volume,'lost':lost,'changed':changed}


# -- Writing -----------------------------------------------------------------
def _video_item(effect):
    """Kdenlive ID and properties of one of our video effects."""
    kind=effect['type']
    name,service=BY_TARGET.get(kind,(None,None))
    if service is None or service.kind!='video':raise Lost('Kdenlive에 같은 결과를 내는 효과가 없어요.')
    if effect.get('keys'):raise Lost('효과 키프레임은 저장할 수 없어요.')
    if kind=='rgbChannelRoute':
        rows=[(f'av.{target}{source}',str(int(effect[key]==place))) for target,key in zip('rgb',('fromRed','fromGreen','fromBlue')) for place,source in enumerate('rgb')]
    elif kind=='binaryThreshold':
        rows=[('midpoint',f"0={effect['binCut']}"),('use_alpha',str(int(effect['binAlpha']))),('invert',str(int(effect['binInvert'])))]
    else:
        values={**effect,'lensAmount':effect['lensAmount']/100} if kind=='lensWarp' else effect
        rows=_rows(service,values)
    return name,effect['enabled'],rows


def _rows(service,values):
    rows=[(field.names[0],f'{field.theirs(values[field.key]):.12g}') for field in service.fields]
    return rows+[(fixed.names[0],fixed.written) for fixed in service.fixed if fixed.written is not None]


def _audio_items(audio,volume):
    """``(our unit, enabled, Kdenlive ID, properties)`` in processing order.  Untouched units are left out."""
    value=audio_fx.normalize(audio);untouched=audio_fx.normalize({})
    items=[]
    for unit in UNIT_ORDER[:-1]:
        settings=value[unit];enabled=settings['enabled']
        if settings==untouched[unit]:continue
        if unit not in BY_TARGET:
            items.append((unit,enabled,None,None));continue
        name,service=BY_TARGET[unit]
        rows=[settings]
        if unit=='eq':
            used=[index for index,band in enumerate(settings['bands']) if band!=untouched['eq']['bands'][index]]
            rows=settings['bands'][:max(used)+1] if used else []
        items+=[(unit,enabled,name,_rows(service,row)) for row in rows]
    if volume is not None and volume!=1:
        name,service=BY_TARGET['volume']
        level=20*math.log10(volume) if volume>0 else -math.inf
        items.append(('volume',True,name,_rows(service,{'level':round(level,8)}) if -36<=level<=6 else None))
    return items


def plan(kind,effects=(),audio=None,volume=None):
    """What a saved stack would contain.  Every row says whether it survives and why not."""
    rows=[]
    if kind=='video':
        for effect in effects:
            try:rows.append({'type':effect['type'],'ok':True,'reason':'','item':_video_item(effect)})
            except Lost as reason:rows.append({'type':effect['type'],'ok':False,'reason':str(reason)})
        return rows
    for unit,enabled,name,properties in _audio_items(audio,volume):
        if properties is None:rows.append({'type':unit,'ok':False,'reason':'Kdenlive에 같은 결과를 내는 효과가 없어요.' if name is None else '볼륨은 −36~+6 dB만 저장할 수 있어요.'})
        else:rows.append({'type':unit,'ok':True,'reason':'','item':(name,enabled,properties)})
    return rows


def write(name,kind,effects=(),audio=None,volume=None,*,allow_loss=False):
    """The XML of a Kdenlive effect stack.  Effects that cannot be kept need ``allow_loss``."""
    name=name.strip() if type(name) is str else ''
    if not 0<len(name)<=80 or not name.isprintable():raise ValueError('스택 이름은 1~80자로 입력하세요.')
    rows=plan(kind,effects,audio,volume)
    kept=[row['item'] for row in rows if row['ok']]
    if len(kept)<len(rows) and allow_loss is not True:raise ValueError('Kdenlive로 옮길 수 없는 효과가 있어요. 빠지는 효과를 먼저 확인하세요.')
    if not kept:raise ValueError('Kdenlive로 옮길 수 있는 효과가 없어요.')
    description='Cut Studio effect stack'
    root=ET.Element('effectgroup',{'id':name,'parentIn':'0','description':description,**({'type':'customAudio'} if kind=='audio' else {})})
    ET.SubElement(root,'description').text=description
    for service,enabled,properties in kept:
        node=ET.SubElement(root,'effect',{'id':service})
        for key,value in [*properties,*([] if enabled else [('disable','1')])]:
            ET.SubElement(node,'property',{'name':key}).text=value
    ET.indent(root,space='  ')
    return ET.tostring(root,encoding='unicode',short_empty_elements=True)+'\n'


def register(registry):
    app=registry.app
    def chain(value):
        import effect_scopes
        kind=value.get('kind')
        if kind not in ('video','audio'):raise ValueError('화면 효과와 소리 효과 가운데 하나를 고르세요.')
        parts=effect_scopes.stack({key:value[key] for key in ('effects','audioFX') if key in value},app,'master')
        volume=value.get('volume')
        if volume is not None and (type(volume) not in (int,float) or not 0<=volume<=2):raise ValueError('볼륨 값이 올바르지 않아요.')
        return kind,parts.get('effects',[]),parts.get('audioFX'),volume
    def check(request):
        value=request.json(128*1024,keys=('kind',),optional=('effects','audioFX','volume'))
        return {'rows':[{key:row[key] for key in ('type','ok','reason')} for row in plan(*chain(value))]}
    def save(request):
        value=request.json(128*1024,keys=('kind','name'),optional=('effects','audioFX','volume','allowLoss'))
        return {'xml':write(value['name'],*chain(value),allow_loss=value.get('allowLoss') is True)}
    def load(request):
        result=read(request.json(6*MAX_XML+64,keys=('xml',))['xml'])
        effects=app.normalize_effects(result['effects'])
        if effects!=result['effects']:raise ValueError(BAD)
        return result
    registry.get('kdenlive-stack',lambda request:{'mapping':documentation()})
    registry.post('kdenlive-stack/check',check)
    registry.post('kdenlive-stack/write',save)
    registry.post('kdenlive-stack/read',load)
