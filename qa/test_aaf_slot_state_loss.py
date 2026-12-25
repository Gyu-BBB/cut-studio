"""Exact AAF authored slot/descriptor loss guards; pure mock graph tests.

The fake objects exercise offline_document itself without any worker, AAF
I/O, media, host, or live editor. Optional independent typed witness source
at the end is intentionally not launched in the light pure suite.
"""
import contextlib
from fractions import Fraction
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import aaf_inspect
import aaf_stereo

BASE='urn:smpte:umid:060a2b34.01010101.01010f00.13000000.060e2b34.7f7f2a80.4fa5c20f.'


class Fields:
    def __init__(self,**fields):self.props={};self.__dict__.update(fields)
    def get(self,k,allkeys=False):return self.props.get(k)
    def getvalue(self,k):return self.props.get(k)
    def keys(self):return set(self.base_keys)|self.props.keys()


class Filler(Fields):base_keys=('ObjClass','DataDefinition','Length')
class Sequence(Fields):base_keys=('ObjClass','DataDefinition','Length','Components')
class SourceClip(Fields):base_keys=('ObjClass','DataDefinition','Length','SourceID','SourceMobSlotID','StartTime')
class Timecode(Fields):pass
class Transition(Fields):pass
class OperationGroup(Fields):pass
class TimelineMobSlot(Fields):pass
class ImportDescriptor(Fields):pass
class CompositionMob(Fields):pass
class MasterMob(Fields):pass
class SourceMob(Fields):pass


def uid(n):return BASE+f'{n:08x}'


def slot(ident,clock,kind,segment):
    return TimelineMobSlot(slot_id=ident,edit_rate=Fraction(clock,1),origin=0,media_kind=kind,segment=segment)


def graph(audio_only=False):
    """Independent constructed ordinary mono or audio-only object graph."""
    comp=CompositionMob(mob_id=uid(1),slots=[])
    mobs=[comp];locations={'composition':comp}
    for n,(kind,clock,total,span,source_start) in enumerate((('video',25,25,10,2),('audio',48000,48000,19200,3840)),1):
        if audio_only and kind=='video':continue
        media='Picture' if kind=='video' else 'Sound'
        terminal=Filler(media_kind=media,length=total)
        ss=slot(11,clock,media,terminal)
        source=SourceMob(mob_id=uid(10*n),slots=[ss],descriptor=ImportDescriptor())
        link=SourceClip(media_kind=media,length=total,start=0,slot_id=11,mob_id=source.mob_id,mob=source)
        ms=slot(7,clock,media,link)
        master=MasterMob(mob_id=uid(10*n+1),slots=[ms])
        cut=SourceClip(media_kind=media,length=span,start=source_start,slot_id=7,mob_id=master.mob_id,mob=master)
        seq=Sequence(media_kind=media,length=span,components=[cut])
        record=slot(n,clock,media,seq)
        comp.slots.append(record);mobs.extend((master,source))
        locations.update({kind+'-record':record,kind+'-master':ms,kind+'-source':ss,
                          kind+'-descriptor':source.descriptor})
    stamp=Timecode(media_kind='Timecode',fps=25,drop=False,start=0,length=10)
    tc=slot(9,25,'Timecode',stamp);comp.slots.append(tc);locations['timecode']=tc
    module=types.ModuleType('aaf2')
    module.components=types.SimpleNamespace(Filler=Filler,Sequence=Sequence,SourceClip=SourceClip,
                                           Timecode=Timecode,Transition=Transition,OperationGroup=OperationGroup)
    module.essence=types.SimpleNamespace(ImportDescriptor=ImportDescriptor)
    module.mobs=types.SimpleNamespace(CompositionMob=CompositionMob,MasterMob=MasterMob,SourceMob=SourceMob)
    module.mobslots=types.SimpleNamespace(TimelineMobSlot=TimelineMobSlot)
    doc=types.SimpleNamespace(content=types.SimpleNamespace(mobs=mobs,essencedata=[],compositionmobs=lambda:[comp]))
    module.open=lambda *a,**k:contextlib.nullcontext(doc)
    return module,locations


def inspect(module):
    with patch.dict(sys.modules,{'aaf2':module}):
        return aaf_inspect.offline_document(module,Path('/not-opened-synthetic'))


def check(ok):
    if not ok:raise aaf_inspect.InspectorError('offline')


