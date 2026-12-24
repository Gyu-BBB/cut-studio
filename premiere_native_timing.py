"""Bounded declared .prproj A/V cut timing projection, no source resolution.

The graph and exact raw timing fields are witnessed in a pinned CC0 project
and independently documented; no Premiere host or media offset is inferred.
"""
from fractions import Fraction
import re

from premiere_native_preflight import (_xml, _uid, _numeric, _single,
    _children, _reference, inspect, need)

TICKS_PER_SECOND = 254_016_000_000
MAX_TICKS = 10**18
MAX_SEQUENCES = 8
MAX_TRACKS = 64
MAX_ITEMS = 256
RATES = {Fraction(n,d) for n,d in ((24,1),(25,1),(30,1),(48,1),(50,1),(60,1),
                                  (24000,1001),(30000,1001),(60000,1001))}
AUDIO_RATES = {32000,44100,48000,88200,96000,192000}


def _integer(text, maximum=MAX_TICKS):
    need(isinstance(text,str) and re.fullmatch(r'(?:0|[1-9][0-9]{0,18})',text) is not None)
    val=int(text)
    need(val<=maximum)
    return val


def _leaf(parent, tag, optional=False):
    node=_single(parent,tag,optional=optional)
    if node is None:return None
    need(not node.attrib and not len(node) and isinstance(node.text,str))
    return node.text


def _ordered(nodes):
    # Scope: explicitly enumerated contiguous ordinals, not arbitrary document
    # order or assumptions that video is group index zero.
    indexed={}
    for node in nodes:
        idx=_integer(node.get('Index'),MAX_ITEMS)
        need(idx not in indexed)
        indexed[idx]=node
    need(set(indexed)==set(range(len(nodes))))
    return [indexed[i] for i in range(len(nodes))]


def _bool(parent, tag):
    val=_leaf(parent,tag,optional=True)
    need(val is None or val in ('true','false'))
    return val=='true'


def _frame(ticks, unit):
    return ticks//unit if ticks%unit==0 else None


def _timeline(item, version, prefix, byid, byuid, media_index):
    ct=_single(item,'ClipTrackItem')
    need(ct.get('Version')=='8')
    ti=_single(ct,'TrackItem')
    rev=ti.get('Version')
    need(rev==('4' if version==45 else '3'))
    # Modern absent zero start has a documented versioned meaning; older
    # missing values are refused. No timing assumptions for other revisions.
    start=_leaf(ti,'Start',optional=(version==45 and rev=='4'))
    start=0 if start is None else _integer(start)
    end=_integer(_leaf(ti,'End'))
    need(start<end)
    sub=_reference(_single(ct,'SubClip'),'ObjectRef',byid)
    need(sub.tag=='SubClip')
    bound=_reference(_single(sub,'Clip'),'ObjectRef',byid)
    need(bound.tag==prefix+'Clip')
    master=_reference(_single(sub,'MasterClip'),'ObjectURef',byuid)
    need(master.tag=='MasterClip')
    clip=_single(bound,'Clip')
    need(clip.get('Version')=='18')
    source_in=_integer(_leaf(clip,'InPoint'))
    source_out=_integer(_leaf(clip,'OutPoint'))
    # Only exact same declared duration with absent or explicit unit speed.
    # Do not model speed ramps, reverse, transitions, or effect semantics.
    need(source_in<source_out and source_out-source_in==end-start)
    need(_leaf(clip,'PlaybackSpeed',optional=True) in (None,'1','1.0'))
    for node in (ct, bound, master):
        need(not any(x.tag in ('TimeRemapping','Reverse','Speed','HeadTransition','TailTransition')
                     for x in node.iter()))
    src=_reference(_single(clip,'Source'),'ObjectRef',byid)
    need(src.tag==prefix+'MediaSource')
    media=_reference(_single(_single(src,'MediaSource'),'Media'),'ObjectURef',byuid)
    need(media.tag=='Media' and media in media_index)
    adjustment=_bool(bound,'AdjustmentLayer')
    need(adjustment==_bool(master,'IsAdjustmentLayer') and (prefix=='Video' or not adjustment))
    return start,end,source_in,source_out,('adjustment_layer_requires_recreation' if adjustment
        else 'unresolved_media_object'),None if adjustment else media_index[media]


