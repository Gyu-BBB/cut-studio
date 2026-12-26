"""Two distinct audio-only offline source chains; no media or host relink."""
import hashlib,json,sys
from pathlib import Path
ROOT=Path('/app');SDK=Path('/sdk');SCRATCH=Path('/scratch');META=SDK/'pyaaf2-1.7.1.dist-info'
PINS={'aaf_export.py':'9dedb86015ffe035fd5ee3dc318642a3cf2ce78b2990741d28f8ad48e8c1d974','aaf_inspect.py':'d3cd2b12e03cf09d88d065204d929e230089df5f97c663cef89afe6c383ca03f','aaf_gain.py':'005dd2bcbf5bb4efd9784983f6dbf58e941e93cdafe835ef00503b9f077aa9c3','aaf_stereo.py':'d69458f52f10a61db087dc791dd9fef6a2b5d178afa657d6b2ab9749727f41d1','audio_copy_provenance.py':'5be8fdc30a4bd9730771c386cf7308a8d6eda4c7aab44e181b38fed7505dd078'}
FPS=25;CLOCK=48000;U=1920;ORIGIN=513;TOTALS=(86400,53760);MAX_BYTES=4*1024*1024
ROWS=((2,7,4,0),(8,5,5,1),(15,27,5,0),(22,17,4,1))
EDITED=((2,7,4,0),(9,6,4,1),(15,28,4,0),(22,18,4,1))
ASSET_IDS=('synthetic-long','synthetic-short')
MUTATIONS=tuple((where,key,value) for where in ('record','master-second','source-second','timecode') for key,value in (('PhysicalTrackNumber',2),('MarkIn',0),('MarkOut',10),('UserPos',1)))+(
    ('cut-second','StartTime',25*U),('cut-second','SourceMobSlotID',65535),('master-second-link','StartTime',U))

def need(ok):
    if not ok:raise RuntimeError('audio-only two-source typed witness refused')
def sha(b):return hashlib.sha256(b).hexdigest()
def end(rows):return rows[-1][0]+rows[-1][2]
def validate_rows(rows):
    need(len(rows)==4 and end(rows)==26)
    cursor=0;first=[]
    for at,start,span,index in rows:
        need(type(index)is int and 0<=index<2 and cursor<at and start>0 and span>0 and (start+span)*U<TOTALS[index])
        if index not in first:first.append(index)
        cursor=at+span
    need(first==[0,1] and [r[3] for r in rows]==[0,1,0,1])

def author(aaf2,path):
    validate_rows(ROWS)
    with aaf2.open(str(path),'w') as f:
        comp=f.create.CompositionMob('Independent audio-only offline cuts');f.content.mobs.append(comp)
        masters={}
        # Author by reverse inventory order, not product writer or first-use order.
        for i in (1,0):
            total=TOTALS[i];source=f.create.SourceMob('Independent original '+str(i));source.descriptor=f.create.ImportDescriptor()
            s=source.create_timeline_slot(CLOCK,11+i);s.segment=f.create.Filler('Sound',total);f.content.mobs.append(source)
            master=f.create.MasterMob('Independent master '+str(i));m=master.create_timeline_slot(CLOCK,7+i);m.segment=source.create_source_clip(11+i,start=0,length=total);f.content.mobs.append(master);masters[i]=master
        slot=comp.create_timeline_slot(CLOCK,5);seq=f.create.Sequence(media_kind='Sound');slot.segment=seq;cursor=0
        for at,start,span,index in ROWS:
            seq.components.append(f.create.Filler('Sound',(at-cursor)*U));seq.components.append(masters[index].create_source_clip(7+index,start=start*U,length=span*U));cursor=at+span
        seq.length=cursor*U;tc=comp.create_timeline_slot(FPS,9);tc.segment=f.create.Timecode(FPS,False,cursor);tc.segment.start=ORIGIN

def clean_slot(aaf2,s,clock):
    need(type(s)is aaf2.mobslots.TimelineMobSlot and s.origin==0 and s.edit_rate==clock and all(s.get(k,allkeys=False)is None for k in ('MarkIn','MarkOut','UserPos','PhysicalTrackNumber')))

