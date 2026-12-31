"""QA-05: compare explicit requirements for native NDF EDL or FCPXML.

The supported native serializers derive omission warnings from approved saved
metadata; FCPXML additionally projects an in-memory native parser roundtrip for
silent same-rate sources. Nothing is published, opened, or accepted here.
"""
from pathlib import Path
import json
import math

import edl
import fcpxml_export
import fcpxml_import
import exchange_preflight
import project_migration
import source_technical
from rec709_export import CLIP_KEYS,NEUTRAL
from mcp_read_store import ReadFault,_id,_snapshot
from mcp_range_plan_store import _technical_fields
from mcp_shot_assembly import _eligible
from mcp_staged_data_read import ApprovedStagedReadStore

TOP={'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange','edlExchange'}
LOSSES={'other-clips','video-effects','source-audio','audio-edits','markers','export-range'}


def _checklist(raw):
    p=project_migration.parse(raw)
    if (set(p)!={'version','format','expectedCuts','expectedSources','expectedEffectCuts','requiredLossesAbsent'}
        or type(p['version']) is not int or p['version']!=1 or p['format'] not in ('edl','fcpxml')
        or any(type(p[k]) is not int for k in ('expectedCuts','expectedSources','expectedEffectCuts'))
        or not 1<=p['expectedCuts']<=8 or not 1<=p['expectedSources']<=4
        or not 0<=p['expectedEffectCuts']<=p['expectedCuts']
        or type(p['requiredLossesAbsent']) is not list or len(p['requiredLossesAbsent'])>len(LOSSES)
        or any(type(k) is not str or k not in LOSSES for k in p['requiredLossesAbsent'])
        or len(set(p['requiredLossesAbsent']))!=len(p['requiredLossesAbsent'])):
        raise ReadFault('MIGRATION_ACCEPTANCE_CHECKLIST_UNSUPPORTED')
    return p


def _native(raw,form):
    p=project_migration.parse(raw);pid=_id(p.get('id'))
    _,_,canonical,doc=_snapshot(raw,pid,include_project=True)
    if (set(p)-TOP or p['fps'] not in (edl.RATES if form=='edl' else fcpxml_export.RATES) or len(p['tracks'])!=1
        or p['tracks'][0]['type']!='visual' or p['tracks'][0].get('muted')
        or not 1<=len(p['clips'])<=8 or not isinstance(p.get('assets'),list) or not 1<=len(p['assets'])<=4
        or any(c['kind']!='video' or set(c)-CLIP_KEYS for c in p['clips'])
        or p.get('edlExchange',{}).get('dfConform')):
        raise ReadFault('MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED')
    if form=='fcpxml':
        track=p['tracks'][0]
        if ((p['width'],p['height']) not in fcpxml_export.PROFILES or p.get('edlExchange')
            or set(track)-{'id','name','type','muted','locked','syncRipple','editOff','insertTarget'}
            or type(p.get('markers',[])) is not list or len(p.get('markers',[]))>100
            or type(p.get('exportRange',{})) is not dict
            or any(type(track[k]) is not bool for k in ('muted','locked','syncRipple') if k in track)):
            raise ReadFault('MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED')
    assets={}
    for asset in p['assets']:
        aid=_id(asset.get('id'))
        if (aid in assets or not isinstance(asset.get('name'),str) or asset['type']!='video'
            or any(asset.get(k) for k in ('nativeHdr10','colorConversion','previewUrl'))):
            raise ReadFault('MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED')
        _technical_fields(asset)
        if form=='fcpxml':
            proof=_eligible(asset,p['fps'])
            metadata=asset.get('sourceMetadata',{})
            color=asset.get('sourceColor',{})
            technical=source_technical.validated(asset['sourceTechnical']) if 'sourceTechnical' in asset else None
            if (not proof or set(asset.get('reverseSource',{}))!={'fps','frames'} or not (
                2<=proof['width']<=32768 and 2<=proof['height']<=32768)
                or type(metadata) is not dict or metadata.get('timecode','00:00:00:00') not in ('','00:00:00:00')
                or metadata.get('audio') or type(color) is not dict
                or color.get('color_transfer') in ('smpte2084','arib-std-b67') or color.get('color_primaries')=='bt2020'
                or asset.get('integerVfrSeek')
                or ('sourceTechnical' in asset and (not technical or technical['audioTrackCount']
                     or technical['videoCodec']!='h264' or technical['declaredRate']!=f"{p['fps']}/1"))):
                raise ReadFault('MIGRATION_ACCEPTANCE_FCPXML_SOURCE_CLOCK_UNSUPPORTED')
        assets[aid]=asset
    used={c.get('assetId') for c in p['clips']}
    if used!=assets.keys():raise ReadFault('MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED')
    clips=sorted(p['clips'],key=lambda c:c['start'])
    if any(a['start']+a['duration']>b['start']+1e-8 for a,b in zip(clips,clips[1:])):
        raise ReadFault('MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED')
    mapping={c['id']:c['assetId'] for c in p['clips']}
    timing=[(mapping[row['clipId']],row['startFrame'],row['durationFrames'],row['sourceInFrame'])
            for row in canonical]
    if form=='fcpxml':
        for c in clips:
            for k,default in NEUTRAL.items():
                if k not in c:continue
                value=c[k]
                if type(default) is bool:valid=type(value) is bool
                elif k=='maskShape':valid=type(value) is str and value in ('none','rectangle','ellipse')
                elif default is None and value is None:valid=True
                else:valid=type(value) in (int,float) and math.isfinite(value)
                if not valid:raise ReadFault('MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED')
        # No dormant mask state whose loss the native FCPXML exporter cannot
        # report; active mask geometry is already a video-effects omission.
        if any(c.get('maskShape','none')=='none' and any(c.get(k,NEUTRAL[k])!=NEUTRAL[k]
            for k in ('maskX','maskY','maskWidth','maskHeight','maskFeather','maskInvert')) for c in clips):
            raise ReadFault('MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED')
        if any(src+n>_eligible(assets[aid],p['fps'])['availableSourceFrames']
               for aid,_,n,src in timing):
            raise ReadFault('MIGRATION_ACCEPTANCE_FCPXML_SOURCE_RANGE_INVALID')
    modified=sum(bool((edl.modifiers if form=='edl' else fcpxml_export._effect)(c)) for c in clips)
    return doc,assets,timing,modified


