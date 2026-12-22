"""Exact one-use local SRT publication using the native browser serializer."""
import json
import os
from pathlib import Path
import stat
import subprocess
from uuid import uuid4

from mcp_read_store import ProjectStore,REVISION,ReadFault,_CAPTION_TRIM,_id

SCOPE='all_caption_tracks'
NODE='/opt/homebrew/bin/node'
ENCODER=Path(__file__).resolve().parent/'static'/'caption-srt.js'
MAX_JSON=256*1024
MAX_SRT=192*1024


def checked(project_id,scope,expected_revision):
    _id(project_id)
    if scope!=SCOPE:
        raise ReadFault('INVALID_SRT_EXPORT_SCOPE')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


def _plan(store,project_id,scope,expected_revision):
    checked(project_id,scope,expected_revision)
    summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:
        raise ReadFault('REVISION_MISMATCH')
    captions=[{'id':t['id'],'role':'caption'} for t in project['tracks'] if t.get('role')=='caption']
    ids={t['id'] for t in captions}
    cues=[]
    for clip in project['clips']:
        if clip['kind']!='text' or clip['trackId'] not in ids:continue
        text=clip.get('text','')
        if type(text) is not str or len(text)>240:
            raise ReadFault('SRT_CUE_UNSUPPORTED')
        if not text.strip(_CAPTION_TRIM):continue
        cues.append({k:clip[k] for k in ('trackId','kind','start','duration','text')})
    if not cues:raise ReadFault('NO_SRT_CUES')
    return {'ok':True,'kind':'srt_export_preview','projectId':project_id,'revision':expected_revision,
            'scope':SCOPE,'captionTrackCount':len(captions),'cueCount':len(cues)}, {'tracks':captions,'clips':cues}


def preview_saved(store,project_id,scope,expected_revision):
    with store._lock:
        return _plan(store,project_id,scope,expected_revision)[0]


def _encode(project):
    data=json.dumps(project,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    if len(data)>MAX_JSON:raise ReadFault('SRT_EXPORT_LIMIT')
    try:
        result=subprocess.run([NODE,str(ENCODER)],input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              timeout=5,check=True,env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
    except (OSError,subprocess.SubprocessError):
        raise ReadFault('SRT_ENCODER_UNAVAILABLE') from None
    result=result.stdout
    if not 0<len(result)<=MAX_SRT or not result.endswith(b'\n'):
        raise ReadFault('SRT_EXPORT_LIMIT')
    return result


class ApprovedSrtExportStore(ProjectStore):
    """Publish one generated UUID .srt in an operator-selected private local output root."""
    def __init__(self,data_root,approval):
        checked(*approval)
        super().__init__(data_root,pin_render_output=True)
        try:self._private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def _private(self):
        info=os.fstat(self._render_output_fd)
        if info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)!=0o700:
            raise ReadFault('SRT_ROOT_NOT_PRIVATE')

    def apply(self,project_id,scope,expected_revision):
        checked(project_id,scope,expected_revision)
        if (project_id,scope,expected_revision)!=self._approval:
            raise ReadFault('SRT_EXPORT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._private()
            plan,projection=_plan(self,project_id,scope,expected_revision)
            raw=_encode(projection)
            ident=uuid4().hex
            temp='.'+uuid4().hex+'.pending'
            fd=self._render_output_fd
            staged=False
            try:
                f=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
                staged=True
                with os.fdopen(f,'wb') as target:
                    target.write(raw)
                    target.flush()
                    os.fsync(target.fileno())
                self._private()
                if self._read(project_id)[0]['revision']!=expected_revision:
                    raise ReadFault('REVISION_MISMATCH')
                os.link(temp,ident+'.srt',src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
                self._used=True
            except FileExistsError:
                raise ReadFault('SRT_OUTPUT_NAME_CONFLICT') from None
            except OSError:
                raise ReadFault('SRT_OUTPUT_WRITE_FAILED') from None
            finally:
                if staged:
                    try:os.unlink(temp,dir_fd=fd)
                    except OSError:pass
            return plan|{'kind':'srt_export_receipt','exportId':ident,'format':'srt'}
