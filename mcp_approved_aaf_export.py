"""Approved offline AAF with two exact private short source clocks; no locators or essence."""
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from uuid import uuid4

import aaf_export
import aaf_inspect
from mcp_approved_aaf_import import CAP_AAF,CAP_VIDEO,CAP_WAV,_scope,_video_proof
from mcp_approved_audio_import import pcm_layout
from mcp_approved_render import _copy_bytes,_private
from mcp_approved_video_import import DIGEST,TOKEN,_fingerprint
from mcp_range_plan_store import _ordinary,_signature,_source_metadata,_technical_fields
from mcp_read_store import ProjectStore,READ_FLAGS,REVISION,SUFFIX,ReadFault,_id

PROJECT_KEYS={'id','name','version','width','height','fps','tracks','assets','clips','markers','exportRange'}
TRACK_KEYS={'id','name','type','muted','locked','syncRipple','audioSolo','audioGainDb','editOff','insertTarget'}

def projection(p,vid,aid):
    if (p.keys()-PROJECT_KEYS or p.get('markers') or p.get('exportRange')
        or (p['width'],p['height'],p['fps'])!=(1280,720,25) or len(p['tracks'])!=2
        or len(p['clips'])!=2 or len(p['assets'])!=2
        or {a['id'] for a in p['assets']}!={vid,aid}):
        raise ReadFault('AAF_EXPORT_SCOPE')
    tracks={t['type']:t for t in p['tracks']}
    if tracks.keys()!={'visual','audio'} or any(t.keys()-TRACK_KEYS or any(t.get(k) for k in
                ('muted','locked','syncRipple','audioSolo','audioGainDb')) for t in tracks.values()):
        raise ReadFault('AAF_EXPORT_SCOPE')
    clips={c['kind']:c for c in p['clips']}
    if clips.keys()!={'video','audio'}:raise ReadFault('AAF_EXPORT_SCOPE')
    for kind,track,asset in (('video','visual',vid),('audio','audio',aid)):
        c=clips[kind]
        if (c.get('assetId')!=asset or c.get('trackId')!=tracks[track]['id']
            or any(k not in aaf_export.KEYS and (k not in aaf_export.DEFAULTS or v!=aaf_export.DEFAULTS[k]) for k,v in c.items())):
            raise ReadFault('AAF_EXPORT_SCOPE')
        pos,src,dur=[c[k]*25 for k in ('start','sourceIn','duration')]
        if any(not 0<=v<=25 or abs(v-round(v))>1e-6 for v in (pos,src,dur)) or dur<1 or max(pos,src)+dur>25:
            raise ReadFault('AAF_EXPORT_SCOPE')
    return p

