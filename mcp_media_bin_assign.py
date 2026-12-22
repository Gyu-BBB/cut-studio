"""Move one approved asset ID into one saved native folder in a private copy."""
from uuid import uuid4

from edit_split_copy import _reserved_ids
from media_bin import MAX_MEDIA, normalize
from mcp_read_store import REVISION, ReadFault, _id, snapshot_revision
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result


def _validate(project_id, asset_id, folder_id, expected_revision):
    _id(project_id); _id(asset_id); _id(folder_id)
    if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


class ApprovedMediaBinAssignStore(PrivateApprovedCopyPublisher):
    def __init__(self,data_root,approval):
        _validate(*approval)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_media_bin_assign_copy(self,project_id,asset_id,folder_id,expected_revision):
        args=(project_id,asset_id,folder_id,expected_revision)
        _validate(*args)
        if args!=self._approval:raise ReadFault('MEDIA_BIN_ASSIGN_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            assets=project.get('assets')
            if type(assets) is not list or not 1<=len(assets)<=MAX_MEDIA:
                raise ReadFault('MEDIA_BIN_INVALID_ASSETS')
            ids=[]
            for row in assets:
                if type(row) is not dict:raise ReadFault('MEDIA_BIN_INVALID_ASSETS')
                ids.append(_id(row.get('id')))
            if len(ids)!=len(set(ids)):raise ReadFault('MEDIA_BIN_INVALID_ASSETS')
            if asset_id not in ids:raise ReadFault('MEDIA_BIN_ASSET_UNAVAILABLE')
            raw=project.get('mediaBin')
            native=normalize(raw,ids)
            if not native or native!=raw:
                raise ReadFault('MEDIA_BIN_STATE_NOT_CANONICAL')
            folders={item['id'] for item in native['folders']}
            if folder_id not in folders:raise ReadFault('MEDIA_BIN_FOLDER_UNAVAILABLE')
            if native['assignments'].get(asset_id)==folder_id:
                raise ReadFault('MEDIA_BIN_ASSIGN_NO_CHANGE')
            new_id=uuid4().hex
            if new_id in (_reserved_ids(project)|folders):
                raise ReadFault('COPY_NAME_CONFLICT')
            project['id']=new_id
            native['assignments'][asset_id]=folder_id
            project['mediaBin']=native
            result,payload=_validated_result({'ok':True,'projectId':new_id,
                'revision':snapshot_revision(project),'project':project})
            self._publish(payload,new_id,project_id,expected_revision)
            return {'ok':True,'kind':'media_bin_assign_copy','projectId':result['projectId'],
                    'revision':result['revision'],'sourceProjectId':project_id,
                    'sourceRevision':expected_revision,'assetId':asset_id,'folderId':folder_id}
