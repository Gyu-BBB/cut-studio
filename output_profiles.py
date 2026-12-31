"""Extra output profiles: what each one keeps, the encoder it needs and its FFmpeg arguments.

The renderer composites once for a *carrier* preset it already knows: ProRes 422 for opaque
pictures, ProRes 4444 for alpha, WAV for sound and PNG frames for sequences.  A video profile
only replaces the codec arguments of its carrier, so timing, alpha and effects stay the
renderer's own.  Compressed audio, animations and other image formats are derived afterwards
from a lossless carrier.  The existing presets are not touched by this module.
"""
from __future__ import annotations
import json
import math
import struct
from dataclasses import dataclass, field

import hardware_diagnostics
import output_cadence
import output_size
import project_authored_metadata

UNKNOWN='지원하지 않는 출력 프로필이에요.'
ENGINE_UNKNOWN='FFmpeg의 인코더 목록을 확인하지 못해 이 형식을 쓸 수 없어요.'
COLOUR='outputProfileColour'
ANIMATION_SECONDS=60
AUDIO_LAYOUTS=('stereo','mono','left','right')
FRAME_RATES=(24,25,30,50,60)
X_PRESETS=('ultrafast','veryfast','fast','medium','slow','veryslow')
SPEEDS=('fast','medium','slow')


@dataclass(frozen=True)
class Codec:
    """One video codec: encoders in order of preference and the controls it understands."""
    probe:str
    encoders:tuple
    modes:tuple=()
    crf:tuple=()              # lowest, highest, default
    presets:tuple=()
    preset:str=''


CODECS={
    'h264':Codec('h264',('libx264',),('crf','bitrate','twopass'),(0,51,18),X_PRESETS,'medium'),
    'hevc':Codec('hevc',('libx265',),('crf','bitrate'),(0,51,20),X_PRESETS,'fast'),
    'vp9':Codec('vp9',('libvpx-vp9',),('crf','bitrate','twopass'),(0,63,28),SPEEDS,'medium'),
    'av1':Codec('av1',('libsvtav1','libaom-av1'),('crf','bitrate'),(0,63,30),SPEEDS,'medium'),
    'dnxhr_hq':Codec('dnxhd',('dnxhd',)),'dnxhr_hqx':Codec('dnxhd',('dnxhd',)),'dnxhr_444':Codec('dnxhd',('dnxhd',)),
    'proxy':Codec('prores',('prores_ks',)),'lt':Codec('prores',('prores_ks',)),'hq':Codec('prores',('prores_ks',)),
    '4444xq':Codec('prores',('prores_ks',)),
    'ffv1':Codec('ffv1',('ffv1',)),
}
PRORES={'proxy':('0','apco'),'lt':('1','apcs'),'hq':('3','apch'),'4444xq':('5','ap4x')}
# encoder, ffprobe codec name, offered kbps, default kbps
AUDIO={
    'aac':('aac','aac',(96,128,192,256,320),192),'opus':('libopus','opus',(64,96,128,160,192,256),160),
    'mp3':('libmp3lame','mp3',(96,128,160,192,256,320),256),'vorbis':('libvorbis','vorbis',(96,128,160,192,256,320),192),
    'alac':('alac','alac',(),None),'flac':('flac','flac',(),None),
    'pcm16':('pcm_s16le','pcm_s16le',(),None),'pcm24':('pcm_s24le','pcm_s24le',(),None),'pcm32f':('pcm_f32le','pcm_f32le',(),None),
}
LOSSLESS=frozenset(('alac','flac','pcm16','pcm24','pcm32f'))


@dataclass(frozen=True)
class Profile:
    id:str
    group:str                 # video, alpha, audio, animation or sequence
    ko:str
    en:str
    ext:str
    mux:str
    codec:str=''
    pix:str=''
    bits:int=8
    alpha:bool=False
    audio:tuple=()            # offered audio codecs, the first is the default
    rates:tuple=(48000,)
    note_ko:str=''
    note_en:str=''
    encoder:str=field(default='')   # image and animation encoder

    @property
    def carrier(self):
        if self.group=='audio':return 'wavPcm24'
        if self.group=='sequence':return 'pngSequence'
        return 'prores4444Alpha' if self.alpha else 'prores422'


