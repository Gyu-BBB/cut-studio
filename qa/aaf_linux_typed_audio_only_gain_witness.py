"""Fixed two-source audio-only clip gain typed proof; no media or host."""
import hashlib,json,sys
from fractions import Fraction
from pathlib import Path
ROOT=Path('/app');SDK=Path('/sdk');SCRATCH=Path('/scratch');META=SDK/'pyaaf2-1.7.1.dist-info'
PINS={'aaf_export.py': 'd5789dbe89324a617955d7b8cd9f59ccf0237e9e39ea298c10dbde55e17c0705', 'aaf_inspect.py': '45b4ac58626f70a37228f9ae96cc6b736274d4b813e9123ce5add077b82dd9f4', 'aaf_gain.py': 'a95d50e8022bcf598c50ecc5ea7505f79e7261381b3e3c4e5547a8c70eba1cd9', 'aaf_stereo.py': 'd69458f52f10a61db087dc791dd9fef6a2b5d178afa657d6b2ab9749727f41d1', 'audio_copy_provenance.py': '5be8fdc30a4bd9730771c386cf7308a8d6eda4c7aab44e181b38fed7505dd078'}
FPS=25;CLOCK=48000;U=1920;ORIGIN=513;TOTALS=(86400,53760);MAX_BYTES=4*1024*1024
ROWS=((2,7,4,0),(8,5,5,1),(15,27,5,0),(22,17,4,1))
EDITED=((2,7,4,0),(9,6,4,1),(15,28,4,0),(22,18,4,1))
ASSET_IDS=('synthetic-long','synthetic-short')
OP='9d2ea894-0968-11d3-8a38-0050040ef7d2';AMP='e4962321-2267-11d3-8a4c-0050040ef7d2';RATIONAL='03010100-0000-0000-060e-2b3401040101'
GAINS=(0,500000,2000000,None);EDITED_GAINS=(0,750000,1250000,None)
MUTATIONS=('bypassOverride','timeWarp','displayUnits','nonExactRational','unityWrapper','overGain','sourceOverrun','sourceMarkIn','rendering')

def need(ok):
    if not ok:raise RuntimeError('audio-only clip gain typed witness refused')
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
        # Independently author standard AS-01 Mono Audio Gain definitions;
        # do not call product wrap or writer for input.
        from aaf2.auid import AUID
        param=f.create.ParameterDef(AUID(AMP),'Amplitude multiplier',typedef='Rational');f.dictionary.register_def(param)
        op=f.create.OperationDef(AUID(OP),'Mono Audio Gain');op.media_kind='Sound';op.number_inputs=1
        op['IsTimeWarp'].value=False;op['Bypass'].value=1;op.parameters.append(param);f.dictionary.register_def(op)
        slot=comp.create_timeline_slot(CLOCK,5);seq=f.create.Sequence(media_kind='Sound');slot.segment=seq;cursor=0
        for (at,start,span,index),gain in zip(ROWS,GAINS,strict=True):
            seq.components.append(f.create.Filler('Sound',(at-cursor)*U));cut=masters[index].create_source_clip(7+index,start=start*U,length=span*U)
            if gain is not None:
                group=f.create.OperationGroup(AUID(OP),span*U,'Sound');group.segments.append(cut)
                group.parameters.append(f.create.ConstantValue(AUID(AMP),Fraction(gain,1000000)));cut=group
            seq.components.append(cut);cursor=at+span
        seq.length=cursor*U;tc=comp.create_timeline_slot(FPS,9);tc.segment=f.create.Timecode(FPS,False,cursor);tc.segment.start=ORIGIN

def clean_slot(aaf2,s,clock):
    need(type(s)is aaf2.mobslots.TimelineMobSlot and s.origin==0 and s.edit_rate==clock and all(s.get(k,allkeys=False)is None for k in ('MarkIn','MarkOut','UserPos','PhysicalTrackNumber')))