class ApprovedAafExportStore(ProjectStore):
    def __init__(self,root,approval):
        token,pid,rev,vid,vsha,aid,asha=approval
        for v in (pid,vid,aid):_id(v)
        if (not TOKEN.fullmatch(token) or not REVISION.fullmatch(rev) or vid==aid
            or not all(DIGEST.fullmatch(x) for x in (vsha,asha))):
            raise ReadFault('INVALID_AAF_EXPORT_APPROVAL')
        super().__init__(root,pin_media=True,pin_render_output=True)
        try:self._private()
        except ReadFault:
            self.close();raise
        self._approval=approval;self._used=False

    def _private(self):
        if not all(_private(fd) for fd in (self._fd,self._media_fd,self._render_output_fd)):
            raise ReadFault('AAF_EXPORT_ROOT_NOT_PRIVATE')

    def apply(self,approval_id):
        token,pid,rev,vid,vsha,aid,asha=self._approval
        if token!=approval_id:raise ReadFault('AAF_EXPORT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._private()
            m=self._media_fd
            specs=((self._fd,pid+SUFFIX,2*1024**2),(m,vid+'.mp4',CAP_VIDEO),(m,aid+'.wav',CAP_WAV),
                   (m,vid+'.json',16384),(m,aid+'.json',16384))
            try:
                watch=[]
                for folder,name,limit in specs:
                    st=os.stat(name,dir_fd=folder,follow_symlinks=False)
                    if not _ordinary(st) or st.st_uid!=os.geteuid() or stat.S_IMODE(st.st_mode)&0o022 or not 0<st.st_size<=limit:
                        raise ReadFault('AAF_EXPORT_INPUT_UNAVAILABLE')
                    watch.append((folder,name,_signature(st),st.st_size))
                def unchanged():
                    self._private()
                    if any(_signature(os.stat(n,dir_fd=f,follow_symlinks=False))!=key for f,n,key,_ in watch):
                        raise ReadFault('AAF_EXPORT_INPUT_CHANGED')
                summary,_,_,p=self._read(pid,include_project=True)
                if summary['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
                projection(p,vid,aid)
                by_id={a['id']:a for a in p['assets']}
                with tempfile.TemporaryDirectory(prefix='cut-mcp-aaf-export-source-') as d:
                    staged={}
                    for i,id,ext,limit,digest,kind in ((1,vid,'.mp4',CAP_VIDEO,vsha,'video'),(2,aid,'.wav',CAP_WAV,asha,'audio')):
                        target=Path(d)/(kind+ext)
                        f,n,key,size=watch[i]
                        with os.fdopen(os.open(n,READ_FLAGS,dir_fd=f),'rb') as src,target.open('xb') as out:
                            if _signature(os.fstat(src.fileno()))!=key:raise ReadFault('AAF_EXPORT_INPUT_CHANGED')
                            _copy_bytes(src,out,size,limit)
                            if _signature(os.fstat(src.fileno()))!=key:raise ReadFault('AAF_EXPORT_INPUT_CHANGED')
                        if _fingerprint(target)!=digest:raise ReadFault('AAF_EXPORT_SOURCE_DIGEST_MISMATCH')
                        row=_source_metadata(m,id)
                        typ,duration,has_audio,w,h=_technical_fields(row)
                        if (typ!=kind or has_audio!=(kind=='audio') or not 0<duration<=1
                            or (w,h)!=((320,180) if kind=='video' else (0,0))
                            or _technical_fields(by_id[id])!=(typ,duration,has_audio,w,h)
                            or row.get('filename')!=id+ext or row.get('previewFilename') or row.get('previewUrl')
                            or row.get('nativeHdr10') or row.get('colorConversion')):
                            raise ReadFault('AAF_EXPORT_SOURCE_SCOPE')
                        asset=dict(id=id,type=typ,name='Synthetic '+kind+ext,duration=duration,hasAudio=has_audio,width=w,height=h,url='/media/'+id)
                        if kind=='video':
                            proof=_video_proof(target,asset)
                            if row.get('rgbVideoSource')!=proof:raise ReadFault('AAF_EXPORT_SOURCE_SCOPE')
                            asset['rgbVideoSource']=proof
                        else:
                            samples,channels,bits=pcm_layout(target)
                            if ((channels,bits)!=(1,16) or not 0<samples<=48000 or abs(duration*48000-samples)>.05
                                or row.get('aafPcmSource')!={'samples':samples} or row.get('aafMonoSource') is not True):
                                raise ReadFault('AAF_EXPORT_SOURCE_SCOPE')
                            asset.update(aafPcmSource={'samples':samples},aafMonoSource=True,nativeWavSamples=samples)
                        staged[id]=(asset,target)
                    from server import validate
                    unchanged()
                    plan=aaf_export.ready(p,lambda raw:validate(raw,isolated_assets=staged))
                    data=aaf_export.export(plan)
                    if len(data)>CAP_AAF:raise ReadFault('AAF_EXPORT_OUTPUT_SCOPE')
                    report=aaf_inspect.inspect(data,offline=True)
                    _scope(report)
                    for kind in ('video','audio'):
                        lane=report['tracks'][kind]
                        at,src,dur,index=plan['tracks'][kind]['cuts'][0]
                        if index!=0 or [lane['offset'],lane['sourceStart'],lane['length'],lane['sourceTotal']]!=[
                            at,src,dur,plan['tracks'][kind]['sourceTotals'][0]]:
                            raise ReadFault('AAF_EXPORT_OUTPUT_SCOPE')
                out=uuid4().hex;pending='.'+uuid4().hex+'.pending';fd=self._render_output_fd
                h=os.open(pending,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
                try:
                    with os.fdopen(h,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
                    if self._read(pid)[0]['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
                    unchanged()
                    os.link(pending,out+'.aaf',src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
                    self._used=True
                finally:
                    try:os.unlink(pending,dir_fd=fd)
                    except OSError:pass
            except ReadFault as exc:
                # Source verifier shared with the paired import lane uses import codes;
                # expose only a fixed export fault, not its internals.
                if str(exc).startswith('AAF_IMPORT_'):raise ReadFault('AAF_EXPORT_SOURCE_OR_OUTPUT_SCOPE') from None
                raise
            except (aaf_export.ExportError,aaf_inspect.InspectorError):
                raise ReadFault('AAF_EXPORT_WORKER_OR_SCOPE') from None
            except (OSError,ValueError,TypeError,KeyError,ArithmeticError,subprocess.SubprocessError):
                raise ReadFault('AAF_EXPORT_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {'ok':True,'kind':'approved_aaf_offline_export','outputId':out,'pictureCuts':1,
                    'audioCuts':1,'fps':25,'manualRelink':True}
