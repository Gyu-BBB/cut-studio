"""Exact safe synthetic static-title + one WAV gain XML exchange proof."""
import hashlib
import math
import os
from pathlib import Path
import re
import stat
import tempfile
from uuid import uuid4

import exchange
import title_typography
from mcp_approved_audio_import import pcm_layout
from mcp_approved_fcp7 import CLIP_DEFAULTS,PROJECT_KEYS
from mcp_approved_render import _copy_bytes,_private
from mcp_approved_video_import import DIGEST,TOKEN,_fingerprint
from mcp_range_plan_store import _ordinary,_signature,_source_metadata,_technical_fields
from mcp_read_store import ProjectStore,READ_FLAGS,REVISION,SUFFIX,ReadFault,_id

TITLE='컷 스튜디오 XML 테스트\nTitle & Gain'
TITLE_SHA=hashlib.sha256(TITLE.encode()).hexdigest()
ALIAS=Path('/Cut-Studio-Relink/source.wav')
MAX_WAV=128*1024
CLIP_KEYS={'id','trackId','kind','start','duration','sourceIn'}
T_FIELDS={'text','fontFamily','fontSize','color','textAlign','lineSpacing'}
TRACK_KEYS={'id','name','type','muted','locked','syncRipple','audioGainDb','audioSolo','editOff','insertTarget'}


def _frames(clip):
    raw=[clip[k]*30 for k in ('start','duration','sourceIn')]
    if any(not math.isfinite(x) or not 0<=x<=30 or abs(x-round(x))>1e-6 for x in raw):
        raise ReadFault('FCP7_TITLE_GAIN_SCOPE')
    start,count,src=map(round,raw)
    if not 1<=count or start+count>30 or src+count>30:raise ReadFault('FCP7_TITLE_GAIN_SCOPE')
    return start,count,src


def _projection(p,aid):
    if (p.keys()-PROJECT_KEYS or p.get('exportRange') or p.get('markers')
        or (p['width'],p['height'],p['fps'])!=(1280,720,30) or len(p['assets'])!=1
        or p['assets'][0].get('id')!=aid or len(p['tracks'])!=2 or len(p['clips'])!=2):
        raise ReadFault('FCP7_TITLE_GAIN_SCOPE')
    tracks={t['type']:t for t in p['tracks']}
    if tracks.keys()!={'visual','audio'} or any(t.keys()-TRACK_KEYS or any(t.get(c) for c in
            ('muted','locked','syncRipple','audioGainDb','audioSolo')) for t in tracks.values()):
        raise ReadFault('FCP7_TITLE_GAIN_SCOPE')
    clips={c['kind']:c for c in p['clips']}
    if clips.keys()!={'text','audio'}:raise ReadFault('FCP7_TITLE_GAIN_SCOPE')
    text,audio=clips['text'],clips['audio']
    if (text.get('text')!=TITLE or text.keys()-CLIP_KEYS-T_FIELDS-CLIP_DEFAULTS.keys()
        or exchange.nondefault(text,CLIP_DEFAULTS) or text.get('trackId')!=tracks['visual']['id']
        or text.get('fontFamily') not in title_typography.FONTS
        or type(text.get('fontSize')) is not int or not 16<=text['fontSize']<=120
        or not re.fullmatch(r'#[a-f0-9]{6}',text.get('color','')) or text.get('textAlign') not in exchange.ALIGNMENT
        or text.get('lineSpacing',8)!=8):
        raise ReadFault('FCP7_TITLE_GAIN_SCOPE')
    vol=audio.get('volume')
    defaults={k:v for k,v in CLIP_DEFAULTS.items() if k!='volume'}
    if (audio.keys()-CLIP_KEYS-{'assetId','volume'}-defaults.keys() or exchange.nondefault(audio,defaults)
        or audio.get('assetId')!=aid or audio.get('trackId')!=tracks['audio']['id']
        or type(vol) not in (int,float) or not math.isfinite(vol) or not 0<vol<=2 or vol==1):
        raise ReadFault('FCP7_TITLE_GAIN_SCOPE')
    ts,td,ti=_frames(text)
    start,count,src=_frames(audio)
    if ti!=0:raise ReadFault('FCP7_TITLE_GAIN_SCOPE')
    title={k:text[k] for k in ('text','fontFamily','fontSize','color','textAlign')}
    return ({'name':'Cut Studio title and gain relink','width':1280,'height':720,'fps':30,'tracks':[
                dict(id='v1',type='visual',name='Title'),dict(id='a1',type='audio',name='Audio')],
              'clips':[dict(id='title',trackId='v1',kind='text',start=ts/30,duration=td/30,sourceIn=0,**title),
                       dict(id='gain-audio',trackId='a1',kind='audio',assetId='source',
                            start=start/30,duration=count/30,sourceIn=src/30,volume=vol)]},src+count)


