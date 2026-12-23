"""Exact approved visible PSD title copy into a private new native project."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from uuid import uuid4

import psd_visible_title_copy as native
from psd_layers import image
from mcp_approved_psd_raster_layers import ApprovedPsdRasterLayersStore
from mcp_approved_video_import import MAX_METADATA,_fingerprint
from mcp_read_store import READ_FLAGS,SUFFIX,ReadFault,_snapshot
from mcp_range_plan_store import _ordinary,_signature

MAX_PNG=4*1024**2


class ApprovedPSDVisibleTitleCopyStore(ApprovedPsdRasterLayersStore):
    prefix='PSD_VISIBLE_TITLE_COPY'

    def apply(self,approval_id):
        token,digest=self._approval
        if approval_id!=token:raise ReadFault(self.prefix+'_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            try:
                fd=self._media_import_fd;name=token+'.psd'
                before=os.stat(name,dir_fd=fd,follow_symlinks=False)
                stamp=_signature(before)
                if (not _ordinary(before) or before.st_uid!=os.geteuid() or
                        stat.S_IMODE(before.st_mode)&0o077 or not 0<before.st_size<=native.LIMIT):
                    raise ReadFault(self.prefix+'_SOURCE_UNAVAILABLE')
                def unchanged():
                    self._privacy()
                    if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=stamp:
                        raise ReadFault(self.prefix+'_SOURCE_CHANGED')
                with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as stream:
                    if _signature(os.fstat(stream.fileno()))!=stamp:raise ReadFault(self.prefix+'_SOURCE_CHANGED')
                    raw=stream.read(before.st_size+1)
                    if len(raw)!=before.st_size or _signature(os.fstat(stream.fileno()))!=stamp:
                        raise ReadFault(self.prefix+'_SOURCE_CHANGED')
                unchanged()
                if hashlib.sha256(raw).hexdigest()!=digest:raise ReadFault(self.prefix+'_DIGEST_MISMATCH')
                # Same native typed literal + independently verified visible glyph pixels.
                title,planes=native.read(raw,native.DIMS)
                w,h=native.DIMS
                from server import store_media,validate
                with tempfile.TemporaryDirectory(prefix='cut-mcp-psd-title-') as d:
                    folder=Path(d)
                    visible=folder/'visible.png'
                    image(visible,w,h,{'bounds':(0,0,w,h),'opacity':255},planes)
                    aid,tid,cid,ttid,tcid,pid=(uuid4().hex for _ in range(6))
                    png=folder/(aid+'.png');meta=folder/(aid+'.json')
                    asset=store_media(visible,aid,'Visible source raster.png',media_dir=folder,source_ext='.png',
                                      preview_timeout=8,private_png_import=True)
                    row=json.loads(meta.read_text())
                    if (row.get('id')!=aid or row.get('filename')!=png.name or row.get('type')!='image'
                        or (row.get('width'),row.get('height'))!=(w,h) or row.get('hasAudio') is not False
                        or row.get('url')!='/media/'+aid or {'previewFilename','previewUrl'}&row.keys()
                        or _fingerprint(png)!=_fingerprint(visible)):
                        raise ReadFault(self.prefix+'_PNG_UNVERIFIED')
                    from title_typography import available_fonts
                    fonts=available_fonts()
                    if not fonts:raise ReadFault(self.prefix+'_NATIVE_FONT_UNAVAILABLE')
                    clip=dict(id=cid,trackId=tid,kind='image',assetId=aid,start=0,sourceIn=0,duration=4,opacity=1)
                    copy=dict(id=tcid,trackId=ttid,kind='text',start=0,duration=4,text=title,fontSize=94,color='#ffffff',
                              fontFamily=fonts[0],opacity=1,x=.5,y=.5)
                    project=validate(dict(id=pid,version=1,name='PSD visible title copy',width=w,height=h,fps=30,
                        assets=[dict(id=aid)],tracks=[dict(id=tid,name='Visible source raster',type='visual',muted=False),
                            dict(id=ttid,name='Editable title copy (hidden)',type='visual',muted=True)],
                        clips=[clip,copy]),isolated_assets={aid:(asset,png)})
                    if (len(project['tracks'])!=2 or len(project['clips'])!=2 or
                        [t['id'] for t in project['tracks']]!=[tid,ttid] or
                        [t['muted'] for t in project['tracks']]!=[False,True] or
                        any(project['clips'][0].get(k)!=v for k,v in clip.items()) or
                        any(project['clips'][1].get(k)!=v for k,v in copy.items())):
                        raise ReadFault(self.prefix+'_NATIVE_MISMATCH')
                    data=json.dumps(project,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
                    summary,_,_=_snapshot(data,pid)
                    pfile=folder/(pid+SUFFIX);pfile.write_bytes(data)
                    self._publish_group([(png,self._media_fd,png.name,MAX_PNG),(meta,self._media_fd,meta.name,MAX_METADATA),
                                        (pfile,self._fd,pfile.name,64*1024)],unchanged)
            except ReadFault:raise
            except (OSError,ValueError,TypeError,KeyError,ArithmeticError,subprocess.SubprocessError):
                raise ReadFault(self.prefix+'_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {'ok':True,'kind':'approved_psd_visible_title_copy','projectId':pid,'revision':summary['revision'],
                    'layerCount':2,'sourceWidth':w,'sourceHeight':h,'titleInitiallyMuted':True,'originalTypographyRetained':False}
