"""Read-only strict declared .prproj minimal picture clock reconciliation.

Not a native importer, no source/frame/host validation. The observed minimal
synthetic graph is accepted only to prepare explicit operator declarations.
"""
import base64
import hashlib
import json
from premiere_native_preflight import (_xml,_numeric,_uid,_single,_reference,PROJECT_CLASS,MAX_SOURCE)
from premiere_native_timing import (project_timing,TICKS_PER_SECOND,_integer)

PROFILE='cut-studio-premiere-declared-clock-plan-v1'
MULTI_PROFILE='cut-studio-premiere-declared-clock-plan-v2-multitrack'
MAX_TRACKS=4
MAX_REQUEST=3*1024**2
MAX_ITEMS=64
MAX_SOURCES=8
MAX_SOURCE_FRAMES=10800
MAX_TIMELINE_SECONDS=1800
RATES={24,25,30,50,60}
ERROR='Unsupported declared Premiere picture clock plan.'


def need(ok):
    if not ok:raise ValueError(ERROR)


def sha(raw):return hashlib.sha256(raw).hexdigest()


def unique(rows):
    out=dict(rows);need(len(out)==len(rows));return out


def shape(node,attrs,children,optional=()):
    need(node is not None and node.attrib.keys()==set(attrs) and not (node.text or '').strip())
    tags=[ch.tag for ch in node]
    need(len(tags)==len(set(tags)) and set(children)<=set(tags)<=set(children)|set(optional))
    need(all(not (ch.tail or '').strip() for ch in node))
    return node


def leaf(parent,name,*,optional=False,maximum=256):
    node=_single(parent,name,optional=optional)
    if node is None:return None
    need(not node.attrib and not len(node) and isinstance(node.text,str) and len(node.text)<=maximum and not (node.tail or '').strip())
    return node.text


def ref(parent,name,attr,index,*,index_value=None):
    node=_single(parent,name);attrs={attr} if index_value is None else {attr,'Index'}
    need(node.attrib.keys()==attrs and (index_value is None or node.get('Index')==str(index_value)) and not (node.tail or '').strip())
    return _reference(node,attr,index)


def repeated(node,name):
    need(node is not None and not node.attrib and not (node.text or '').strip() and all(ch.tag==name and not (ch.tail or '').strip() for ch in node))
    return list(node)


