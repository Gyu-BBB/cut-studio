"""Pure independent two-original audio-only AAF graph/plan, no SDK or media."""
import contextlib
import copy
import hashlib
import json
from fractions import Fraction
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

import aaf_export
import aaf_inspect
import aaf_relink
from qa.test_aaf_slot_state_loss import (
    Filler,Sequence,SourceClip,Timecode,Transition,OperationGroup,
    TimelineMobSlot,ImportDescriptor,CompositionMob,MasterMob,SourceMob,uid,slot,
)

U=1920
ORIGIN=375
TOTALS=(76800,48000)
# Distinct 1.6s and 1s original extent; canonical source order follows
# the first timeline use, not asset list order or Mob vector order.
CUTS=((1,5,3,0),(6,2,4,1),(12,20,3,0),(18,10,2,1))
SOURCE_IDS=('sound-long','sound-short')
SENTINEL=b'audio-only-two-source-graph-not-a-container'


def assets():
    return {aid:({'id':aid,'type':'audio','hasAudio':True,'name':aid+'.wav','duration':total/48000,
                  'aafMonoSource':True,'aafPcmSource':{'samples':total}},None)
            for aid,total in zip(SOURCE_IDS,TOTALS,strict=True)}


def validate(raw):
    from server import validate as native_validate
    return native_validate(raw,isolated_assets=assets())


def raw_project():
    return {'id':'audio-only-two','version':1,'name':'Two recordings','fps':25,'width':1280,'height':720,
            'assets':[{'id':i} for i in reversed(SOURCE_IDS)],'tracks':[{'id':'audio','type':'audio'}],
            'clips':[{'id':f'cut{i}','trackId':'audio','kind':'audio','assetId':SOURCE_IDS[index],
                      'start':at/25,'sourceIn':src/25,'duration':span/25}
                     for i,(at,src,span,index) in enumerate(CUTS)],
            'aafTimecode':{'fps':25,'startFrame':ORIGIN}}


def expected(rows=CUTS):
    return {'fps':25,'audioOnly':True,'compositionStartFrame':ORIGIN,
            'tracks':{'audio':{'sourceTotals':list(TOTALS),'cuts':[[a*U,s*U,n*U,i] for a,s,n,i in rows]}}}


def author():
    """Construct independent fake objects using documented AAF graph types."""
    comp=CompositionMob(mob_id=uid(1),slots=[]);sources=[];masters=[]
    for i,total in enumerate(TOTALS):
        terminal=Filler(media_kind='Sound',length=total)
        ss=slot(11+i,48000,'Sound',terminal)
        source=SourceMob(mob_id=uid(20+i),slots=[ss],descriptor=ImportDescriptor())
        link=SourceClip(media_kind='Sound',length=total,start=0,slot_id=ss.slot_id,mob_id=source.mob_id,mob=source)
        ms=slot(7+i,48000,'Sound',link)
        master=MasterMob(mob_id=uid(10+i),slots=[ms]);sources.append(source);masters.append(master)
    sequence=Sequence(media_kind='Sound',components=[],length=20*U);cursor=0
    for at,src,span,i in CUTS:
        if at>cursor:sequence.components.append(Filler(media_kind='Sound',length=(at-cursor)*U))
        master=masters[i]
        sequence.components.append(SourceClip(media_kind='Sound',length=span*U,start=src*U,
                                              slot_id=master.slots[0].slot_id,mob_id=master.mob_id,mob=master))
        cursor=at+span
    comp.slots=[slot(5,48000,'Sound',sequence),slot(9,25,'Timecode',Timecode(media_kind='Timecode',fps=25,drop=False,start=ORIGIN,length=20))]
    # Mob vector order is intentionally different from source use.
    objects=[comp,sources[1],masters[1],sources[0],masters[0]]
    module=types.ModuleType('aaf2')
    module.components=types.SimpleNamespace(Filler=Filler,Sequence=Sequence,SourceClip=SourceClip,
                                           Timecode=Timecode,Transition=Transition,OperationGroup=OperationGroup)
    module.essence=types.SimpleNamespace(ImportDescriptor=ImportDescriptor)
    module.mobs=types.SimpleNamespace(CompositionMob=CompositionMob,MasterMob=MasterMob,SourceMob=SourceMob)
    module.mobslots=types.SimpleNamespace(TimelineMobSlot=TimelineMobSlot)
    doc=types.SimpleNamespace(content=types.SimpleNamespace(mobs=objects,essencedata=[],compositionmobs=lambda:[comp]))
    module.open=lambda *a,**k:contextlib.nullcontext(doc)
    return module,comp,masters,sources,sequence,objects


def inspect_graph(module,bindings=False):
    with patch.dict(sys.modules,{'aaf2':module}):
        return aaf_inspect.offline_document(module,Path('/not-opened-synthetic'),bindings=bindings)