class SlotLossPure(unittest.TestCase):
    def test_canonical_absence_and_empty_aux_vectors_still_accepted(self):
        for audio_only in (False,True):
            module,loc=graph(audio_only)
            report=inspect(module)
            self.assertEqual((report['fps'],report['length']),(25,10))
            self.assertEqual(set(report['tracks']),{'audio'} if audio_only else {'video','audio'})
            self.assertEqual(report.get('audioOnly',False),audio_only)
            for name in tuple(loc):
                if name.endswith('descriptor'):loc[name].props.update(Locator=[],SubDescriptors=[])
            self.assertEqual(inspect(module),report)

    def test_authored_slot_routing_selection_and_playhead_refused_in_all_ordinary_positions(self):
        for audio_only in (False,True):
            _,locations=graph(audio_only)
            slots=[k for k in locations if k=='timecode' or k.endswith(('-record','-master','-source'))]
            for location in slots:
                for key,value in (('PhysicalTrackNumber',2),('MarkIn',0),('MarkOut',10),('UserPos',1)):
                    with self.subTest(audio_only=audio_only,location=location,key=key):
                        module,loc=graph(audio_only)
                        loc[location].props[key]=value
                        with self.assertRaisesRegex(aaf_inspect.InspectorError,'^offline$'):inspect(module)

    def test_nonempty_descriptor_and_alternate_rendering_refused(self):
        for audio_only in (False,True):
            _,locations=graph(audio_only)
            for location in (k for k in locations if k.endswith('descriptor')):
                for key in ('Locator','SubDescriptors'):
                    module,loc=graph(audio_only);loc[location].props[key]=[object()]
                    with self.assertRaisesRegex(aaf_inspect.InspectorError,'^offline$'):inspect(module)
            module,loc=graph(audio_only)
            loc['composition'].props['Rendering']=uid(33)
            with self.assertRaisesRegex(aaf_inspect.InspectorError,'^offline$'):inspect(module)

    def test_matched_stereo_channel_rules_unchanged_and_unknown_state_refused(self):
        for lane in (1,2):
            s=TimelineMobSlot();s.props['PhysicalTrackNumber']=lane
            aaf_stereo.check_slot_state(s,check,physical_track=lane)
            for change in ({'PhysicalTrackNumber':3-lane},{'PhysicalTrackNumber':True},
                           {'MarkIn':0},{'MarkOut':1920},{'UserPos':1920}):
                bad=TimelineMobSlot();bad.props.update(s.props,**change)
                with self.assertRaises(aaf_inspect.InspectorError):
                    aaf_stereo.check_slot_state(bad,check,physical_track=lane)
            bad=TimelineMobSlot()
            with self.assertRaises(aaf_inspect.InspectorError):
                aaf_stereo.check_slot_state(bad,check,physical_track=lane)
        descriptor=Fields();aaf_stereo.check_offline_descriptor(descriptor,check)
        descriptor.props.update(Locator=[],SubDescriptors=[])
        aaf_stereo.check_offline_descriptor(descriptor,check)
        descriptor.props['SubDescriptors']=[object()]
        with self.assertRaises(aaf_inspect.InspectorError):
            aaf_stereo.check_offline_descriptor(descriptor,check)


# Typed witness source for separate lightweight pinned-worker validation,
# NOT executed by the pure suite. Only pre-existing metadata-only AAF bytes.
MUTATE="""
import sys,aaf2
assert aaf2.__version__=='1.7.1'
where,key=sys.argv[2:]
with aaf2.open(sys.argv[1],'rw') as f:
    comp=next(f.content.compositionmobs())
    sound=next(s for s in comp.slots if s.media_kind=='Sound')
    tc=next(s for s in comp.slots if s.media_kind=='Timecode')
    cut=next(c for c in sound.segment.components if type(c) is aaf2.components.SourceClip)
    master=cut.mob.slots[0];source=master.segment.mob.slots[0]
    target={'record':sound,'master':master,'source':source,'timecode':tc}[where]
    assert key in ('PhysicalTrackNumber','MarkIn','MarkOut','UserPos')
    target[key].value=0 if key=='MarkIn' else 2
"""


@unittest.skipUnless(os.environ.get('CUT_STUDIO_QA_AAF_SLOT_STATE_TYPED')=='1' and
                     os.environ.get('CUT_STUDIO_AAF_PYTHON'),'explicit pinned metadata worker opt-in only')
class SlotLossTypedWitness(unittest.TestCase):
    def test_exact_authored_slot_fields_refused_before_relink_selection(self):
        import aaf_export
        import aaf_relink
        import hashlib
        from unittest.mock import Mock
        worker=os.environ['CUT_STUDIO_AAF_PYTHON']
        for audio_only in (False,True):
            plan={'fps':25,'tracks':{'audio':{'sourceTotals':[48000],'cuts':[[0,3840,19200,0]]}}}
            if audio_only:plan['audioOnly']=True
            else:plan['tracks']['video']={'sourceTotals':[25],'cuts':[[0,2,10,0]]}
            raw=aaf_export.export(plan)
            self.assertEqual(aaf_relink.check(raw).get('audioOnly',False),audio_only)
            # Mock traversal covers every combination, while the optional
            # typed worker witness checks four representative positions.
            cases=(('record','PhysicalTrackNumber'),('master','MarkIn'),
                   ('source','MarkOut'),('timecode','UserPos'))
            for where,key in cases:
                with self.subTest(audio_only=audio_only,where=where,key=key),tempfile.TemporaryDirectory() as root:
                    p=Path(root)/'changed.aaf';p.write_bytes(raw)
                    subprocess.run([worker,'-I','-B','-c',MUTATE,str(p),where,key],cwd=root,
                        env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},capture_output=True,timeout=5,check=True)
                    changed=p.read_bytes();self.assertNotEqual(changed,raw)
                    read=Mock();validate=Mock()
                    with self.assertRaisesRegex(aaf_inspect.InspectorError,'^offline$'):
                        aaf_relink.check(changed)
                    with self.assertRaisesRegex(aaf_inspect.InspectorError,'^offline$'):
                        aaf_relink.relink(changed,'' if audio_only else 'v','a','1280x720',
                            hashlib.sha256(changed).hexdigest(),read,validate)
                    read.assert_not_called();validate.assert_not_called()
                    self.assertEqual(p.read_bytes(),changed)


if __name__=='__main__':unittest.main()
