"""Plan or apply only independent native field changes against one saved revision."""
from hashlib import sha256
import json

from audio_fade_edit import audio_fades_copy
from clip_opacity_edit import clip_opacity_copy
from clip_position_edit import clip_position_copy
from clip_rotation_edit import clip_rotation_copy
from clip_scale_edit import clip_scale_copy
from clip_volume_edit import clip_volume_copy
from edit_preflight import _canonical, _id
from edit_split_copy import _MAX_COPY_JSON, _reserved_ids
from title_alignment_edit import title_alignment_copy, valid as is_title_alignment
from title_color_edit import is_title_color, title_color_copy

MAX_PROPERTY_STEPS=8
# Native field ownership is explicit. Single-action copy builders provide the
# validation and exact native values, so a batch cannot drift from individual edits.
ACTIONS={
    'position':(clip_position_copy,{'x_percent':'xPercent','y_percent':'yPercent'},('x','y')),
    'scale':(clip_scale_copy,{'scale_percent':'scalePercent'},('scale',)),
    'rotation':(clip_rotation_copy,{'rotation_degrees':'rotationDegrees'},('rotation',)),
    'opacity':(clip_opacity_copy,{'opacity_percent':'opacityPercent'},('opacity',)),
    'volume':(clip_volume_copy,{'volume_percent':'volumePercent'},('volume',)),
    'audio_fades':(audio_fades_copy,{'fade_in_frames':'fadeInFrames','fade_out_frames':'fadeOutFrames'},
                   ('audioFadeIn','audioFadeOut')),
    'title_alignment':(title_alignment_copy,{'text_align':'textAlign'},('textAlign',)),
    'title_color':(title_color_copy,{'color_hex':'colorHex'},('color',)),
}
_VALUE_CHECKS={'title_alignment':is_title_alignment,'title_color':is_title_color}


def _failure(code,index=None):
    clean=f'PROPERTY_BATCH_ITEM_REJECTED:{index}:{code}' if index is not None else code
    return {'ok':False,'error':{'code':clean}}


def valid_shape(edits):
    if type(edits) is not list or not 1<=len(edits)<=MAX_PROPERTY_STEPS:return False
    for edit in edits:
        if type(edit) is not dict or type(edit.get('op')) is not str or edit['op'] not in ACTIONS:
            return False
        keys=ACTIONS[edit['op']][1]
        check=_VALUE_CHECKS.get(edit['op'],lambda value:type(value) is int)
        if (set(edit)!={'op','clip_id','track_id',*keys}
            or not _id(edit['clip_id']) or not _id(edit['track_id'])
            or any(not check(edit[key]) for key in keys)):
            return False
    return True


def property_batch(project,project_id,edits,revision,*,new_project_id=None):
    if not valid_shape(edits):return _failure('INVALID_PROPERTY_BATCH_ARGUMENTS')
    try:
        copied=json.loads(_canonical(project))
        # The read store verifies the exact canonical snapshot; leave the same
        # checks here before any independent copy builder sees the object.
        if type(copied) is not dict or copied.get('id')!=project_id or 'clips' not in copied:
            return _failure('BAD_SNAPSHOT')
        if 'sha256:'+sha256(_canonical(copied)).hexdigest()!=revision:
            return _failure('REVISION_MISMATCH')
        clips=copied['clips']
        if type(clips) is not list or any(type(c) is not dict or not _id(c.get('id')) for c in clips):
            return _failure('BAD_SNAPSHOT')
        originals={c['id']:c for c in clips}
        if len(originals)!=len(clips):return _failure('BAD_SNAPSHOT')
        reserved=_reserved_ids(copied)
    except (ValueError,TypeError,RecursionError,OverflowError):
        return _failure('BAD_SNAPSHOT')
    if new_project_id is not None and (not _id(new_project_id) or new_project_id in reserved):
        return _failure('ID_COLLISION')
    # Preview needs a temporary in-memory ID for the existing pure copy builders.
    # The placeholder never leaves the process, and the real ID is checked above.
    sample_id=new_project_id or next(candidate for n in range(len(reserved)+1)
                                    if (candidate:=f'{n:032x}') not in reserved)
    touched=set();changes=[];patches={}
    for index,edit in enumerate(edits,1):
        op,cid,tid=edit['op'],edit['clip_id'],edit['track_id']
        builder,keys,fields=ACTIONS[op]
        claims={(cid,k) for k in fields}
        if touched&claims:return _failure('DUPLICATE_FIELD',index)
        touched.update(claims)
        request={'projectId':project_id,'clipId':cid,'trackId':tid,'expectedRevision':revision,
                 **{native:edit[key] for key,native in keys.items()}}
        candidate=builder(copied,request,new_project_id=sample_id)
        if not candidate['ok']:return _failure(candidate['error']['code'],index)
        changed=next(c for c in candidate['project']['clips'] if c['id']==cid)
        patch={field:changed[field] for field in fields}
        after=patches.setdefault(cid,{})
        after.update(patch)
        changes.append({'op':op,'clipId':cid,'trackId':tid,
                        'previous':{k:originals[cid].get(k) for k in fields},'target':patch})
    result={'ok':True,'kind':'property_batch_preview','projectId':project_id,'revision':revision,
            'changes':changes,'affectedClipCount':len(patches),'sourceUnchanged':True}
    if new_project_id is None:return result
    for cid,fields in patches.items():
        originals[cid].update(fields)
    copied['id']=new_project_id
    data=_canonical(copied)
    if len(data)>_MAX_COPY_JSON:return _failure('COPY_TOO_LARGE')
    return result|{'kind':'property_batch_copy','sourceProjectId':project_id,'sourceRevision':revision,
                   'projectId':new_project_id,'revision':'sha256:'+sha256(data).hexdigest(),'project':copied}
