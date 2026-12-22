"""PST-01: reapply one exact native data-only visual preset to a private still copy."""
import json
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,clip_fields_copy
from mcp_native_visual_preset import checked
from mcp_read_store import ReadFault
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
from mcp_staged_data_read import ApprovedStagedReadStore
from visual_presets import RANGES,SCHEMA,apply_preset


def _unique(pairs):
    obj=dict(pairs)
    if len(obj)!=len(pairs):raise ValueError()
    return obj


def _preset_effect(raw):
    from server import normalize_effects
    try:
        if not raw or len(raw)>4096:raise ValueError()
        preset=json.loads(raw.decode('utf-8'),object_pairs_hook=_unique)
        if (type(preset) is not dict or set(preset) not in ({'schema','version','name','settings'},
                                                            {'schema','version','name','settings','release'})
            or preset['schema']!=SCHEMA or type(preset['version']) is not int or preset['version']!=1
            or type(preset['name']) is not str or not 1<=len(preset['name'])<=80
            or type(preset['settings']) is not dict):
            raise ValueError()
        effects=preset['settings'].get('effects')
        if type(effects) is not list or len(effects)!=1 or type(effects[0]) is not dict:raise ValueError()
        effect=effects[0]
        if (set(effect)!={'type','enabled','levels'} or effect['type']!='posterize' or effect['enabled'] is not True
            or type(effect['levels']) is not int or not 2<=effect['levels']<=32):
            raise ValueError()
        # Exact same validator and patch builder used by the native file picker.
        # LUT keys (even null), plugins and other resources never reach this call.
        patch=apply_preset(preset,None,normalize_effects)
        if (any(patch[k]!=default for k,(_,_,default) in RANGES.items()) or patch['motionKeys'] or patch['transformKeys']
            or patch['lutId'] is not None or patch['lutName'] is not None or patch['effects']!=effects):
            raise ValueError()
        return patch['effects']
    except (ValueError,TypeError,KeyError,RecursionError,OverflowError):
        raise ReadFault('VISUAL_PRESET_IMPORT_PLAIN_POSTERIZE_REQUIRED') from None


def _plan(store,request):
    summary,_,_,project=store._read(request['projectId'],include_project=True)
    if summary['revision']!=request['expectedRevision']:raise ReadFault('REVISION_MISMATCH')
    state,error=_checked_clip(project,request,set(request))
    if error:raise ReadFault(error['error']['code'])
    saved,revision,clip,track,clips,assets=state
    if (track.get('muted') or len(clips)!=1 or len(assets)!=1 or clip.get('frei0rStillInvert') or clip.get('frei0rVideoInvert')
        or clip.get('frameInterpolation') or clip.get('maskSourceSpan') or clip.get('lutName')
        or ordinary_visual_error(saved,clip,track,clips,assets,kinds=('image',))
        or any(clip.get(k,default)!=default for k,(_,_,default) in RANGES.items())):
        raise ReadFault('VISUAL_PRESET_IMPORT_PLAIN_STILL_REQUIRED')
    asset=assets[clip['assetId']]
    color=asset.get('sourceColor')
    if (asset.get('url')!='/media/'+asset['id'] or asset.get('hasAudio') is not False
        or any(asset.get(k) for k in ('nativeHdr10','colorConversion','previewUrl'))
        or type(color) is dict and color.get('color_transfer') in ('smpte2084','arib-std-b67')):
        raise ReadFault('VISUAL_PRESET_IMPORT_PLAIN_STILL_REQUIRED')
    return saved,{'ok':True,'kind':'visual_preset_import_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'effectCount':1,'formatVersion':1}


class ApprovedVisualPresetImportStore(ApprovedStagedReadStore,PrivateApprovedCopyPublisher):
    prefix='VISUAL_PRESET_IMPORT'
    suffix='.cutpreset.json'
    max_bytes=4096

    def __init__(self,root,approval):
        token,digest,project_id,clip_id,track_id,revision=approval
        checked(project_id,clip_id,track_id,revision)
        super().__init__(root,(token,digest))
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._scope=(token,project_id,clip_id,track_id,revision)
        self._used=False

    def _request(self,approval_id,project_id,clip_id,track_id,expected_revision):
        request=checked(project_id,clip_id,track_id,expected_revision)
        if (approval_id,project_id,clip_id,track_id,expected_revision)!=self._scope:
            raise ReadFault('VISUAL_PRESET_IMPORT_NOT_APPROVED')
        return request

    def preview(self,approval_id,project_id,clip_id,track_id,expected_revision):
        request=self._request(approval_id,project_id,clip_id,track_id,expected_revision)
        _preset_effect(self._approved_bytes(approval_id))
        with self._lock:
            return _plan(self,request)[1]

    def apply(self,approval_id,project_id,clip_id,track_id,expected_revision):
        request=self._request(approval_id,project_id,clip_id,track_id,expected_revision)
        effect=_preset_effect(self._approved_bytes(approval_id))
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            project,receipt=_plan(self,request)
            # Native save omits empty motion/transform/LUT columns; neutral
            # target already matches every other field in the native patch.
            result,payload=_validated_result(clip_fields_copy(project,receipt,uuid4().hex,{'effects':effect},'visual_preset_import_copy'))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {k:v for k,v in result.items() if k!='project'}
