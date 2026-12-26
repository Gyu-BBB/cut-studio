"""Read-only AAF structural diagnostics in an opt-in isolated Python worker."""
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import threading

# The worker uses -I. Load only its named, app-owned sibling rather than extending sys.path.
from importlib.util import module_from_spec, spec_from_file_location
_gain_spec=spec_from_file_location('cut_studio_aaf_gain',Path(__file__).with_name('aaf_gain.py'))
aaf_gain=module_from_spec(_gain_spec)
_gain_spec.loader.exec_module(aaf_gain)
_stereo_spec=spec_from_file_location('cut_studio_aaf_stereo',Path(__file__).with_name('aaf_stereo.py'))
aaf_stereo=module_from_spec(_stereo_spec)
_stereo_spec.loader.exec_module(aaf_stereo)

MAX_BYTES=4*1024**2
MAX_MOBS=512
MAX_TRACKS=32
MAX_PARTS=256
CFBF=b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'
PIN='1.7.1'
OFFLINE_MAX_CUTS={'video':4,'audio':4}
OFFLINE_PAIRED_MAX_CUTS={'video':2,'audio':4}
OFFLINE_MAX_SOURCES=2
OFFLINE_AUDIO_ONLY_MAX_SOURCES=2
OFFLINE_AUDIO_ONLY_MAX_CUTS=4
LOCK=threading.BoundedSemaphore(1)
UMID=re.compile(r'urn:smpte:umid:[0-9a-f]{8}(?:\.[0-9a-f]{8}){7}')


class InspectorError(ValueError):
    pass


def inspect(data, *, offline=False, bindings=False,audio_only_gain=False):
    if type(audio_only_gain) is not bool or audio_only_gain and not offline:raise InspectorError('offline')
    if not LOCK.acquire(blocking=False):raise InspectorError('limit')
    try:return inspect_one(data,offline=offline,bindings=bindings,**({"audio_only_gain":True} if audio_only_gain else {}))
    finally:LOCK.release()


def inspect_one(data, *, offline=False, bindings=False,audio_only_gain=False):
    if type(audio_only_gain) is not bool or audio_only_gain and not offline:raise InspectorError('offline')
    if not data.startswith(CFBF) or not 512<=len(data)<=MAX_BYTES:
        raise InspectorError('format')
    configured=os.environ.get('CUT_STUDIO_AAF_PYTHON')
    if not configured:raise InspectorError('parser')
    python=Path(configured)
    if not python.is_absolute() or not python.is_file():raise InspectorError('parser')
    with tempfile.TemporaryDirectory(prefix='cut-aaf-inspect-') as d:
        p=Path(d)/'document.aaf';p.write_bytes(data)
        try:
            job=subprocess.run([str(python),'-I','-B',str(Path(__file__).resolve()),str(p),*(['--offline-audio-only-gain-bindings'] if audio_only_gain and bindings else ['--offline-audio-only-gain'] if audio_only_gain else ['--offline-bindings'] if offline and bindings else ['--offline'] if offline else [])],cwd=d,
                env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},capture_output=True,timeout=5)
        except (OSError,subprocess.TimeoutExpired) as exc:
            raise InspectorError('limit') from exc
        if job.returncode or not 0<len(job.stdout)<=196_608:raise InspectorError('structure')
        try:answer=json.loads(job.stdout)
        except ValueError as exc:raise InspectorError('structure') from exc
        if type(answer) is not dict:raise InspectorError('structure')
        if answer.get('reason') in ('parser','limit','composition','structure','offline'):raise InspectorError(answer['reason'])
        if answer.get('mode')!=('offline-cuts' if offline else 'inspect-only'):raise InspectorError('structure')
        if audio_only_gain and answer.get('audioOnlyGain') is not True or not audio_only_gain and 'audioOnlyGain' in answer:raise InspectorError('structure')
        return answer