ROWS=(
    Profile('h264-mov','video','H.264 · MOV','H.264 · MOV','.mov','mov','h264','yuv420p',8,audio=('aac','pcm24'),note_ko='거의 모든 앱에서 열려요. 8비트 4:2:0이에요.',note_en='Opens almost everywhere. 8-bit 4:2:0.'),
    Profile('h264-mkv','video','H.264 · MKV','H.264 · MKV','.mkv','matroska','h264','yuv420p',8,audio=('aac','opus','flac'),note_ko='8비트 4:2:0이고 무손실 FLAC 소리를 담을 수 있어요.',note_en='8-bit 4:2:0. Can carry lossless FLAC sound.'),
    Profile('hevc10-mov','video','HEVC 10비트 · MOV','HEVC 10-bit · MOV','.mov','mov','hevc','yuv420p10le',10,audio=('aac','pcm24'),note_ko='10비트로 저장해 그라데이션 줄무늬가 적어요. 합성은 8비트로 해요.',note_en='Stored as 10-bit for smoother gradients. Compositing is 8-bit.'),
    Profile('hevc10-mkv','video','HEVC 10비트 · MKV','HEVC 10-bit · MKV','.mkv','matroska','hevc','yuv420p10le',10,audio=('aac','opus','flac'),note_ko='10비트로 저장해요. 합성은 8비트로 해요.',note_en='Stored as 10-bit. Compositing is 8-bit.'),
    Profile('vp9-webm','video','VP9 · WebM','VP9 · WebM','.webm','webm','vp9','yuv420p',8,audio=('opus',),note_ko='웹용 8비트 4:2:0이에요.',note_en='8-bit 4:2:0 for the web.'),
    Profile('vp9-mp4','video','VP9 · MP4','VP9 · MP4','.mp4','mp4','vp9','yuv420p',8,audio=('aac',),note_ko='8비트 4:2:0이에요. QuickTime에서는 열리지 않을 수 있어요.',note_en='8-bit 4:2:0. QuickTime may not open it.'),
    Profile('av1-webm','video','AV1 10비트 · WebM','AV1 10-bit · WebM','.webm','webm','av1','yuv420p10le',10,audio=('opus',),note_ko='파일이 작지만 느려요. 10비트 4:2:0이에요.',note_en='Small files, slow to make. 10-bit 4:2:0.'),
    Profile('av1-mp4','video','AV1 10비트 · MP4','AV1 10-bit · MP4','.mp4','mp4','av1','yuv420p10le',10,audio=('aac','opus'),note_ko='파일이 작지만 느려요. 10비트 4:2:0이에요.',note_en='Small files, slow to make. 10-bit 4:2:0.'),
    Profile('dnxhr-hq','video','DNxHR HQ · MOV','DNxHR HQ · MOV','.mov','mov','dnxhr_hq','yuv422p',8,audio=('pcm24',),note_ko='편집 교환용 8비트 4:2:2예요.',note_en='8-bit 4:2:2 for editorial exchange.'),
    Profile('dnxhr-hqx','video','DNxHR HQX 10비트 · MOV','DNxHR HQX 10-bit · MOV','.mov','mov','dnxhr_hqx','yuv422p10le',10,audio=('pcm24',),note_ko='편집 교환용 10비트 4:2:2예요.',note_en='10-bit 4:2:2 for editorial exchange.'),
    Profile('prores-proxy','video','ProRes 422 Proxy · MOV','ProRes 422 Proxy · MOV','.mov','mov','proxy','yuv422p10le',10,audio=('pcm24',),note_ko='가벼운 편집용 10비트 4:2:2예요.',note_en='Light 10-bit 4:2:2 for editing.'),
    Profile('prores-lt','video','ProRes 422 LT · MOV','ProRes 422 LT · MOV','.mov','mov','lt','yuv422p10le',10,audio=('pcm24',),note_ko='10비트 4:2:2이고 용량이 작아요.',note_en='10-bit 4:2:2 with smaller files.'),
    Profile('prores-hq','video','ProRes 422 HQ · MOV','ProRes 422 HQ · MOV','.mov','mov','hq','yuv422p10le',10,audio=('pcm24',),note_ko='마스터용 10비트 4:2:2예요.',note_en='10-bit 4:2:2 for masters.'),
    Profile('ffv1-mkv','video','FFV1 무손실 · MKV','FFV1 lossless · MKV','.mkv','matroska','ffv1','yuv422p10le',10,audio=('flac','pcm24'),note_ko='10비트 4:2:2로 바꾼 뒤 무손실로 저장해요. 파일이 커요.',note_en='Lossless after conversion to 10-bit 4:2:2. Large files.'),
    Profile('vp9-alpha','alpha','VP9 투명 · WebM','VP9 with alpha · WebM','.webm','webm','vp9','yuva420p',8,True,('opus',),note_ko='투명도를 보존하는 웹용 8비트예요.',note_en='8-bit for the web, keeps transparency.'),
    Profile('prores-4444xq','alpha','ProRes 4444 XQ 투명 · MOV','ProRes 4444 XQ with alpha · MOV','.mov','mov','4444xq','yuva444p10le',10,True,('pcm24',),note_ko='투명도와 4:4:4 색을 보존해요.',note_en='Keeps transparency and 4:4:4 colour.'),
    Profile('ffv1-alpha','alpha','FFV1 투명 무손실 · MKV','FFV1 lossless with alpha · MKV','.mkv','matroska','ffv1','yuva444p10le',10,True,('flac','pcm24'),note_ko='투명도와 4:4:4 색을 무손실로 저장해요.',note_en='Lossless 4:4:4 with transparency.'),
    Profile('audio-wav','audio','WAV','WAV','.wav','wav',audio=('pcm24','pcm16','pcm32f'),rates=(44100,48000,96000),note_ko='압축하지 않아요. 48kHz 24비트 스테레오는 편집 믹스와 샘플까지 같아요.',note_en='Uncompressed. 48 kHz 24-bit stereo is sample-exact to the edit mix.'),
    Profile('audio-flac','audio','FLAC','FLAC','.flac','flac',audio=('flac',),rates=(44100,48000,96000),note_ko='24비트 무손실 압축이에요.',note_en='24-bit lossless compression.'),
    Profile('audio-alac','audio','ALAC · M4A','ALAC · M4A','.m4a','ipod',audio=('alac',),rates=(44100,48000,96000),note_ko='Apple 기기용 24비트 무손실이에요.',note_en='24-bit lossless for Apple devices.'),
    Profile('audio-aac','audio','AAC · M4A','AAC · M4A','.m4a','ipod',audio=('aac',),rates=(44100,48000),note_ko='앞에 인코더 지연이 붙지만 파일에 기록돼 재생기가 맞춰요.',note_en='Encoder delay is written in the file so players can trim it.'),
    Profile('audio-mp3','audio','MP3','MP3','.mp3','mp3',audio=('mp3',),rates=(44100,48000),note_ko='앞에 인코더 지연이 붙어요. 지연을 모르는 재생기에서는 시작이 조금 늦어요.',note_en='Adds encoder delay. Players that ignore it start slightly late.'),
    Profile('audio-opus','audio','Opus','Opus','.opus','opus',audio=('opus',),note_ko='48kHz로 저장하고 앞쪽 지연은 파일에 기록돼요.',note_en='Stored at 48 kHz. The pre-skip is written in the file.'),
    Profile('audio-ogg','audio','Ogg Vorbis','Ogg Vorbis','.ogg','ogg',audio=('vorbis',),rates=(44100,48000),note_ko='손실 압축이에요. 끝 길이가 몇 샘플 다를 수 있어요.',note_en='Lossy. The end can differ by a few samples.'),
    Profile('gif','animation','GIF 애니메이션','Animated GIF','.gif','gif',encoder='gif',note_ko='256색이고 소리가 없어요. 60초까지 만들어요.',note_en='256 colours, no sound, up to 60 seconds.'),
    Profile('webp','animation','WebP 애니메이션','Animated WebP','.webp','webp',alpha=True,encoder='libwebp_anim',note_ko='투명도를 보존하고 소리가 없어요. 60초까지 만들어요.',note_en='Keeps transparency, no sound, up to 60 seconds.'),
    Profile('seq-jpeg','sequence','JPEG 시퀀스 ZIP','JPEG sequence ZIP','.zip','image2',encoder='mjpeg',note_ko='투명한 곳은 검정으로 채워요. 240장까지 만들어요.',note_en='Transparency becomes black. Up to 240 frames.'),
    Profile('seq-png16','sequence','PNG 16비트 시퀀스 ZIP','16-bit PNG sequence ZIP','.zip','image2',bits=16,alpha=True,encoder='png',note_ko='8비트 합성을 16비트 파일로 저장하고 투명도를 보존해요. 240장까지 만들어요.',note_en='8-bit composite stored as 16-bit with alpha. Up to 240 frames.'),
    Profile('seq-tiff16','sequence','TIFF 16비트 시퀀스 ZIP','16-bit TIFF sequence ZIP','.zip','image2',bits=16,alpha=True,encoder='tiff',note_ko='8비트 합성을 16비트 파일로 저장하고 투명도를 보존해요. 240장까지 만들어요.',note_en='8-bit composite stored as 16-bit with alpha. Up to 240 frames.'),
    Profile('seq-exr','sequence','OpenEXR 시퀀스 ZIP','OpenEXR sequence ZIP','.zip','image2',bits=16,alpha=True,encoder='exr',note_ko='16비트 부동소수점이고 화면용 색 값을 그대로 담아요. 선형 변환은 하지 않아요. 240장까지 만들어요.',note_en='16-bit half float holding display-referred values, not linearised. Up to 240 frames.'),
)
PROFILES={row.id:row for row in ROWS}
SEQUENCE_EXT={'mjpeg':'jpg','png':'png','tiff':'tif','exr':'exr'}