class ApprovedFcp7TitleAudioStore(ProjectStore):
    def __init__(self,root,approval):
        token,pid,aid,rev,source_sha,title_sha=approval
        _id(pid);_id(aid)
        if (not TOKEN.fullmatch(token) or not REVISION.fullmatch(rev) or not DIGEST.fullmatch(source_sha)
            or title_sha!=TITLE_SHA):
            raise ReadFault('INVALID_FCP7_TITLE_GAIN_APPROVAL')
        super().__init__(root,pin_media=True,pin_render_output=True)
        try:self._private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def _private(self):
        if not all(_private(fd) for fd in (self._fd,self._media_fd,self._render_output_fd)):
            raise ReadFault('FCP7_TITLE_GAIN_ROOT_NOT_PRIVATE')

    def apply(self,approval_id):
        token,pid,aid,rev,digest,_=self._approval
        if approval_id!=token:raise ReadFault('FCP7_TITLE_GAIN_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._private()
            media=self._media_fd
            entries=((self._fd,pid+SUFFIX,2*1024**2),(media,aid+'.wav',MAX_WAV),(media,aid+'.json',16384))
            try:
                watch=[]
                for folder,name,cap in entries:
                    st=os.stat(name,dir_fd=folder,follow_symlinks=False)
                    if (not _ordinary(st) or st.st_uid!=os.geteuid() or stat.S_IMODE(st.st_mode)&0o022 or st.st_size>cap):
                        raise ReadFault('FCP7_TITLE_GAIN_INPUT_UNAVAILABLE')
                    watch.append((folder,name,_signature(st),st.st_size))
                def unchanged():
                    self._private()
                    if any(_signature(os.stat(n,dir_fd=f,follow_symlinks=False))!=key for f,n,key,_ in watch):
                        raise ReadFault('FCP7_TITLE_GAIN_INPUT_CHANGED')
                summary,_,_,project=self._read(pid,include_project=True)
                if summary['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
                projected,end=_projection(project,aid)
                meta=_source_metadata(media,aid)
                typ,duration,has_audio,w,h=_technical_fields(meta)
                if ((typ,has_audio,w,h)!=('audio',True,0,0)
                    or _technical_fields(project['assets'][0])!=(typ,duration,has_audio,w,h)
                    or meta.get('filename')!=aid+'.wav' or meta.get('previewFilename') or meta.get('previewUrl')
                    or meta.get('aafMonoSource') is not True or not 0<duration<=1):
                    raise ReadFault('FCP7_TITLE_GAIN_SOURCE_SCOPE')
                with tempfile.TemporaryDirectory(prefix='cut-fcp7-title-gain-') as tmp:
                    wav=Path(tmp)/'bound.wav'
                    folder,name,key,size=watch[1]
                    with os.fdopen(os.open(name,READ_FLAGS,dir_fd=folder),'rb') as src,wav.open('xb') as out:
                        if _signature(os.fstat(src.fileno()))!=key:raise ReadFault('FCP7_TITLE_GAIN_INPUT_CHANGED')
                        _copy_bytes(src,out,size,MAX_WAV)
                        if _signature(os.fstat(src.fileno()))!=key:raise ReadFault('FCP7_TITLE_GAIN_INPUT_CHANGED')
                    if _fingerprint(wav)!=digest:raise ReadFault('FCP7_TITLE_GAIN_SOURCE_DIGEST_MISMATCH')
                    samples,channels,bits=pcm_layout(wav)
                    if ((channels,bits)!=(1,16) or not end*1600<=samples<=48000
                        or samples%1600 or abs(duration*48000-samples)>.05
                        or meta.get('aafPcmSource')!={'samples':samples}):
                        raise ReadFault('FCP7_TITLE_GAIN_SOURCE_SCOPE')
                result=exchange.export_xml(projected,lambda key:(dict(id='source',name=ALIAS.name,type='audio',
                      hasAudio=True,aafMonoSource=True,duration=duration,width=0,height=0),ALIAS))
                if result['omittedItems'] or result['titlesOmitted'] or result['effectsOmitted']:
                    raise ReadFault('FCP7_TITLE_GAIN_SCOPE')
                out=uuid4().hex; pending='.'+uuid4().hex+'.pending'; fd=self._render_output_fd
                h=os.open(pending,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
                try:
                    with os.fdopen(h,'wb') as f:
                        f.write(result['xml'].encode());f.flush();os.fsync(f.fileno())
                    if self._read(pid)[0]['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
                    unchanged()
                    os.link(pending,out+'.xml',src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
                    self._used=True
                finally:
                    try:os.unlink(pending,dir_fd=fd)
                    except OSError:pass
            except ReadFault:raise
            except FileExistsError:raise ReadFault('FCP7_TITLE_GAIN_OUTPUT_CONFLICT') from None
            except (OSError,ValueError,KeyError,TypeError,ArithmeticError):
                raise ReadFault('FCP7_TITLE_GAIN_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {'ok':True,'kind':'approved_fcp7_title_gain_export','outputId':out,'format':'xmeml_v5',
                    'titleCount':1,'audioGainCount':1,'manualRelink':True}
