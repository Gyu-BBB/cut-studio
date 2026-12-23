"""QA-01: count-only audit of exact staged native archive and two snapshots."""
import io
import zipfile

import project_migration
import project_package
from mcp_read_store import ReadFault, _id
from mcp_range_plan_store import _technical_fields
from mcp_staged_data_read import ApprovedStagedReadStore

EXTENSIONS={'.mp4','.png','.wav'}
TOP={'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange'}
COMPLEX={'maskSourceSpan','multicamGroup','linkedSource','stampDocument','regionDocument','audioFromVideo',
         'nestedTimeline','avPeerId','avOriginId','audioDetached','freei0rVideoInvert','frei0rVideoInvert','nativeTone'}
REG_FIELDS=('name','type','width','height','duration','hasAudio')


def _native_snapshot(raw):
    p=project_migration.parse(raw)
    if (p.keys()!=TOP or type(p.get('version')) is not int or p['version']!=1
        or not isinstance(p['tracks'],list) or not 1<=len(p['tracks'])<=4
        or not isinstance(p['clips'],list) or not 1<=len(p['clips'])<=8
        or not isinstance(p['assets'],list) or not 1<=len(p['assets'])<=4):
        raise ReadFault('PACKAGE_ROUNDTRIP_SCOPE')
    _id(p['id'])
    assets=p['assets'];ids=set()
    for asset in assets:
        if not isinstance(asset,dict):raise ReadFault('PACKAGE_ROUNDTRIP_SCOPE')
        aid=_id(asset.get('id'))
        if aid in ids or any(asset.get(k) for k in ('nativeHdr10','colorConversion')):raise ReadFault('PACKAGE_ROUNDTRIP_SCOPE')
        ids.add(aid);_technical_fields(asset)
    for clip in p['clips']:
        if (not isinstance(clip,dict) or clip.keys()&COMPLEX
            or clip.get('kind') not in ('video','image','audio','text')
            or (clip.get('kind')=='text' and 'assetId' in clip)
            or (clip.get('kind')!='text' and clip.get('assetId') not in ids)):
            raise ReadFault('PACKAGE_ROUNDTRIP_SCOPE')
    if any(not isinstance(t,dict) or t.get('type') not in ('visual','audio') or 'psdRaster' in t for t in p['tracks']):
        raise ReadFault('PACKAGE_ROUNDTRIP_SCOPE')
    return p


def audit(raw,original_bytes,reopened_bytes):
    try:
        original=_native_snapshot(original_bytes);reopened=_native_snapshot(reopened_bytes)
        # Shared native ZIP end record and manifest checker only. Media members
        # are not opened, decoded, CRC-checked or extracted by this tool.
        project_package.check_directory_record(len(raw),raw[-22:])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            doc=project_package._check(archive,EXTENSIONS)
        if doc['version']!=1:raise ReadFault('PACKAGE_ROUNDTRIP_SCOPE')
        packed=doc['project']
        manifest_ids=[a['id'] for a in doc['media']]
        original_ids=[a['id'] for a in original['assets']]
        reopened_ids=[a['id'] for a in reopened['assets']]
        manifest_match=(packed=={**original,'assets':[{'id':i} for i in original_ids]}
                        and manifest_ids==original_ids
                        and all(row['name']==asset['name'] for row,asset in zip(doc['media'],original['assets'])))
        # Exact same dependency policy used in native importer. No LUT file,
        # plugin, source or arbitrary font file access.
        import title_typography
        from native_project_effects import SUPPORTED_EFFECTS
        try:
            project_package.dependencies(packed,title_typography.DEFAULT_FONT,title_typography.available_fonts(),SUPPORTED_EFFECTS)
            supported=True
        except ValueError:supported=False
        new_ids=(original['id']!=reopened['id'] and len(original_ids)==len(reopened_ids)
                 and not set(original_ids)&set(reopened_ids))
        metadata_match=(len(original_ids)==len(reopened_ids) and all(
            all(a.get(k)==b.get(k) for k in REG_FIELDS) for a,b in zip(original['assets'],reopened['assets'])))
        copy_match=False
        if new_ids:
            mapping=dict(zip(original_ids,reopened_ids))
            expected={**original,'id':reopened['id'],'assets':reopened['assets'],
                      'clips':[({**c,'assetId':mapping[c['assetId']]} if 'assetId' in c else c) for c in original['clips']]}
            copy_match=expected==reopened
        return {'kind':'approved_native_package_roundtrip_audit','packageVersion':1,
                'sourceCount':len(manifest_ids),'trackCount':len(original['tracks']),'clipCount':len(original['clips']),
                'manifestMatchesOriginal':manifest_match,'dependencyCheckPassed':supported,
                'replacementIdsDistinct':new_ids,'registeredMetadataMatches':metadata_match,'authoredCopyMatches':copy_match,
                'allStructuralChecksPassed':all((manifest_match,supported,new_ids,metadata_match,copy_match)),
                'archiveMediaExtracted':False,'archiveMediaCrcChecked':False,'decodedOutputVerified':False}
    except ReadFault:raise
    except (ValueError,TypeError,KeyError,OSError,zipfile.BadZipFile,RuntimeError,RecursionError):
        raise ReadFault('PACKAGE_ROUNDTRIP_INVALID_OR_UNAVAILABLE') from None


class _Original(ApprovedStagedReadStore):
    prefix='PACKAGE_AUDIT_ORIGINAL';suffix='.original.cutstudio.json';max_bytes=64*1024


class _Reopened(ApprovedStagedReadStore):
    prefix='PACKAGE_AUDIT_REOPENED';suffix='.reopened.cutstudio.json';max_bytes=64*1024


class ApprovedPackageRoundtripAuditStore(ApprovedStagedReadStore):
    prefix='PACKAGE_AUDIT';suffix='.zip';max_bytes=4*1024**2

    def __init__(self,root,approval):
        token,archive_sha,original_sha,reopened_sha=approval
        self._original=self._reopened=None
        if len({archive_sha,original_sha,reopened_sha})!=3:raise ReadFault('INVALID_PACKAGE_AUDIT_APPROVAL')
        super().__init__(root,(token,archive_sha))
        try:
            self._original=_Original(root,(token,original_sha))
            self._reopened=_Reopened(root,(token,reopened_sha))
        except ReadFault:
            self.close()
            raise

    def close(self):
        for store in (self._original,self._reopened):
            if store:store.close()
        super().close()

    def get_approved_package_roundtrip_audit(self,approval_id):
        return audit(self._approved_bytes(approval_id),self._original._approved_bytes(approval_id),
                     self._reopened._approved_bytes(approval_id))
