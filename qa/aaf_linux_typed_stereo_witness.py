"""Fixed stereo metadata-only typed AAF proof, after exact Linux kernel guard."""
import hashlib,json,sys
from pathlib import Path
P=Path;ROOT=P('/app');SDK=P('/sdk');SCRATCH=P('/scratch')
META=SDK/'pyaaf2-1.7.1.dist-info'
PINS={'aaf_export.py':'e4047d8acb79bc08965dbcaf7988a2395a1740378cf8e0f6ca2f8fe38577a845','aaf_inspect.py':'383e3b118786e37a619bcdcc10397f3c6550884b6fae236465fa0e2aa27b82f1','aaf_gain.py':'005dd2bcbf5bb4efd9784983f6dbf58e941e93cdafe835ef00503b9f077aa9c3','aaf_stereo.py':'d69458f52f10a61db087dc791dd9fef6a2b5d178afa657d6b2ab9749727f41d1'}
FPS=25;CLOCK=48000;U=1920;ORIGIN=375;PICTURE_TOTAL=35
# Each row: timeline frame, source frame, frame span, first-use source index.
SOURCE_TOTALS=(48000,57600);SOURCE_BITS=(24,16)
PICTURE=((0,2,8,0),(11,8,13,0))
PAIRED=((2,3,3,0),(7,6,4,1),(13,12,3,0),(19,14,5,1))
EDITED_PICTURE=((0,2,8,0),(11,10,13,0))
EDITED_PAIRED=((3,4,3,0),(7,6,4,1),(13,11,3,0),(19,15,5,1))
MAX_BYTES=4*1024*1024
LANES=(1,2)
# Scalar type declarations come from pyaaf2 v1.7.1 classdefs and typedefs;
# no external locator, embedded essence, unknown strong reference or stream.
PCM_MUTATIONS=(('Locked',True),('AudioRefLevel',-20),('DialNorm',27),('SequenceOffset',0),
               ('PeakEnvelopeVersion',1),('PeakEnvelopeFormat',1),('PointsPerPeakValue',1),
               ('PeakEnvelopeBlockSize',128),('PeakChannels',1),('PeakFrames',1),('PeakOfPeaksPosition',0))
MUTATIONS=tuple(('pcm-left',key,value) for key,value in PCM_MUTATIONS)+(
    ('multiple','LinkedSlotID',1),('pcm-left','LinkedSlotID',2),
    ('pcm-right','Channels',2),('record-right','PhysicalTrackNumber',1),
    ('master-right','PhysicalTrackNumber',1),('source-right','PhysicalTrackNumber',1),
    ('record-right','MarkIn',0),('master-right','MarkOut',U),('source-right','UserPos',U),
    ('clip-right','StartTime',4*U))
def need(value):
    if not value:raise RuntimeError('stereo typed witness refused')
def sha(x):return hashlib.sha256(x).hexdigest()

def expected_end(picture,paired):
    return max(*(a+c for a,_,c,_ in picture),*(a+c for a,_,c,_ in paired))
def validate_plan_rows(picture,paired):
    # Refuse an accidental fixture outside the intended fixed subset before
    # any typed authoring. All handles are positive; no overlap or source EOF.
    need(len(picture)==2 and len(paired)==4 and expected_end(picture,paired)==24)
    for rows,totals,unit in ((picture,(PICTURE_TOTAL,),1),(paired,SOURCE_TOTALS,U)):
        cursor=0;first=[]
        for at,src,span,which in rows:
            need(type(which) is int and 0<=which<len(totals) and 0<=cursor<=at and src>0 and span>0 and (src+span)*unit<totals[which])
            if which not in first:first.append(which)
            cursor=at+span
        need(first==list(range(len(totals))))
    need(all(paired[i][0]>paired[i-1][0]+paired[i-1][2] for i in range(1,len(paired))) and paired[0][0]>0)