class NativeTwoSourcePure(unittest.TestCase):
    def test_native_plan_uses_first_cut_order_and_exact_original_handles(self):
        raw=raw_project();before=copy.deepcopy(raw)
        self.assertEqual(aaf_export.ready(raw,validate,audio_only=True),expected())
        self.assertEqual(raw,before)
        with self.assertRaises(aaf_export.ExportError):aaf_export.ready(raw,validate)
        for options in ({'paired_stereo':True},{'preserve_references':True}):
            with self.assertRaises(aaf_export.ExportError):aaf_export.ready(raw,validate,audio_only=True,**options)

    def test_plan_refuses_unknown_unused_reordered_and_shorter_source_overrun(self):
        for mutate in (
            lambda p:p['tracks']['audio']['sourceTotals'].append(48000),
            lambda p:p['tracks']['audio']['sourceTotals'].__setitem__(1,True),
            lambda p:p['tracks']['audio']['cuts'][0].__setitem__(3,1),
            lambda p:p['tracks']['audio']['cuts'][1].__setitem__(3,2),
            lambda p:p['tracks']['audio']['cuts'][1].__setitem__(1,25*U),
            lambda p:[r.__setitem__(3,0) for r in p['tracks']['audio']['cuts']],
            lambda p:p['tracks']['audio']['cuts'].append([21*U,0,U,0]),
            lambda p:p['tracks']['audio']['cuts'][1].__setitem__(0,2*U),
            lambda p:p['tracks']['audio']['cuts'][0].__setitem__(3,True),
            lambda p:p['tracks']['audio'].update(trackGainPpm=1000000)):
            bad=expected();mutate(bad)
            with self.assertRaises(aaf_export.ExportError):aaf_export.check_audio_only_plan(bad)
        for mutate in (
            lambda p:p['assets'].append({'id':SOURCE_IDS[0]}),
            lambda p:[c.update(assetId=SOURCE_IDS[0]) for c in p['clips']],
            lambda p:p['clips'][1].update(assetId='missing'),
            lambda p:p['clips'][1].update(sourceIn=24/25),
            lambda p:p['clips'][0].update(volume=.5),
            lambda p:p['clips'][0].update(audioFadeIn=.04),
            lambda p:p['clips'][0].update(start=.041),
            lambda p:p['tracks'][0].update(audioGainDb=1),
            lambda p:p['clips'].append(dict(p['clips'][0],id='extra'))):
            bad=raw_project();mutate(bad)
            with self.assertRaises(aaf_export.ExportError):aaf_export.ready(bad,validate,audio_only=True)

    def test_independent_graph_relink_edit_and_per_source_metadata(self):
        module,_,_,_,_,_=author()
        report=inspect_graph(module,bindings=True)
        self.assertEqual(report['fps'],25);self.assertEqual(report['length'],20)
        self.assertEqual(report['compositionStartFrame'],ORIGIN);self.assertTrue(report['audioOnly'])
        self.assertNotIn('referenceBindings',report)
        lane=report['tracks']['audio']
        self.assertEqual(lane,{'editRate':[48000,1],'unit':U,
            'sources':[{'key':f'audio-{i+1}','sourceTotal':total} for i,total in enumerate(TOTALS)],
            'cuts':[{'offset':a*U,'length':n*U,'sourceStart':s*U,'sourceKey':f'audio-{i+1}'} for a,s,n,i in CUTS]})
        mapping={'audio-1':SOURCE_IDS[0],'audio-2':SOURCE_IDS[1]}
        revision=hashlib.sha256(SENTINEL).hexdigest()
        def read_asset(aid):
            try:return copy.deepcopy(assets()[aid])
            except KeyError:raise FileNotFoundError from None
        def parser(body,*,offline=False,bindings=False):
            self.assertEqual(body,SENTINEL);self.assertTrue(offline and bindings)
            return inspect_graph(module,bindings=True)
        with patch.object(aaf_inspect,'inspect',side_effect=parser):
            doc=aaf_relink.relink(SENTINEL,'','','1280x720',revision,read_asset,validate,source_map=json.dumps(mapping))
            self.assertEqual(aaf_export.ready(doc,validate,audio_only=True),expected())
            doc['clips'][2].update(start=11/25,sourceIn=21/25,duration=4/25)
            edited=(CUTS[0],CUTS[1],(11,21,4,0),CUTS[3])
            self.assertEqual(aaf_export.ready(validate(doc),validate,audio_only=True),expected(edited))
            for wrong in ({'audio-1':SOURCE_IDS[1],'audio-2':SOURCE_IDS[0]},
                          {'audio-1':SOURCE_IDS[0],'audio-2':SOURCE_IDS[0]},
                          {'audio-1':SOURCE_IDS[0]}, {'audio-1':SOURCE_IDS[0],'audio-2':'missing'}):
                with self.assertRaises(aaf_inspect.InspectorError):
                    aaf_relink.relink(SENTINEL,'','','1280x720',revision,read_asset,validate,source_map=json.dumps(wrong))
            def not_mono(aid):
                result,path=read_asset(aid);result['aafMonoSource']=False;return result,path
            with self.assertRaises(aaf_inspect.InspectorError):
                aaf_relink.relink(SENTINEL,'','','1280x720',revision,not_mono,validate,source_map=json.dumps(mapping))

    def test_independent_graph_refusals(self):
        for mutate in (
            lambda comp,masters,sources,seq,objects:seq.components[-1].__setattr__('start',25*U),
            lambda comp,masters,sources,seq,objects:seq.components[-1].__setattr__('slot_id',7),
            lambda comp,masters,sources,seq,objects:seq.components[-1].props.update(ChannelIDs=[1]),
            lambda comp,masters,sources,seq,objects:sources[1].descriptor.props.update(Locator=[object()]),
            lambda comp,masters,sources,seq,objects:masters[1].slots[0].props.update(MarkIn=0),
            lambda comp,masters,sources,seq,objects:comp.slots[-1].segment.__setattr__('drop',True),
            lambda comp,masters,sources,seq,objects:seq.components.append(copy.deepcopy(seq.components[-1])),
            lambda comp,masters,sources,seq,objects:objects.extend([copy.deepcopy(masters[0]),copy.deepcopy(sources[0])] ),
            lambda comp,masters,sources,seq,objects:seq.components.append(Filler(media_kind='Sound',length=U))):
            module,comp,masters,sources,seq,objects=author()
            mutate(comp,masters,sources,seq,objects)
            with self.assertRaises(aaf_inspect.InspectorError):inspect_graph(module)


