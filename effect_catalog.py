"""Public description of every effect this build can render.

Each entry has a stable ID, a parameter schema with units, ranges and defaults, and its needs:
bit depth, processing unit, platform, licence and FFmpeg filters.  The filter list is read from the
graph that the renderer really builds, and an effect of a feature module is described by its own
normaliser, so no registered effect can be missing or described wrongly.
"""
from __future__ import annotations
import re
import subprocess
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
import audio_fx
import scope_filters
from native_project_effects import VIGNETTE
from transitions import SPATIAL

PLATFORMS=['macOS']
PROBE_SECONDS=30
FILTER_ROW=re.compile(r'^\s*[TSC.]{2,3}\s+(\w+)\s+\S+->\S+',re.M|re.ASCII)
# FFmpeg builds without --enable-gpl leave these out.
GPL_FILTERS=frozenset(('boxblur','colormatrix','cover_rect','cropdetect','delogo','eq','find_rect','fspp','histeq','hqdn3d',
    'kerndeint','mcdeint','mpdecimate','nnedi','owdenoise','perspective','phase','pp7','pullup','repeatfields','sab',
    'signature','smartblur','spp','stereo3d','super2xsai','tinterlace','uspp','vaguedenoiser'))
MISSING='설치된 FFmpeg에 {} 필터가 없어요. Homebrew의 ffmpeg를 다시 설치하세요.'
_lock=threading.Lock()
_filters={}
_built={}


def number(ko,en,low,high,default,unit='',step=1):
    return {'type':'number','label':{'ko':ko,'en':en},'min':low,'max':high,'default':default,'step':step,'unit':unit}


def toggle(ko,en,default=False):
    return {'type':'toggle','label':{'ko':ko,'en':en},'default':default}


def choice(ko,en,default,rows):
    return {'type':'choice','label':{'ko':ko,'en':en},'default':default,
            'choices':[{'value':value,'label':{'ko':first,'en':second}} for value,first,second in rows]}


_CENTER={'centerX':number('중심 X','Center X',0,100,50,'%'),'centerY':number('중심 Y','Center Y',0,100,50,'%')}
_CHANNELS=((0,'빨강 (R)','Red (R)'),(1,'초록 (G)','Green (G)'),(2,'파랑 (B)','Blue (B)'))

