"""One operator-approved tiny ordered opaque PNG sequence, private native media registration."""
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from uuid import uuid4

from image_sequence_import import encode_sequence, png_dimensions
from mcp_approved_png_import import _shape
from mcp_approved_render import _copy_bytes, _private
from mcp_approved_video_import import TOKEN,DIGEST,MAX_METADATA,_fingerprint,publish_private_registration
from mcp_range_plan_store import _ordinary,_signature
from mcp_read_store import READ_FLAGS,ProjectStore,ReadFault

MAX_FRAME=512*1024
MAX_OUTPUT=2*1024**2
RATES={24,30}


class ApprovedPngSequenceStore(ProjectStore):
    def __init__(self,root,approval):
        token,fps,hashes=approval
        if (not TOKEN.fullmatch(token) or type(fps) is not int or fps not in RATES
            or type(hashes) not in (list,tuple) or not 2<=len(hashes)<=4
            or any(not isinstance(item,str) or not DIGEST.fullmatch(item) for item in hashes)):
            raise ReadFault('INVALID_PNG_SEQUENCE_APPROVAL')
        super().__init__(root,pin_media=True,pin_media_import=True)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self._approval=token,fps,tuple(hashes)
        self._used=False

    def _privacy(self):
        if not all(_private(fd) for fd in (self._fd,self._media_fd,self._media_import_fd)):
            raise ReadFault('PNG_SEQUENCE_ROOT_NOT_PRIVATE')

    def apply_approved_png_sequence(self,approval_id):
        token,fps,hashes=self._approval
        if approval_id!=token:raise ReadFault('PNG_SEQUENCE_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            try:
                ident=uuid4().hex
                with tempfile.TemporaryDirectory(prefix='cut-mcp-png-sequence-') as d:
                    stage=Path(d)
                    originals=[]
                    dims=None
                    fd=self._media_import_fd
                    for i,expected in enumerate(hashes,1):
                        name=f'{token}-{i:04}.png'
                        target=stage/f'{i:04}.png'
                        try:before=os.stat(name,dir_fd=fd,follow_symlinks=False)
                        except FileNotFoundError:raise ReadFault('PNG_SEQUENCE_FRAME_MISSING') from None
                        if (not _ordinary(before) or before.st_uid!=os.geteuid()
                            or stat.S_IMODE(before.st_mode)&0o077 or before.st_size>MAX_FRAME):
                            raise ReadFault('PNG_SEQUENCE_FRAME_UNAVAILABLE')
                        with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as src,target.open('xb') as out:
                            if _signature(os.fstat(src.fileno()))!=_signature(before):raise ReadFault('PNG_SEQUENCE_FRAME_CHANGED')
                            _copy_bytes(src,out,before.st_size,MAX_FRAME)
                            if _signature(os.fstat(src.fileno()))!=_signature(before):raise ReadFault('PNG_SEQUENCE_FRAME_CHANGED')
                        if _fingerprint(target)!=expected:raise ReadFault('PNG_SEQUENCE_DIGEST_MISMATCH')
                        try:
                            current=_shape(target,opaque_sequence=True)
                            if png_dimensions(target)!=current:raise ValueError('PNG dimensions mismatch')
                        except (ReadFault,ValueError):
                            raise ReadFault('PNG_SEQUENCE_FRAME_UNSUPPORTED') from None
                        w,h=current
                        if (not 2<=w<=320 or not 2<=h<=180 or (dims is not None and current!=dims)
                            or w%2 or h%2):
                            raise ReadFault('PNG_SEQUENCE_FRAME_UNSUPPORTED')
                        dims=current
                        originals.append((name,before))
                    from server import FFMPEG,FFPROBE,store_media,write_json
                    encoded=encode_sequence(stage,'png','png',fps,len(hashes),FFMPEG,FFPROBE,threads=1,encode_timeout=10)
                    asset=store_media(encoded,ident,'승인된 이미지 시퀀스.mov',media_dir=stage,source_ext='.mov',
                                      preview_timeout=10,private_sequence_import=True)
                    metadata=stage/(ident+'.json')
                    payload=stage/(ident+'.mov')
                    preview=stage/(ident+'-preview.mp4')
                    doc=json.loads(metadata.read_text(encoding='utf8'))
                    if (doc.get('id')!=ident or doc.get('filename')!=payload.name or doc.get('previewFilename')!=preview.name
                        or doc.get('previewUrl')!='/preview/'+ident or doc.get('type')!='video' or doc.get('hasAudio') is not False
                        or (doc.get('width'),doc.get('height'))!=dims or abs(doc['duration']-len(hashes)/fps)>1e-5
                        or _fingerprint(encoded)!=_fingerprint(payload)
                        or any(doc.get(k)!=asset.get(k) for k in ('type','id','width','height','duration','hasAudio'))):
                        raise ReadFault('PNG_SEQUENCE_OUTPUT_UNVERIFIED')
                    _check_preview(preview,len(hashes),fps,dims,FFPROBE)
                    for name,info in originals:
                        if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(info):
                            raise ReadFault('PNG_SEQUENCE_FRAME_CHANGED')
                    doc['mcpApprovedPngSequence']=True
                    write_json(metadata,doc)
                    publish_private_registration(self,ident,((payload,'.mov',MAX_OUTPUT),
                        (preview,'-preview.mp4',MAX_OUTPUT),(metadata,'.json',MAX_METADATA)))
            except ReadFault:raise
            except (OSError,ValueError,TypeError,KeyError,OverflowError,subprocess.SubprocessError):
                raise ReadFault('PNG_SEQUENCE_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {'id':ident,'frames':len(hashes),'fps':fps,'width':dims[0],'height':dims[1]}


def _check_preview(path,count,fps,dims,ffprobe):
    from server import private_mp4_input
    result=subprocess.run([ffprobe,'-v','error',*private_mp4_input('.mp4'),'-show_entries',
                           'stream=codec_name,width,height,pix_fmt,avg_frame_rate,nb_frames,duration',
                           '-of','json',str(path)],capture_output=True,timeout=5)
    if result.returncode or len(result.stdout)>16384:raise ReadFault('PNG_SEQUENCE_OUTPUT_UNVERIFIED')
    rows=json.loads(result.stdout)['streams']
    if len(rows)!=1:raise ReadFault('PNG_SEQUENCE_OUTPUT_UNVERIFIED')
    row=rows[0]
    if (row.get('codec_name')!='h264' or row.get('pix_fmt')!='yuv420p'
        or (row.get('width'),row.get('height'))!=dims or row.get('nb_frames')!=str(count)
        or row.get('avg_frame_rate')!=f'{fps}/1' or abs(float(row.get('duration',0))-count/fps)>1e-5):
        raise ReadFault('PNG_SEQUENCE_OUTPUT_UNVERIFIED')