# -- Settings -------------------------------------------------------------------
def controls(profile):
    """The settings a profile understands: ``key -> rule``.  The dialog and the validator share it."""
    out={}
    codec=CODECS.get(profile.codec)
    if codec and codec.modes:
        low,high,default=codec.crf
        out['mode']={'type':'choice','values':list(codec.modes),'default':'crf'}
        out['crf']={'type':'int','min':low,'max':high,'default':default,'when':['crf']}
        out['videoKbps']={'type':'int','min':200,'max':200000,'default':8000,'when':['bitrate','twopass']}
        out['preset']={'type':'choice','values':list(codec.presets),'default':codec.preset}
        out['gop']={'type':'int','min':0,'max':600,'default':0}
    if codec:
        if profile.mux in ('mov','mp4'):out['faststart']={'type':'bool','default':True}
        out['outputFps']={'type':'choice','values':[None,*FRAME_RATES],'default':None}
        out['outputSize']={'type':'choice','values':[None,*output_size.SIZES],'default':None}
    if profile.audio:
        out['audioCodec']={'type':'choice','values':list(profile.audio),'default':profile.audio[0]}
        lossy=[name for name in profile.audio if AUDIO[name][2]]
        if lossy:out['audioKbps']={'type':'choice','values':list(AUDIO[lossy[0]][2]),'default':AUDIO[lossy[0]][3]}
        out['channels']={'type':'choice','values':list(AUDIO_LAYOUTS),'default':'stereo'}
        if len(profile.rates)>1:out['sampleRate']={'type':'choice','values':list(profile.rates),'default':48000}
    if profile.group=='animation':
        out['animFps']={'type':'choice','values':[10,12,15,20,25],'default':15}
        out['animWidth']={'type':'choice','values':[320,480,640,960,1280],'default':640}
    if profile.id in ('webp','seq-jpeg'):out['quality']={'type':'int','min':1,'max':100,'default':85}
    return out


