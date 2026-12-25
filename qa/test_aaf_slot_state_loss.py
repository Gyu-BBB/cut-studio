"""Exact AAF authored slot/descriptor loss guards; pure mock graph tests.

The fake objects exercise offline_document itself without any worker, AAF
I/O, media, host, or live editor. The relink tests deliberately replace only
the external byte parser with this constructed graph; asset reads and the
project validator are instrumented fakes, not real asset registration.
"""
import contextlib
import hashlib
from fractions import Fraction
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch

import aaf_inspect
import aaf_stereo
import aaf_relink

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


# The adapter uses an exact literal sentinel rather than pretending a
# mock graph is an AAF byte stream. No pyaaf2 module, parser worker, file,
# or media is opened. The real relink preflight/selection control flow
# runs around the constructed offline graph.
SYNTHETIC=b'cut-studio/aaf-slot-state-not-a-container/v1'
REVISION=hashlib.sha256(SYNTHETIC).hexdigest()


def graph_adapter(module):
    def inspect_data(data,*,offline=False,bindings=False):
        if data!=SYNTHETIC or offline is not True or type(bindings) is not bool:
            raise AssertionError('unexpected adapter input')
        with patch.dict(sys.modules,{'aaf2':module}):
            return aaf_inspect.offline_document(module,Path('/not-opened-synthetic'),
                                                bindings=bindings)
    return inspect_data


class RelinkGraphPure(unittest.TestCase):
    def test_canonical_graph_preflight_and_selection_remain_exact(self):
        for audio_only in (False,True):
            with self.subTest(audio_only=audio_only):
                module,loc=graph(audio_only)
                for name,obj in loc.items():
                    if name.endswith('descriptor'):obj.props.update(Locator=[],SubDescriptors=[])
                def read(key):
                    if key=='v' and not audio_only:
                        return {'type':'video','hasAudio':False,
                                'rgbVideoSource':{'fps':25,'frames':25}},None
                    if key=='a':
                        return {'type':'audio','hasAudio':True,'aafMonoSource':True,
                                'aafPcmSource':{'samples':48000}},None
                    raise AssertionError('unexpected asset')
                read_asset=Mock(side_effect=read)
                validate=Mock(side_effect=lambda doc:doc)
                with patch.object(aaf_inspect,'inspect',side_effect=graph_adapter(module)):
                    checked=aaf_relink.check(SYNTHETIC)
                    self.assertEqual((checked['fps'],checked['length'],checked['revision']),
                                     (25,10,REVISION))
                    out=aaf_relink.relink(SYNTHETIC,'' if audio_only else 'v','a','1280x720',
                                        REVISION,read_asset,validate)
                actual=[(c['kind'],c['assetId'],c['start'],c['duration'],c['sourceIn']) for c in out['clips']]
                expected=[('audio','a',0,0.4,0.08)]
                if not audio_only:expected.insert(0,('video','v',0,0.4,0.08))
                self.assertEqual(actual,expected)
                self.assertEqual(read_asset.call_count,1 if audio_only else 2)
                validate.assert_called_once()

    def test_authored_state_refused_before_any_relink_asset_or_validator(self):
        for audio_only in (False,True):
            _,locations=graph(audio_only)
            slot_locations=[k for k in locations if k=='timecode' or
                            k.endswith(('-record','-master','-source'))]
            cases=[(loc,field,value) for loc in slot_locations
                   for field,value in (('PhysicalTrackNumber',2),('MarkIn',0),
                                       ('MarkOut',10),('UserPos',1))]
            cases += [(loc,field,[object()]) for loc in locations if loc.endswith('descriptor')
                      for field in ('Locator','SubDescriptors')]
            cases += [('composition','Rendering',uid(33))]
            for loc,field,value in cases:
                with self.subTest(audio_only=audio_only,loc=loc,field=field):
                    module,objects=graph(audio_only)
                    objects[loc].props[field]=value
                    read_asset=Mock();validate=Mock();post_check=Mock()
                    with patch.object(aaf_inspect,'inspect',side_effect=graph_adapter(module)):
                        with self.assertRaisesRegex(aaf_inspect.InspectorError,'^offline$'):
                            aaf_relink.check(SYNTHETIC)
                        with self.assertRaisesRegex(aaf_inspect.InspectorError,'^offline$'):
                            aaf_relink.relink(SYNTHETIC,'' if audio_only else 'v','a','1280x720',
                                                REVISION,read_asset,validate,check_report=post_check)
                    read_asset.assert_not_called();validate.assert_not_called();post_check.assert_not_called()
                    self.assertIs(objects[loc].props[field],value)


if __name__=='__main__':unittest.main()
