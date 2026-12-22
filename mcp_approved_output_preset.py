"""Exact bounded native v4 software MP4 preset through the existing isolated renderer."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

import encode_policy
import exchange
import export_bitrate
import output_cadence
import output_size
from mcp_approved_fcp7 import _proof
from mcp_approved_render import ApprovedRangeRenderStore,RenderProofLimits,_private,_verify_job_output
from mcp_approved_video_import import DIGEST,TOKEN,_fingerprint
from mcp_range_plan_store import _ordinary,_signature,_source_metadata
from mcp_read_store import READ_FLAGS,SUFFIX,ReadFault,_id,_pairs,_unknown_constant
from render_preflight import plan_range_render

MAX_JSON=8192
MAX_SOURCE=2*1024**2
LIMITS=RenderProofLimits(project_frames=30,range_frames=30,asset_seconds=1)
KEYS={'format','encodeAcceleration','outputFps','outputSize','videoBitrateKbps','audioBitrateKbps',
      'loudnessTarget','loudnessPeak'}
CLIP_FIELDS={'id','trackId','assetId','kind','start','duration','sourceIn'}
CLIP_DEFAULTS=exchange.FEATURES|exchange.EXTRA_EFFECTS|{'maskX':.5,'maskY':.5,'maskWidth':.7,'maskHeight':.7}


def approved_rates(raw,frames):
    try:
        doc=json.loads(raw.decode('utf8'),object_pairs_hook=_pairs,parse_constant=_unknown_constant)
        if (type(doc) is not dict or doc.keys()!={'kind','version','name','settings'}
            or doc['kind']!='cut-studio-export-preset' or type(doc['version']) is not int or doc['version']!=4):
            raise ReadFault('OUTPUT_PRESET_SCOPE')
        name=doc['name']; settings=doc['settings']
        if (type(name) is not str or not 1<=len(name.strip().encode('utf-16-le'))//2<=64 or re.search(r'[\x00-\x1f\x7f]',name)
            or type(settings) is not dict or settings.keys()!=KEYS
            or (settings['format'],settings['encodeAcceleration'],settings['outputSize'],settings['outputFps'])!=('mp4','off','1280x720',30)
            or type(settings['outputFps']) is not int or settings['loudnessTarget'] is not None or settings['loudnessPeak'] is not None):
            raise ReadFault('OUTPUT_PRESET_SCOPE')
        v,a=settings['videoBitrateKbps'],settings['audioBitrateKbps']
        if type(v) is not int or not 500<=v<=8000 or type(a) is not int or a not in (96,128,192):
            raise ReadFault('OUTPUT_PRESET_SCOPE')
        encode_policy.check_policy(settings['encodeAcceleration'])
        if output_cadence.choice(settings['outputFps'],'mp4',30,frames) is not None or output_size.choice(settings['outputSize'],'mp4',(1280,720)) is not None:
            raise ReadFault('OUTPUT_PRESET_SCOPE')
        return export_bitrate.configuration('mp4',v,a)
    except ReadFault:raise
    except (ValueError,TypeError,KeyError,RecursionError):
        raise ReadFault('OUTPUT_PRESET_SCOPE') from None


def _plain(project,aid):
    if (len(project['assets'])!=1 or len(project['tracks'])!=1 or len(project['clips'])!=1
        or not isinstance(project['assets'][0],dict) or project['assets'][0].get('id')!=aid
        or project.keys()-{'id','name','version','width','height','fps','tracks','clips','assets','markers','exportRange','mediaBin'}):
        raise ReadFault('OUTPUT_PRESET_SCOPE')
    clip=project['clips'][0];track=project['tracks'][0]
    if (clip['assetId']!=aid or clip['start']!=0 or clip.keys()-CLIP_FIELDS-CLIP_DEFAULTS.keys()
        or exchange.nondefault(clip,CLIP_DEFAULTS) or track.get('muted') or track.get('audioGainDb') or track.get('audioSolo')):
        raise ReadFault('OUTPUT_PRESET_SCOPE')
    count=round(clip['duration']*30)
    src=round(clip['sourceIn']*30)
    if (not 1<=count<=30 or not 0<=src or src+count>30 or abs(clip['duration']*30-count)>1e-6
        or abs(clip['sourceIn']*30-src)>1e-6 or project.get('exportRange')!={'in':0,'out':count/30}):
        raise ReadFault('OUTPUT_PRESET_SCOPE')
    return count,src


def _audio_samples(path,row,min_samples):
    import native_aac_clock
    from server import FFPROBE,file_input,private_mp4_input
    probe=subprocess.run([FFPROBE,'-v','error',*private_mp4_input('.mp4'),'-max_streams','2',
        '-show_streams','-show_format','-of','json',str(path)],capture_output=True,check=True,timeout=4)
    if not 0<len(probe.stdout)<=32768:raise ReadFault('OUTPUT_PRESET_SOURCE_SCOPE')
    report=json.loads(probe.stdout)
    if not native_aac_clock.eligible(report,'.mp4'):raise ReadFault('OUTPUT_PRESET_SOURCE_SCOPE')
    n=native_aac_clock.verify(path,report,FFPROBE,file_input('.mp4'))
    if type(n) is not int or not min_samples<=n<=48000 or row.get('nativeAacSamples')!=n:
        raise ReadFault('OUTPUT_PRESET_SOURCE_SCOPE')
    return n


class ApprovedOutputPresetStore(ApprovedRangeRenderStore):
    limits=LIMITS

    def __init__(self,root,approval):
        token,pid,aid,revision,preset_sha,source_sha=approval
        _id(aid)
        if not TOKEN.fullmatch(token) or not DIGEST.fullmatch(preset_sha) or not DIGEST.fullmatch(source_sha):
            raise ReadFault('INVALID_OUTPUT_PRESET_APPROVAL')
        super().__init__(root,(pid,0,1,'mp4',revision),pin_media_import=True)
        if not _private(self._media_import_fd):
            self.close()
            raise ReadFault('OUTPUT_PRESET_ROOT_NOT_PRIVATE')
        self._token=token
        self._asset_id=aid
        self._preset_hash=preset_sha
        self._source_hash=source_sha
        self._rates=None

    def _native_render_options(self):
        return {'rates':self._rates}

    def apply(self,approval_id):
        if approval_id!=self._token:raise ReadFault('OUTPUT_PRESET_NOT_APPROVED')
        pid,_,_,_,revision=self.approval
        aid=self._asset_id
        with self._lock:
            if self.used:raise ReadFault('APPROVAL_ALREADY_USED')
            fd=self._media_import_fd;media=self._media_fd
            entries=((fd,self._token+'.json',MAX_JSON),(self._fd,pid+SUFFIX,2*1024**2),
                     (media,aid+'.mp4',MAX_SOURCE),(media,aid+'.json',16384))
            try:
                witness=[]
                for folder,name,cap in entries:
                    info=os.stat(name,dir_fd=folder,follow_symlinks=False)
                    if (not _ordinary(info) or info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)&0o022
                        or folder==fd and stat.S_IMODE(info.st_mode)&0o077 or info.st_size>cap):
                        raise ReadFault('OUTPUT_PRESET_INPUT_UNAVAILABLE')
                    witness.append((folder,name,_signature(info),info.st_size))
                def unchanged():
                    if not all(_private(f) for f in (self._fd,media,fd,self._render_output_fd)):
                        raise ReadFault('OUTPUT_PRESET_ROOT_NOT_PRIVATE')
                    if any(_signature(os.stat(n,dir_fd=f,follow_symlinks=False))!=sig for f,n,sig,_ in witness):
                        raise ReadFault('OUTPUT_PRESET_INPUT_CHANGED')
                _,name,sig,size=witness[0]
                with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as src:
                    if _signature(os.fstat(src.fileno()))!=sig:raise ReadFault('OUTPUT_PRESET_INPUT_CHANGED')
                    raw=src.read(size+1)
                    if len(raw)!=size or _signature(os.fstat(src.fileno()))!=sig:raise ReadFault('OUTPUT_PRESET_INPUT_CHANGED')
                if hashlib.sha256(raw).hexdigest()!=self._preset_hash:raise ReadFault('OUTPUT_PRESET_DIGEST_MISMATCH')
                project=self._current_approved_project(pid,revision)
                count,start=_plain(project,aid)
                rates=approved_rates(raw,count)
                row=_source_metadata(media,aid)
                if (row.get('filename')!=aid+'.mp4' or (row.get('width'),row.get('height'))!=(1280,720)
                    or row.get('hasAudio') is not True or row.get('previewFilename') or row.get('previewUrl')
                    or row.get('nativeHdr10') or row.get('colorConversion')):
                    raise ReadFault('OUTPUT_PRESET_SOURCE_SCOPE')
                with tempfile.TemporaryDirectory(prefix='cut-output-preset-') as stage:
                    temp=Path(stage); original=temp/'source';original.mkdir(mode=0o700)
                    staged=self._stage_inputs(project['assets'],original,unchanged)
                    path=staged[aid][1]
                    if _fingerprint(path)!=self._source_hash:raise ReadFault('OUTPUT_PRESET_SOURCE_DIGEST_MISMATCH')
                    if _proof(path)<start+count:raise ReadFault('OUTPUT_PRESET_SOURCE_SCOPE')
                    staged[aid][0]['nativeAacSamples']=_audio_samples(path,row,(start+count)*1600)
                    plan=plan_range_render(project,{'projectId':pid,'expectedRevision':revision,
                        'startFrame':0,'endFrameExclusive':count,'preset':'mp4'},verified_asset_ids={aid})
                    if not plan['ok']:raise ReadFault(plan['error']['code'])
                    unchanged()
                    self._rates=rates
                    self.used=True
                    out=temp/'preset.mp4'
                    try:self._encode(project,staged,(0,count),out)
                    finally:self._rates=None
                    _verify_job_output(out,count)
                    output,size=self._publish(out,pid,revision,check_inputs=unchanged)
            except ReadFault:raise
            except (OSError,ValueError,TypeError,KeyError,ArithmeticError,subprocess.SubprocessError):
                raise ReadFault('OUTPUT_PRESET_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {'ok':True,'kind':'approved_native_output_preset','outputId':output,'sizeBytes':size,'frameCount':count,
                    'format':'mp4','width':1280,'height':720,'fps':30,'encoder':'libx264',
                    'videoTargetKbps':rates[0],'audioTargetKbps':rates[1]}