def accepts(rule,value):
    if rule['type']=='bool':return type(value) is bool
    if rule['type']=='int':return type(value) is int and rule['min']<=value<=rule['max']
    return any(type(value) is type(item) and value==item for item in rule['values'])


def normalize(raw):
    """Complete, checked settings.  A setting the profile cannot honour is refused, not dropped."""
    if type(raw) is not dict or type(raw.get('profile')) is not str or raw['profile'] not in PROFILES:raise ValueError(UNKNOWN)
    profile=PROFILES[raw['profile']];rules=controls(profile)
    extra=sorted(set(raw)-set(rules)-{'profile'})
    if extra:raise ValueError(f"{profile.ko} 형식은 이 설정을 지원하지 않아요: {', '.join(map(str,extra))[:120]}")
    out={'profile':profile.id}
    for key,rule in rules.items():
        value=raw.get(key,rule['default'])
        if not accepts(rule,value):raise ValueError(f'{profile.ko} 형식의 {key} 값이 지원 범위를 벗어났어요.')
        out[key]=value
    # Keep only what takes effect, so that equal results have equal settings.
    if 'mode' in out:del out['videoKbps' if out['mode']=='crf' else 'crf']
    if out.get('audioCodec') in LOSSLESS:out.pop('audioKbps',None)
    return out