def _fcpxml_preflight(original,assets,timing):
    """Native serializer/parser over saved clocks, anonymous local placeholders.

    Never probe, open, export to caller paths, or take caller XML as input.
    Import uses the exact same synthetic registration inventory.
    """
    paths={aid:Path('/__cut_studio_offline_relink__')/f'SOURCE_{i:03d}.mp4'
           for i,aid in enumerate(assets,1)}
    read=lambda aid:(assets[aid],paths[aid])
    def saved(aid):
        proof=_eligible(assets[aid],original['fps'])
        return proof['width'],proof['height'],proof['availableSourceFrames']
    captured={}
    def export(_,project):
        answer=fcpxml_export.export_fcpxml(project,read,None,offline_source=saved)
        captured.update(answer)
        return answer
    report=exchange_preflight.check({'format':'fcpxml','project':original},export)
    if report['status']=='blocked':return report
    try:
        parsed=fcpxml_import.import_fcpxml({'xml':captured['xml'],'assetIds':list(assets)},read,lambda p:p)
        reopened=parsed['project']
        _,_,rows,_=_snapshot(json.dumps(reopened).encode(),reopened['id'],include_project=True)
        mapping={c['id']:c['assetId'] for c in reopened['clips']}
        restored=[(mapping[row['clipId']],row['startFrame'],row['durationFrames'],row['sourceInFrame']) for row in rows]
        if (restored!=timing or any(reopened[k]!=original[k] for k in ('width','height','fps'))
            or parsed['audioCuts'] or parsed['cuts']!=len(timing)
            or any(parsed['warnings'].get(k) for k in ('mutedAudio','omittedRoles','omittedMetadata'))):
            return {'status':'blocked','warnings':report.get('warnings',[])}
    except (ValueError,TypeError,KeyError,IndexError,OverflowError,ReadFault):
        return {'status':'blocked','warnings':report.get('warnings',[])}
    return report


def inspect(checklist_bytes,original_bytes,reopened_bytes):
    try:
        checklist=_checklist(checklist_bytes)
        form=checklist['format']
        original,original_assets,original_timing,original_effects=_native(original_bytes,form)
        reopened,reopened_assets,reopened_timing,reopened_effects=_native(reopened_bytes,form)
        if original['id']==reopened['id']:raise ReadFault('MIGRATION_ACCEPTANCE_INDEPENDENT_COPY_REQUIRED')
        # Native serializers use saved metadata only; no read_asset file
        # inspection or in-memory serialized text is returned.
        if original.get('edlExchange'):raise ReadFault('MIGRATION_ACCEPTANCE_SNAPSHOT_UNSUPPORTED')
        read=lambda aid:(original_assets[aid],None)
        report=(_fcpxml_preflight(original,original_assets,original_timing) if form=='fcpxml'
                else exchange_preflight.check({'format':'edl','project':original},lambda _,p:edl.export_edl(p,read)))
        losses=report.get('warnings',[])
        timing_equal=(original['fps']==reopened['fps'] and original_timing==reopened_timing)
        all_ids=original_assets.keys()==reopened_assets.keys()
        metadata_equal=(all_ids and all(_technical_fields(a)==_technical_fields(reopened_assets[k])
                                       for k,a in original_assets.items()))
        if form=='fcpxml':
            metadata_equal=(metadata_equal and all(a['reverseSource']==reopened_assets[k]['reverseSource']
                and all(a.get(field)==reopened_assets[k].get(field)
                        for field in ('sourceMetadata','sourceTechnical','sourceColor'))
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
        if form=='fcpxml':
            if any(original[k]!=reopened[k] for k in ('width','height','fps')):
                missing.append('sequence_profile')
            # The native importer mutes video clips (even silent sources). A
            # neutral 0 or 1 gain on a saved silent source is equivalent; no
            # other new adjustment or metadata can be treated as exact.
            if (reopened_effects or reopened.get('markers') or reopened.get('exportRange')
                or any(c.get('volume',1) not in (0,1) or c.get('audioFadeIn') or c.get('audioFadeOut')
                       for c in reopened['clips'])):
                missing.append('reopened_unexpected_changes')
        if (form=='fcpxml' and losses) or any(w['code'] in checklist['requiredLossesAbsent'] for w in losses):
            missing.append('required_loss_absence')
        return {'kind':'approved_native_migration_acceptance_preflight','format':form,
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
