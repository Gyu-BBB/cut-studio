"""FX-04 one bounded native data-only visual preset export to private storage."""
import json
import os
from pathlib import Path
import stat
import subprocess
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip
from mcp_read_store import ProjectStore,REVISION,ReadFault,_id

NAME='컷 스튜디오 효과 프리셋'
SUFFIX='.cutpreset.json'
ENCODER=Path(__file__).resolve().parent/'static'/'native-preset-codec.js'
_FIELDS={'projectId','clipId','trackId','expectedRevision'}
_PARAM={'sharpen':{'amount','radius','threshold'},'posterize':{'levels'},
        'photoGray':set(),'mirrorHorizontal':set(),'mirrorVertical':set()}


def checked(project_id,clip_id,track_id,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'expectedRevision':expected_revision}


def _plan(store,request):
    from server import normalize_effects
    from visual_presets import export_preset,validate_preset
    summary,_,_,project=store._read(request['projectId'],include_project=True)
    if summary['revision']!=request['expectedRevision']:raise ReadFault('REVISION_MISMATCH')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:raise ReadFault(error['error']['code'])
    saved,revision,clip,track,clips,assets=state
    projected={**clip,'effects':[]}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets):
        code=error['error']['code']
        raise ReadFault('VISUAL_PRESET_UNSUPPORTED_CLIP' if code=='OPACITY_COMPOSITE_UNSUPPORTED' else code)
    source=assets[clip['assetId']]
    color=source.get('sourceColor')
    if source.get('nativeHdr10') or (type(color) is dict and color.get('color_transfer') in ('smpte2084','arib-std-b67')):
        raise ReadFault('VISUAL_PRESET_UNSUPPORTED_CLIP')
    effects=clip.get('effects')
    if type(effects) is not list or not 1<=len(effects)<=4:
        raise ReadFault('VISUAL_PRESET_UNSUPPORTED_STACK')
    for row in effects:
        if type(row) is not dict or type(row.get('type')) is not str:
            raise ReadFault('VISUAL_PRESET_UNSUPPORTED_STACK')
        params=_PARAM.get(row['type'])
        if (params is None or set(row)!=params|{'type','enabled'} or type(row['enabled']) is not bool
            or any(type(row[k]) is not int for k in params)):
            raise ReadFault('VISUAL_PRESET_UNSUPPORTED_STACK')
    if not any(row['enabled'] for row in effects) or normalize_effects(effects)!=effects:
        raise ReadFault('VISUAL_PRESET_UNSUPPORTED_STACK')
    try:
        # No LUTs are admitted by ordinary_visual_error. Do not supply a filesystem root to the native serializer.
        preset=export_preset({'clip':clip,'name':NAME},None,normalize_effects)
        validate_preset(preset,normalize_effects)
    except (ValueError,TypeError,KeyError):
        raise ReadFault('VISUAL_PRESET_UNSUPPORTED_CLIP') from None
    return {'ok':True,'kind':'visual_preset_export_preview','projectId':saved['id'],'revision':revision,
            'clipId':clip['id'],'trackId':track['id'],'effectCount':len(effects),'formatVersion':1},preset


def preview_saved(store,project_id,clip_id,track_id,expected_revision):
    request=checked(project_id,clip_id,track_id,expected_revision)
    with store._lock:
        return _plan(store,request)[0]


def _serialize(preset):
    encoded=json.dumps(preset,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
    if len(encoded)>16*1024:raise ReadFault('VISUAL_PRESET_SIZE_LIMIT')
    try:
        raw=subprocess.run(['/opt/homebrew/bin/node',str(ENCODER)],input=encoded,stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL,check=True,timeout=5,
                           env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'}).stdout
    except (OSError,subprocess.SubprocessError):
        raise ReadFault('VISUAL_PRESET_SERIALIZER_UNAVAILABLE') from None
    if not 0<len(raw)<=32*1024 or not raw.endswith(b'\n'):
        raise ReadFault('VISUAL_PRESET_SIZE_LIMIT')
    return raw


class ApprovedNativeVisualPresetStore(ProjectStore):
    """One exact native stack export; source project and media are never changed."""
    def __init__(self,data_root,approval):
        checked(*approval)
        super().__init__(data_root,pin_render_output=True)
        try:self._private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval;self._used=False

    def _private(self):
        info=os.fstat(self._render_output_fd)
        if info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)!=0o700:
            raise ReadFault('VISUAL_PRESET_ROOT_NOT_PRIVATE')

    def apply(self,project_id,clip_id,track_id,expected_revision):
        request=checked(project_id,clip_id,track_id,expected_revision)
        if (project_id,clip_id,track_id,expected_revision)!=self._approval:
            raise ReadFault('VISUAL_PRESET_EXPORT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._private()
            plan,preset=_plan(self,request)
            data=_serialize(preset)
            ident=uuid4().hex
            temp='.'+uuid4().hex+'.pending'
            fd=self._render_output_fd;staged=False
            try:
                handle=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
                staged=True
                with os.fdopen(handle,'wb') as stream:
                    stream.write(data);stream.flush();os.fsync(stream.fileno())
                self._private()
                if self._read(project_id)[0]['revision']!=expected_revision:
                    raise ReadFault('REVISION_MISMATCH')
                os.link(temp,ident+SUFFIX,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
                self._used=True
            except FileExistsError:
                raise ReadFault('VISUAL_PRESET_OUTPUT_CONFLICT') from None
            except OSError:
                raise ReadFault('VISUAL_PRESET_WRITE_FAILED') from None
            finally:
                if staged:
                    try:os.unlink(temp,dir_fd=fd)
                    except OSError:pass
            return plan|{'kind':'visual_preset_export_receipt','exportId':ident}