# -- Engine ---------------------------------------------------------------------
def engine(ffmpeg):
    video=hardware_diagnostics.build_encoders(ffmpeg);audio=hardware_diagnostics.build_audio_encoders(ffmpeg)
    return None if video is None or audio is None else frozenset(video)|frozenset(audio)


def video_encoder(profile,listed):
    names=CODECS[profile.codec].encoders if profile.codec else (profile.encoder,) if profile.encoder else ()
    return next((name for name in names if name in listed),None),names


def missing(profile,listed,audio=None):
    """Why this FFmpeg cannot make the profile, or None."""
    if listed is None:return ENGINE_UNKNOWN
    found,names=video_encoder(profile,listed)
    if names and not found:return f"이 FFmpeg에는 {' 또는 '.join(names)} 인코더가 없어 {profile.ko} 형식을 만들 수 없어요."
    needed=[audio] if audio else list(profile.audio)
    if needed and not any(AUDIO[name][0] in listed for name in needed):
        return f"이 FFmpeg에는 {AUDIO[needed[0]][0]} 인코더가 없어 {profile.ko} 형식을 만들 수 없어요."
    return None


def describe(profile,listed):
    encoder=video_encoder(profile,listed)[0] if listed is not None else None
    return {'id':profile.id,'group':profile.group,'ko':profile.ko,'en':profile.en,'ext':profile.ext,'bits':None if profile.group=='audio' else profile.bits,
            'alpha':profile.alpha,'chroma':{'yuv420p':'4:2:0','yuv422p':'4:2:2','yuv444p':'4:4:4'}.get(profile.pix.replace('yuva','yuv').removesuffix('10le'),''),
            'noteKo':profile.note_ko,'noteEn':profile.note_en,'encoder':encoder,'hardware':False,
            'controls':controls(profile),'unavailable':missing(profile,listed)}


# -- FFmpeg arguments -----------------------------------------------------------
def audio_args(settings):
    encoder,_,_,_=AUDIO[settings['audioCodec']];name=settings['audioCodec']
    # The stream letter matters: without it the bit depth would also reach the video encoder.
    args=['-c:a',encoder]
    if 'audioKbps' in settings:args+=['-b:a',f"{settings['audioKbps']}k"]
    if name=='flac':args+=['-sample_fmt:a','s32','-bits_per_raw_sample:a','24']
    if name=='alac':args+=['-sample_fmt:a','s32p','-bits_per_raw_sample:a','24']
    return args


