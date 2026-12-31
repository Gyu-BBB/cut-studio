"""Effect stacks for a source, a track and the whole programme.

A clip keeps its stack in ``effects`` and ``audioFX``.  The other scopes use the same shapes:
``binEffects`` {asset ID: stack} and ``masterEffects`` on the project, ``trackEffects`` on a track.
Picture and sound pass the stacks in the order source, clip, track, master.
"""
from __future__ import annotations
from dataclasses import dataclass
from types import SimpleNamespace
import audio_fx
import effect_catalog
import kdenlive_stack_map
import noise_grain
import scope_filters
import track_layers
from native_project_effects import VIGNETTE

MAX_EFFECTS=8
MAX_NAME=60
GROUP_SCHEMA='cut-studio.effect-group'
SCOPES=('source','track','master')
NAMES={'source':'소스 효과','track':'트랙 효과','master':'마스터 효과'}
LAYER_STYLES=('layerShadow','layerOutline','layerGloss')
AUDIO_FORMAT='aformat=sample_rates=48000:channel_layouts=stereo'


# -- Data --------------------------------------------------------------------
@dataclass(frozen=True)
class AudioPart:
    """One audio member of a stack.  ``suffix(value)`` is '' or FFmpeg filters that start with a comma."""
    normalize: object
    suffix: object


def lossless(raw,value):
    """True when normalising kept every authored value.  Missing defaults may be filled in."""
    if type(raw) is dict:return type(value) is dict and all(key in value and lossless(item,value[key]) for key,item in raw.items())
    if type(raw) is list:return type(value) is list and len(raw)==len(value) and all(map(lossless,raw,value))
    if type(raw) in (int,float):return type(value) in (int,float) and raw==value
    return type(raw) is type(value) and raw==value


def _audio_fx(raw):
    value=audio_fx.normalize(raw)
    if type(raw) is not dict or not lossless(raw,value):raise ValueError('오디오 효과 값이 올바르지 않아요.')
    return value


AUDIO_PARTS={'audioFX':AudioPart(_audio_fx,audio_fx.filter_suffix)}


def audio_part(key,normalize,suffix):
    """Let every scope carry another audio member next to ``audioFX``.  Parts run in the order they were added.

    ``normalize(value)`` returns the strict value or raises ValueError with a Korean message.
    ``suffix(value)`` returns '' or filters for 48 kHz stereo sound, each after a comma."""
    AUDIO_PARTS[key]=AudioPart(normalize,suffix)


def stack(raw,app,scope,*,picture=True,sound=True):
    """Strict, lossless copy of one effect stack.  Raises ValueError with a Korean reason."""
    name=NAMES[scope]
    if type(raw) is not dict or not set(raw)<={'enabled','effects',*AUDIO_PARTS} or type(raw.get('enabled',True)) is not bool:
        raise ValueError(f'{name} 값이 올바르지 않아요.')
    result={}
    if 'enabled' in raw:result['enabled']=raw['enabled']
    if 'effects' in raw:
        rows=raw['effects']
        if type(rows) is not list or len(rows)>MAX_EFFECTS:raise ValueError(f'{name}는 {MAX_EFFECTS}개까지 넣을 수 있어요.')
        if rows and not picture:raise ValueError(f'소리만 있는 대상에는 화면용 {name}를 넣을 수 없어요.')
        effects=app.normalize_effects(rows)
        if not lossless(rows,effects):raise ValueError(f'{name}에 지원하지 않는 효과나 범위를 벗어난 값이 있어요.')
        if scope=='source':_require_source_effects(effects)
        result['effects']=effects
    for key,part in AUDIO_PARTS.items():
        if key not in raw:continue
        if not sound:raise ValueError(f'소리가 없는 대상에는 소리용 {name}를 넣을 수 없어요.')
        result[key]=part.normalize(raw[key])
    return result


def _require_source_effects(effects):
    if any(fx['type']==VIGNETTE for fx in effects):
        raise ValueError('비네팅은 소스 효과로 쓸 수 없어요. 클립, 트랙 또는 마스터에 넣으세요.')
    if any(noise_grain.animated(fx) for fx in effects):
        raise ValueError('움직이는 그레인은 소스 효과로 쓸 수 없어요. 그레인을 고정하거나 클립, 트랙 또는 마스터에 넣으세요.')


def bin_field(raw,context):
    if type(raw) is not dict or len(raw)>len(context.assets):raise ValueError('소스 효과 값이 올바르지 않아요.')
    result={}
    for key,value in raw.items():
        asset=context.assets.get(key) if context.app.cleanid(key) else None
        if asset is None:raise ValueError('소스 효과가 프로젝트에 없는 미디어를 가리켜요.')
        result[key]=stack(value,context.app,'source',picture=asset['type']!='audio',sound=asset['type']!='image')
    return result


def track_field(raw,track,context):
    if track.get('role'):raise ValueError('자막 트랙에는 트랙 효과를 넣을 수 없어요.')
    return stack(raw,context.app,'track',picture=track['type']=='visual')


def master_field(raw,context):
    return stack(raw,context.app,'master')