# type: category, Korean name, English name, parameters
VIDEO={
    'gaussianBlur':('blur','가우시안 블러','Gaussian blur',{
        'x':number('가로 반경','Horizontal radius',0,24,4,'px',.1),'y':number('세로 반경','Vertical radius',0,24,4,'px',.1)}),
    'directionalBlur':('blur','방향 블러','Directional blur',{
        'angle':number('각도','Angle',0,179,0,'°'),'length':number('길이','Span',0,72,18,'px')}),
    'radialBlur':('blur','방사형 블러 (줌)','Radial blur (zoom)',{**_CENTER,'strength':number('강도','Strength',0,55,20,'%')}),
    'spinBlur':('blur','방사형 블러 (회전)','Radial blur (spin)',{**_CENTER,'spinDegrees':number('회전 범위','Rotation span',0,90,30,'°')}),
    'highlightGlow':('light','하이라이트 글로우','Highlight glow',{
        'glowThreshold':number('밝기 임계값','Brightness threshold',0,100,65,'%'),
        'glowRadius':number('확산 반경','Spread radius',1,24,8,'px'),'glowStrength':number('글로우 강도','Glow strength',0,200,70,'%')}),
    VIGNETTE:('light','비네팅 (가장자리 어둡게)','Centered vignette',{'vignetteStrength':number('비네팅 강도','Vignette strength',0,100,60,'%')}),
    'sdrGrade':('color','기본 색 보정 (SDR)','Basic color correction (SDR)',{
        'exposure':number('노출','Exposure',-3,3,0,'EV',.1),'temperature':number('온도','Temperature',-100,100,0),
        'tint':number('틴트','Tint',-100,100,0),'highlights':number('하이라이트 강도','Highlight strength',-100,100,0)}),
    'rgbCurves':('color','RGB 곡선·색상 휠','RGB curves and color wheels',{
        'curveRed':number('빨강 곡선 가운데','Red curve midpoint',5,95,50,'%'),
        'curveGreen':number('초록 곡선 가운데','Green curve midpoint',5,95,50,'%'),
        'curveBlue':number('파랑 곡선 가운데','Blue curve midpoint',5,95,50,'%'),
        'shadowX':number('암부 온도 축','Shadow warmth',-50,50,0),'shadowY':number('암부 틴트 축','Shadow tint',-50,50,0),
        'midX':number('중간톤 온도 축','Midtone warmth',-50,50,0),'midY':number('중간톤 틴트 축','Midtone tint',-50,50,0),
        'lightX':number('명부 온도 축','Highlight warmth',-50,50,0),'lightY':number('명부 틴트 축','Highlight tint',-50,50,0)}),
    'rgbChannelRoute':('color','RGB 채널 바꾸기','RGB channel routing',{
        'fromRed':choice('빨강 출력의 원본','Red output source',0,_CHANNELS),
        'fromGreen':choice('초록 출력의 원본','Green output source',1,_CHANNELS),
        'fromBlue':choice('파랑 출력의 원본','Blue output source',2,_CHANNELS)}),
    'photoGray':('color','흑백','Black and white',{}),
    'posterize':('stylize','포스터화','Posterize',{'levels':number('단계','Levels',2,32,5)}),
    'photoEmboss':('stylize','엠보스','Emboss',{}),
    'binaryThreshold':('stylize','흑백 임계값','Binarize',{
        'binCut':number('임계값 코드','Threshold code',0,255,128),
        'binAlpha':toggle('휘도 대신 투명도 비교','Compare alpha instead of luma'),'binInvert':toggle('흑백 뒤집기','Invert black and white')}),
    'sharpen':('detail','선명하게 (언샵 마스크)','Sharpen (unsharp mask)',{
        'amount':number('강도','Amount',0,200,75,'%'),'radius':number('반경','Radius',1,6,1,'px'),
        'threshold':number('임계값','Threshold',0,64,4)}),
    'noiseGrain':('detail','노이즈 감소·필름 그레인','Noise reduction and film grain',{
        'noiseReduction':number('노이즈 감소','Noise reduction',0,100,75,'%'),'grainAmount':number('그레인 강도','Grain amount',0,100,0,'%'),
        'grainSeed':number('그레인 패턴 번호','Grain seed',0,255,23),
        'grainAnimate':toggle('프레임마다 그레인 변경','Change grain every frame')}),
    'chromaKey':('key','크로마 키','Chroma key',{
        'keyColor':{'type':'color','label':{'ko':'제거할 색','en':'Key color'},'default':'#00ff00'},
        'tolerance':number('색 허용 범위','Tolerance',1,100,28,'%'),'softness':number('경계 부드러움','Softness',0,100,16,'%'),
        'spill':number('초록·파랑 번짐 제거','Green/blue spill reduction',0,100,40,'%')}),
    'privacyMosaic':('privacy','모자이크 (프라이버시)','Mosaic (privacy)',{
        'mosaicSize':number('블록 크기 (짧은 변)','Block size (short side)',3,50,15,'%'),
        'mosaicLeft':number('영역 왼쪽','Region left',0,95,25,'%'),'mosaicTop':number('영역 위쪽','Region top',0,95,25,'%'),
        'mosaicWidth':number('영역 너비','Region width',5,100,50,'%'),'mosaicHeight':number('영역 높이','Region height',5,100,50,'%')}),
    'lensWarp':('geometry','렌즈 왜곡·보정','Lens distortion and correction',{'lensAmount':number('왜곡 계수','Distortion coefficient',-30,30,15,'%')}),
    'mirrorHorizontal':('geometry','좌우 반전','Flip horizontally',{}),
    'mirrorVertical':('geometry','상하 반전','Flip vertically',{}),
}
_THRESHOLD=('문턱값','Threshold')
AUDIO={
    'dehum':('repair','50/60Hz 험 제거','50/60 Hz hum removal',{
        'frequency':choice('전원 주파수','Mains frequency',50,((50,'50 Hz','50 Hz'),(60,'60 Hz','60 Hz')))}),
    'deesser':('repair','디에서 (치찰음 감소)','De-esser',{
        'frequency':number('주파수','Frequency',4500,9500,6500,'Hz',50),'threshold':number(*_THRESHOLD,-36,-8,-20,'dBFS',.5),
        'depth':number('최대 감소량','Maximum cut',1,15,8,'dB',.5)}),
    'noiseReduction':('repair','저레벨 잡음 감소','Low-level noise reduction',{
        'threshold':number(*_THRESHOLD,-55,-20,-36,'dBFS',.5),'depth':number('최대 감소량','Maximum cut',3,24,12,'dB',.5)}),
    'eq':('equalizer','3밴드 파라메트릭 EQ','3-band parametric EQ',{
        f'bands.{band}.{key}':number(f'밴드 {band+1} {ko}',f'Band {band+1} {en}',low,high,frequency if key=='frequency' else default,unit,step)
        for band,frequency in enumerate(audio_fx.DEFAULT_FREQUENCIES)
        for key,ko,en,low,high,default,unit,step in (('frequency','주파수','frequency',30,16000,None,'Hz',1),
            ('q','Q','Q',.2,10,1,'',.05),('gain','게인','gain',-18,18,0,'dB',.25))}),
    'compressor':('dynamics','컴프레서','Compressor',{
        'threshold':number(*_THRESHOLD,-48,0,-18,'dBFS',.5),'ratio':number('비율','Ratio',1,20,3,':1',.1),
        'attack':number('어택','Attack',1,100,12,'ms'),'release':number('릴리스','Release',20,1000,130,'ms')}),
    'limiter':('dynamics','하드 피크 제한','Hard peak limit',{'ceiling':number('상한','Ceiling',-18,0,-1,'dBFS',.1)}),
}