def bounded(n,lo=0,hi=2**31-1):
    if type(n) is not int or not lo<=n<=hi:raise InspectorError('structure')
    return n


def rate(r):
    return [bounded(r.numerator,1,1_000_000),bounded(r.denominator,1,100_000)]


def uid(m):
    if m is None:raise InspectorError('structure')
    name=str(m)
    if not UMID.fullmatch(name):raise InspectorError('structure')
    return name


def container_bounds(p):
    # Check declared sizes against the physical bounded file before reading property streams.
    from aaf2.cfb import CompoundFileBinary
    with open(p,'rb') as f:
        header=f.read(512)
        file_size=os.fstat(f.fileno()).st_size
        if len(header)!=512 or header[:8]!=CFBF:raise InspectorError('format')
        order,sector,mini=struct.unpack_from('<HHH',header,28)
        if order!=0xfffe or sector not in (9,12) or mini!=6:raise InspectorError('structure')
        sector_size=1<<sector
        sectors=file_size//sector_size-1
        if sectors<1 or file_size%sector_size:raise InspectorError('structure')
        if any(struct.unpack_from('<I',header,offset)[0]>sectors for offset in (40,44,64,72)):
            raise InspectorError('structure')
        f.seek(0)
        compound=CompoundFileBinary(f,'rb')
        for sid in compound.dir_fat_chain:
            if not 0<=sid<sectors:raise InspectorError('structure')
            wire=compound.read_sector_data(sid)
            if len(wire)!=sector_size:raise InspectorError('structure')
            for off in range(0,sector_size,128):
                if wire[off+66] in (2,5) and struct.unpack_from('<Q',wire,off+120)[0]>file_size:
                    raise InspectorError('limit')


def document(aaf2,p):
    import aaf2.components as components
    import aaf2.mobslots as mobslots
    import aaf2.mobs as mobs
    with aaf2.open(p,'r') as f:
        if len(f.content.mobs)>MAX_MOBS:raise InspectorError('limit')
        comps=list(f.content.compositionmobs())
        if len(comps)!=1:raise InspectorError('composition')
        comp=comps[0]
        if len(comp.slots)>MAX_TRACKS:raise InspectorError('limit')
        tracks=[]; total=MAX_PARTS
        def ref_info(clip):
            id_=uid(clip.mob_id); slot=bounded(clip.slot_id,hi=2**32-1)
            result={'mobId':id_,'slotId':slot,'start':bounded(clip.start,-2**31),'editRate':None,'locatorPresent':None}
            # Get only metadata from mob slots. We never dereference locator
            # objects or read their string properties, and never open media.
            node=clip.mob; seen=set()
            for depth in range(4):
                if node is None or (key:=(uid(node.mob_id),slot)) in seen:break
                seen.add(key)
                if len(node.slots)>MAX_TRACKS:break
                source_slot=next((n for n in node.slots if n.slot_id==slot),None)
                if depth==0 and isinstance(source_slot,mobslots.TimelineMobSlot):
                    result['editRate']=rate(source_slot.edit_rate)
                if isinstance(node,mobs.SourceMob):
                    desc=node.descriptor
                    if desc is not None:
                        prop=desc.get('Locator')
                        result['locatorPresent']=bool(len(prop)) if prop is not None else False
                    break
                next_clip=source_slot.segment if source_slot is not None else None
                if not isinstance(next_clip,components.SourceClip):break
                slot=bounded(next_clip.slot_id,hi=2**32-1);node=next_clip.mob
            return result
        for slot in comp.slots:
            s={'id':bounded(slot.slot_id,hi=2**32-1),'kind':'other','editRate':None,'origin':None,'length':None,'status':'unsupported','cuts':[]}
            tracks.append(s)
            if not isinstance(slot,mobslots.TimelineMobSlot):continue
            segment=slot.segment
            medium=slot.media_kind
            if medium in ('Picture','Sound','Timecode'):s['kind']=medium.lower()
            s.update(editRate=rate(slot.edit_rate),origin=bounded(slot.origin,-2**31),length=bounded(segment.length))
            if medium=='Timecode' and isinstance(segment,components.Timecode):
                s.update(status='timecode',timecode={'start':bounded(segment.start,-2**31),
                    'nominalFps':bounded(segment.fps,1,120),'drop':segment.drop is True})
                continue
            if medium not in ('Picture','Sound'):continue
            if isinstance(segment,components.Sequence):
                if len(segment.components)>total:raise InspectorError('limit')
                parts=list(segment.components)
            else:parts=[segment]
            total-=len(parts)
            if total<0:raise InspectorError('limit')
            # Transitions overlap timeline time. Never report fabricated
            # cumulative positions after an unknown component on this track.
            if not all(type(z) in (components.Filler,components.SourceClip) and z.media_kind==medium for z in parts):continue
            at=0;cuts=[]
            for part in parts:
                length=bounded(part.length)
                if isinstance(part,components.SourceClip) and length:
                    cuts.append({'offset':at,'length':length,'source':ref_info(part)})
                at=bounded(at+length)
            if at==s['length']:
                s.update(status='cuts',cuts=cuts)
        return {'mode':'inspect-only','compositionId':uid(comp.mob_id),'tracks':tracks}