def remap(project,mapping):
    """Follow asset IDs that were replaced by a relink or a package import."""
    stacks=project.get('binEffects')
    if type(stacks) is dict:project['binEffects']={mapping.get(key,key):value for key,value in stacks.items()}


# -- Reading a stack ---------------------------------------------------------
def pictures(value,app):
    """The effects of a stack that change the picture, in order."""
    if not value or value.get('enabled') is False:return []
    return [fx for fx in value.get('effects',[]) if scope_filters.active(fx,app)]


def sounds(value):
    """FFmpeg filters of the audio side of a stack: '' or filters that start with a comma."""
    if not value or value.get('enabled') is False:return ''
    return ''.join(part.suffix(value[key]) for key,part in AUDIO_PARTS.items() if key in value)


def in_use(scope,app):
    def find(project):
        stacks=((project.get('binEffects') or {}).values() if scope=='source' else [project.get('masterEffects')] if scope=='master'
                else [track.get('trackEffects') for track in project['tracks']])
        return NAMES[scope] if any(pictures(value,app) or sounds(value) for value in stacks) else None
    return find


# -- Source scope ------------------------------------------------------------
def _source_conflict(clip,clips):
    """Reason why the source effects cannot reach this instance, or None."""
    if clip.get('frei0rStillInvert') or clip.get('frei0rVideoInvert'):return '로컬 색 반전'
    if any((clip.get(key) or {}).get('enabled') for key in LAYER_STYLES):return '레이어 스타일'
    for other in clips:
        move=other.get('transition') or {}
        if move.get('kind')==track_layers.MATCH and clip['id'] in (other['id'],move['fromId']):return '모션 연결 전환'
    return None


def with_sources(project,app):
    """Give every visible instance of an asset the effects of that asset, in front of its own stack."""
    stacks={asset:value for asset,value in (project.get('binEffects') or {}).items() if pictures(value,app) or sounds(value)}
    if not stacks:return project
    muted={track['id'] for track in project['tracks'] if track['muted']}
    names={asset['id']:asset.get('name','') for asset in project['assets']}
    clips=[]
    for clip in project['clips']:
        value=stacks.get(clip.get('assetId'))
        if value is None or clip['trackId'] in muted:
            clips.append(clip);continue
        clip=dict(clip)
        if sounds(value):clip['sourceAudio']=sounds(value)
        effects=pictures(value,app) if clip['kind']!='audio' else []
        if effects:
            conflict=_source_conflict(clip,project['clips'])
            if conflict:
                raise ValueError(f"'{names[clip['assetId']][:40]}'의 소스 효과는 {conflict}이 있는 클립에 적용할 수 없어요. 소스 효과를 끄거나 클립의 {conflict}을 제거하세요.")
            clip.update(effects=[*effects,*clip.get('effects',[])],sourceEffectCount=len(effects))
        clips.append(clip)
    return {**project,'clips':clips}


# -- Track scope -------------------------------------------------------------
def track_rule(app):
    """Hook for ``Registry.track_layer``: run the visual stack of a track on its finished layers."""
    def rule(track,stage):
        effects=pictures(track.get('trackEffects'),app)
        if not effects:return None
        whole=any(scope_filters.temporal(fx,app) for fx in effects)
        def process(layer):
            label=layer.label
            if not whole:
                # Frames without a clip stay clear, so the effects can skip them.  Timestamps do not change.
                stage.graph.append(f"[{label}]select='{track_layers.during(layer.windows)}'[{layer.tag}_shown]")
                label=f'{layer.tag}_shown'
            return scope_filters.apply(effects,label,SimpleNamespace(**{**vars(stage),'tag':layer.tag}),app)
        return {'process':process}
    return rule


class AudioBuses:
    """Sum, stack and gain of every audible track that has an active audio stack.

    ``clip_gain`` maps a track to the gain of its clips: the track gain, or 1 when the bus applies it."""
    def __init__(self,project,track_gain):
        self.buses={}
        for track in project['tracks']:
            suffix=sounds(track.get('trackEffects'))
            if suffix and track_gain.get(track['id']):self.buses[track['id']]=(suffix,track_gain[track['id']])
        self.clip_gain={**track_gain,**dict.fromkeys(self.buses,1)}

    def mix(self,graph,labels,clips,duration,tag):
        """Replace the labels of clips on bus tracks by one label per track.  A label ends with its clip number."""
        rest=[];members={}
        for label in labels:
            track=clips[int(label.lstrip('abcdefghijklmnopqrstuvwxyz'))]['trackId']
            (members.setdefault(track,[]) if track in self.buses else rest).append(label)
        for number,(track,inputs) in enumerate(members.items()):
            suffix,gain=self.buses[track];name=f'{tag}{number}'
            graph.append(f'anullsrc=r=48000:cl=stereo:d={duration:.6f}[{name}_silence]')
            graph.append(''.join(f'[{label}]' for label in (f'{name}_silence',*inputs))+
                         f'amix=inputs={len(inputs)+1}:duration=first:normalize=0,{AUDIO_FORMAT}{suffix},volume={gain:.6f}[{name}]')
            rest.append(name)
        return rest


