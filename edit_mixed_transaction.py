"""Apply only trusted in-process preflight results from independent edit families."""
from hashlib import sha256

from edit_preflight import _canonical
from edit_split_copy import _MAX_COPY_JSON,apply_reduce_plans


def apply_mixed_plans(project,preview,*,new_project_id):
    cut=apply_reduce_plans(project,preview['cutPlan'],new_project_id=new_project_id)
    if not cut['ok']:return cut
    data=cut['project']
    clips={c['id']:c for c in data['clips']}
    for change in preview['propertyPlan']['changes']:
        # Overlapping targets were ruled out before preflight. Defensively
        # refuse a violated invariant rather than create a partial result.
        clip=clips.get(change['clipId'])
        if clip is None:return {'ok':False,'error':{'code':'MIXED_TRANSACTION_TARGET_MISSING'}}
        clip.update(change['target'])
    raw=_canonical(data)
    if len(raw)>_MAX_COPY_JSON:return {'ok':False,'error':{'code':'COPY_TOO_LARGE'}}
    return preview|{'kind':'mixed_transaction_copy','sourceProjectId':preview['projectId'],
                    'sourceRevision':preview['revision'],'projectId':new_project_id,
                    'revision':'sha256:'+sha256(raw).hexdigest(),'project':data}
