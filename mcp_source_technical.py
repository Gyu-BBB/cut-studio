"""An exact saved registered video report; only project and sidecar bytes are read."""
import os
import stat

from mcp_approved_render import _private
from mcp_read_store import REVISION,SUFFIX,ProjectStore,ReadFault,_id
from mcp_range_plan_store import _ordinary,_signature,_source_metadata,_technical_fields
import source_technical


class ApprovedSourceTechnicalStore(ProjectStore):
    def __init__(self,root,approval):
        pid,aid,revision=approval
        _id(pid);_id(aid)
        if not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_SOURCE_TECHNICAL_APPROVAL')
        super().__init__(root,pin_media=True)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self._approval=approval

    def _privacy(self):
        if not _private(self._fd) or not _private(self._media_fd):
            raise ReadFault('SOURCE_TECHNICAL_ROOT_NOT_PRIVATE')

    def inspect_approved_source_technical(self,project_id,asset_id,expected_revision):
        if (project_id,asset_id,expected_revision)!=self._approval:
            raise ReadFault('SOURCE_TECHNICAL_NOT_APPROVED')
        with self._lock:
            self._privacy()
            try:
                original=os.stat(project_id+SUFFIX,dir_fd=self._fd,follow_symlinks=False)
                if not _owned(original):raise ReadFault('SOURCE_TECHNICAL_UNAVAILABLE')
                summary,_,_,project=self._read(project_id,include_project=True)
                if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
                assets=project.get('assets')
                if type(assets) is not list or len(assets)>500:
                    raise ReadFault('SOURCE_TECHNICAL_UNAVAILABLE')
                rows=[row for row in assets if isinstance(row,dict) and row.get('id')==asset_id]
                if len(rows)!=1 or rows[0].get('type')!='video':
                    raise ReadFault('SOURCE_TECHNICAL_UNAVAILABLE')
                saved=rows[0]
                basename=asset_id+'.json'
                side_before=os.stat(basename,dir_fd=self._media_fd,follow_symlinks=False)
                if not _owned(side_before):raise ReadFault('SOURCE_TECHNICAL_UNAVAILABLE')
                record=_source_metadata(self._media_fd,asset_id)
                if _technical_fields(record)!=_technical_fields(saved):
                    raise ReadFault('SOURCE_TECHNICAL_METADATA_MISMATCH')
                if any(obj.get(key) for obj in (saved,record) for key in ('colorConversion','nativeHdr10')):
                    raise ReadFault('SOURCE_TECHNICAL_UNAVAILABLE')
                raw=record.get('sourceTechnical')
                if raw!=saved.get('sourceTechnical'):raise ReadFault('SOURCE_TECHNICAL_METADATA_MISMATCH')
                technical=source_technical.validated(raw)
                if raw is not None and (technical is None or bool(technical['audioTrackCount'])!=saved['hasAudio']):
                    raise ReadFault('SOURCE_TECHNICAL_INVALID_METADATA')
                for fd,name,info in ((self._fd,project_id+SUFFIX,original),(self._media_fd,basename,side_before)):
                    if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(info):
                        raise ReadFault('SOURCE_TECHNICAL_METADATA_CHANGED')
            except OSError:
                raise ReadFault('SOURCE_TECHNICAL_UNAVAILABLE') from None
            return {'projectId':project_id,'assetId':asset_id,'revision':expected_revision,
                    'width':saved['width'],'height':saved['height'],'hasAudio':saved['hasAudio'],
                    'basis':'registration_metadata_only',
                    'technical':technical}


def _owned(info):
    return _ordinary(info) and info.st_uid==os.geteuid() and not info.st_mode&(stat.S_IWGRP|stat.S_IWOTH)