_DIRECTIONS={'Left':('왼쪽에서','from left'),'Right':('오른쪽에서','from right'),'Up':('아래에서 위로','upward'),'Down':('위에서 아래로','downward')}
TRANSITIONS={'dissolve':('교차 디졸브','Cross dissolve'),'dipBlack':('검정으로 전환','Dip to black'),'dipWhite':('흰색으로 전환','Dip to white'),
    'matchMove':('모션 연결','Motion match'),
    **{kind+direction:(f'{ko} {name}',f'{title} {en}') for kind,name,title in (('wipe','와이프','Wipe'),('push','푸시','Push'),('slide','슬라이드','Slide'))
       for direction,(ko,en) in _DIRECTIONS.items()}}


def label(kind,app):
    if kind in VIDEO:return VIDEO[kind][1]
    spec=app.FEATURES.effects.get(kind)
    return spec.label if spec else kind


# -- Schemas -----------------------------------------------------------------
def _limit(spec,kind,key,value):
    try:return spec.normalize({'type':kind,key:value}).get(key)
    except ValueError:return None


def derived(kind,spec):
    """Parameters of a feature effect, read from the answers of its normaliser."""
    params={}
    for key,value in spec.normalize({'type':kind}).items():
        base={'label':{'ko':key,'en':key},'default':value}
        if type(value) is bool:params[key]={'type':'toggle',**base}
        elif type(value) in (int,float):
            low,high=(_limit(spec,kind,key,bound) for bound in (-1e9,1e9))
            sample=_limit(spec,kind,key,(low if low is not None else value)+.123456789)
            fraction=f'{sample:.6f}'.rstrip('0').partition('.')[2] if type(sample) in (int,float) else ''
            params[key]={'type':'number',**base,'min':low,'max':high,'step':10.0**-len(fraction) if fraction else 1,'unit':''}
        elif isinstance(value,str) and re.fullmatch('#[0-9a-f]{6}',value):params[key]={'type':'color',**base}
        else:params[key]={'type':'value',**base}
    return params


def schema(kind,app):
    if kind in VIDEO:return VIDEO[kind][3]
    spec=app.FEATURES.effects.get(kind)
    return derived(kind,spec) if spec else None


def sample(kind,app):
    """A valid effect of this type that changes the picture."""
    values={'type':kind,'enabled':True}
    effect=app.normalize_effects([values])[0]
    for key,param in schema(kind,app).items():
        if scope_filters.active(effect,app):break
        if param['type']=='number' and param['max'] is not None:values[key]=param['max']
        elif param['type']=='choice':values[key]=next(row['value'] for row in param['choices'] if row['value']!=param['default'])
        effect=app.normalize_effects([values])[0]
    return effect