def author_picture(f,composition,rows):
    src=f.create.SourceMob('Independent picture offline');src.descriptor=f.create.ImportDescriptor()
    src_slot=src.create_timeline_slot(FPS,11);src_slot.segment=f.create.Filler('Picture',PICTURE_TOTAL);f.content.mobs.append(src)
    master=f.create.MasterMob('Independent picture master');slot=master.create_timeline_slot(FPS,7);slot.segment=src.create_source_clip(11,start=0,length=PICTURE_TOTAL);f.content.mobs.append(master)
    record=composition.create_timeline_slot(FPS,21)
    seq=f.create.Sequence(media_kind='Picture');record.segment=seq
    cursor=0
    for at,start,span,_ in rows:
        if at>cursor:seq.components.append(f.create.Filler('Picture',at-cursor))
        seq.components.append(master.create_source_clip(7,start=start,length=span));cursor=at+span
    seq.length=cursor

def independent_audio_sources(f):
    result=[]
    for i,(total,bits) in enumerate(zip(SOURCE_TOTALS,SOURCE_BITS,strict=True)):
        src=f.create.SourceMob('Independent sound original '+str(i));master=f.create.MasterMob('Independent sound master '+str(i))
        f.content.mobs.append(src);f.content.mobs.append(master)
        desc=f.create.MultipleDescriptor();desc.length=total;desc['SampleRate'].value=CLOCK;src.descriptor=desc
        for channel in LANES:
            # Author typed descriptor individually; no product writer helper.
            pcm=f.create.PCMDescriptor();pcm.length=total
            pcm['AudioSamplingRate'].value=CLOCK;pcm['SampleRate'].value=CLOCK
            pcm['QuantizationBits'].value=bits;pcm['Channels'].value=1
            pcm['BlockAlign'].value=bits//8;pcm['AverageBPS'].value=CLOCK*(bits//8)
            pcm['LinkedSlotID'].value=channel
            desc['FileDescriptors'].append(pcm)
            s=src.create_timeline_slot(CLOCK,channel);s['PhysicalTrackNumber'].value=channel
            s.segment=f.create.Filler('Sound',total)
            m=master.create_timeline_slot(CLOCK,channel);m['PhysicalTrackNumber'].value=channel
            m.segment=src.create_source_clip(channel,start=0,length=total)
        result.append(master)
    return result

def typed_author(aaf2,path,picture,paired):
    validate_plan_rows(picture,paired)
    with aaf2.open(str(path),'w') as f:
        comp=f.create.CompositionMob('Independent synthetic stereo');f.content.mobs.append(comp)
        author_picture(f,comp,picture)
        masters=independent_audio_sources(f)
        for channel in LANES:
            record=comp.create_timeline_slot(CLOCK,21+channel);record['PhysicalTrackNumber'].value=channel
            seq=f.create.Sequence(media_kind='Sound');record.segment=seq
            cursor=0
            for at,start,span,which in paired:
                if at>cursor:seq.components.append(f.create.Filler('Sound',(at-cursor)*U))
                seq.components.append(masters[which].create_source_clip(channel,start=start*U,length=span*U));cursor=at+span
            seq.length=cursor*U
        tc=comp.create_timeline_slot(FPS,24);tc.segment=f.create.Timecode(FPS,False,expected_end(picture,paired));tc.segment.start=ORIGIN

def clean_slot(s,clock,channel=None):
    need(s.origin==0 and s.edit_rate==clock and all(s.get(k,allkeys=False) is None for k in ('MarkIn','MarkOut','UserPos')))
    if channel is None:need(s.get('PhysicalTrackNumber',allkeys=False) is None)
    else:need(type(s.getvalue('PhysicalTrackNumber')) is int and s.getvalue('PhysicalTrackNumber')==channel)

def clean_offline_descriptor(d):
    need(all(d.get(k,allkeys=False) is None or len(d.get(k,allkeys=False))==0 for k in ('Locator','SubDescriptors')))

