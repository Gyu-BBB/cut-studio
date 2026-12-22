"""Exact staged locator-free AAF and two source hashes; local new-project relink only."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

import aaf_inspect
import aaf_relink
from mcp_approved_audio_import import pcm_layout
from mcp_approved_render import _copy_bytes,_private
from mcp_approved_video_import import DIGEST,TOKEN,_fingerprint
from mcp_new_project import ApprovedNewProjectStore
from mcp_range_plan_store import _ordinary,_signature,_source_metadata,_technical_fields
from mcp_read_store import ProjectStore,READ_FLAGS,ReadFault,_id,_snapshot

CAP_AAF=512*1024
CAP_VIDEO=1024**2
CAP_WAV=128*1024
FIELDS={'editRate','unit','sourceTotal','sourceId','offset','length','sourceStart'}


def _scope(report):
    if (report.get('fps')!=25 or not 0<report['length']<=25
        or report.keys()-{'mode','fps','tracks','length','referenceBindings'}
        or report['tracks'].keys()!={'video','audio'}):
        raise ReadFault('AAF_IMPORT_SCOPE')
    for kind,clock,upper in (('video',25,25),('audio',48000,48000)):
        lane=report['tracks'][kind]
        if (lane.keys()!=FIELDS or lane['editRate']!=[clock,1] or lane['unit']!=clock//25
            or not 0<lane['sourceTotal']<=upper
            or lane['sourceStart']+lane['length']>lane['sourceTotal']):
            raise ReadFault('AAF_IMPORT_SCOPE')


def _video_proof(path,asset):
    import clip_retime
    import rgb_video_adjustment
    from server import FFPROBE,private_mp4_input
    result=subprocess.run([FFPROBE,'-v','error',*private_mp4_input('.mp4'),'-max_streams','1',
                           '-show_streams','-of','json',str(path)],capture_output=True,timeout=5,check=True)
    if not 0<len(result.stdout)<=16384:raise ReadFault('AAF_IMPORT_SOURCE_SCOPE')
    stream,=json.loads(result.stdout)['streams']
    if stream.get('codec_type')!='video' or (stream.get('width'),stream.get('height'))!=(320,180):
        raise ReadFault('AAF_IMPORT_SOURCE_SCOPE')
    candidate=clip_retime.reverse_source_info(stream,'.mp4',True)
    proof=rgb_video_adjustment.proof(path,stream,asset,candidate,1,FFPROBE,private_mp4_input)
    if (proof is None or proof['fps']!=25 or not 1<=proof['frames']<=25
        or abs(asset['duration']*25-proof['frames'])>1e-5):
        raise ReadFault('AAF_IMPORT_SOURCE_SCOPE')
    return proof


class ApprovedAafImportStore(ApprovedNewProjectStore):
    def __init__(self,root,approval):
        token,aaf_sha,video,video_sha,audio,audio_sha=approval
        _id(video);_id(audio)
        if not TOKEN.fullmatch(token) or video==audio or not all(DIGEST.fullmatch(s) for s in (aaf_sha,video_sha,audio_sha)):
            raise ReadFault('INVALID_AAF_IMPORT_APPROVAL')
        ProjectStore.__init__(self,root,pin_media=True,pin_media_import=True)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def _ensure_publisher_private(self):
        if not all(_private(fd) for fd in (self._fd,self._media_fd,self._media_import_fd)):
            raise ReadFault('AAF_IMPORT_ROOT_NOT_PRIVATE')

    def apply(self,approval_id):
        token,aaf_sha,video,video_sha,audio,audio_sha=self._approval
        if approval_id!=token:raise ReadFault('AAF_IMPORT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            media=self._media_fd; input_fd=self._media_import_fd
            specs=((input_fd,token+'.aaf',CAP_AAF),(media,video+'.mp4',CAP_VIDEO),(media,audio+'.wav',CAP_WAV),
                   (media,video+'.json',16384),(media,audio+'.json',16384))
            try:
                witnesses=[]
                for fd,name,cap in specs:
                    info=os.stat(name,dir_fd=fd,follow_symlinks=False)
                    if (not _ordinary(info) or info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)&0o022
                        or fd==input_fd and stat.S_IMODE(info.st_mode)&0o077 or info.st_size>cap):
                        raise ReadFault('AAF_IMPORT_INPUT_UNAVAILABLE')
                    witnesses.append((fd,name,_signature(info),info.st_size))
                def unchanged():
                    self._ensure_publisher_private()
                    if any(_signature(os.stat(n,dir_fd=f,follow_symlinks=False))!=sig for f,n,sig,_ in witnesses):
                        raise ReadFault('AAF_IMPORT_INPUT_CHANGED')
                def opened_verified(index):
                    fd,name,stamp,_=witnesses[index]
                    f=os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb')
                    if _signature(os.fstat(f.fileno()))==stamp:return f
                    f.close()
                    raise ReadFault('AAF_IMPORT_INPUT_CHANGED')
                with opened_verified(0) as f:
                    _,_,stamp,size=witnesses[0]
                    data=f.read(size+1)
                    if len(data)!=size or _signature(os.fstat(f.fileno()))!=stamp:
                        raise ReadFault('AAF_IMPORT_INPUT_CHANGED')
                if hashlib.sha256(data).hexdigest()!=aaf_sha:raise ReadFault('AAF_IMPORT_DOCUMENT_DIGEST_MISMATCH')
                with tempfile.TemporaryDirectory(prefix='cut-mcp-aaf-source-') as d:
                    staged={}
                    for idx,aid,ext,cap,digest,kind in ((1,video,'.mp4',CAP_VIDEO,video_sha,'video'),
                                                         (2,audio,'.wav',CAP_WAV,audio_sha,'audio')):
                        target=Path(d)/(kind+ext)
                        with opened_verified(idx) as f,target.open('xb') as out:
                            _,_,stamp,size=witnesses[idx]
                            _copy_bytes(f,out,size,cap)
                            if _signature(os.fstat(f.fileno()))!=stamp:raise ReadFault('AAF_IMPORT_INPUT_CHANGED')
                        if _fingerprint(target)!=digest:raise ReadFault('AAF_IMPORT_SOURCE_DIGEST_MISMATCH')
                        row=_source_metadata(media,aid)
                        typ,duration,has_audio,w,h=_technical_fields(row)
                        if (typ!=kind or has_audio!=(kind=='audio') or not 0<duration<=1
                            or (w,h)!=((320,180) if kind=='video' else (0,0))
                            or row.get('filename')!=aid+ext or row.get('previewFilename') or row.get('previewUrl')
                            or row.get('nativeHdr10') or row.get('colorConversion')):
                            raise ReadFault('AAF_IMPORT_SOURCE_SCOPE')
                        asset=dict(id=aid,type=typ,name='AAF '+kind+ext,duration=duration,
                                   hasAudio=has_audio,width=w,height=h,url='/media/'+aid)
                        if kind=='video':
                            proof=_video_proof(target,asset)
                            if row.get('rgbVideoSource')!=proof:raise ReadFault('AAF_IMPORT_SOURCE_SCOPE')
                            asset['rgbVideoSource']=proof
                        else:
                            n,channels,bits=pcm_layout(target)
                            proof={'samples':n}
                            if (channels,bits)!=(1,16) or n>48000 or abs(duration*48000-n)>.05 or row.get('aafPcmSource')!=proof or row.get('aafMonoSource') is not True:
                                raise ReadFault('AAF_IMPORT_SOURCE_SCOPE')
                            asset.update(aafPcmSource=proof,aafMonoSource=True,nativeWavSamples=n)
                        staged[aid]=(asset,target)
                    unchanged()
                    from server import validate
                    project=aaf_relink.relink(data,video,audio,'1280x720',aaf_sha,staged.__getitem__,
                                              lambda p:validate(p,isolated_assets=staged),check_report=_scope)
                if len(project['clips'])!=2 or len(project['tracks'])!=2 or len(project['assets'])!=2:
                    raise ReadFault('AAF_IMPORT_SCOPE')
                pid=project['id']
                doc=json.dumps(project,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
                summary,_,_=_snapshot(doc,pid)
                self._publish_blank(doc,pid,check_inputs=unchanged)
            except ReadFault:raise
            except aaf_inspect.InspectorError as exc:
                raise ReadFault('AAF_IMPORT_'+{'parser':'DECODER_UNAVAILABLE','offline':'OFFLINE_SCOPE',
                                'video':'SOURCE_SCOPE','audio':'SOURCE_SCOPE'}.get(str(exc),'UNSUPPORTED')) from None
            except (OSError,ValueError,TypeError,KeyError,ArithmeticError,subprocess.SubprocessError):
                raise ReadFault('AAF_IMPORT_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {'ok':True,'kind':'approved_aaf_offline_import','projectId':pid,'revision':summary['revision'],
                    'pictureCuts':1,'audioCuts':1,'fps':25}
