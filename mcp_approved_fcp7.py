"""One private native FCP 7 XML with a synthetic media relink reference."""
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from uuid import uuid4

import exchange
from mcp_approved_render import ApprovedRangeRenderStore, RenderProofLimits, FFPROBE, _private
from mcp_approved_video_import import DIGEST, _fingerprint
from mcp_range_plan_store import _ordinary, _signature
from mcp_read_store import ReadFault, SUFFIX, _id

RELINK = Path('/Cut-Studio-Relink/source.mp4')
MAX_SOURCE = 2 * 1024**2
LIMITS = RenderProofLimits(project_frames=60,range_frames=1,asset_seconds=1)
PROJECT_KEYS = {'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange','mediaBin'}
CLIP_DEFAULTS = exchange.FEATURES | exchange.EXTRA_EFFECTS | {'maskX':.5,'maskY':.5,'maskWidth':.7,'maskHeight':.7}
CLIP_KEYS = {'id','trackId','kind','assetId','start','duration','sourceIn'}


def _proof(path):
    """Verify the staged source is an exact 30 fps clock, and ordinary stereo AAC."""
    proof=path.with_suffix('.fcp7-probe.json')
    with proof.open('x+b') as sink:
        subprocess.run([FFPROBE,'-v','error','-max_alloc','67108864','-protocol_whitelist','file',
             '-f','mov','-enable_drefs','0','-use_absolute_path','0','-show_packets','-show_streams',
             '-show_entries','packet=stream_index,pts,duration:stream=index,codec_type,codec_name,profile,time_base,width,height,sample_rate,channels',
             '-of','json',str(path)],stdin=subprocess.DEVNULL,stdout=sink,stderr=subprocess.DEVNULL,timeout=8,check=True)
        sink.seek(0);raw=sink.read(32769)
    if len(raw)>32768:raise ReadFault('FCP7_SOURCE_UNSUPPORTED')
    metadata=json.loads(raw)
    vid,snd=metadata['streams']
    if ((vid['codec_type'],vid['codec_name'],vid['width'],vid['height'])!=('video','h264',1280,720)
        or (snd['codec_type'],snd['codec_name'],snd['profile'],snd['channels'],snd['sample_rate'])!=('audio','aac','LC',2,'48000')):
        raise ReadFault('FCP7_SOURCE_UNSUPPORTED')
    video=sorted((int(p['pts']),int(p['duration'])) for p in metadata['packets'] if p['stream_index']==vid['index'])
    base=Fraction(vid['time_base'])
    if not 1<=len(video)<=30 or any(p*base!=Fraction(i,30) or d*base!=Fraction(1,30) for i,(p,d) in enumerate(video)):
        raise ReadFault('FCP7_SOURCE_UNSUPPORTED')
    audio=[]; abase=Fraction(snd['time_base'])*48000
    for p in metadata['packets']:
        if p['stream_index']!=snd['index']:continue
        t,d=int(p['pts'])*abase,int(p['duration'])*abase
        if t.denominator!=1 or d.denominator!=1:raise ReadFault('FCP7_SOURCE_UNSUPPORTED')
        audio.append((t,d))
    if (not 1<=len(audio)<=49 or audio[0][0] not in (-1024,0) or audio[-1][0]+audio[-1][1]<len(video)*1600
        or any(not 0<d<=1024 or (i and t!=audio[i-1][0]+audio[i-1][1]) for i,(t,d) in enumerate(audio))):
        raise ReadFault('FCP7_SOURCE_UNSUPPORTED')
    return len(video)


def _projection(p, aid, source_frames):
    if (p.keys()-PROJECT_KEYS or p.get('markers') or p.get('exportRange')
        or len(p['tracks'])!=1 or len(p['assets'])!=1 or p['assets'][0].get('id')!=aid):
        raise ReadFault('FCP7_SCOPE')
    track=p['tracks'][0]
    if (track.keys()-{'id','name','type','muted','locked','syncRipple','audioGainDb','audioSolo','editOff','insertTarget'}
        or any(track.get(k) for k in ('muted','locked','syncRipple','audioGainDb','audioSolo'))):
        raise ReadFault('FCP7_SCOPE')
    entries=[];previous=0
    for i,c in enumerate(sorted(p['clips'],key=lambda c:c['start']),1):
        if (c.keys()-CLIP_KEYS-CLIP_DEFAULTS.keys() or c['assetId']!=aid or c['trackId']!=track['id']
            or exchange.nondefault(c,CLIP_DEFAULTS)):
            raise ReadFault('FCP7_SCOPE')
        times=[c[k]*30 for k in ('start','duration','sourceIn')]
        if any(not math.isfinite(t) or abs(t-round(t))>1e-6 for t in times):raise ReadFault('FCP7_SCOPE')
        start,duration,source=map(round,times)
        if start<previous or duration<1 or source<0 or source+duration>source_frames:
            raise ReadFault('FCP7_SCOPE')
        previous=start+duration
        entries.append(dict(id=f'clip-{i}',kind='video',trackId='v1',assetId='source',
                            start=start/30,duration=duration/30,sourceIn=source/30))
    return {**{k:p[k] for k in ('width','height','fps')},'name':'Cut Studio relink',
            'tracks':[dict(id='v1',name='Video',type='visual')],'clips':entries}


