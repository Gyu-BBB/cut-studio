"""Paired descriptor loss refusal exercised through the real stereo parser.

All objects are independently constructed pure fakes. No AAF worker,
media, SDK, host, subprocess or live app.
"""
from fractions import Fraction
import sys
import types
import unittest
from unittest.mock import patch

import aaf_inspect
import aaf_stereo
from qa.test_aaf_slot_state_loss import (Fields,Filler,Sequence,SourceClip,Transition,OperationGroup,
    TimelineMobSlot,MasterMob,SourceMob,uid,slot,check)


class Descriptor(Fields):
    def __getitem__(self,key):
        value=self.props[key]
        return value if key=='FileDescriptors' else types.SimpleNamespace(value=value)


class MultipleDescriptor(Descriptor):pass
class PCMDescriptor(Descriptor):pass


def stereo_graph(bits=16):
    """One independent source, two canonical physically routed audio lanes."""
    full=48000;span=19200;clock=48000
    multi=MultipleDescriptor(length=full)
    pcms=[];source_slots=[];master_slots=[];record_slots=[]
    source=SourceMob(mob_id=uid(100),slots=source_slots,descriptor=multi)
    master=MasterMob(mob_id=uid(101),slots=master_slots)
    for lane in (1,2):
        pcm=PCMDescriptor(length=full)
        pcm.props.update(SampleRate=Fraction(clock,1),AudioSamplingRate=Fraction(clock,1),
                         Channels=1,BlockAlign=bits//8,AverageBPS=clock*(bits//8),QuantizationBits=bits,LinkedSlotID=lane)
        pcms.append(pcm)
        ss=slot(lane,clock,'Sound',Filler(media_kind='Sound',length=full))
        ss.props['PhysicalTrackNumber']=lane;source_slots.append(ss)
        link=SourceClip(media_kind='Sound',length=full,start=0,slot_id=lane,mob_id=source.mob_id,mob=source)
        ms=slot(lane,clock,'Sound',link)
        ms.props['PhysicalTrackNumber']=lane;master_slots.append(ms)
        cut=SourceClip(media_kind='Sound',length=span,start=3840,slot_id=lane,mob_id=master.mob_id,mob=master)
        record=slot(lane+2,clock,'Sound',Sequence(media_kind='Sound',length=span,components=[cut]))
        record.props['PhysicalTrackNumber']=lane;record_slots.append(record)
    multi.props.update(SampleRate=Fraction(clock,1),FileDescriptors=pcms)
    module=types.ModuleType('aaf2')
    module.components=types.SimpleNamespace(Filler=Filler,Sequence=Sequence,SourceClip=SourceClip,
                                           Transition=Transition,OperationGroup=OperationGroup)
    module.essence=types.SimpleNamespace(MultipleDescriptor=MultipleDescriptor,PCMDescriptor=PCMDescriptor)
    module.mobs=types.SimpleNamespace(MasterMob=MasterMob,SourceMob=SourceMob)
    module.mobslots=types.SimpleNamespace(TimelineMobSlot=TimelineMobSlot)
    return module,record_slots,multi,pcms


def inspect_graph(module,records):
    def absent(*a,**k):raise AssertionError('no gain/transition in this graph')
    with patch.dict(sys.modules,{'aaf2':module}):
        return aaf_stereo.inspect(records,25,set(),check,aaf_inspect.rate,aaf_inspect.bounded,aaf_inspect.uid,
                                  absent,absent,absent)


# Exact known AAF declarations in pinned pyaaf2 model. Authored false/zero
# scalar is deliberately not conflated with absent metadata.
PCM_CASES={
    'ContainerFormat':object(),'CodecDefinition':object(),'Compression':object(),
    'Locked':False,'AudioRefLevel':0,'ElectroSpatial':0,'DialNorm':0,'SequenceOffset':0,
    'ChannelAssignment':object(),'PeakEnvelopeVersion':1,'PeakEnvelopeFormat':1,
    'PointsPerPeakValue':1,'PeakEnvelopeBlockSize':1,'PeakChannels':1,'PeakFrames':1,
    'PeakOfPeaksPosition':0,'PeakEnvelopeTimestamp':object(),'PeakEnvelopeData':object(),
}
MULTIPLE_CASES={'ContainerFormat':object(),'CodecDefinition':object(),'LinkedSlotID':1}


class PairedDescriptorLoss(unittest.TestCase):
    def test_canonical_16_24_and_empty_vectors_still_exact(self):
        for bits in (16,24):
            module,records,multi,pcms=stereo_graph(bits)
            baseline=inspect_graph(module,records)
            self.assertEqual(baseline,{'editRate':[48000,1],'unit':1920,'pairedStereo':True,
                'sourceTotal':48000,'sourceId':uid(101),'sourceBits':bits,'offset':0,'sourceStart':3840,'length':19200})
            for descriptor in (multi,*pcms):descriptor.props.update(Locator=[],SubDescriptors=[])
            self.assertEqual(inspect_graph(module,records),baseline)

    def test_every_optional_pcm_declaration_refused_even_if_channels_agree(self):
        self.assertEqual(set(aaf_stereo.PCM_UNREPRESENTED),set(PCM_CASES))
        for key,value in PCM_CASES.items():
            for lane in (1,2,'both'):
                with self.subTest(key=key,lane=lane):
                    module,records,_,pcms=stereo_graph()
                    for index,pcm in enumerate(pcms,1):
                        if lane in (index,'both'):pcm.props[key]=value
                    with self.assertRaisesRegex(aaf_inspect.InspectorError,'^offline$'):
                        inspect_graph(module,records)

    def test_multiple_descriptor_inherited_codec_container_slot_refused(self):
        self.assertEqual(set(aaf_stereo.MULTIPLE_UNREPRESENTED),set(MULTIPLE_CASES))
        for key,value in MULTIPLE_CASES.items():
            module,records,multi,_=stereo_graph()
            multi.props[key]=value
            with self.assertRaisesRegex(aaf_inspect.InspectorError,'^offline$'):
                inspect_graph(module,records)

    def test_pcm_linked_slot_id_still_mapped_not_silently_removed(self):
        module,records,_,pcms=stereo_graph()
        self.assertEqual(inspect_graph(module,records)['sourceBits'],16)
        pcms[1].props['LinkedSlotID']=1
        with self.assertRaisesRegex(aaf_inspect.InspectorError,'^offline$'):
            inspect_graph(module,records)


if __name__=='__main__':unittest.main()