def check_sequence(aaf2,slot,rows,unit,kind):
    need(type(slot.segment)is aaf2.components.Sequence and slot.media_kind==kind)
    seq=slot.segment;parts=iter(seq.components);cursor=0;out=[]
    for at,src,span,which in rows:
        if at>cursor:
            gap=next(parts);need(type(gap)is aaf2.components.Filler and gap.media_kind==kind and gap.length==(at-cursor)*unit)
        cut=next(parts);need(type(cut)is aaf2.components.SourceClip and cut.media_kind==kind and cut.start==src*unit and cut.length==span*unit)
        need(all(cut.get(k,allkeys=False) is None for k in ('ChannelIDs','MonoSourceSlotIDs','FadeInLength','FadeInType','FadeOutLength','FadeOutType')))
        out.append((cut,which));cursor=at+span
    need(next(parts,None)is None and seq.length==cursor*unit)
    return out

def check_picture(aaf2,slot,picture):
    clean_slot(slot,FPS);identities=set()
    for cut,_ in check_sequence(aaf2,slot,picture,1,'Picture'):
        m=cut.mob;need(type(m)is aaf2.mobs.MasterMob and len(m.slots)==1);ms,=m.slots;clean_slot(ms,FPS)
        link=ms.segment;need(type(link)is aaf2.components.SourceClip and cut.slot_id==ms.slot_id and link.start==0 and link.length==PICTURE_TOTAL)
        source=link.mob;need(type(source)is aaf2.mobs.SourceMob and len(source.slots)==1);ss,=source.slots;clean_slot(ss,FPS)
        need(link.slot_id==ss.slot_id and type(ss.segment)is aaf2.components.Filler and ss.segment.media_kind=='Picture' and ss.segment.length==PICTURE_TOTAL)
        need(type(source.descriptor)is aaf2.essence.ImportDescriptor);clean_offline_descriptor(source.descriptor)
        identities.add((str(m.mob_id),str(source.mob_id)))
    need(len(identities)==1);return next(iter(identities))