def validate_typed(aaf2,path,rows):
    validate_rows(rows)
    with aaf2.open(str(path),'r') as f:
        need(len(f.content.mobs)==5 and not len(f.content.essencedata));comp,=list(f.content.compositionmobs());sound,tc=comp.slots
        need(type(comp)is aaf2.mobs.CompositionMob and sound.slot_id!=tc.slot_id and sound.media_kind=='Sound')
        need(all(comp.get(k,allkeys=False)is None for k in ('DefaultFadeLength','DefFadeType','DefFadeEditUnit','Rendering')))
        clean_slot(aaf2,sound,CLOCK);clean_slot(aaf2,tc,FPS)
        seq=sound.segment;need(type(seq)is aaf2.components.Sequence and seq.media_kind=='Sound');parts=iter(seq.components);cursor=0;seen={}
        for at,start,span,index in rows:
            gap=next(parts);need(type(gap)is aaf2.components.Filler and gap.media_kind=='Sound' and gap.length==(at-cursor)*U)
            cut=next(parts);need(type(cut)is aaf2.components.SourceClip and cut.media_kind=='Sound' and cut.start==start*U and cut.length==span*U)
            need(all(cut.get(k,allkeys=False)is None for k in ('ChannelIDs','MonoSourceSlotIDs','FadeInLength','FadeInType','FadeOutLength','FadeOutType')))
            master=cut.mob;need(type(master)is aaf2.mobs.MasterMob and len(master.slots)==1)
            ms,=master.slots;clean_slot(aaf2,ms,CLOCK);link=ms.segment
            need(type(link)is aaf2.components.SourceClip and link.media_kind=='Sound' and cut.slot_id==ms.slot_id and link.start==0 and link.length==TOTALS[index])
            src=link.mob;need(type(src)is aaf2.mobs.SourceMob and len(src.slots)==1)
            ss,=src.slots;clean_slot(aaf2,ss,CLOCK);terminal=ss.segment
            need(link.slot_id==ss.slot_id and type(terminal)is aaf2.components.Filler and terminal.media_kind=='Sound' and terminal.length==TOTALS[index])
            desc=src.descriptor;need(type(desc)is aaf2.essence.ImportDescriptor and all(desc.get(k,allkeys=False)is None or len(desc.get(k,allkeys=False))==0 for k in ('Locator','SubDescriptors')))
            ids=str(master.mob_id),str(src.mob_id)
            if index in seen:need(seen[index]==ids)
            else:seen[index]=ids
            cursor=at+span
        need(next(parts,None)is None and seq.length==cursor*U and list(seen)==[0,1] and seen[0]!=seen[1])
        identities={str(comp.mob_id),*seen[0],*seen[1]};need(len(identities)==5 and identities=={str(m.mob_id) for m in f.content.mobs})
        stamp=tc.segment;need(type(stamp)is aaf2.components.Timecode and tc.media_kind=='Timecode' and stamp.fps==FPS and stamp.start==ORIGIN and stamp.drop is False and stamp.length==end(rows))

def expected_report(rows):
    return {'mode':'offline-cuts','fps':FPS,'audioOnly':True,'compositionStartFrame':ORIGIN,'length':end(rows),'tracks':{'audio':{'editRate':[CLOCK,1],'unit':U,'sources':[{'key':f'audio-{i+1}','sourceTotal':t} for i,t in enumerate(TOTALS)],'cuts':[{'offset':a*U,'sourceStart':b*U,'length':c*U,'sourceKey':f'audio-{i+1}'} for a,b,c,i in rows]}}}
def verify_report(inspect,aaf2,path,rows):
    inspect.container_bounds(path);report=inspect.offline_document(aaf2,path,bindings=True);need(report==expected_report(rows));return report

def expected_plan(rows):
    validate_rows(rows);return {'fps':FPS,'audioOnly':True,'compositionStartFrame':ORIGIN,'tracks':{'audio':{'sourceTotals':list(TOTALS),'cuts':[[a*U,b*U,c*U,i] for a,b,c,i in rows]}}}
def native_from_report(report):
    # Explicit witness-only source-key mapping and synthetic registry facts.
    # No file registration, physical audio, relink handler, or server validation.
    mapping={f'audio-{i+1}':aid for i,aid in enumerate(ASSET_IDS)}
    track=report['tracks']['audio'];need(track['sources']==expected_report(ROWS)['tracks']['audio']['sources'])
    return {'fps':FPS,'assets':[{'id':aid} for aid in reversed(ASSET_IDS)],'tracks':[{'id':'sound','type':'audio'}],
        'clips':[{'id':f'clip-{i}','kind':'audio','assetId':mapping[c['sourceKey']],'trackId':'sound','start':c['offset']/CLOCK,'sourceIn':c['sourceStart']/CLOCK,'duration':c['length']/CLOCK} for i,c in enumerate(track['cuts'])],
        'aafTimecode':{'fps':FPS,'startFrame':report['compositionStartFrame']}}
def metadata_only_validator(raw):
    facts={aid:{'id':aid,'type':'audio','hasAudio':True,'aafMonoSource':True,'aafPcmSource':{'samples':t}} for aid,t in zip(ASSET_IDS,TOTALS,strict=True)}
    return {**raw,'assets':[facts[a['id']] for a in raw['assets']]}
