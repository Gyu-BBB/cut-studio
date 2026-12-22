"""Import one tiny plain PSD into a new private native editable layer project."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from uuid import uuid4

import psd_layers
from mcp_approved_render import _copy_bytes
from mcp_approved_video_import import MAX_METADATA,_ApprovedStagedImportStore,_fingerprint
from mcp_read_store import READ_FLAGS, SUFFIX, ReadFault, _snapshot
from mcp_range_plan_store import _ordinary,_signature

MAX_PSD=768*1024
MAX_PNG=384*1024


class ApprovedPsdRasterLayersStore(_ApprovedStagedImportStore):
    prefix='PSD_RASTER_LAYERS'

    def apply(self,approval_id):
        token,digest=self._approval
        if approval_id!=token:raise ReadFault('PSD_RASTER_LAYERS_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            try:
                fd=self._media_import_fd; name=token+'.psd'
                before=os.stat(name,dir_fd=fd,follow_symlinks=False)
                stamp=_signature(before)
                if (not _ordinary(before) or before.st_uid!=os.geteuid()
                    or stat.S_IMODE(before.st_mode)&0o077 or before.st_size>MAX_PSD):
                    raise ReadFault('PSD_RASTER_LAYERS_SOURCE_UNAVAILABLE')
                def unchanged():
                    self._privacy()
                    if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=stamp:
                        raise ReadFault('PSD_RASTER_LAYERS_SOURCE_CHANGED')
                with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as f:
                    if _signature(os.fstat(f.fileno()))!=stamp:raise ReadFault('PSD_RASTER_LAYERS_SOURCE_CHANGED')
                    raw=f.read(before.st_size+1)
                    if len(raw)!=before.st_size or _signature(os.fstat(f.fileno()))!=stamp:
                        raise ReadFault('PSD_RASTER_LAYERS_SOURCE_CHANGED')
                unchanged()
                if hashlib.sha256(raw).hexdigest()!=digest:raise ReadFault('PSD_RASTER_LAYERS_DIGEST_MISMATCH')
                from server import store_media,validate
                with tempfile.TemporaryDirectory(prefix='cut-mcp-psd-raster-') as d:
                    folder=Path(d)
                    records=psd_layers.rasterize(raw,folder,2,preserve_opacity=True,private_raw=True)
                    w,h=psd_layers.inspect_psd(raw)
                    isolated={}; staged=[]; tracks=[]; clips=[]
                    for row in records:
                        ident,tid,cid=(uuid4().hex for _ in range(3))
                        png=folder/(ident+'.png'); meta=folder/(ident+'.json')
                        asset=store_media(row['path'],ident,row['name']+'.png',media_dir=folder,
                                          source_ext='.png',preview_timeout=8,private_png_import=True)
                        doc=json.loads(meta.read_text())
                        if (doc.get('id')!=ident or doc.get('filename')!=png.name or doc.get('type')!='image'
                            or (doc.get('width'),doc.get('height'))!=(w,h) or doc.get('hasAudio') is not False
                            or doc.get('url')!='/media/'+ident or {'previewFilename','previewUrl'}&doc.keys()
                            or _fingerprint(png)!=_fingerprint(row['path'])):
                            raise ReadFault('PSD_RASTER_LAYERS_PNG_UNVERIFIED')
                        staged.extend(((png,self._media_fd,png.name,MAX_PNG),(meta,self._media_fd,meta.name,MAX_METADATA)))
                        isolated[ident]=(asset,png)
                        tracks.append(dict(id=tid,name=row['name'],type='visual',muted=not row['visible']))
                        clips.append(dict(id=cid,trackId=tid,kind='image',assetId=ident,start=0,sourceIn=0,duration=4,
                                          opacity=row['opacity']/255))
                    pid=uuid4().hex
                    project=validate(dict(id=pid,version=1,name='PSD 픽셀 레이어 가져오기',width=1280,height=720,fps=30,
                        assets=[dict(id=a) for a in isolated],tracks=tracks,clips=clips),isolated_assets=isolated)
                    if (len(project['tracks'])!=len(records) or len(project['clips'])!=len(records)
                        or any(c['id']!=p['id'] or c['assetId']!=p['assetId'] or c['opacity']!=p['opacity'] or c['trackId']!=p['trackId']
                               for c,p in zip(project['clips'],clips,strict=True))):
                        raise ReadFault('PSD_RASTER_LAYERS_NATIVE_MISMATCH')
                    doc=json.dumps(project,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
                    summary,_,_=_snapshot(doc,pid)
                    pfile=folder/(pid+SUFFIX)
                    pfile.write_bytes(doc)
                    staged.append((pfile,self._fd,pfile.name,64*1024))
                    self._publish_group(staged,unchanged)
            except ReadFault:raise
            except (OSError,ValueError,TypeError,KeyError,ArithmeticError,subprocess.SubprocessError):
                raise ReadFault('PSD_RASTER_LAYERS_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {'ok':True,'kind':'approved_psd_pixel_layers','projectId':pid,'revision':summary['revision'],
                    'layerCount':len(records),'sourceWidth':w,'sourceHeight':h}

    def _publish_group(self, entries, check_inputs):
        """Publish new resources only; link the editable project last as the commit marker."""
        staged=[]; placed=[]
        try:
            for src,fd,dest,cap in entries:
                pending='.cutstudio-psd-'+uuid4().hex+'.pending'
                f=os.open(pending,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
                staged.append((fd,pending,dest))
                with os.fdopen(f,'wb') as out,src.open('rb') as file:
                    _copy_bytes(file,out,src.stat().st_size,cap)
                    out.flush()
                    os.fsync(out.fileno())
            check_inputs()
            for fd,pending,dest in staged:
                if fd==self._fd:check_inputs()
                os.link(pending,dest,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
                placed.append((fd,pending,dest))
            self._used=True
        except FileExistsError:raise ReadFault('PSD_RASTER_LAYERS_OUTPUT_CONFLICT') from None
        finally:
            if not self._used:
                for fd,pending,dest in reversed(placed):
                    try:
                        a=os.stat(pending,dir_fd=fd,follow_symlinks=False)
                        b=os.stat(dest,dir_fd=fd,follow_symlinks=False)
                        if (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino):os.unlink(dest,dir_fd=fd)
                    except FileNotFoundError:pass
            for fd,pending,_ in staged:
                try:os.unlink(pending,dir_fd=fd)
                except OSError:pass