def problem(effect,app):
    """Korean reason why one authored effect is not valid, or None."""
    kind=effect.get('type') if type(effect) is dict else None
    params=schema(kind,app) if type(kind) is str else None
    if params is None:return f"'{str(kind)[:40]}' 효과는 이 버전에 없어요."
    name=label(kind,app)
    for key,value in effect.items():
        if key in ('type','enabled'):
            if key=='enabled' and type(value) is not bool:return f"'{name}'의 사용 여부가 올바르지 않아요."
            continue
        param=params.get(key)
        if param is None:
            if kind in VIDEO:return f"'{name}'에 알 수 없는 값이 있어요: {key[:40]}"
            continue
        title=param['label']['ko']
        if param['type']=='number':
            low,high=param['min'],param['max']
            if type(value) not in (int,float) or low is not None and not low<=value or high is not None and not value<=high:
                return f"'{name}'의 {title}: {low}~{high}{param['unit']} 사이로 입력하세요."
        elif param['type']=='toggle' and type(value) is not bool or param['type']=='choice' and value not in [row['value'] for row in param['choices']]:
            return f"'{name}'의 {title} 값이 올바르지 않아요."
        elif param['type']=='color' and not (type(value) is str and re.fullmatch('#[0-9a-fA-F]{6}',value)):
            return f"'{name}'의 {title}: #rrggbb 형식의 색을 입력하세요."
    return None


# -- What the renderer needs -------------------------------------------------
def used_filters(graph):
    """Names of the FFmpeg filters in a filter graph."""
    plain=re.sub(r"'[^']*'",'',graph.replace('\\,',''))
    parts=re.split(r'[;,]',re.sub(r'\[[^\]]*\]','',plain))
    return {match[1] for part in parts if (match:=re.match(r'\s*([a-z][a-z0-9_]*)(?:@\w+)?(?:=|\s*$)',part))}


def video_graph(effect,app,folder,*,size=(64,36),fps=30,frames=3):
    """A complete test graph that ends in ``[out]``, with the extra inputs of the effect."""
    inputs=[];folder=Path(folder)
    def add_input(values):
        inputs.append(list(values))
        return len(inputs)-1
    def localpath(value):
        # The probe runs inside the folder, so its own files need no drive or directory name.
        value=Path(value)
        return app.localpath(value.relative_to(folder).as_posix() if value.is_relative_to(folder) else value)
    width,height=size
    graph=[f'testsrc2=s={width}x{height}:r={fps}:d={frames/fps:.6f}[in]']
    stage=SimpleNamespace(graph=graph,add_input=add_input,tag='probe',width=width,height=height,canvas=size,fps=fps,start=0,
        duration=frames/fps,frames=frames,kind='video',clip=None,temp=folder,localpath=localpath,transparent=True)
    graph.append(f'[{scope_filters.apply([effect],"in",stage,app)}]null[out]')
    return ';'.join(graph),inputs


def audio_graph(unit):
    value=audio_fx.normalize({unit:{'enabled':True,'bands':[{'gain':3},{'gain':3},{'gain':3}]}})
    return 'sine=frequency=440:duration=0.2:sample_rate=48000,aformat=channel_layouts=stereo'+audio_fx.filter_suffix(value)+'[out]'


def _needs(kind,app):
    try:
        with tempfile.TemporaryDirectory(prefix='cut-effect-') as folder:graph,inputs=video_graph(sample(kind,app),app,folder)
    except Exception:
        # A feature effect may need a real clip.  The probe reports the reason to the user.
        return None
    names=used_filters(graph)
    for values in inputs:
        if '-i' in values and 'lavfi' in values:names|=used_filters(str(values[values.index('-i')+1]))
    return sorted(names-{'testsrc2','null'})


def installed(app):
    """Filters of the configured FFmpeg, or None when they cannot be listed."""
    if app.FFMPEG not in _filters:
        try:
            text=subprocess.run([app.FFMPEG,'-hide_banner','-filters'],stdin=subprocess.DEVNULL,capture_output=True,
                                text=True,encoding='utf-8',errors='replace',timeout=10,check=True).stdout
        except (OSError,subprocess.SubprocessError):return None
        names=set(FILTER_ROW.findall(text))
        if not names:return None
        _filters[app.FFMPEG]=names
    return _filters[app.FFMPEG]


def _entry(kind,row,params,filters,available,*,sort,scopes,preview,origin):
    missing=sorted(set(filters or ())-available) if available is not None else []
    known=filters is not None and available is not None
    return {'id':f'{sort}.{kind}','type':kind,'kind':sort,'category':row[0],'label':{'ko':row[1],'en':row[2]},'params':params,
            'scopes':scopes,'origin':origin,'bits':8 if sort!='audio' else 32,'color':'SDR RGBA' if sort!='audio' else '48 kHz stereo float',
            'render':'CPU','preview':preview,'platforms':PLATFORMS,
            'licence':'GPL-2.0-or-later' if GPL_FILTERS&set(filters or ()) else 'LGPL-2.1-or-later',
            'filters':filters,'checked':known,'available':not missing,'reason':MISSING.format(', '.join(missing)) if missing else ''}


