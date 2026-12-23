"""QA-05: compare explicit operator migration requirements for native NDF EDL.

The supported native EDL serializer derives omission warnings from the
approved saved metadata; nothing is exported, opened, or accepted here.
"""
import edl
import exchange_preflight
import project_migration
from rec709_export import CLIP_KEYS
from mcp_read_store import ReadFault,_id,_snapshot
from mcp_range_plan_store import _technical_fields
from mcp_staged_data_read import ApprovedStagedReadStore

TOP={'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange','edlExchange'}
LOSSES={'other-clips','video-effects','source-audio','audio-edits','markers','export-range'}


def _checklist(raw):
    p=project_migration.parse(raw)
    if (set(p)!={'version','format','expectedCuts','expectedSources','expectedEffectCuts','requiredLossesAbsent'}
        or type(p['version']) is not int or p['version']!=1 or p['format']!='edl'
        or any(type(p[k]) is not int for k in ('expectedCuts','expectedSources','expectedEffectCuts'))
        or not 1<=p['expectedCuts']<=8 or not 1<=p['expectedSources']<=4
        or not 0<=p['expectedEffectCuts']<=p['expectedCuts']
        or type(p['requiredLossesAbsent']) is not list or len(p['requiredLossesAbsent'])>len(LOSSES)
        or any(type(k) is not str or k not in LOSSES for k in p['requiredLossesAbsent'])
        or len(set(p['requiredLossesAbsent']))!=len(p['requiredLossesAbsent'])):
        raise ReadFault('MIGRATION_ACCEPTANCE_CHECKLIST_UNSUPPORTED')
    return p


def _native(raw):
    p=project_migration.parse(raw);pid=_id(p.get('id'))
    _,_,canonical,doc=_snapshot(raw,pid,include_project=True)
    if (set(p)-TOP or p['fps'] not in edl.RATES or len(p['tracks'])!=1
        or p['tracks'][0]['type']!='visual' or p['tracks'][0].get('muted')
        or not 1<=len(p['clips'])<=8 or not isinstance(p.get('assets'),list) or not 1<=len(p['assets'])<=4
        or any(c['kind']!='video' or set(c)-CLIP_KEYS for c in p['clips'])
        or p.get('edlExchange',{}).get('dfConform')):
        raise ReadFault('MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED')
    assets={}
    for asset in p['assets']:
        aid=_id(asset.get('id'))
        if (aid in assets or not isinstance(asset.get('name'),str) or asset['type']!='video'
            or any(asset.get(k) for k in ('nativeHdr10','colorConversion','previewUrl'))):
            raise ReadFault('MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED')
        _technical_fields(asset);assets[aid]=asset
    used={c.get('assetId') for c in p['clips']}
    if used!=assets.keys():raise ReadFault('MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED')
    clips=sorted(p['clips'],key=lambda c:c['start'])
    if any(a['start']+a['duration']>b['start']+1e-8 for a,b in zip(clips,clips[1:])):
        raise ReadFault('MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED')
    mapping={c['id']:c['assetId'] for c in p['clips']}
    timing=[(mapping[row['clipId']],row['startFrame'],row['durationFrames'],row['sourceInFrame'])
            for row in canonical]
    modified=sum(bool(edl.modifiers(c)) for c in clips)
    return doc,assets,timing,modified


def inspect(checklist_bytes,original_bytes,reopened_bytes):
    try:
        checklist=_checklist(checklist_bytes)
        original,original_assets,original_timing,original_effects=_native(original_bytes)
        reopened,reopened_assets,reopened_timing,reopened_effects=_native(reopened_bytes)
        if original['id']==reopened['id']:raise ReadFault('MIGRATION_ACCEPTANCE_INDEPENDENT_COPY_REQUIRED')
        # Native NDF EDL serializer uses saved metadata only here. It does not
        # inspect files via read_asset or return the in-memory serialized text.
        if original.get('edlExchange'):raise ReadFault('MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED')
        read=lambda aid:(original_assets[aid],None)
        report=exchange_preflight.check({'format':'edl','project':original},
                                         lambda _,p:edl.export_edl(p,read))
        losses=report.get('warnings',[])
        timing_equal=(original['fps']==reopened['fps'] and original_timing==reopened_timing)
        all_ids=original_assets.keys()==reopened_assets.keys()
        metadata_equal=(all_ids and all(_technical_fields(a)==_technical_fields(reopened_assets[k])
                                       for k,a in original_assets.items()))
        counts={'originalCuts':len(original_timing),'reopenedCuts':len(reopened_timing),
                'originalSources':len(original_assets),'reopenedSources':len(reopened_assets),
                'originalEffectCuts':original_effects,'reopenedEffectCuts':reopened_effects}
        missing=[]
        if report['status']=='blocked':missing.append('native_preflight')
        if len(original_timing)!=checklist['expectedCuts'] or len(reopened_timing)!=checklist['expectedCuts']:
            missing.append('cut_count')
        if len(original_assets)!=checklist['expectedSources'] or len(reopened_assets)!=checklist['expectedSources']:
            missing.append('source_count')
        if original_effects!=checklist['expectedEffectCuts'] or reopened_effects!=checklist['expectedEffectCuts']:
            missing.append('effect_cut_count')
        if not timing_equal:missing.append('cut_timing_source_binding')
        if not metadata_equal:missing.append('registered_source_metadata')
        if any(w['code'] in checklist['requiredLossesAbsent'] for w in losses):
            missing.append('required_loss_absence')
        return {'kind':'approved_native_migration_acceptance_preflight','format':'edl',
                'counts':counts,'nativePreflightStatus':report['status'],'unsupportedLosses':losses,
                'cutTimingAndSourceBindingMatch':timing_equal,'registeredSourceMetadataMatch':metadata_equal,
                'missingRequirements':missing,'decision':'requirements_missing' if missing else 'needs_user_approval',
                'userAcceptanceRecorded':False,'externalHostVerified':False,'mediaOpened':False,'exported':False}
    except ReadFault:raise
    except (ValueError,TypeError,KeyError,IndexError,OSError,OverflowError,RecursionError):
        raise ReadFault('MIGRATION_ACCEPTANCE_INVALID_OR_UNAVAILABLE') from None


class _Original(ApprovedStagedReadStore):
    prefix='MIGRATION_ACCEPTANCE_ORIGINAL';suffix='.original.cutstudio.json';max_bytes=64*1024


class _Reopened(ApprovedStagedReadStore):
    prefix='MIGRATION_ACCEPTANCE_REOPENED';suffix='.reopened.cutstudio.json';max_bytes=64*1024


class ApprovedMigrationAcceptanceStore(ApprovedStagedReadStore):
    prefix='MIGRATION_ACCEPTANCE';suffix='.checklist.json';max_bytes=4096

    def __init__(self,root,approval):
        token,checklist_sha,original_sha,reopened_sha=approval
        self._original=self._reopened=None
        if len({checklist_sha,original_sha,reopened_sha})!=3:
            raise ReadFault('INVALID_MIGRATION_ACCEPTANCE_APPROVAL')
        super().__init__(root,(token,checklist_sha))
        try:
            self._original=_Original(root,(token,original_sha))
            self._reopened=_Reopened(root,(token,reopened_sha))
        except ReadFault:
            self.close();raise

    def close(self):
        for store in (self._original,self._reopened):
            if store:store.close()
        super().close()

    def get_approved_migration_acceptance_preflight(self,approval_id):
        return inspect(self._approved_bytes(approval_id),self._original._approved_bytes(approval_id),
                       self._reopened._approved_bytes(approval_id))
