"""Explicit bounded native H.264 VideoToolbox proxy, separate from software/MCP."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
from fractions import Fraction
import re
import stat
import subprocess
import tempfile

SCHEMA='cut-studio-hardware-proxy-v1'
MAX_BYTES=24*1024**2
MAX_FRAMES=90
TIMEOUT=25
SCOPE='하드웨어 프록시는 최대 3초의 720p/1080p 30fps SDR H.264 MP4 원본만 지원해요.'
FAILED='하드웨어 프록시를 검증하지 못했어요. 소프트웨어 프록시로 대체하지 않았어요.'
CACHE_ERROR='하드웨어 프록시 원본 또는 검증 기록이 달라졌어요. 기존 결과를 덮어쓰지 않았어요.'
CODEC=('-map','0:v:0','-map','0:a:0?','-vf','scale=960:540:flags=bilinear',
       '-c:v','h264_videotoolbox','-allow_sw','0','-profile:v','high','-b:v','3000k',
       '-tag:v','avc1','-pix_fmt','yuv420p','-fps_mode','passthrough',
       '-c:a','aac','-b:a','128k','-movflags','+faststart')
CACHE_NAME='.hardware-proxy-v1'


def digest(data):return hashlib.sha256(data).hexdigest()


def read_regular(path,limit=MAX_BYTES,*,trusted_executable=False):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC),'rb') as f:
        old=os.fstat(f.fileno())
        if (not stat.S_ISREG(old.st_mode) or old.st_uid not in ((0,os.geteuid()) if trusted_executable else (os.geteuid(),)) or old.st_mode&0o022
                or not 0<old.st_size<=limit):raise ValueError(CACHE_ERROR)
        data=f.read(limit+1);new=os.fstat(f.fileno())
        if len(data)!=old.st_size or (old.st_size,old.st_mtime_ns,old.st_ctime_ns)!=(new.st_size,new.st_mtime_ns,new.st_ctime_ns):
            raise ValueError(CACHE_ERROR)
        return data


def source_scope(asset,source):
    if (asset.get('type')!='video' or source.suffix.lower()!='.mp4' or
        (asset.get('width'),asset.get('height')) not in ((1280,720),(1920,1080)) or
        not isinstance(asset.get('duration'),(int,float)) or not 0<asset['duration']<=3.01 or
        any(asset.get(k) for k in ('nativeHdr10','colorConversion','nativeWebmClock','integerVfrSeek','originalClockPreview','previewFilename','previewUrl'))):
        raise ValueError(SCOPE)


def run(args):
    return subprocess.run(args,stdin=subprocess.DEVNULL,capture_output=True,timeout=TIMEOUT,check=False)


def encoder_inventory(ffmpeg,runner=run):
    # Export diagnostics only inventory video encoders. A hardware proxy may
    # include AAC; inspect the complete native table explicitly instead of
    # pretending a video-only list establishes audio encoder availability.
    from offline_media_routes import parse_listing
    try:
        result=runner([ffmpeg,'-hide_banner','-encoders'])
        if result.returncode:return None
        return parse_listing('encoder',result.stdout.decode('utf-8','strict'))['encoder']
    except (OSError,ValueError,UnicodeError,subprocess.SubprocessError):return None


def probe(path,ffprobe,input_args,runner=run):
    def query(*extra):
        p=runner([ffprobe,'-v','error',*input_args,'-max_streams','2',*extra,'-of','json',str(path)])
        if p.returncode or getattr(p,'stderr',b'') or len(p.stdout)>256*1024:raise ValueError(FAILED)
        return json.loads(p.stdout)
    return query('-show_streams','-show_format'),query('-select_streams','v:0','-show_frames','-show_entries','frame=best_effort_timestamp_time')


def proof(raw,frames,dimensions):
    streams=raw['streams'];vs=[s for s in streams if s.get('codec_type')=='video']; aus=[s for s in streams if s.get('codec_type')=='audio']
    if len(vs)!=1 or len(aus)>1 or len(streams)!=1+len(aus):raise ValueError(SCOPE)
    v=vs[0];n=int(v['nb_frames']);length=Fraction(n,30)
    if ((v.get('width'),v.get('height'))!=dimensions or v.get('codec_name')!='h264' or v.get('codec_tag_string')!='avc1' or
        v.get('pix_fmt')!='yuv420p' or v.get('disposition',{}).get('attached_pic') or v.get('sample_aspect_ratio') not in (None,'1:1') or v.get('side_data_list') or
        v.get('color_primaries')=='bt2020' or v.get('color_transfer') in ('smpte2084','arib-std-b67') or
        v.get('avg_frame_rate')!='30/1' or v.get('r_frame_rate')!='30/1' or not 1<=n<=MAX_FRAMES or
        Fraction(v['start_time'])!=0 or abs(Fraction(v['duration'])-length)>Fraction(1,100000) or
        not 0<Fraction(raw['format']['duration'])<=Fraction(303,100)):
        raise ValueError(SCOPE)
    ts=frames['frames']
    if len(ts)!=n or any(abs(Fraction(row['best_effort_timestamp_time'])-Fraction(i,30))>Fraction(1,100000) for i,row in enumerate(ts)):
        raise ValueError(SCOPE)
    channels=None
    if aus:
        a=aus[0];channels=a.get('channels')
        if (a.get('codec_name')!='aac' or a.get('profile')!='LC' or channels not in (1,2) or a.get('sample_rate')!='48000' or
            Fraction(a['start_time'])!=0 or abs(Fraction(a['duration'])-length)>Fraction(1,40)):
            raise ValueError(SCOPE)
    return {'frames':n,'audioChannels':channels}


def cache_root(media,create=False):
    root=media/CACHE_NAME
    if create:
        try:root.mkdir(mode=0o700)
        except FileExistsError:pass
    info=root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)!=0o700:raise ValueError(CACHE_ERROR)
    return root


def locations(root,asset_id,key):
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}',asset_id) or not re.fullmatch('[0-9a-f]{64}',key):raise ValueError(CACHE_ERROR)
    return root/(asset_id+'.'+key+'.mp4'),root/(asset_id+'.'+key+'.json')


def receipt(asset_id,key,source_sha,output_sha,dimensions,clock,tool_sha):
    return {'schema':SCHEMA,'assetId':asset_id,'cacheKey':key,'sourceSha256':source_sha,'outputSha256':output_sha,
            'encoder':'h264_videotoolbox','hardwareOnly':True,'recipe':list(CODEC),'sourceDimensions':list(dimensions),
            'outputDimensions':[960,540],'clock':clock,'executableSha256':tool_sha}


def load_verified(root,aid,key,source_sha,dimensions):
    video,meta=locations(root,aid,key)
    try:
        r=json.loads(read_regular(meta,8192));output=read_regular(video)
        clock=r['clock'];tool=r['executableSha256']
        if (type(clock) is not dict or set(clock)!={'frames','audioChannels'} or type(clock['frames']) is not int or
                not 1<=clock['frames']<=MAX_FRAMES or clock['audioChannels'] not in (None,1,2) or not isinstance(tool,str) or
                not re.fullmatch('[0-9a-f]{64}',tool) or key!=digest((SCHEMA+source_sha+tool).encode()) or
                r!=receipt(aid,key,source_sha,digest(output),dimensions,clock,tool)):
            raise ValueError(CACHE_ERROR)
        return r,output
    except (OSError,ValueError,KeyError,TypeError) as exc:raise ValueError(CACHE_ERROR) from exc


def generate(media,asset,source,ffmpeg,ffprobe,input_args,listed,*,runner=run):
    source_scope(asset,source)
    if listed is None or 'h264_videotoolbox' not in listed or 'aac' not in listed:raise ValueError(FAILED)
    aid=asset['id'];dims=(asset['width'],asset['height']);raw=read_regular(source);source_sha=digest(raw)
    # Bind to the exact selected native executable bytes, not PATH or a label.
    # Its transitive dylib identities are not certified by this receipt.
    tool_sha=digest(read_regular(Path(ffmpeg).resolve(strict=True),64*1024**2,trusted_executable=True))
    key=digest((SCHEMA+source_sha+tool_sha).encode());root=cache_root(media,True)
    video,meta=locations(root,aid,key)
    if os.path.lexists(video) or os.path.lexists(meta):
        r,_=load_verified(root,aid,key,source_sha,dims)
        return r,True
    if len(list(root.glob('*.json')))>=24:raise ValueError('하드웨어 프록시 캐시가 가득 찼어요.')
    try:
        with tempfile.TemporaryDirectory(prefix='.pending-',dir=root) as tmp:
            stage=Path(tmp);original=stage/'original.mp4';result=stage/'proxy.mp4';record=stage/'receipt.json'
            original.write_bytes(raw)
            before=proof(*probe(original,ffprobe,input_args,runner),dims)
            if bool(before['audioChannels'])!=bool(asset.get('hasAudio')):raise ValueError(SCOPE)
            r=runner([ffmpeg,'-v','error','-nostdin','-n','-filter_threads','1','-threads','1',*input_args,'-i',str(original),*CODEC,str(result)])
            if r.returncode or getattr(r,'stderr',b''):raise ValueError(FAILED)
            output=read_regular(result)
            if len(output)<1000 or proof(*probe(result,ffprobe,input_args,runner),(960,540))!=before:raise ValueError(FAILED)
            if digest(read_regular(source))!=source_sha or digest(read_regular(Path(ffmpeg).resolve(strict=True),64*1024**2,trusted_executable=True))!=tool_sha:raise ValueError(CACHE_ERROR)
            r=receipt(aid,key,source_sha,digest(output),dims,before,tool_sha)
            record.write_text(json.dumps(r,separators=(',',':')),encoding='utf-8')
            # Hard links never overwrite prior cache objects. Receipt last is
            # the visibility marker; a failed publication removes our link.
            os.link(result,video,follow_symlinks=False)
            try:os.link(record,meta,follow_symlinks=False)
            except OSError:
                video.unlink();raise
            return r,False
    except (OSError,subprocess.SubprocessError,KeyError,TypeError,ZeroDivisionError) as exc:raise ValueError(FAILED) from exc


def serve(media,asset,source,key):
    source_scope(asset,source)
    sha=digest(read_regular(source));dims=(asset['width'],asset['height'])
    _,body=load_verified(cache_root(media),asset['id'],key,sha,dims)
    return body
