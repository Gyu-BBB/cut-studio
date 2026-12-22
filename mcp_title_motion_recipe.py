"""GFX-19 exact built-in motion recipe replacements in private project copies."""
from functools import cache
import json
from pathlib import Path
import subprocess
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from edit_preflight import _FPS,_frame,_MAX_SECONDS
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
from motion import normalize_motion
from title_typography import resolve_font
from transform_keys import normalize_transform_keys

RECIPES=('title','lower','intro')
_FIELDS={'projectId','clipId','trackId','recipe','durationFrames','expectedRevision'}


@cache
def _native_recipes():
    file=Path(__file__).resolve().parent/'static'/'title-motion-recipes.js'
    try:
        raw=subprocess.run(['/opt/homebrew/bin/node',str(file)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            timeout=5,check=True,env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'}).stdout
        if not 0<len(raw)<=4096:raise ValueError
        result=json.loads(raw)
        if set(result)!=set(RECIPES):raise ValueError
        for p in result.values():
            p['motionKeys']=normalize_motion(p['motionKeys'])
            p['transformKeys']=normalize_transform_keys(p['transformKeys'])
        return result
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
        raise ReadFault('NATIVE_TITLE_MOTION_RECIPES_UNAVAILABLE') from None


def valid(recipe,duration):
    return type(recipe) is str and recipe in RECIPES and type(duration) is int and 1<=duration<=600


def _preview(project,request):
    if type(request) is not dict or not valid(request.get('recipe'),request.get('durationFrames')):
        return None,_error('BAD_TITLE_MOTION_REQUEST'),None
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_TITLE_MOTION_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error,None
    saved,revision,clip,track,clips,assets=state
    fps=saved.get('fps')
    if type(fps) is not int or fps not in _FPS:
        return None,_error('BAD_SNAPSHOT'),None
    count=request['durationFrames']
    start=_frame(clip.get('start'),fps)
    old=_frame(clip.get('duration'),fps)
    if start is None or old is None or not 6*fps<=count*10<=100*fps or start+count>_MAX_SECONDS*fps:
        return None,_error('TITLE_MOTION_DURATION_UNSUPPORTED'),None
    recipes=_native_recipes()
    current=next((name for name,patch in recipes.items() if all(clip.get(k)==v for k,v in patch.items())),None)
    if current is None:
        return None,_error('TITLE_MOTION_NOT_BUILTIN'),None
    if track.get('muted') or not resolve_font(clip.get('fontFamily')) or clip.get('opacity',1)!=1 or clip.get('scale',1)!=1 or clip.get('rotation',0):
        return None,_error('TITLE_MOTION_COMPOSITE_UNSUPPORTED'),None
    projected={k:v for k,v in clip.items() if k not in ('motionKeys','transformKeys')}
    for length in (old,count):
        projected['duration']=length/fps
        if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets,kinds=('text',)):
            if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':error=_error('TITLE_MOTION_COMPOSITE_UNSUPPORTED')
            return None,error,None
    target=request['recipe']
    if current==target and old==count:
        return None,_error('TITLE_MOTION_NO_CHANGE'),None
    return saved,{'ok':True,'kind':'title_motion_recipe_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'beforeRecipe':current,'targetRecipe':target,
                  'beforeDurationFrames':old,'targetDurationFrames':count},recipes[target]|{'duration':count/fps}


def recipe_copy(project,request,*,new_project_id):
    saved,result,patch=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,patch,'title_motion_recipe_copy')


def checked_request(project_id,clip_id,track_id,recipe,duration_frames,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(recipe,duration_frames):raise ReadFault('BAD_TITLE_MOTION_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'recipe':recipe,
            'durationFrames':duration_frames,'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,recipe,duration_frames,expected_revision):
    request=checked_request(project_id,clip_id,track_id,recipe,duration_frames,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    _,result,_=_preview(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedTitleMotionRecipeCopyStore(PrivateApprovedCopyPublisher):
    """One exact approved existing built-in title recipe and frame duration, new private project."""
    def __init__(self,data_root,approval):
        checked_request(*approval)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,recipe,duration_frames,expected_revision):
        request=checked_request(project_id,clip_id,track_id,recipe,duration_frames,expected_revision)
        if (project_id,clip_id,track_id,recipe,duration_frames,expected_revision)!=self._approval:
            raise ReadFault('TITLE_MOTION_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(recipe_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