def layout_args(settings):
    channels=settings.get('channels','stereo')
    return ['-ac','2' if channels=='stereo' else '1']


def video_args(profile,encoder,settings,fps):
    """Codec arguments for one encoder.  ``fps`` is the output rate, for the automatic GOP."""
    codec=profile.codec;args=['-c:v',encoder]
    preset=settings.get('preset')
    if encoder in ('libx264','libx265'):
        args+=['-threads','4','-preset',preset]
        if encoder=='libx264':args+=['-profile:v','high']
        else:args+=['-profile:v','main10','-x265-params','log-level=error']
        if profile.mux in ('mov','mp4'):args+=['-tag:v','avc1' if encoder=='libx264' else 'hvc1']
    elif encoder=='libvpx-vp9':
        args+=['-threads','4','-row-mt','1','-deadline','good','-cpu-used',{'fast':'5','medium':'3','slow':'1'}[preset]]
        if profile.alpha:args+=['-auto-alt-ref','0']
    elif encoder=='libsvtav1':args+=['-preset',{'fast':'10','medium':'8','slow':'5'}[preset]]
    elif encoder=='libaom-av1':args+=['-threads','4','-row-mt','1','-cpu-used',{'fast':'8','medium':'6','slow':'4'}[preset]]
    elif encoder=='dnxhd':args+=['-profile:v',codec]
    elif encoder=='prores_ks':
        number,tag=PRORES[codec];args+=['-profile:v',number,'-tag:v',tag,'-threads','4']
        if profile.alpha:args+=['-alpha_bits','16']
    elif encoder=='ffv1':args+=['-level','3','-g','1','-slices','16','-slicecrc','1','-threads','4']
    if 'mode' in settings:
        if settings['mode']=='crf':
            args+=['-crf',str(settings['crf'])]
            if encoder in ('libvpx-vp9','libaom-av1'):args+=['-b:v','0']
        else:args+=['-b:v',f"{settings['videoKbps']}k"]
        args+=['-g',str(settings['gop'] or max(1,round(fps*5)))]
    return args+['-pix_fmt',profile.pix,'-colorspace','bt709','-color_range','tv']


def metadata_args(project,profile):
    """The project's own author fields, when the project asks for them in exports."""
    tags=project_authored_metadata.selected(project)
    return [part for key,value in tags.items() for part in ('-metadata:g',f'{key}={value}')]


def carrier_args(profile,settings,project,listed,*,stage=0,stats=None):
    """Arguments that replace the carrier's codec.  ``stage`` 1 and 2 are the two passes, 0 is a single pass."""
    if profile.group=='animation':
        # A lossless stand-in keeps the picture intact until the palette or WebP step.
        return ('-c:v','ffv1','-level','3','-g','1','-threads','4','-pix_fmt','yuva444p10le' if profile.alpha else 'yuv422p10le',
                '-colorspace','bt709','-color_range','tv','-c:a','pcm_s16le','-f','matroska')
    encoder,_=video_encoder(profile,listed)
    args=video_args(profile,encoder,settings,settings.get('outputFps') or project['fps'])
    if stage:args+=['-pass',str(stage),'-passlogfile',str(stats)]
    # The first pass only gathers statistics; plain PCM keeps its throw-away file valid.
    if stage==1:return tuple(args+['-c:a','pcm_s16le','-f','matroska'])
    args+=audio_args(settings)+layout_args(settings)+['-map_metadata','-1',*metadata_args(project,profile)]
    if profile.mux in ('mov','mp4'):args+=['-movflags','+use_metadata_tags'+('+faststart' if settings['faststart'] else '')]
    return tuple(args+['-f',profile.mux])


