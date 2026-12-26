"""Fixed synthetic typed AAF witness, only after disposable Linux kernel guard."""
import hashlib,json,os
from pathlib import Path
import sys

P=Path;ROOT=P('/app');SDK=P('/sdk');SCRATCH=P('/scratch');META=SDK/'pyaaf2-1.7.1.dist-info'
PINS={'aaf_export.py':'e4047d8acb79bc08965dbcaf7988a2395a1740378cf8e0f6ca2f8fe38577a845','aaf_inspect.py':'383e3b118786e37a619bcdcc10397f3c6550884b6fae236465fa0e2aa27b82f1','aaf_gain.py':'005dd2bcbf5bb4efd9784983f6dbf58e941e93cdafe835ef00503b9f077aa9c3','aaf_stereo.py':'d69458f52f10a61db087dc791dd9fef6a2b5d178afa657d6b2ab9749727f41d1'}
FPS=25;U=1920;TOTAL=48000;ROWS=((2,4,3),(8,10,4));ORIGIN=375

def need(x):
    if not x:raise RuntimeError('typed witness refused')
def sha(x):return hashlib.sha256(x).hexdigest()

def typed_author(aaf2,p):
    # Independent authored sound/timecode, not product export implementation.
    with aaf2.open(str(p),'w') as f:
        comp=f.create.CompositionMob('Synthetic typed fixture');f.content.mobs.append(comp)
        source=f.create.SourceMob('Synthetic offline sound');source.descriptor=f.create.ImportDescriptor();ss=source.create_timeline_slot(48000,11);ss.segment=f.create.Filler('Sound',TOTAL);f.content.mobs.append(source)
        master=f.create.MasterMob('Synthetic offline master');ms=master.create_timeline_slot(48000,7);ms.segment=source.create_source_clip(11,start=0,length=TOTAL);f.content.mobs.append(master)
        slot=comp.create_timeline_slot(48000,5);seq=f.create.Sequence(media_kind='Sound');slot.segment=seq;cursor=0
        for at,src,span in ROWS:
            if at*U>cursor:seq.components.append(f.create.Filler('Sound',at*U-cursor))
            seq.components.append(master.create_source_clip(7,start=src*U,length=span*U));cursor=(at+span)*U
        seq.length=cursor;tc=comp.create_timeline_slot(FPS,9);tc.segment=f.create.Timecode(FPS,False,cursor//U);tc.segment.start=ORIGIN

def validate_audio(aaf2,p,rows):
    # Independent typed serialization oracle for actual writer output.
    with aaf2.open(str(p),'r') as f:
        need(len(f.content.mobs)==3 and not len(f.content.essencedata)); comp,=list(f.content.compositionmobs()); sound,tc=comp.slots
        need(sound.media_kind=='Sound' and sound.origin==0 and sound.edit_rate==48000 and type(sound.segment)is aaf2.components.Sequence)
        seq=sound.segment;parts=iter(seq.components);cursor=0;masters=set()
        for at,src,span in rows:
            if at*U>cursor:
                gap=next(parts);need(type(gap)is aaf2.components.Filler and gap.length==at*U-cursor and gap.media_kind=='Sound')
            c=next(parts);need(type(c)is aaf2.components.SourceClip and c.media_kind=='Sound' and (c.start,c.length)==(src*U,span*U))
            master=c.mob;masters.add(str(master.mob_id));ms,=master.slots;link=ms.segment;source=link.mob;ss,=source.slots
            need(link.start==0 and link.length==TOTAL and ss.edit_rate==ms.edit_rate==48000 and c.slot_id==ms.slot_id and link.slot_id==ss.slot_id and type(ss.segment)is aaf2.components.Filler and ss.segment.length==TOTAL and type(source.descriptor)is aaf2.essence.ImportDescriptor)
            cursor=(at+span)*U
        need(next(parts,None)is None and seq.length==cursor and len(masters)==1 and tc.media_kind=='Timecode' and tc.edit_rate==FPS and tc.segment.start==ORIGIN and tc.segment.drop is False and tc.segment.length==cursor//U)

def inspect_audio(inspect,aaf2,p,rows):
    inspect.container_bounds(p);doc=inspect.offline_document(aaf2,p);track=doc['tracks']['audio']
    need(doc['fps']==FPS and doc['audioOnly'] is True and doc['compositionStartFrame']==ORIGIN and set(doc['tracks'])=={'audio'} and doc['length']==rows[-1][0]+rows[-1][2]);need(track['editRate']==[48000,1] and track['unit']==U and track['sourceTotal']==TOTAL)
    need(track['cuts']==[{'offset':a*U,'sourceStart':b*U,'length':c*U} for a,b,c in rows]);return doc

def location(f,name):
    c,=list(f.content.compositionmobs());s,tc=c.slots;clip=next(x for x in s.segment.components if x.media_kind=='Sound' and type(x).__name__=='SourceClip');m,=clip.mob.slots;src,=m.segment.mob.slots
    return {'record':s,'master':m,'source':src,'timecode':tc}[name]

def main():
    # Exact mounted content only. Kernel security tests must pass before SDK
    # import or file fixture creation. Never install or discover other packages.
    need('aaf2' not in sys.modules and sys.path==['/usr/local/lib/python313.zip','/usr/local/lib/python3.13','/usr/local/lib/python3.13/lib-dynload'])
    sys.path.insert(0,str(ROOT));from aaf_linux_isolation import confine
    guards=confine();need(all(guards.values()))
    for name,pin in PINS.items():need(sha((ROOT/name).read_bytes())==pin)
    need(sha((META/'METADATA').read_bytes())=='3974d23d929e8ba4de0ec22bbc13d90295fe17a6e22a5420dcf4b0a54cce1e7f')
    sys.path.insert(0,str(SDK));import aaf2,aaf_inspect,aaf_export
    need(aaf2.__version__=='1.7.1' and Path(aaf2.__file__).is_relative_to(SDK/'aaf2'))
    original=SCRATCH/'original.aaf';typed_author(aaf2,original);raw=original.read_bytes();need(512<=len(raw)<=4*1024**2);validate_audio(aaf2,original,ROWS);inspect_audio(aaf_inspect,aaf2,original,ROWS)
    edited=((2,4,3),(7,11,3));out=SCRATCH/'edited.aaf';plan={'fps':25,'audioOnly':True,'compositionStartFrame':ORIGIN,'tracks':{'audio':{'sourceTotals':[TOTAL],'cuts':[[a*U,b*U,c*U,0] for a,b,c in edited]}}};aaf_export.write(aaf2,plan,str(out));validate_audio(aaf2,out,edited);inspect_audio(aaf_inspect,aaf2,out,edited)
    count=0
    for pos in ('record','master','source','timecode'):
        for key,value in (('PhysicalTrackNumber',2),('MarkIn',0),('MarkOut',10),('UserPos',1)):
            bad=SCRATCH/'mutated.aaf';bad.write_bytes(raw)
            with aaf2.open(str(bad),'rw') as f:location(f,pos)[key].value=value
            with aaf2.open(str(bad),'r') as f:need(location(f,pos).get(key,allkeys=False) is not None and location(f,pos).getvalue(key)==value)
            try:aaf_inspect.offline_document(aaf2,bad)
            except aaf_inspect.InspectorError as ex:need(str(ex)=='offline')
            else:raise RuntimeError('authored slot state accepted')
            bad.unlink();count+=1
    need(count==16 and original.read_bytes()==raw and set(SCRATCH.iterdir())=={original,out})
    # Cleanup only exact files. No actual user project/AAF SDK/host/media.
    original.unlink();out.unlink();need(not list(SCRATCH.iterdir()))
    print(json.dumps({'schema':'cut-studio.aaf-linux-typed-proof.v1','guard':guards,'independentAuthoredAudioOnly':True,'typedReexportExact':True,'typedRefusals':count,'hostVerified':False,'httpVerified':False,'nativeMacWorkerVerified':False,'mcpVerified':False,'qaCompleted':False},sort_keys=True))

if __name__=='__main__':main()