def check_audio_source(aaf2,cut,channel,which):
    total,bits=SOURCE_TOTALS[which],SOURCE_BITS[which]
    master=cut.mob;need(type(master)is aaf2.mobs.MasterMob and [s.slot_id for s in master.slots]==[1,2] and cut.slot_id==channel)
    ms=master.slots[channel-1];clean_slot(ms,CLOCK,channel)
    link=ms.segment;need(type(link)is aaf2.components.SourceClip and link.media_kind=='Sound' and link.slot_id==channel and link.start==0 and link.length==total)
    src=link.mob;need(type(src)is aaf2.mobs.SourceMob and [s.slot_id for s in src.slots]==[1,2])
    ss=src.slots[channel-1];clean_slot(ss,CLOCK,channel)
    need(type(ss.segment)is aaf2.components.Filler and ss.segment.media_kind=='Sound' and ss.segment.length==total)
    multi=src.descriptor;need(type(multi)is aaf2.essence.MultipleDescriptor and multi.length==total and multi['SampleRate'].value==CLOCK)
    clean_offline_descriptor(multi);need(multi.get('LinkedSlotID',allkeys=False) is None)
    descriptors=list(multi['FileDescriptors']);need(len(descriptors)==2)
    for c,d in zip(LANES,descriptors,strict=True):
        need(type(d)is aaf2.essence.PCMDescriptor and d.length==total);clean_offline_descriptor(d)
        need((d['LinkedSlotID'].value,d['Channels'].value,d['QuantizationBits'].value,d['BlockAlign'].value,d['AverageBPS'].value)==(c,1,bits,bits//8,CLOCK*(bits//8)))
        need(d['SampleRate'].value==CLOCK and d['AudioSamplingRate'].value==CLOCK)
        need(all(d.get(k,allkeys=False) is None for k,_ in PCM_MUTATIONS))
    return str(master.mob_id),str(src.mob_id)

def validate_typed(aaf2,path,picture,paired):
    """Independent expected rows, typed identities, both lane relationships."""
    with aaf2.open(str(path),'r') as f:
        need(len(f.content.mobs)==7 and not len(f.content.essencedata));comp,=list(f.content.compositionmobs())
        pic,left,right,tc=comp.slots;need(len({s.slot_id for s in comp.slots})==4)
        picture_ids=check_picture(aaf2,pic,picture);per_lane=[]
        for channel,slot in zip(LANES,(left,right),strict=True):
            clean_slot(slot,CLOCK,channel);seen={};ordered=[]
            for cut,which in check_sequence(aaf2,slot,paired,U,'Sound'):
                ids=check_audio_source(aaf2,cut,channel,which)
                if which in seen:need(seen[which]==ids)
                else:seen[which]=ids
                ordered.append(ids)
            need(list(seen)==[0,1] and seen[0]!=seen[1]);per_lane.append(ordered)
        need(per_lane[0]==per_lane[1])
        ids={*picture_ids,*per_lane[0][0],*per_lane[0][1],str(comp.mob_id)}
        need(len(ids)==7 and ids=={str(m.mob_id) for m in f.content.mobs})
        clean_slot(tc,FPS);need(type(tc.segment)is aaf2.components.Timecode and tc.media_kind=='Timecode' and tc.segment.fps==FPS and tc.segment.start==ORIGIN and tc.segment.drop is False and tc.segment.length==expected_end(picture,paired))
        return picture_ids[0]

def verify_inspector(inspect,aaf2,path,picture,paired,picture_id):
    inspect.container_bounds(path);doc=inspect.offline_document(aaf2,path)
    need(doc['mode']=='offline-cuts' and doc['fps']==FPS and 'audioOnly' not in doc and doc['compositionStartFrame']==ORIGIN and doc['length']==expected_end(picture,paired) and set(doc['tracks'])=={'video','audio'})
    expected_pic={'editRate':[FPS,1],'unit':1,'sourceTotal':PICTURE_TOTAL,'sourceId':picture_id,'cuts':[{'offset':at,'sourceStart':start,'length':span} for at,start,span,_ in picture]}
    expected_audio={'editRate':[CLOCK,1],'unit':U,'pairedStereo':True,'sources':[{'key':'audio-'+str(i+1),'sourceTotal':total,'sourceBits':bits} for i,(total,bits) in enumerate(zip(SOURCE_TOTALS,SOURCE_BITS,strict=True))],'cuts':[{'offset':at*U,'sourceStart':start*U,'length':span*U,'sourceKey':'audio-'+str(which+1)} for at,start,span,which in paired]}
    need(doc['tracks']=={'video':expected_pic,'audio':expected_audio})

def edited_plan():
    validate_plan_rows(EDITED_PICTURE,EDITED_PAIRED)
    return {'fps':FPS,'compositionStartFrame':ORIGIN,'tracks':{
        'video':{'sourceTotals':[PICTURE_TOTAL],'cuts':[list(row) for row in EDITED_PICTURE]},
        'audio':{'pairedStereo':True,'sourceTotals':list(SOURCE_TOTALS),'sourceBits':list(SOURCE_BITS),'cuts':[[at*U,start*U,span*U,which] for at,start,span,which in EDITED_PAIRED]}}}

def target(f,name):
    c,=list(f.content.compositionmobs());_,left,right,_=c.slots
    cut_left=next(x for x in left.segment.components if type(x).__name__=='SourceClip')
    cut_right=next(x for x in right.segment.components if type(x).__name__=='SourceClip')
    master=cut_left.mob;source=master.slots[0].segment.mob
    return {'pcm-left':source.descriptor['FileDescriptors'][0],'pcm-right':source.descriptor['FileDescriptors'][1],
            'multiple':source.descriptor,'record-right':right,'master-right':master.slots[1],
            'source-right':source.slots[1],'clip-right':cut_right}[name]

def refusal_cases(aaf2,inspect,raw):
    count=0
    for where,key,value in MUTATIONS:
        bad=SCRATCH/'mutated.aaf';need(not bad.exists());bad.write_bytes(raw)
        try:
            with aaf2.open(str(bad),'rw') as f:
                node=target(f,where)
                # Optional fields truly absent originally, not existing defaults.
                if where=='pcm-left' and key in {k for k,_ in PCM_MUTATIONS} or key in ('MarkIn','MarkOut','UserPos') or where=='multiple':
                    need(node.get(key,allkeys=False) is None)
                else:need(node.getvalue(key)!=value)
                node[key].value=value
            need(512<=bad.stat().st_size<=MAX_BYTES)
            with aaf2.open(str(bad),'r') as f:
                n=target(f,where)
                need(n.get(key,allkeys=False) is not None and n.getvalue(key)==value)
                if key=='Locked':need(type(n.getvalue(key)) is bool)
            inspect.container_bounds(bad)
            try:inspect.offline_document(aaf2,bad)
            except inspect.InspectorError as ex:need(str(ex)=='offline')
            else:raise RuntimeError('unsupported stereo typed state accepted')
            count+=1
        finally:bad.unlink()
    need(count==len(MUTATIONS)==21);return count

def main():
    # Identical successful disposable Linux isolation, before SDK import.
    need('aaf2' not in sys.modules and sys.path==['/usr/local/lib/python313.zip','/usr/local/lib/python3.13','/usr/local/lib/python3.13/lib-dynload'])
    sys.path.insert(0,str(ROOT));from aaf_linux_isolation import confine
    guards=confine();need(all(guards.values()))
    for name,pin in PINS.items():need(sha((ROOT/name).read_bytes())==pin)
    need(sha((META/'METADATA').read_bytes())=='3974d23d929e8ba4de0ec22bbc13d90295fe17a6e22a5420dcf4b0a54cce1e7f')
    sys.path.insert(0,str(SDK));import aaf2,aaf_inspect,aaf_export
    need(aaf2.__version__=='1.7.1' and Path(aaf2.__file__).is_relative_to(SDK/'aaf2'))
    original=SCRATCH/'original.aaf';out=SCRATCH/'edited.aaf';typed_author(aaf2,original,PICTURE,PAIRED)
    raw=original.read_bytes();need(512<=len(raw)<=MAX_BYTES);pid=validate_typed(aaf2,original,PICTURE,PAIRED);verify_inspector(aaf_inspect,aaf2,original,PICTURE,PAIRED,pid)
    aaf_export.write(aaf2,edited_plan(),str(out));need(512<=out.stat().st_size<=MAX_BYTES)
    pid=validate_typed(aaf2,out,EDITED_PICTURE,EDITED_PAIRED);verify_inspector(aaf_inspect,aaf2,out,EDITED_PICTURE,EDITED_PAIRED,pid)
    count=refusal_cases(aaf2,aaf_inspect,raw);need(original.read_bytes()==raw and set(SCRATCH.iterdir())=={original,out})
    original.unlink();out.unlink();need(not list(SCRATCH.iterdir()))
    print(json.dumps({'schema':'cut-studio.aaf-linux-typed-stereo-proof.v1','guard':guards,'independentAuthoredPairedStereo':True,'mixedPcmSourceBits':[24,16],'audioSources':2,'pictureCuts':2,'pairedCuts':4,'compositionStartFrame':ORIGIN,'typedReexportExact':True,'typedRefusals':count,'hostVerified':False,'sourceMediaVerified':False,'relinkVerified':False,'httpVerified':False,'nativeMacWorkerVerified':False,'mcpVerified':False,'qaCompleted':False},sort_keys=True))
if __name__=='__main__':main()