def catalog(app):
    """Every video effect, audio unit and transition with its schema, needs and availability."""
    available=installed(app)
    with _lock:
        for kind in (*VIDEO,*app.FEATURES.effects):
            if kind not in _built:_built[kind]=_needs(kind,app)
    entries=[]
    for kind,row in VIDEO.items():
        scopes=['clip','track','master'] if kind==VIGNETTE else ['source','clip','track','master']
        entries.append(_entry(kind,row,row[3],_built[kind],available,sort='video',scopes=scopes,preview='WebGL 2',origin='builtin'))
    for kind,spec in app.FEATURES.effects.items():
        entries.append(_entry(kind,('other',spec.label,spec.label),derived(kind,spec),_built[kind],available,sort='video',
                              scopes=['source','clip','track','master'],preview='Canvas 2D',origin='feature'))
    for unit,row in AUDIO.items():
        entries.append(_entry(unit,row,row[3],sorted(used_filters(audio_graph(unit))-{'sine','aformat'}),available,sort='audio',
                              scopes=['source','clip','track','master'],preview='Web Audio',origin='builtin'))
    for kind,names in TRANSITIONS.items():
        needs=['overlay'] if kind in SPATIAL else ['blend','geq','overlay'] if kind=='matchMove' else ['blend','overlay']
        entries.append(_entry(kind,('transition',*names),{'duration':number('길이','Duration',.016,8,1,'s',.001)},needs,available,
                              sort='transition',scopes=['clip'],preview='Canvas 2D',origin='builtin'))
    return {'effects':entries,'engineListed':available is not None}


# -- Real render check -------------------------------------------------------
def probe(sort,kind,app):
    """Run the filters of one effect in the configured FFmpeg on a tiny generated picture or tone."""
    if sort=='audio' and kind in AUDIO:
        return _run(app,audio_graph(kind),[],None)
    if sort!='video' or schema(kind,app) is None:raise ValueError('확인할 수 없는 효과예요.')
    with tempfile.TemporaryDirectory(prefix='cut-effect-') as folder:
        try:graph,inputs=video_graph(sample(kind,app),app,folder)
        except Exception as error:
            return {'ok':False,'reason':str(error)[:200] if isinstance(error,ValueError) else '이 효과는 실제 클립이 있어야 확인할 수 있어요.'}
        return _run(app,graph,inputs,folder)


def _run(app,graph,inputs,folder):
    args=[app.FFMPEG,'-hide_banner','-loglevel','error','-nostdin',*(value for row in inputs for value in row),
          '-filter_complex',graph,'-map','[out]','-f','null','-']
    try:
        done=subprocess.run([str(value) for value in args],stdin=subprocess.DEVNULL,capture_output=True,text=True,
                            encoding='utf-8',errors='replace',timeout=PROBE_SECONDS,cwd=folder)
    except subprocess.TimeoutExpired:return {'ok':False,'reason':'FFmpeg 확인이 30초 안에 끝나지 않았어요.'}
    except OSError:return {'ok':False,'reason':'FFmpeg를 실행하지 못했어요.'}
    if done.returncode==0:return {'ok':True,'reason':''}
    missing=re.search(r"No such filter: '(\w+)'",done.stderr)
    return {'ok':False,'reason':MISSING.format(missing[1]) if missing else 'FFmpeg가 이 효과를 처리하지 못했어요.'}


def register(registry):
    app=registry.app;running=threading.Lock()
    def run_probe(request):
        value=request.json(4096,keys=('kind','type'))
        if not all(type(value[key]) is str and len(value[key])<=64 for key in ('kind','type')):raise ValueError('확인할 수 없는 효과예요.')
        if not running.acquire(blocking=False):raise ValueError('다른 효과를 확인하고 있어요. 잠시 뒤 다시 시도하세요.')
        try:return probe(value['kind'],value['type'],app)
        finally:running.release()
    def check(request):
        rows=request.json(256*1024,keys=('effects',))['effects']
        if type(rows) is not list or len(rows)>64:raise ValueError('효과 목록이 올바르지 않아요.')
        reasons=[problem(row,app) for row in rows]
        return {'valid':not any(reasons),'reasons':reasons}
    registry.get('effect-catalog',lambda request:catalog(app))
    registry.post('effect-catalog/probe',run_probe)
    registry.post('effect-catalog/check',check)