# Independent in-memory AAF writer adapter. No real AAF format, SDK, or I/O;
# each created Mob/slot/clip is recorded for a separate exact graph oracle.
class WriteMob:
    def __init__(self,kind,name):self.kind=kind;self.name=name;self.slots=[]
    def create_timeline_slot(self,clock,slot_id=None):
        result=types.SimpleNamespace(slot_id=len(self.slots)+1 if slot_id is None else slot_id,clock=clock)
        self.slots.append(result);return result
    def create_source_clip(self,slot_id,start,length):
        return types.SimpleNamespace(kind='sourceclip',mob=self,slot_id=slot_id,start=start,length=length)
class WriteSequence:
    def __init__(self,media_kind):self.media_kind=media_kind;self.components=[];self.length=0
    def __getitem__(self,key):
        if key!='Components':raise AssertionError(key)
        class Components:
            def __init__(self,owner):self.owner=owner
            @property
            def value(self):return self.owner.components
            @value.setter
            def value(self,v):self.owner.components=v
        return Components(self)


class WriterPure(unittest.TestCase):
    def test_exact_two_master_two_source_graph_with_hard_cuts(self):
        records=[]
        make=types.SimpleNamespace(
            CompositionMob=lambda n:WriteMob('composition',n),
            MasterMob=lambda n:WriteMob('master',n),
            SourceMob=lambda n:WriteMob('source',n),
            ImportDescriptor=lambda:types.SimpleNamespace(kind='offline'),
            Filler=lambda k,n:types.SimpleNamespace(kind='filler',media_kind=k,length=n),
            Sequence=lambda media_kind:WriteSequence(media_kind),
            Timecode=lambda fps,drop,length:types.SimpleNamespace(kind='timecode',fps=fps,drop=drop,length=length))
        file=types.SimpleNamespace(create=make,content=types.SimpleNamespace(mobs=records))
        adapter=types.SimpleNamespace(open=lambda target,mode:contextlib.nullcontext(file))
        aaf_export.write(adapter,expected(),Path('/not-opened-synthetic'))
        comp,source0,master0,source1,master1=records
        self.assertEqual([r.kind for r in records],['composition','source','master','source','master'])
        self.assertEqual(len(comp.slots),2)
        for source,master,total in zip((source0,source1),(master0,master1),TOTALS,strict=True):
            ss,=source.slots;ms,=master.slots
            self.assertEqual((ss.clock,ss.segment.kind,ss.segment.length,ms.clock),(48000,'filler',total,48000))
            self.assertEqual(source.descriptor.kind,'offline')
            self.assertIs(ms.segment.mob,source)
            self.assertEqual((ms.segment.slot_id,ms.segment.start,ms.segment.length),(ss.slot_id,0,total))
        sound,tc=comp.slots
        self.assertEqual((sound.clock,sound.segment.media_kind,sound.segment.length),(48000,'sound',20*U))
        parts=iter(sound.segment.components);cursor=0
        for at,src,span,index in CUTS:
            if at>cursor:
                gap=next(parts);self.assertEqual((gap.kind,gap.length),('filler',(at-cursor)*U))
            entry=next(parts)
            self.assertIs(entry.mob,(master0,master1)[index])
            self.assertEqual((entry.start,entry.length),(src*U,span*U));cursor=at+span
        self.assertIsNone(next(parts,None));self.assertEqual((tc.clock,tc.segment.fps,tc.segment.start,tc.segment.drop,tc.segment.length),(25,25,ORIGIN,False,20))


if __name__=='__main__':unittest.main()