def audio_derive(profile,settings,project,source,target):
    side={'left':'c0','right':'c1'}.get(settings['channels'])
    return ['-i',str(source),'-map','0:a:0','-vn',*(['-af',f'pan=mono|c0={side}'] if side else layout_args(settings)),
            *audio_args(settings),'-ar',str(settings.get('sampleRate',48000)),'-map_metadata','-1',
            *metadata_args(project,profile),'-f',profile.mux,str(target)]


def animation_derive(profile,settings,source,target):
    scale=f"fps={settings['animFps']},scale='min({settings['animWidth']},iw)':-2:flags=lanczos"
    if profile.id=='gif':
        return ['-i',str(source),'-filter_complex',f'[0:v]{scale},split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=3[o]',
                '-map','[o]','-an','-loop','0','-f','gif',str(target)]
    return ['-i',str(source),'-vf',f'{scale},format=yuva420p','-an','-c:v',profile.encoder,'-quality',str(settings['quality']),
            '-loop','0','-f','webp',str(target)]


def sequence_derive(profile,settings,fps,start,frames,out):
    source=['-framerate',str(fps),'-start_number',str(start),'-i',str(frames/'frame_%08d.png')]
    target=['-fps_mode','passthrough','-start_number',str(start),'-f','image2',str(out/('frame_%08d.'+SEQUENCE_EXT[profile.encoder]))]
    if profile.encoder=='mjpeg':
        # 1..100 maps onto the MJPEG scale, where 2 is best and 31 is worst.
        scale=round(31-(settings['quality']-1)*29/99)
        return [*source,'-vf','premultiply=inplace=1,format=rgb24','-c:v','mjpeg','-q:v',str(scale),'-pix_fmt','yuvj444p',*target]
    if profile.encoder=='exr':return [*source,'-c:v','exr','-format','half','-compression','zip16','-pix_fmt','gbrapf32le',*target]
    return [*source,'-c:v',profile.encoder,'-pix_fmt','rgba64be' if profile.encoder=='png' else 'rgba64le',*target]


# -- Result check ---------------------------------------------------------------
def probe_args(ffprobe,path):
    return [ffprobe,'-v','error','-count_packets','-show_entries',
            'format=format_name,duration:stream=codec_type,codec_name,codec_tag_string,profile,width,height,pix_fmt,r_frame_rate,'
            'nb_read_packets,duration,start_time,sample_rate,channels,channel_layout,initial_padding,bits_per_raw_sample,'
            'color_range,color_space,color_transfer,color_primaries:stream_tags=alpha_mode','-of','json',str(path)]


def summary(raw):
    """The facts worth keeping from an ffprobe report."""
    data=json.loads(raw)
    keep=('codec_name','codec_tag_string','profile','width','height','pix_fmt','r_frame_rate','duration','start_time','sample_rate','channels',
          'channel_layout','initial_padding','bits_per_raw_sample','color_range','color_space','color_transfer','color_primaries')
    out={'container':data.get('format',{}).get('format_name',''),'duration':data.get('format',{}).get('duration')}
    for stream in data.get('streams',[]):
        kind=stream.get('codec_type')
        if kind not in ('video','audio') or kind in out:continue
        row={key:stream[key] for key in keep if key in stream}
        row['packets']=int(stream.get('nb_read_packets') or 0)
        if stream.get('tags',{}).get('alpha_mode')=='1':row['alpha']=True
        out[kind]=row
    return out


def webp_summary(path):
    """Frame count and canvas of an animated WebP, which ffprobe cannot read."""
    size=path.stat().st_size;frames=0;canvas=None;alpha=False
    with path.open('rb') as data:
        head=data.read(12)
        if len(head)!=12 or head[:4]!=b'RIFF' or head[8:]!=b'WEBP':raise ValueError('WebP')
        while data.tell()+8<=size:
            tag,length=struct.unpack('<4sI',data.read(8));at=data.tell()
            if tag==b'VP8X':
                body=data.read(10);alpha=bool(body[0]&16);canvas=(int.from_bytes(body[4:7],'little')+1,int.from_bytes(body[7:10],'little')+1)
            frames+=tag==b'ANMF';data.seek(at+length+(length&1))
    if not frames or canvas is None:raise ValueError('WebP')
    return {'container':'webp','video':{'codec_name':'webp','width':canvas[0],'height':canvas[1],'packets':frames,'alpha':alpha}}


