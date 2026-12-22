"""One exact staged private canonical xmeml into a new editable native project."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

import exchange
from mcp_approved_fcp7 import RELINK, MAX_SOURCE, _proof, _projection, render_relink_xml
from mcp_approved_render import _copy_bytes,_private
from mcp_approved_video_import import TOKEN,DIGEST,_fingerprint
from mcp_new_project import ApprovedNewProjectStore
from mcp_range_plan_store import _ordinary,_signature,_source_metadata,_technical_fields
from mcp_read_store import READ_FLAGS,ProjectStore,ReadFault,_id,_snapshot

MAX_XML=32*1024


def _canonical(raw, meta, count):
    source='source'; rows=[]
    xml=raw.decode('utf8')
    root=exchange._parse(xml)
    nodes=root.findall('./sequence/media/video/track/clipitem')
    if not 1<=len(nodes)<=4:raise ReadFault('FCP7_IMPORT_UNSUPPORTED_XML')
    for i,node in enumerate(nodes,1):
        v=[exchange._int(node.findtext(k)) for k in ('start','end','in')]
        if any(x is None or not 0<=x<=60 for x in v):raise ReadFault('FCP7_IMPORT_UNSUPPORTED_XML')
        start,end,src=v
        rows.append(dict(id=f'clip-{i}',trackId='v1',kind='video',assetId=source,
                         start=start/30,duration=(end-start)/30,sourceIn=src/30))
    projected=_projection(dict(width=1280,height=720,fps=30,tracks=[dict(id='v1',type='visual',name='Video')],
                              clips=rows,assets=[dict(id=source)]),source,count)
    if render_relink_xml(projected,meta,count)!=raw:raise ReadFault('FCP7_IMPORT_UNSUPPORTED_XML')
    return xml,rows


class ApprovedFcp7ImportStore(ApprovedNewProjectStore):
    def __init__(self,root,approval):
        token,aid,xml_sha,source_sha=approval
        _id(aid)
        if not TOKEN.fullmatch(token) or not DIGEST.fullmatch(xml_sha) or not DIGEST.fullmatch(source_sha):
            raise ReadFault('INVALID_FCP7_IMPORT_APPROVAL')
        ProjectStore.__init__(self,root,pin_media=True,pin_media_import=True)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def _ensure_publisher_private(self):
        if not all(_private(fd) for fd in (self._fd,self._media_fd,self._media_import_fd)):
            raise ReadFault('FCP7_IMPORT_ROOT_NOT_PRIVATE')

    def apply(self,approval_id):
        token,aid,xml_sha,source_sha=self._approval
        if approval_id!=token:raise ReadFault('FCP7_IMPORT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            fd=self._media_fd; xid=self._media_import_fd
            entries=((xid,token+'.xml',MAX_XML),(fd,aid+'.mp4',MAX_SOURCE),(fd,aid+'.json',16384))
            try:
                watch=[]
                for folder,name,cap in entries:
                    st=os.stat(name,dir_fd=folder,follow_symlinks=False)
                    if (not _ordinary(st) or st.st_uid!=os.geteuid() or stat.S_IMODE(st.st_mode)&0o022
                        or (folder==xid and stat.S_IMODE(st.st_mode)&0o077) or st.st_size>cap):
                        raise ReadFault('FCP7_IMPORT_INPUT_UNAVAILABLE')
                    watch.append((folder,name,_signature(st),st.st_size))
                def unchanged():
                    self._ensure_publisher_private()
                    if any(_signature(os.stat(name,dir_fd=folder,follow_symlinks=False))!=key for folder,name,key,_ in watch):
                        raise ReadFault('FCP7_IMPORT_INPUT_CHANGED')
                folder,name,key,size=watch[0]
                with os.fdopen(os.open(name,READ_FLAGS,dir_fd=folder),'rb') as f:
                    if _signature(os.fstat(f.fileno()))!=key:raise ReadFault('FCP7_IMPORT_INPUT_CHANGED')
                    raw=f.read(size+1)
                    if len(raw)!=size or _signature(os.fstat(f.fileno()))!=key:raise ReadFault('FCP7_IMPORT_INPUT_CHANGED')
                if hashlib.sha256(raw).hexdigest()!=xml_sha:raise ReadFault('FCP7_IMPORT_XML_DIGEST_MISMATCH')
                row=_source_metadata(fd,aid)
                typ,duration,has_audio,w,h=_technical_fields(row)
                if ((typ,has_audio,w,h)!=('video',True,1280,720) or not 0<duration<=1
                    or row.get('filename')!=aid+'.mp4' or row.get('previewFilename') or row.get('previewUrl')
                    or row.get('nativeHdr10') or row.get('colorConversion')):
                    raise ReadFault('FCP7_IMPORT_SOURCE_UNSUPPORTED')
                asset=dict(id=aid,type=typ,name=RELINK.name,duration=duration,hasAudio=has_audio,
                           width=w,height=h,url='/media/'+aid)
                with tempfile.TemporaryDirectory(prefix='cut-fcp7-import-') as d:
                    source=Path(d)/'registered.mp4'
                    folder,name,key,size=watch[1]
                    with os.fdopen(os.open(name,READ_FLAGS,dir_fd=folder),'rb') as f,source.open('xb') as out:
                        if _signature(os.fstat(f.fileno()))!=key:raise ReadFault('FCP7_IMPORT_INPUT_CHANGED')
                        _copy_bytes(f,out,size,MAX_SOURCE)
                        if _signature(os.fstat(f.fileno()))!=key:raise ReadFault('FCP7_IMPORT_INPUT_CHANGED')
                    if _fingerprint(source)!=source_sha:raise ReadFault('FCP7_IMPORT_SOURCE_DIGEST_MISMATCH')
                    count=_proof(source)
                    if abs(duration*30-count)>1e-5:raise ReadFault('FCP7_IMPORT_SOURCE_UNSUPPORTED')
                    xml,expected=_canonical(raw,asset,count)
                    def read(ident):
                        if ident!=aid:raise ReadFault('FCP7_IMPORT_NO_RELINK')
                        return asset,RELINK  # native parser only uses basename
                    def linked(ident,fps):
                        if ident!=aid or fps!=30:raise ReadFault('FCP7_IMPORT_NO_RELINK')
                        return 2  # independently proved by prior _proof
                    from server import validate
                    result=exchange.import_xml(dict(xml=xml,assetIds=[aid],preserveLinkedAudio=True),
                                read,lambda p:validate(p,isolated_assets={aid:(asset,source)}),linked)
                project=result['project']
                if (result['ignoredFeatures'] or len(project['tracks'])!=2
                    or len(project['clips'])!=len(expected)*2):raise ReadFault('FCP7_IMPORT_NATIVE_MISMATCH')
                clips={c['id']:c for c in project['clips']}
                fields=('start','duration','sourceIn')
                video=sorted((c for c in clips.values() if c['kind']=='video'),key=lambda c:c['start'])
                for v,e in zip(video,expected,strict=True):
                    a=clips[v['avPeerId']]
                    if (a['kind']!='audio' or a['avPeerId']!=v['id'] or a['avOriginId']!=v['id']
                        or not v['audioDetached'] or not a['audioFromVideo']
                        or any(v[k]!=a[k] or a[k]!=e[k] for k in fields)
                        or v['assetId']!=aid or a['assetId']!=aid):
                        raise ReadFault('FCP7_IMPORT_NATIVE_MISMATCH')
                project['name']='FCP 7 XML 가져오기'
                payload=json.dumps(project,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
                pid=project['id']
                summary,_,_=_snapshot(payload,pid)
                unchanged()
                self._publish_blank(payload,pid,check_inputs=unchanged)
            except ReadFault:raise
            except (OSError,ValueError,TypeError,KeyError,ArithmeticError,RecursionError,subprocess.SubprocessError):
                raise ReadFault('FCP7_IMPORT_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {'ok':True,'kind':'approved_fcp7_relink_import','projectId':pid,'revision':summary['revision'],
                    'cutCount':len(expected),'linkedAudioCount':len(video)}