def native_edited(raw):
    # Independent fixed edit: shorten/shift second and third cuts, shift source-in of last.
    result=json.loads(json.dumps(raw));need(len(result['clips'])==4)
    result['clips'][1].update(start=9/FPS,sourceIn=6/FPS,duration=4/FPS)
    result['clips'][2].update(sourceIn=28/FPS,duration=4/FPS)
    result['clips'][3].update(sourceIn=18/FPS)
    return result

def target(f,name):
    comp,=list(f.content.compositionmobs());sound,tc=comp.slots
    cuts=[x for x in sound.segment.components if type(x).__name__=='SourceClip'];second=cuts[1];ms,=second.mob.slots;ss,=ms.segment.mob.slots
    return {'record':sound,'timecode':tc,'master-second':ms,'source-second':ss,'master-second-link':ms.segment,'cut-second':second}[name]
def refused(inspect,aaf2,path):
    inspect.container_bounds(path)
    try:inspect.offline_document(aaf2,path)
    except inspect.InspectorError as e:need(str(e)=='offline')
    else:raise RuntimeError('typed unsupported state accepted')
def refusal_cases(aaf2,inspect,raw):
    count=0
    for where,key,value in MUTATIONS:
        bad=SCRATCH/'mutated.aaf';need(not bad.exists());bad.write_bytes(raw)
        try:
            with aaf2.open(str(bad),'rw') as f:
                node=target(f,where)
                if key in ('PhysicalTrackNumber','MarkIn','MarkOut','UserPos'):need(node.get(key,allkeys=False)is None)
                else:need(node.getvalue(key)!=value)
                node[key].value=value
            need(512<=bad.stat().st_size<=MAX_BYTES)
            # For wrong slot avoid resolving the invalid link when selecting target.
            with aaf2.open(str(bad),'r') as f:
                if key=='SourceMobSlotID':
                    comp,=list(f.content.compositionmobs());node=[x for x in comp.slots[0].segment.components if type(x).__name__=='SourceClip'][1]
                else:node=target(f,where)
                need(node.getvalue(key)==value)
            refused(inspect,aaf2,bad);count+=1
        finally:bad.unlink()
    need(count==len(MUTATIONS)==19);return count

def main():
    need('aaf2' not in sys.modules and sys.path==['/usr/local/lib/python313.zip','/usr/local/lib/python3.13','/usr/local/lib/python3.13/lib-dynload'])
    sys.path.insert(0,str(ROOT));from aaf_linux_isolation import confine
    guards=confine();need(all(guards.values()))
    for name,pin in PINS.items():need(sha((ROOT/name).read_bytes())==pin)
    need(sha((META/'METADATA').read_bytes())=='3974d23d929e8ba4de0ec22bbc13d90295fe17a6e22a5420dcf4b0a54cce1e7f')
    sys.path.insert(0,str(SDK));import aaf2,aaf_inspect,aaf_export
    need(aaf2.__version__=='1.7.1' and Path(aaf2.__file__).is_relative_to(SDK/'aaf2'))
    original=SCRATCH/'original.aaf';out=SCRATCH/'edited.aaf';author(aaf2,original);raw=original.read_bytes();need(512<=len(raw)<=MAX_BYTES)
    validate_typed(aaf2,original,ROWS);report=verify_report(aaf_inspect,aaf2,original,ROWS);native=native_from_report(report)
    need(aaf_export.ready(native,metadata_only_validator,audio_only=True)==expected_plan(ROWS))
    edited=native_edited(native);plan=aaf_export.ready(edited,metadata_only_validator,audio_only=True);need(plan==expected_plan(EDITED));aaf_export.write(aaf2,plan,str(out));need(512<=out.stat().st_size<=MAX_BYTES)
    validate_typed(aaf2,out,EDITED);again=verify_report(aaf_inspect,aaf2,out,EDITED);need(aaf_export.ready(native_from_report(again),metadata_only_validator,audio_only=True)==expected_plan(EDITED))
    count=refusal_cases(aaf2,aaf_inspect,raw);need(original.read_bytes()==raw and set(SCRATCH.iterdir())=={original,out})
    original.unlink();out.unlink();need(not list(SCRATCH.iterdir()))
    print(json.dumps({'schema':'cut-studio.aaf-linux-typed-audio-only-two-proof.v1','guard':guards,'independentAuthoredAudioOnlyTwoSource':True,'audioSources':2,'sourceSampleExtents':list(TOTALS),'audioCuts':4,'compositionStartFrame':ORIGIN,'nativePlanWithSyntheticRegistryExact':True,'typedReexportExact':True,'typedRefusals':count,'hostVerified':False,'sourceMediaVerified':False,'relinkVerified':False,'serverValidationVerified':False,'httpVerified':False,'nativeMacWorkerVerified':False,'mcpVerified':False,'qaCompleted':False},sort_keys=True))
if __name__=='__main__':main()