def expectation(settings,project,ticks):
    """What the finished file must contain.  ``ticks`` counts project frames."""
    profile=PROFILES[settings['profile']]
    seconds=ticks/project['fps'];want={'seconds':seconds}
    if profile.codec:
        rate=settings['outputFps'] or project['fps']
        want['video']={'codec':CODECS[profile.codec].probe,'frames':output_cadence.frame_count(rate,project['fps'],ticks),'alpha':profile.alpha,
                       'size':list(output_size.SIZES[settings['outputSize']] if settings['outputSize'] else (project['width'],project['height']))}
    if profile.group=='animation':want['animation']=profile.encoder.removeprefix('lib').removesuffix('_anim')
    if profile.audio:
        want['audio']={'codec':AUDIO[settings['audioCodec']][1],'channels':2 if settings['channels']=='stereo' else 1,
                       'rate':settings.get('sampleRate',48000)}
    return want


def differences(found,want):
    """Korean descriptions of everything that does not match; empty when the file is right."""
    bad=[];video,audio=found.get('video'),found.get('audio')
    if 'animation' in want and (not video or video.get('codec_name')!=want['animation'] or not video['packets']):bad.append('움직이는 이미지가 아니에요.')
    if 'video' in want:
        need=want['video']
        if not video:bad.append('영상 스트림이 없어요.')
        else:
            if need['codec'] and video.get('codec_name')!=need['codec']:bad.append(f"영상 코덱이 달라요 (예상 {need['codec']}, 실제 {video.get('codec_name')}).")
            if video['packets']!=need['frames']:bad.append(f"프레임 수가 달라요 (예상 {need['frames']}, 실제 {video['packets']}).")
            # FFprobe opens the decoder for this, so a file that no player can decode has no format here.
            if video.get('pix_fmt') in (None,'','unknown'):bad.append('만든 영상을 다시 읽지 못했어요.')
            if need['size'] and [video.get('width'),video.get('height')]!=need['size']:bad.append('해상도가 설정과 달라요.')
            if need['alpha'] and not (video.get('alpha') or 'yuva' in video.get('pix_fmt','')):bad.append('투명도가 저장되지 않았어요.')
    if 'audio' in want:
        need=want['audio']
        if not audio:bad.append('오디오 스트림이 없어요.')
        elif need['codec'] and audio.get('codec_name')!=need['codec']:bad.append(f"오디오 코덱이 달라요 (예상 {need['codec']}, 실제 {audio.get('codec_name')}).")
        elif audio.get('channels')!=need['channels'] or str(audio.get('sample_rate'))!=str(need['rate']):bad.append('채널 수나 샘플레이트가 설정과 달라요.')
    try:length=float(found.get('duration') or 0)
    except ValueError:length=0
    # Lossy audio may add up to a few codec frames at the end; pictures are counted exactly above.
    if 'animation' not in want and (not math.isfinite(length) or abs(length-want['seconds'])>.12):
        bad.append(f"길이가 달라요 (예상 {want['seconds']:.3f}초, 실제 {length:.3f}초).")
    return bad


def tag_colour(project,label,stage):
    """Profiles convert to BT.709 and say so in the file; the older presets keep their output."""
    if project.get(COLOUR) is not True:return label
    stage.graph.append(f'[{label}]setparams=color_primaries=bt709:color_trc=bt709[outputcolour]')
    return 'outputcolour'


def view(request):
    listed=engine(request.app.FFMPEG)
    return {'engineKnown':listed is not None,'profiles':[describe(row,listed) for row in ROWS]}


def register(registry):
    registry.get('output-profiles',view)
    registry.video_tail(tag_colour,order=900)
