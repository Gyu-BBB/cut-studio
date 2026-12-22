"""GFX-09 native SRT parser plus a one-use private, append-track project copy."""
from hashlib import sha256
from hmac import compare_digest
import json
import math
import re
import subprocess
from uuid import uuid4

from edit_split_copy import _reserved_ids
from mcp_read_store import REVISION,ReadFault,_id,snapshot_revision
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
from mcp_srt_export import ENCODER,NODE

SCOPE='new_caption_track'
MAX_SRT_BYTES=192*1024
MAX_PARSED_BYTES=256*1024
DIGEST=re.compile(r'^sha256:[0-9a-f]{64}$')


def _scope(project_id,scope,expected_revision):
    _id(project_id)
    if scope!=SCOPE:raise ReadFault('INVALID_SRT_IMPORT_SCOPE')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


def _payload(value):
    if type(value) is not str or not 1<=len(value)<=MAX_SRT_BYTES:
        raise ReadFault('INVALID_SRT_PAYLOAD')
    try:raw=value.encode('utf-8')
    except UnicodeEncodeError:raise ReadFault('INVALID_SRT_PAYLOAD') from None
    if len(raw)>MAX_SRT_BYTES:raise ReadFault('INVALID_SRT_PAYLOAD')
    return raw


def payload_digest(raw):
    return 'sha256:'+sha256(raw).hexdigest()


def _parse(text,fps):
    body=json.dumps({'srt':text,'fps':fps},ensure_ascii=False,separators=(',',':')).encode('utf-8')
    if len(body)>384*1024:raise ReadFault('INVALID_SRT_PAYLOAD')
    try:
        result=subprocess.run([NODE,str(ENCODER),'--parse-srt'],input=body,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,timeout=5,env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
    except (OSError,subprocess.SubprocessError):
        raise ReadFault('SRT_PARSER_UNAVAILABLE') from None
    if result.returncode==2:raise ReadFault('SRT_CUES_OVERLAP')
    if result.returncode or not 0<len(result.stdout)<=MAX_PARSED_BYTES:
        raise ReadFault('SRT_CUES_INVALID')
    try:rows=json.loads(result.stdout)
    except (ValueError,RecursionError):raise ReadFault('SRT_CUES_INVALID') from None
    if type(rows) is not list or not 1<=len(rows)<=180:raise ReadFault('SRT_CUES_INVALID')
    return rows


def _plan(store,project_id,scope,text,expected_revision):
    summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    rows=_parse(text,project['fps'])
    if len(project['tracks'])>=16 or len(project['clips'])+len(rows)>180:
        raise ReadFault('SRT_IMPORT_NO_ROOM')
    return {'ok':True,'kind':'srt_import_preview','projectId':project_id,'revision':expected_revision,
            'scope':SCOPE,'cueCount':len(rows)},project,rows


def preview_saved(store,project_id,scope,srt_text,expected_revision):
    _scope(project_id,scope,expected_revision)
    _payload(srt_text)
    with store._lock:
        return _plan(store,project_id,scope,srt_text,expected_revision)[0]


def _new_caption(project,rows,new_track_id,new_clip_ids):
    # Canonicalize only the new text-only stub through the actual native save
    # validator; no source assets, file inspection, or existing clips enter it.
    from server import validate
    h=project['height']
    track={'id':new_track_id,'name':'자막','role':'caption','type':'visual','muted':False}
    clips=[{**row,'id':cid,'trackId':new_track_id,'kind':'text','sourceIn':0,'color':'#ffffff',
            'fontSize':max(24,math.floor(h*.052+.5)),'y':.83}
           for row,cid in zip(rows,new_clip_ids,strict=True)]
    stub={key:project[key] for key in ('version','id','width','height','fps')}
    try:normalized=validate(stub|{'assets':[],'tracks':[track],'clips':clips},isolated_assets={})
    except (ValueError,KeyError,TypeError,OverflowError):
        raise ReadFault('SRT_NATIVE_MISMATCH') from None
    canonical=normalized['clips']
    if (len(canonical)!=len(rows) or any(any(got[k]!=row[k] for k in ('text','start','duration'))
                                        for row,got in zip(rows,canonical))):
        raise ReadFault('SRT_NATIVE_MISMATCH')
    return normalized['tracks'][0],canonical


class ApprovedSrtImportCopyStore(PrivateApprovedCopyPublisher):
    """One approved UTF-8 digest and saved revision, one new native caption track in a private copy."""
    def __init__(self,data_root,approval):
        project_id,scope,digest,rev=approval
        _scope(project_id,scope,rev)
        if type(digest) is not str or not DIGEST.fullmatch(digest):
            raise ReadFault('INVALID_SRT_IMPORT_APPROVAL')
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,scope,srt_text,expected_revision):
        _scope(project_id,scope,expected_revision)
        raw=_payload(srt_text)
        pid,approved_scope,digest,rev=self._approval
        if (project_id,scope,expected_revision)!=(pid,approved_scope,rev) or not compare_digest(digest,payload_digest(raw)):
            raise ReadFault('SRT_IMPORT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            planned,project,rows=_plan(self,project_id,scope,srt_text,expected_revision)
            reserved=_reserved_ids(project)
            ids=[uuid4().hex for _ in range(len(rows)+2)]
            if len(set(ids))!=len(ids) or reserved.intersection(ids):raise ReadFault('ID_COLLISION')
            new_id,tid,*cue_ids=ids
            track,cues=_new_caption(project,rows,tid,cue_ids)
            project['id']=new_id
            project['tracks'].append(track)
            project['clips'].extend(cues)
            result,payload=_validated_result(planned|{'kind':'srt_import_copy','projectId':new_id,'trackId':tid,
                'sourceProjectId':project_id,'sourceRevision':expected_revision,'revision':snapshot_revision(project),'project':project})
            self._publish(payload,new_id,project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