def validate_typed(aaf2,path,rows,gains):
    validate_rows(rows)
    with aaf2.open(str(path),'r') as f:
        need(len(f.content.mobs)==5 and not len(f.content.essencedata));comp,=list(f.content.compositionmobs());sound,tc=comp.slots
        need(type(comp)is aaf2.mobs.CompositionMob and sound.slot_id!=tc.slot_id and sound.media_kind=='Sound')
        need(all(comp.get(k,allkeys=False)is None for k in ('DefaultFadeLength','DefFadeType','DefFadeEditUnit','Rendering')))
        clean_slot(aaf2,sound,CLOCK);clean_slot(aaf2,tc,FPS)
        seq=sound.segment;need(type(seq)is aaf2.components.Sequence and seq.media_kind=='Sound');parts=iter(seq.components);cursor=0;seen={}
        for (at,start,span,index),gain in zip(rows,gains,strict=True):
            gap=next(parts);need(type(gap)is aaf2.components.Filler and gap.media_kind=='Sound' and gap.length==(at-cursor)*U)
            cut=next(parts)
            if gain is not None:
                group=cut;need(type(group)is aaf2.components.OperationGroup and group.media_kind=='Sound' and group.length==span*U)
                need(set(group.keys())<={'ObjClass','DataDefinition','Length','Operation','InputSegments','Parameters'})
                operation=group.operation;need(str(operation.auid)==OP and operation.media_kind=='Sound' and operation.number_inputs==1 and operation.name=='Mono Audio Gain')
                need(operation['IsTimeWarp'].value is False and operation['Bypass'].value==1 and operation.get('DegradeTo',allkeys=False) is None)
                definition,=operation.parameters;parameter,=group.parameters
                need(type(parameter)is aaf2.misc.ConstantValue and str(definition.auid)==AMP and str(parameter.parameterdef.auid)==AMP)
                need(str(definition.typedef.auid)==str(parameter.parameterdef.typedef.auid)==RATIONAL and parameter.value==Fraction(gain,1000000))
                prop=parameter['Value'];need(len(prop.data)==25 and str(prop.typedef.decode_typedef(prop.data).auid)==RATIONAL)
                need(all(group.get(k,allkeys=False)is None for k in ('Rendering','BypassOverride')))
                cut,=group.segments
            need(type(cut)is aaf2.components.SourceClip and cut.media_kind=='Sound' and cut.start==start*U and cut.length==span*U)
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

def expected_report(rows,gains):
    return {'mode':'offline-cuts','fps':FPS,'audioOnly':True,'audioOnlyGain':True,'compositionStartFrame':ORIGIN,'length':end(rows),
            'tracks':{'audio':{'editRate':[CLOCK,1],'unit':U,'sources':[{'key':f'audio-{i+1}','sourceTotal':t} for i,t in enumerate(TOTALS)],
            'cuts':[{'offset':a*U,'sourceStart':b*U,'length':c*U,'sourceKey':f'audio-{i+1}',**({'linearGainPpm':gain} if gain is not None else {})} for (a,b,c,i),gain in zip(rows,gains,strict=True)]}}}
def verify_report(inspect,aaf2,path,rows,gains):
    inspect.container_bounds(path);report=inspect.offline_document(aaf2,path,bindings=True,audio_only_gain=True);need(report==expected_report(rows,gains));return report

def expected_plan(rows,gains):
    validate_rows(rows);return {'fps':FPS,'audioOnly':True,'audioOnlyGain':True,'compositionStartFrame':ORIGIN,
            'tracks':{'audio':{'sourceTotals':list(TOTALS),'cuts':[[a*U,b*U,c*U,i]+([gain] if gain is not None else []) for (a,b,c,i),gain in zip(rows,gains,strict=True)]}}}
def native_from_report(report):
    mapping={f'audio-{i+1}':aid for i,aid in enumerate(ASSET_IDS)}
    track=report['tracks']['audio'];need(track['sources']==expected_report(ROWS,GAINS)['tracks']['audio']['sources'])
    return {'fps':FPS,'assets':[{'id':aid} for aid in reversed(ASSET_IDS)],'tracks':[{'id':'sound','type':'audio'}],
        'clips':[{'id':f'clip-{i}','kind':'audio','assetId':mapping[c['sourceKey']],'trackId':'sound','start':c['offset']/CLOCK,
                  'sourceIn':c['sourceStart']/CLOCK,'duration':c['length']/CLOCK,'volume':c.get('linearGainPpm',1000000)/1000000} for i,c in enumerate(track['cuts'])],
        'aafTimecode':{'fps':FPS,'startFrame':report['compositionStartFrame']}}
def metadata_only_validator(raw):
    facts={aid:{'id':aid,'type':'audio','hasAudio':True,'aafMonoSource':True,'aafPcmSource':{'samples':t}} for aid,t in zip(ASSET_IDS,TOTALS,strict=True)}
    return {**raw,'assets':[facts[a['id']] for a in raw['assets']]}
def native_edited(raw):
    result=json.loads(json.dumps(raw));need(len(result['clips'])==4)
    result['clips'][1].update(start=9/FPS,sourceIn=6/FPS,duration=4/FPS,volume=.75)
    result['clips'][2].update(sourceIn=28/FPS,duration=4/FPS,volume=1.25)
    result['clips'][3].update(sourceIn=18/FPS)
    return result

def group_of(f):
    comp,=list(f.content.compositionmobs());sound,tc=comp.slots
    groups=[item for item in sound.segment.components if type(item).__name__=='OperationGroup']
    need(len(groups)==3);return groups[1]