def strict_graph(raw,*,multitrack=False):
    need(type(multitrack)is bool)
    root,_=_xml(raw)
    # Exact minimal synthetic format only. Unknown metadata is refused, not
    # guessed benign: actual host files with more graph objects do not pass.
    allowed={'Project','Sequence','VideoTrackGroup','VideoClipTrack','VideoClipTrackItem','SubClip','VideoClip','VideoMediaSource','MasterClip','Media'}
    need(all(x.tag in allowed and not (x.tail or '').strip() for x in root) and not (root.text or '').strip())
    projects=root.findall('Project');need(len(projects)==2)
    pointer,defn=projects
    shape(pointer,('ObjectRef',),());shape(defn,('ObjectID','ClassID','Version'),())
    need(defn.get('Version') in ('38','45') and defn.get('ClassID')==PROJECT_CLASS and pointer.get('ObjectRef')==defn.get('ObjectID'))
    byid={};byuid={}
    for obj in root:
        if 'ObjectID' in obj.attrib:
            ident=_numeric(obj.get('ObjectID'));need(ident not in byid);byid[ident]=obj
        if 'ObjectUID' in obj.attrib:
            ident=_uid(obj.get('ObjectUID'));need(ident not in byuid);byuid[ident]=obj
    seen={pointer,defn}
    seqs=root.findall('Sequence');need(len(seqs)==1)
    seq=shape(seqs[0],('ObjectUID',),('TrackGroups',),('Name',));seen.add(seq);leaf(seq,'Name',optional=True)
    pairs=repeated(_single(seq,'TrackGroups'),'TrackGroup');need(len(pairs)==1)
    pair=shape(pairs[0],('Index',),('Second',));need(pair.get('Index')=='0')
    group=ref(pair,'Second','ObjectRef',byid);need(group.tag=='VideoTrackGroup');seen.add(group)
    shape(group,('ObjectID',),('TrackGroup',));tg=shape(_single(group,'TrackGroup'),(),('FrameRate','Tracks'))
    step=_integer(leaf(tg,'FrameRate'),TICKS_PER_SECOND);need(step and TICKS_PER_SECOND%step==0 and TICKS_PER_SECOND//step in RATES)
    trackrefs=repeated(_single(tg,'Tracks'),'Track');need(2<=len(trackrefs)<=MAX_TRACKS if multitrack else len(trackrefs)==1)
    master_sources={};total=0
    for tidx,trref in enumerate(trackrefs):
        need(trref.attrib.keys()=={'Index','ObjectURef'} and trref.get('Index')==str(tidx))
        track=_reference(trref,'ObjectURef',byuid);need(track.tag=='VideoClipTrack' and track not in seen);seen.add(track)
        shape(track,('ObjectUID',),('ClipTrack',));ct=shape(_single(track,'ClipTrack'),(),('Track','ClipItems'))
        ti=shape(_single(ct,'Track'),(),('Index',));need(leaf(ti,'Index')==str(tidx))
        ci=shape(_single(ct,'ClipItems'),(),('TrackItems',));refs=repeated(_single(ci,'TrackItems'),'TrackItem')
        need(1<=len(refs)<=MAX_ITEMS-total);total+=len(refs)
        for i,entry in enumerate(refs):
            need(entry.attrib.keys()=={'Index','ObjectRef'} and entry.get('Index')==str(i))
            item=_reference(entry,'ObjectRef',byid);need(item.tag=='VideoClipTrackItem' and item not in seen);seen.add(item)
            shape(item,('ObjectID',),('ClipTrackItem',));itemct=shape(_single(item,'ClipTrackItem'),('Version',),('TrackItem','SubClip'));need(itemct.get('Version')=='8')
            it=_single(itemct,'TrackItem');version=defn.get('Version');need(it.get('Version')==('4' if version=='45' else '3'))
            shape(it,('Version',),('End',) if version=='45' else ('Start','End'),('Start',) if version=='45' else ())
            leaf(it,'Start',optional=version=='45');leaf(it,'End')
            sub=ref(itemct,'SubClip','ObjectRef',byid);need(sub.tag=='SubClip' and sub not in seen);seen.add(sub)
            shape(sub,('ObjectID',),('Clip','MasterClip'),('Name',));leaf(sub,'Name',optional=True)
            bound=ref(sub,'Clip','ObjectRef',byid);need(bound.tag=='VideoClip' and bound not in seen);seen.add(bound)
            shape(bound,('ObjectID',),('Clip','AdjustmentLayer'));need(leaf(bound,'AdjustmentLayer')=='false')
            clip=shape(_single(bound,'Clip'),('Version',),('Source','InPoint','OutPoint'),('PlaybackSpeed',));need(clip.get('Version')=='18' and leaf(clip,'PlaybackSpeed',optional=True) in (None,'1','1.0'))
            leaf(clip,'InPoint');leaf(clip,'OutPoint')
            master=ref(sub,'MasterClip','ObjectURef',byuid);need(master.tag=='MasterClip');seen.add(master)
            shape(master,('ObjectUID',),('IsAdjustmentLayer',));need(leaf(master,'IsAdjustmentLayer')=='false')
            src=ref(clip,'Source','ObjectRef',byid);need(src.tag=='VideoMediaSource');seen.add(src)
            shape(src,('ObjectID',),('MediaSource',));ms=shape(_single(src,'MediaSource'),(),('Media',))
            media=ref(ms,'Media','ObjectURef',byuid);need(media.tag=='Media');seen.add(media)
            # One declared master must never be interpreted as two different
            # source/Media associations even if both objects are reachable.
            previous=master_sources.setdefault(master,(src,media))
            need(previous==(src,media))
            shape(media,('ObjectUID',),(),('FilePath',));leaf(media,'FilePath',optional=True,maximum=4096)
            # FilePath, when present, is only inert declared text. No path access,
            # matching or basename extraction; user supplies ordinal clocks only.
    need(set(root)==seen and 1<=len(root.findall('Media'))<=MAX_SOURCES)
    timing=project_timing(raw);seqrow=timing['sequences'][0]
    tracks=seqrow['tracks']
    need(len(timing['sequences'])==1 and len(tracks)==len(trackrefs) and all(t['trackKind']=='video' and t['trackOrdinal']==i+1 and t['items'] for i,t in enumerate(tracks))
         and not timing['adjustmentLayerItems'] and timing['unresolvedMediaItems']==total)
    items=[dict(item,trackOrdinal=t['trackOrdinal']) for t in tracks for item in t['items']] if multitrack else tracks[0]['items']
    return step,timing['projectRevision'],items,len(root.findall('Media'))

def plan(raw,declarations,*,multitrack=False):
    step,revision,items,n= strict_graph(raw,multitrack=multitrack)
    profile=MULTI_PROFILE if multitrack else PROFILE
    fps=TICKS_PER_SECOND//step
    need(type(declarations) is list and len(declarations)==n)
    clocks={}
    for row in declarations:
        need(type(row) is dict and row.keys()=={'mediaObjectOrdinal','originTicks','frameCount','rateNumerator','rateDenominator'})
        oid=row['mediaObjectOrdinal'];frames=row['frameCount'];num=row['rateNumerator'];den=row['rateDenominator']
        need(type(oid) is int and 1<=oid<=n and oid not in clocks and type(frames) is int and 1<=frames<=MAX_SOURCE_FRAMES and type(num) is int and num==fps and type(den) is int and den==1)
        origin=_integer(row['originTicks']);clocks[oid]=(origin,frames)
    need(set(clocks)==set(range(1,n+1)))
    cuts=[];used=set();previous=0;track=0
    for item in items:
        oid=item['mediaObjectOrdinal'];used.add(oid);need(oid in clocks)
        if multitrack and item['trackOrdinal']!=track:
            need(item['trackOrdinal']==track+1);track=item['trackOrdinal'];previous=0
        origin,capacity=clocks[oid]
        begin=int(item['declaredSourceInTicks'])-origin;end=int(item['declaredSourceOutTicks'])-origin
        sf,ef=item['timelineStartFrame'],item['timelineEndFrame']
        need(0<=begin<end and begin%step==0 and end%step==0 and end//step<=capacity and type(sf) is int and type(ef) is int and previous<=sf<ef<=fps*MAX_TIMELINE_SECONDS and ef-sf==(end-begin)//step)
        cuts.append({'mediaObjectOrdinal':oid,'startFrame':sf,'endFrameExclusive':ef,'declaredSourceInFrame':begin//step,'declaredSourceOutFrameExclusive':end//step});previous=ef
        if multitrack:cuts[-1]['trackOrdinal']=track
    need(used==set(clocks))
    binding={'profile':profile,'sourceSha256':sha(raw),'sourceClocks':sorted(declarations,key=lambda x:x['mediaObjectOrdinal']),'cuts':cuts}
    return {'kind':'premiere_declared_clock_plan','profile':profile,**({'trackCount':track} if multitrack else {}),'projectRevision':revision,'fps':fps,'mediaObjectCount':n,'cutCount':len(cuts),'cuts':cuts,
            'planDigest':sha(json.dumps(binding,sort_keys=True,separators=(',',':'),allow_nan=False).encode()),
            'originAndCapacityOperatorDeclared':True,'sourceOffsetArithmeticOnly':True,'sourcePathsIgnored':True,
            'sourceIdentityVerified':False,'mediaOpened':False,'effectsOrHostVerified':False,'nativeImportSupported':False,'projectModified':False}


def preview_request(raw,*,multitrack=False):
    need(type(raw) is bytes and 0<len(raw)<=MAX_REQUEST)
    try:
        req=json.loads(raw.decode('utf8'),object_pairs_hook=unique,parse_constant=lambda _:need(False))
        need(type(req) is dict and req.keys()=={'profile','projectBase64','projectSha256','sourceClocks'} and req['profile']==(MULTI_PROFILE if multitrack else PROFILE))
        encoded=req['projectBase64'];need(type(encoded) is str and 0<len(encoded)<=4*((MAX_SOURCE+2)//3))
        project=base64.b64decode(encoded,validate=True)
        need(0<len(project)<=MAX_SOURCE and base64.b64encode(project).decode('ascii')==encoded and req['projectSha256']==sha(project))
        return plan(project,req['sourceClocks'],multitrack=multitrack)
    except (ValueError,TypeError,KeyError,UnicodeError,RecursionError,ArithmeticError):raise ValueError(ERROR) from None