def offline_document(aaf2,p,*,bindings=False,audio_only_gain=False):
    from aaf2 import components as c, essence as e, mobs as m, mobslots as slots
    with aaf2.open(p,'r') as f:
        if len(f.content.mobs) not in (3,5,7,9) or len(f.content.essencedata):
            raise InspectorError('offline')
        comp=list(f.content.compositionmobs())
        if len(comp)!=1 or len(comp[0].slots) not in (2,3,4):raise InspectorError('offline')
        composition=comp[0]
        slots_list=list(composition.slots)
        paired_stereo=len(slots_list)==4
        audio_only=len(slots_list)==2
        if not audio_only and len(f.content.mobs) not in (5,7,9):raise InspectorError('offline')
        limits={'audio':OFFLINE_AUDIO_ONLY_MAX_CUTS} if audio_only else OFFLINE_PAIRED_MAX_CUTS if paired_stereo else OFFLINE_MAX_CUTS
        def check(ok):
            if not ok:raise InspectorError('offline')
        order=None
        check(type(audio_only_gain) is bool and (not audio_only_gain or audio_only))
        if audio_only:
            check(len(f.content.mobs) in (3,5) and all(type(s) is slots.TimelineMobSlot for s in slots_list))
            sound,tc=slots_list
            check(sound.media_kind=='Sound' and tc.media_kind=='Timecode')
            picture=None
        elif paired_stereo:
            # Stereo channel order has separate semantics; leave its
            # existing exact Picture, L/R, Timecode path unchanged.
            picture,sound,tc=slots_list[0],slots_list[1],slots_list[-1]
        else:
            # A CompositionMob's slot vector need not use picture first.
            # Only the ordinary exactly-one-lane-per-kind arrangement is
            # order-independent; never infer a lane from rate or position.
            check(all(type(s) is slots.TimelineMobSlot for s in slots_list))
            kinds=[s.media_kind for s in slots_list]
            check(set(kinds)=={'Picture','Sound','Timecode'})
            by_kind=dict(zip(kinds,slots_list,strict=True))
            picture,sound,tc=(by_kind[k] for k in ('Picture','Sound','Timecode'))
            if kinds!=['Picture','Sound','Timecode']:
                order=[k.lower() for k in kinds]
        # All offline lanes have the same lossless-cut contract. Native
        # relink cannot preserve AAF default fades, alternate rendering,
        # clip fades or channel routing. A rendering reference is not
        # substituted for the explicit composition cut graph.
        check(all(composition.get(k,allkeys=False) is None for k in ('DefaultFadeLength','DefFadeType','DefFadeEditUnit','Rendering')))
        check(len({s.slot_id for s in slots_list})==len(slots_list))
        def clean_source_clip(clip,kind):
            check(type(clip) is c.SourceClip and clip.media_kind==kind and
                  all(clip.get(k,allkeys=False) is None for k in aaf_stereo.CHANNEL_FIELDS))
            if audio_only:check(set(clip.keys())<={'ObjClass','DataDefinition','Length','SourceID','SourceMobSlotID','StartTime'})
        fps=rate(tc.edit_rate)[0] if audio_only else rate(picture.edit_rate)[0] if type(picture) is slots.TimelineMobSlot else 0
        check(fps==25 if audio_only else fps in (24,25,30))
        metas={}
        identity={}
        trailing={}
        direct=[]
        wrapped={}
        seen={uid(composition.mob_id)}
        lanes=[] if audio_only else [(picture,'video','Picture',fps)]
        if not paired_stereo:lanes.append((sound,'audio','Sound',48_000))
        for slot,key,kind,clock in lanes:
            check(type(slot) is slots.TimelineMobSlot and slot.origin==0 and rate(slot.edit_rate)==[clock,1])
            aaf_stereo.check_slot_state(slot,check)
            seq=slot.segment
            track_gain=None
            if type(seq) is c.OperationGroup:
                check(not audio_only and key=='audio' and seq.media_kind==kind)
                seq,track_gain=aaf_gain.unwrap(seq,check,track=True)
            # A standard ordinary timeline slot may hold one SourceClip
            # directly instead of a one-item Sequence. It still represents
            # one cut at offset zero. Reuse every source/timing/loss guard;
            # do not broaden the paired-stereo or track-gain structure.
            if not audio_only and not paired_stereo and track_gain is None and type(seq) is c.SourceClip:
                check(seq.media_kind==kind)
                parts=[seq]
                direct.append(key)
            else:
                check(type(seq) is c.Sequence and seq.media_kind==kind and 1<=len(seq.components)<=2*limits[key])
                if audio_only:check(set(seq.keys())<={'ObjClass','DataDefinition','Length','Components'})
                parts=list(seq.components)
            sources={}
            def source_segment(segment,child_type,stage,source_key):
                # Ordinary source-reference chain only: an exact one-item
                # Sequence is equivalent to its child, without an offset or
                # any timing operation. Refuse authored wrapper/child metadata
                # that the canonical native writer would silently drop.
                if not audio_only and not paired_stereo and type(segment) is c.Sequence:
                    check(segment.media_kind==kind and len(segment.components)==1 and
                          set(segment.keys())<={'ObjClass','DataDefinition','Length','Components'})
                    child=segment.components[0]
                    check(type(child) is child_type and child.media_kind==kind and
                          bounded(segment.length,1)==bounded(child.length,1))
                    allowed={'ObjClass','DataDefinition','Length'}
                    if child_type is c.SourceClip:allowed|={'SourceID','SourceMobSlotID','StartTime'}
                    check(set(child.keys())<=allowed)
                    wrapped.setdefault(source_key,[]).append(stage)
                    return child
                return segment
            def source_record(cut,ref):
                master=cut.mob
                check(type(master) is m.MasterMob and len(master.slots)==1 and uid(master.mob_id) not in seen)
                seen.add(uid(master.mob_id))
                ms=master.slots[0]
                check(type(ms) is slots.TimelineMobSlot and cut.slot_id==ms.slot_id and ms.origin==0 and rate(ms.edit_rate)==[clock,1])
                aaf_stereo.check_slot_state(ms,check)
                source_key=f'{key}-{len(sources)+1}'
                link=source_segment(ms.segment,c.SourceClip,'master',source_key)
                clean_source_clip(link,kind)
                check(link.start==0)
                source=link.mob
                check(type(source) is m.SourceMob and len(source.slots)==1 and uid(source.mob_id) not in seen)
                seen.add(uid(source.mob_id))
                ss=source.slots[0]
                desc=source.descriptor
                check(type(desc) is e.ImportDescriptor)
                aaf_stereo.check_offline_descriptor(desc,check)
                check(type(ss) is slots.TimelineMobSlot and link.slot_id==ss.slot_id and ss.origin==0 and rate(ss.edit_rate)==[clock,1])
                aaf_stereo.check_slot_state(ss,check)
                terminal=source_segment(ss.segment,c.Filler,'source',source_key)
                check(type(terminal) is c.Filler and terminal.media_kind==kind)
                if audio_only:check(set(terminal.keys())<={'ObjClass','DataDefinition','Length'})
                full=bounded(terminal.length,1)
                check(link.length==full and (not audio_only or full<=86400*48000))
                return {'key':f'{key}-{len(sources)+1}','sourceTotal':full,'slot':ms.slot_id,'id':ref,
                        'sourceSlot':ss.slot_id,'sourceMob':uid(source.mob_id)}
            unit=clock//fps
            check(clock%fps==0)
            cuts=[];cursor=0;gap=False;dissolve=None
            for item in parts:
                check(item.media_kind==kind)
                span=bounded(item.length,1)
                if type(item) is c.Filler:
                    check(not gap and dissolve is None and span%unit==0)
                    if audio_only:check(set(item.keys())<={'ObjClass','DataDefinition','Length'})
                    gap=True;cursor+=span;continue
                if type(item) is c.Transition:
                    check(not audio_only and key=='audio' and track_gain is None and dissolve is None and not gap and len(cuts)==1 and
                          'linearGainPpm' not in cuts[0] and 768<=span<=120*clock and
                          span%unit==0 and span<cuts[0]['length'])
                    aaf_gain.check_dissolve(item,check)
                    dissolve=span;cursor-=span
                    continue
                gain=None
                if type(item) is c.OperationGroup:
                    check((not audio_only or audio_only_gain) and key=='audio' and dissolve is None)
                    item,gain=(aaf_gain.unwrap_audio_only_clip(item,check) if audio_only else aaf_gain.unwrap(item,check))
                    check(track_gain is None or aaf_gain.exact_stack(track_gain,gain))
                clean_source_clip(item,kind)
                check(len(cuts)<limits[key])
                ref=uid(item.mob_id)
                if ref not in sources:
                    check(len(sources)<(OFFLINE_AUDIO_ONLY_MAX_SOURCES if audio_only else OFFLINE_MAX_SOURCES))
                    sources[ref]=source_record(item,ref)
                source=sources[ref]
                check(item.slot_id==source['slot'])
                start=bounded(item.start)
                check(start+span<=source['sourceTotal'] and start%unit==0 and span%unit==0)
                if dissolve is not None:check(len(cuts)==1 and span>dissolve)
                if key=='audio':check((cursor//unit)*1000%fps==0)
                cuts.append({'offset':cursor,'length':span,'sourceStart':start,'sourceKey':source['key']})
                if gain is not None:cuts[-1]['linearGainPpm']=gain
                cursor+=span;gap=False
            check(cuts and cursor==seq.length)
            if gap:
                # A shorter ordinary lane is implicitly blank after its last
                # cut in the native editor. Only admit an explicit final
                # Filler after at least one real cut; the composition-wide
                # check below ensures this does not extend project duration.
                check(not audio_only and not paired_stereo)
                last_cut=cuts[-1]['offset']+cuts[-1]['length']
                trailing[key]={'span':cursor-last_cut,'endFrame':cursor//unit}
            base={'editRate':[clock,1],'unit':unit}
            if dissolve is not None:
                check(len(cuts)==2)
                base['linearDissolveSamples']=dissolve
            if track_gain is not None:base['trackGainPpm']=track_gain
            # Private reference bindings follow the exact first-use order of
            # source keys. Expose none unless every reference in both lanes
            # qualifies. Keep the existing single-source dict wire shape.
            if (bindings and not audio_only and not paired_stereo and all(
                all(type(slot) is int and 0<slot<=65535 for slot in (source['slot'],source['sourceSlot']))
                and all(source[k].startswith('urn:smpte:umid:060a2b34.') for k in ('id','sourceMob'))
                for source in sources.values())):
                refs=[{'masterId':source['id'],'masterSlot':source['slot'],'sourceId':source['sourceMob'],
                       'sourceSlot':source['sourceSlot'],'span':source['sourceTotal']} for source in sources.values()]
                identity[key]=refs[0] if len(refs)==1 else refs
            if len(sources)==1:
                source=next(iter(sources.values()))
                plain=[{k:v for k,v in x.items() if k!='sourceKey'} for x in cuts]
                metas[key]={**base,'sourceTotal':source['sourceTotal'],'sourceId':source['id'],
                            **(plain[0] if len(plain)==1 else {'cuts':plain})}
            else:
                metas[key]={**base,'cuts':cuts,'sources':[{k:v for k,v in x.items() if k in ('key','sourceTotal')}
                                                           for x in sources.values()]}
        if audio_only_gain:
            check(any('linearGainPpm' in cut for cut in metas['audio'].get('cuts',[metas['audio']])))
        if paired_stereo:
            metas['audio']=aaf_stereo.inspect(slots_list[1:3],fps,seen,check,rate,bounded,uid,aaf_gain.unwrap,aaf_gain.exact_stack,aaf_gain.check_dissolve)
        check(len(seen)==len(f.content.mobs))
        ending=max((cuts[-1]['offset']+cuts[-1]['length'])//v['unit']
                   for v in metas.values() for cuts in [v.get('cuts',[v])])
        check(all(item['endFrame']<=ending for item in trailing.values()))
        check(0<ending<=1800*fps and type(tc) is slots.TimelineMobSlot and tc.origin==0 and rate(tc.edit_rate)==[fps,1])
        aaf_stereo.check_slot_state(tc,check)
        stamp=tc.segment
        check(type(stamp) is c.Timecode and stamp.fps==fps and stamp.drop is False and stamp.length==ending)
        start=bounded(stamp.start)
        check(start+ending<=86400*fps)
        return {'mode':'offline-cuts','fps':fps,'tracks':metas,'length':ending,
                **({'audioOnly':True} if audio_only else {}),
                **({'audioOnlyGain':True} if audio_only_gain else {}),
                **({'compositionStartFrame':start} if start else {}),
                **({'implicitTrailingFillers':{kind:item['span'] for kind,item in trailing.items()}} if trailing else {}),
                **({'directSourceClipLanes':direct} if direct else {}),
                **({'sourceSequenceWrappers':wrapped} if wrapped else {}),
                **({'compositionSlotOrder':order} if order else {}),
                **({'referenceBindings':identity} if set(identity)=={'video','audio'} else {})}


if __name__=='__main__':
    import resource
    try:
        resource.setrlimit(resource.RLIMIT_CPU,(3,3))
        import aaf2
        if aaf2.__version__!=PIN:raise InspectorError('parser')
        container_bounds(sys.argv[1])
        flags=sys.argv[2:]
        result=(offline_document(aaf2,sys.argv[1],bindings=flags in (['--offline-bindings'],['--offline-audio-only-gain-bindings']),
                audio_only_gain=flags in (['--offline-audio-only-gain'],['--offline-audio-only-gain-bindings']))
                if flags in (['--offline'],['--offline-bindings'],['--offline-audio-only-gain'],['--offline-audio-only-gain-bindings']) else document(aaf2,sys.argv[1]))
    except MemoryError:
        result={'reason':'limit'}
    except ImportError:
        result={'reason':'parser'}
    except InspectorError as exc:
        result={'reason':str(exc)}
    except Exception:
        result={'reason':'structure'}
    print(json.dumps(result,ensure_ascii=True,separators=(',',':')))