def mute_value(f,key,write=False):
    group=group_of(f);param,=group.parameters;cut,=group.segments;master=cut.mob;ms,=master.slots;ss,=ms.segment.mob.slots
    if key in ('nonExactRational','unityWrapper','overGain'):
        expected={'nonExactRational':Fraction(1,3),'unityWrapper':Fraction(1),'overGain':Fraction(3)}[key]
        if write:param.value=expected
        need(param.value==expected);return
    if key=='rendering':
        if write:group['Rendering'].value=master.create_source_clip(ms.slot_id,start=cut.start,length=cut.length)
        ref=group['Rendering'].value;need(ref.start==cut.start and ref.length==cut.length);return
    definition,=group.operation.parameters
    node,prop,value={'bypassOverride':(group,'BypassOverride',1),'timeWarp':(group.operation,'IsTimeWarp',True),
                    'displayUnits':(definition,'DisplayUnits','dB'),'sourceOverrun':(cut,'StartTime',25*U),
                    'sourceMarkIn':(ss,'MarkIn',0)}[key]
    if write:node[prop].value=value
    need(node[prop].value==value)

def refused(inspect,aaf2,path,*,gain=True):
    inspect.container_bounds(path)
    try:inspect.offline_document(aaf2,path,audio_only_gain=gain)
    except inspect.InspectorError as e:need(str(e)=='offline')
    else:raise RuntimeError('typed unsupported state accepted')
def refusal_cases(aaf2,inspect,raw):
    count=0
    for mutation in MUTATIONS:
        bad=SCRATCH/'mutated.aaf';need(not bad.exists());bad.write_bytes(raw)
        try:
            with aaf2.open(str(bad),'rw') as f:mute_value(f,mutation,True)
            need(512<=bad.stat().st_size<=MAX_BYTES)
            with aaf2.open(str(bad),'r') as f:mute_value(f,mutation)
            refused(inspect,aaf2,bad);count+=1
        finally:bad.unlink()
    need(count==len(MUTATIONS)==9);return count

def main():
    need('aaf2' not in sys.modules and sys.path==['/usr/local/lib/python313.zip','/usr/local/lib/python3.13','/usr/local/lib/python3.13/lib-dynload'])
    sys.path.insert(0,str(ROOT));from aaf_linux_isolation import confine
    guards=confine();need(all(guards.values()))
    for name,pin in PINS.items():need(sha((ROOT/name).read_bytes())==pin)
    need(sha((META/'METADATA').read_bytes())=='3974d23d929e8ba4de0ec22bbc13d90295fe17a6e22a5420dcf4b0a54cce1e7f')
    sys.path.insert(0,str(SDK));import aaf2,aaf_inspect,aaf_export
    need(aaf2.__version__=='1.7.1' and Path(aaf2.__file__).is_relative_to(SDK/'aaf2'))
    original=SCRATCH/'original.aaf';out=SCRATCH/'edited.aaf';author(aaf2,original);raw=original.read_bytes();need(512<=len(raw)<=MAX_BYTES)
    validate_typed(aaf2,original,ROWS,GAINS);report=verify_report(aaf_inspect,aaf2,original,ROWS,GAINS);native=native_from_report(report)
    refused(aaf_inspect,aaf2,original,gain=False)
    need(aaf_export.ready(native,metadata_only_validator,audio_only=True,audio_only_gain=True)==expected_plan(ROWS,GAINS))
    edited=native_edited(native);plan=aaf_export.ready(edited,metadata_only_validator,audio_only=True,audio_only_gain=True);need(plan==expected_plan(EDITED,EDITED_GAINS));aaf_export.write(aaf2,plan,str(out));need(512<=out.stat().st_size<=MAX_BYTES)
    validate_typed(aaf2,out,EDITED,EDITED_GAINS);again=verify_report(aaf_inspect,aaf2,out,EDITED,EDITED_GAINS);need(aaf_export.ready(native_from_report(again),metadata_only_validator,audio_only=True,audio_only_gain=True)==expected_plan(EDITED,EDITED_GAINS))
    count=refusal_cases(aaf2,aaf_inspect,raw);need(original.read_bytes()==raw and set(SCRATCH.iterdir())=={original,out})
    original.unlink();out.unlink();need(not list(SCRATCH.iterdir()))
    print(json.dumps({'schema':'cut-studio.aaf-linux-typed-audio-only-clip-gain-proof.v1','guard':guards,'independentAuthoredAudioOnlyTwoSourceGain':True,'standardRationalClipGainsExact':True,'legacyGainRefused':True,'gainValuesPpm':list(GAINS),'editedGainValuesPpm':list(EDITED_GAINS),'audioSources':2,'sourceSampleExtents':list(TOTALS),'audioCuts':4,'compositionStartFrame':ORIGIN,'nativePlanWithSyntheticRegistryExact':True,'typedReexportExact':True,'typedRefusals':count,'hostVerified':False,'sourceMediaVerified':False,'relinkVerified':False,'serverValidationVerified':False,'httpVerified':False,'nativeMacWorkerVerified':False,'mcpVerified':False,'qaCompleted':False},sort_keys=True))
if __name__=='__main__':main()
