"""Publish a redacted native CMX3600 NDF hard-cut list, with no media reads."""
import hashlib
import os
from uuid import uuid4

import edl
from edit_preflight import _frame
from mcp_approved_package import _owned
from mcp_approved_render import _private
from mcp_range_plan_store import _signature, _source_metadata, _technical_fields
from mcp_read_store import ProjectStore, ReadFault, REVISION, SUFFIX, _id
from mcp_ripple_delete import ordinary_ripple_clip
from mcp_shot_assembly import _eligible, _inventory

CAP=16
PROJECT_FIELDS={'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange','mediaBin'}
CLIP_FIELDS={'id','trackId','kind','assetId','start','duration','sourceIn','x','y','scale','rotation',
             'opacity','brightness','contrast','saturation','cropLeft','cropRight','cropTop',
             'cropBottom','maskShape','maskX','maskY','maskWidth','maskHeight','maskFeather','maskInvert',
             'volume','fadeIn','fadeOut','audioFadeIn','audioFadeOut','endX','endY'}


class ApprovedEDLStore(ProjectStore):
    mode='EDL'
    suffix='.edl'
    rates=edl.RATES
    kind='approved_native_ndf_edl'
    byte_cap=8192

    def __init__(self,root,approval):
        project_id,revision=approval
        _id(project_id)
        if type(revision) is not str or not REVISION.fullmatch(revision):
            raise ReadFault(f'INVALID_{self.mode}_APPROVAL')
        super().__init__(root,pin_media=True,pin_package_output=True)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def _privacy(self):
        if not all(_private(fd) for fd in (self._fd,self._media_fd,self._package_output_fd)):
            raise ReadFault(f'{self.mode}_ROOT_NOT_PRIVATE')

    def apply_approved_edl_export(self,project_id,expected_revision):
        return self._apply_exact_output(project_id,expected_revision)

    def _apply_exact_output(self,project_id,expected_revision):
        if (project_id,expected_revision)!=self._approval:raise ReadFault(f'{self.mode}_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            try:
                origin=project_id+SUFFIX
                before=os.stat(origin,dir_fd=self._fd,follow_symlinks=False)
                if not _owned(before):raise ReadFault(f'{self.mode}_PROJECT_UNAVAILABLE')
                summary,_,_,project=self._read(project_id,include_project=True)
                if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
                data,count,checks=self._plan(project,project_id,expected_revision)
                result=self._publish(data,origin,before,checks)
            except ReadFault:
                raise
            except (OSError,ValueError,TypeError,KeyError,RecursionError,OverflowError):
                raise ReadFault(f'{self.mode}_UNSUPPORTED_OR_UNAVAILABLE') from None
        return {'ok':True,'kind':self.kind,'projectId':project_id,'revision':expected_revision,
                'artifactId':result,'sha256':hashlib.sha256(data).hexdigest(),'fps':summary['fps'],
                'cutCount':count,'published':True,'redactedLabels':True}

    def _collect(self,p,project_id,revision):
        fps=p['fps'];clips=p['clips']
        if (fps not in self.rates or not 1<=len(clips)<=CAP or set(p)-PROJECT_FIELDS
            or p.get('markers') or p.get('exportRange')):
            raise ReadFault(f'{self.mode}_PLAIN_PROGRAM_REQUIRED')
        tid=clips[0]['trackId']
        track=next((t for t in p['tracks'] if t['id']==tid),None)
        if not track or track['type']!='visual' or track.get('muted') or track.get('role'):
            raise ReadFault(f'{self.mode}_PLAIN_PROGRAM_REQUIRED')
        if any(c['kind']!='video' or c['trackId']!=tid or edl.modifiers(c)
            or c.get('volume',1)!=1 or any(c.get(k) for k in ('audioFadeIn','audioFadeOut','maskFeather','maskInvert'))
            or set(c)-CLIP_FIELDS for c in clips):
            raise ReadFault(f'{self.mode}_PLAIN_PROGRAM_REQUIRED')
        bounds=[]
        for c in clips:
            ordinary_ripple_clip(p,project_id,c['id'],revision)
            at,n,src=(_frame(c[k],fps) for k in ('start','duration','sourceIn'))
            if None in (at,n,src) or n<1:raise ReadFault(f'{self.mode}_EXACT_CLOCK_REQUIRED')
            bounds.append((at,n,src,c['assetId']))
        bounds.sort()
        if any(a[0]+a[1]>b[0] for a,b in zip(bounds,bounds[1:])):
            raise ReadFault(f'{self.mode}_PLAIN_PROGRAM_REQUIRED')
        inventory={a['id']:a for a in _inventory(p)}
        rows={};checks=[]
        for at,n,src,aid in bounds:
            if aid not in rows:
                asset=inventory[aid]
                sidecar=aid+'.json';source=aid+'.mp4'
                first=os.stat(sidecar,dir_fd=self._media_fd,follow_symlinks=False)
                first_media=os.stat(source,dir_fd=self._media_fd,follow_symlinks=False)
                if not _owned(first) or not _owned(first_media):raise ReadFault(f'{self.mode}_SOURCE_UNAVAILABLE')
                proof=_source_metadata(self._media_fd,aid)
                eligible=_eligible(proof,fps)
                if (proof.get('filename')!=source or _technical_fields(proof)!=_technical_fields(asset)
                    or proof.get('reverseSource')!=asset.get('reverseSource') or not eligible
                    or any(proof.get(k) or asset.get(k) for k in ('nativeHdr10','colorConversion'))):
                    raise ReadFault(f'{self.mode}_SOURCE_UNAVAILABLE')
                checks.extend(((sidecar,first),(source,first_media)))
                rows[aid]={'name':f'SOURCE_{len(rows)+1:03d}','duration':proof['duration'],'hasAudio':False,
                           'id':aid,'type':'video','width':proof['width'],'height':proof['height'],
                           'sourceFrames':eligible['availableSourceFrames']}
            if src+n>rows[aid]['sourceFrames']:
                raise ReadFault(f'{self.mode}_SOURCE_RANGE_INVALID')
        return rows,len(bounds),checks

    def _plan(self,p,project_id,revision):
        rows,count,checks=self._collect(p,project_id,revision)
        answer=edl.export_edl({**p,'name':'Cut Studio'},lambda aid:(rows[aid],None))
        if (answer['cuts']!=count or answer['dfConform'] or answer['dissolves'] or answer['ignoredRange']
            or any(answer[k] for k in ('omittedClips','omittedEffects','omittedSourceAudio','omittedAudioEdits','omittedMarkers'))):
            raise ReadFault('EDL_NATIVE_OMISSION')
        data=answer['edl'].encode('ascii')
        if not 0<len(data)<=self.byte_cap:raise ReadFault('EDL_OUTPUT_LIMIT')
        return data,count,checks

    def _publish(self,data,origin,before,checks):
        fd=self._package_output_fd
        artifact=uuid4().hex;pending='.'+artifact+'.pending';created=False
        try:
            handle=os.open(pending,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
            created=True
            with os.fdopen(handle,'wb') as output:
                output.write(data);output.flush();os.fsync(output.fileno())
            self._privacy()
            if _signature(os.stat(origin,dir_fd=self._fd,follow_symlinks=False))!=_signature(before):
                raise ReadFault('REVISION_MISMATCH')
            if any(_signature(os.stat(name,dir_fd=self._media_fd,follow_symlinks=False))!=_signature(info)
                   for name,info in checks):
                raise ReadFault(f'{self.mode}_SOURCE_CHANGED_DURING_EXPORT')
            os.link(pending,artifact+self.suffix,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
            self._used=True
            return artifact
        finally:
            if created:
                try:os.unlink(pending,dir_fd=fd)
                except OSError:pass