def project_timing(raw):
    # First preserve all existing envelope and ordinary membership checks.
    basic=inspect(raw)
    root,_=_xml(raw)
    # Transitions can also be stored as standalone objects, so refuse them
    # even if a sampled clip does not carry a direct transition reference.
    need(not any(e.tag in ('VideoTransitionTrackItem','AudioTransitionTrackItem') for e in root))
    version=basic['projectRevision']
    seqs=root.findall('Sequence')
    need(1<=len(seqs)<=MAX_SEQUENCES and basic['videoTracks']+basic['audioTracks']<=MAX_TRACKS
         and basic['videoItems']+basic['audioItems']<=MAX_ITEMS)
    byid={_numeric(x.get('ObjectID')):x for x in root if 'ObjectID' in x.attrib}
    byuid={_uid(x.get('ObjectUID')):x for x in root if 'ObjectUID' in x.attrib}
    media_index={x:i+1 for i,x in enumerate(root.findall('Media'))}
    results=[]
    ordinary=adjustment=0
    for sidx,seq in enumerate(seqs,1):
        groups={}
        for pg in _ordered(_children(_single(seq,'TrackGroups'),'TrackGroup')):
            group=_reference(_single(pg,'Second'),'ObjectRef',byid)
            groups[group.tag]=_single(group,'TrackGroup')
        need('VideoTrackGroup' in groups)
        vt=_integer(_leaf(groups['VideoTrackGroup'],'FrameRate'))
        need(vt>0)
        rate=Fraction(TICKS_PER_SECOND,vt)
        need(rate in RATES)
        at=None
        if 'AudioTrackGroup' in groups:
            at=_integer(_leaf(groups['AudioTrackGroup'],'FrameRate'))
            need(at>0 and Fraction(TICKS_PER_SECOND,at) in AUDIO_RATES)
        tracks=[]
        for prefix in ('Video','Audio'):
            group=groups.get(prefix+'TrackGroup')
            if group is None:continue
            for tridx,entry in enumerate(_ordered(_children(_single(group,'Tracks',optional=True),'Track'))):
                track=_reference(entry,'ObjectURef',byuid)
                tc=_single(track,'ClipTrack')
                need(_integer(_leaf(_single(tc,'Track'),'Index'),MAX_TRACKS)==tridx)
                ci=_single(tc,'ClipItems',optional=True)
                refs=_ordered(_children(_single(ci,'TrackItems',optional=True),'TrackItem')) if ci is not None else []
                rows=[]
                previous_end=0
                for rowidx,ref in enumerate(refs):
                    item=_reference(ref,'ObjectRef',byid)
                    start,end,source_in,source_out,source_state,ordinal=_timeline(item,version,prefix,byid,byuid,media_index)
                    # Ordinary hard-cut timing only; separate tracks may overlap.
                    need(start>=previous_end)
                    previous_end=end
                    sf,ef=_frame(start,vt),_frame(end,vt)
                    if prefix=='Video':need(sf is not None and ef is not None)
                    if ordinal is None:adjustment+=1
                    else:ordinary+=1
                    rows.append(dict(itemOrdinal=rowidx+1,timelineStartTicks=str(start),timelineEndTicks=str(end),
                        timelineStartFrame=sf,timelineEndFrame=ef,declaredSourceInTicks=str(source_in),
                        declaredSourceOutTicks=str(source_out),sourceState=source_state,mediaObjectOrdinal=ordinal,
                        timelineOnSequenceAudioSampleGrid=(start%at==0 and end%at==0) if at else None))
                tracks.append(dict(trackKind=prefix.lower(),trackOrdinal=tridx+1,items=rows))
        results.append(dict(sequenceOrdinal=sidx,videoRateNumerator=rate.numerator,videoRateDenominator=rate.denominator,
                            audioRateHz=TICKS_PER_SECOND//at if at else None,tracks=tracks))
    need(ordinary+adjustment==basic['videoItems']+basic['audioItems'])
    return dict(kind='approved_premiere_native_timing',scope='declared_unit_duration_av_timing_only',
                projectRevision=version,ticksPerSecond=TICKS_PER_SECOND,
                sequences=results,unresolvedMediaItems=ordinary,adjustmentLayerItems=adjustment,
                sourceOffsetNormalized=False,sourceAssignmentsVerified=False,effectsVerified=False,hostRunVerified=False,
                actualRenderParityVerified=False,mediaOpened=False,pathsReturned=False,
                nativeImportSupported=False,projectModified=False)