# -- Master scope ------------------------------------------------------------
def master_picture(app):
    """Hook for ``Registry.video_tail``: the visual master stack on the finished picture."""
    def finish(project,label,stage):
        effects=pictures(project.get('masterEffects'),app)
        if not effects:return label
        graph=stage.graph;source=label
        local=SimpleNamespace(**{**vars(stage),'tag':'master','kind':'video'})
        if stage.region and not any(scope_filters.temporal(fx,app) for fx in effects):
            # Only the exported frames need the stack.  Their timestamps do not change.  A cached preview may
            # already have dropped frames in front, so the range is given in time and not in frame numbers.
            # One more frame stays at the end: overlay drops the last frame of a stream that a trim has closed.
            first,last=max(0,stage.region[0]-.25)/stage.fps,(stage.region[1]+.75)/stage.fps
            graph.append(f'[{label}]trim=start={first:.9f}:end={last:.9f}[master_range]');source='master_range'
        done=scope_filters.apply(effects,source,local,app)
        # A key or a lens can clear pixels.  Lay the picture on the programme background again.
        clear,straight=('@0',':alpha=straight') if stage.transparent else ('','')
        graph.append(f'color=c=black{clear}:s={stage.width}x{stage.height}:r={stage.fps}:d={stage.duration:.6f}'
                     f'{",format=rgba" if clear else ""}[master_canvas]')
        graph.append(f'[master_canvas][{done}]overlay=x=0:y=0:eof_action=pass:repeatlast=0:format=auto{straight}[master_done]')
        return 'master_done'
    return finish


def master_sound(project):
    """Hook for ``Registry.audio_tail``: the audio master stack on the mix, before the safety limiter."""
    return sounds(project.get('masterEffects')).removeprefix(',')


# -- Cost --------------------------------------------------------------------
def require_time(project,layers,stage,app,wall):
    """Refuse a render whose scope stacks would take more than half of its time limit."""
    size=stage.width*stage.height/1e6
    low,high=stage.region or (0,stage.frames)
    spent=[]
    for track in project['tracks']:
        effects=pictures(track.get('trackEffects'),app)
        whole=any(scope_filters.temporal(fx,app) for fx in effects)
        frames=sum(stage.frames if whole else sum(last-first for first,last in layer.windows) for layer in layers.tracks.get(track['id'],()))
        spent+=[(scope_filters.seconds(fx,app)*size*frames,f"트랙 '{track.get('name','')[:24]}'",fx['type']) for fx in effects]
    effects=pictures(project.get('masterEffects'),app)
    frames=stage.frames if any(scope_filters.temporal(fx,app) for fx in effects) else high-low
    spent+=[(scope_filters.seconds(fx,app)*size*frames,'마스터',fx['type']) for fx in effects]
    total=sum(row[0] for row in spent)
    if total<=wall/2:return
    _,where,kind=max(spent)
    raise ValueError(f"{where}의 '{effect_catalog.label(kind,app)}' 효과는 이 길이와 해상도에서 계산량이 너무 커요. "
                     '효과를 끄거나 내보낼 구간, 해상도를 줄이세요.')


# -- Named groups ------------------------------------------------------------
def group(raw,app):
    """Validate a shareable effect chain.  Values are never repaired."""
    if (type(raw) is not dict or raw.get('schema')!=GROUP_SCHEMA or type(raw.get('version')) is not int or raw['version']!=1
        or not {'schema','version','name'}<set(raw)<={'schema','version','name','effects',*AUDIO_PARTS}):
        raise ValueError('컷 스튜디오 효과 묶음 파일이 아니에요.')
    name=raw['name']
    if type(name) is not str or not 0<len(name.strip())<=MAX_NAME or not name.isprintable():
        raise ValueError(f'효과 묶음 이름은 1~{MAX_NAME}자로 입력하세요.')
    parts={key:value for key,value in raw.items() if key not in ('schema','version','name')}
    value=stack(parts,app,'master')
    if not value.get('effects') and not any(key in value for key in AUDIO_PARTS):raise ValueError('효과 묶음이 비어 있어요.')
    return {'schema':GROUP_SCHEMA,'version':1,'name':name.strip(),**value}


def register(registry):
    app=registry.app
    registry.root_field('binEffects',bin_field)
    registry.root_field('masterEffects',master_field)
    registry.track_field('trackEffects',track_field)
    registry.remap_assets(remap)
    for scope in SCOPES:registry.in_use(in_use(scope,app))
    registry.prepare(lambda project,options:with_sources(project,app))
    registry.clip_audio(lambda clip:clip.get('sourceAudio','').removeprefix(','),order=-100)
    registry.track_layer(track_rule(app))
    registry.video_tail(master_picture(app),order=500)
    registry.audio_tail(master_sound,order=500)
    registry.post('effect-group',lambda request:{'group':group(request.json(256*1024,keys=('group',))['group'],app)})
    effect_catalog.register(registry)
    kdenlive_stack_map.register(registry)