def render_relink_xml(projected,meta,count):
    result=exchange.export_xml(projected,lambda aid:(
        dict(meta,id='source',name=RELINK.name,duration=count/30),RELINK))
    if result['omittedItems']:raise ReadFault('FCP7_SCOPE')
    return result['xml'].encode()


class ApprovedFcp7Store(ApprovedRangeRenderStore):
    limits=LIMITS

    def __init__(self,root,approval):
        pid,aid,rev,digest=approval
        _id(aid)
        if not DIGEST.fullmatch(digest):raise ReadFault('INVALID_FCP7_APPROVAL')
        super().__init__(root,(pid,0,1,'mp4',rev))
        self.request=(pid,aid,rev)
        self.digest=digest

    def apply(self,project_id,asset_id,expected_revision):
        if (project_id,asset_id,expected_revision)!=self.request:raise ReadFault('FCP7_NOT_APPROVED')
        with self._lock:
            if self.used:raise ReadFault('APPROVAL_ALREADY_USED')
            files=((self._fd,project_id+SUFFIX,2*1024**2),(self._media_fd,asset_id+'.mp4',MAX_SOURCE),
                   (self._media_fd,asset_id+'.json',16384))
            try:
                witnesses=[]
                for fd,name,cap in files:
                    info=os.stat(name,dir_fd=fd,follow_symlinks=False)
                    if not _ordinary(info) or info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)&0o022 or info.st_size>cap:
                        raise ReadFault('FCP7_INPUT_UNAVAILABLE')
                    witnesses.append((fd,name,_signature(info)))
                def unchanged():
                    if not all(_private(fd) for fd in (self._fd,self._media_fd,self._render_output_fd)):
                        raise ReadFault('RENDER_ROOT_NOT_PRIVATE')
                    if any(_signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=key for fd,name,key in witnesses):
                        raise ReadFault('FCP7_INPUT_CHANGED')
                p=self._current_approved_project(project_id,expected_revision)
                _projection(p,asset_id,30)
                with tempfile.TemporaryDirectory(prefix='cut-fcp7-source-') as stage:
                    meta,path=self._stage_inputs(p['assets'],Path(stage),unchanged)[asset_id]
                    if _fingerprint(path)!=self.digest:raise ReadFault('FCP7_SOURCE_DIGEST_MISMATCH')
                    count=_proof(path)
                    projected=_projection(p,asset_id,count)
                    if abs(meta['duration']*30-count)>1e-5:raise ReadFault('FCP7_SOURCE_UNSUPPORTED')
                    raw=render_relink_xml(projected,meta,count)
                ident=uuid4().hex; temp='.'+uuid4().hex+'.pending'; fd=self._render_output_fd
                f=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
                try:
                    with os.fdopen(f,'wb') as out:
                        out.write(raw); out.flush(); os.fsync(out.fileno())
                    if self._read(project_id)[0]['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
                    unchanged()
                    os.link(temp,ident+'.xml',src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
                    self.used=True
                finally:
                    try:os.unlink(temp,dir_fd=fd)
                    except OSError:pass
            except ReadFault:raise
            except FileExistsError:raise ReadFault('FCP7_OUTPUT_CONFLICT') from None
            except (OSError,subprocess.SubprocessError,ValueError,TypeError,KeyError,ArithmeticError):
                raise ReadFault('FCP7_INPUT_OR_OUTPUT_UNAVAILABLE') from None
            return {'ok':True,'kind':'approved_fcp7_relink_export','outputId':ident,'cutCount':len(projected['clips']),
                    'format':'xmeml_v5','manualRelink':True}
