"""Matched dual-mono stereo offline subset (AMWA AS-01 §7.8)."""

CLOCK=48_000
TRACKS=(1,2)
LOCATOR='Locator'
CHANNEL_FIELDS=('ChannelIDs','MonoSourceSlotIDs','FadeInLength','FadeInType','FadeOutLength','FadeOutType')


def write(f,comp,spec):
    full=spec['sourceTotals'][0]
    source=f.create.SourceMob('Stereo PCM original offline')
    master=f.create.MasterMob('Stereo PCM pair')
    f.content.mobs.append(source)
    f.content.mobs.append(master)
    multi=f.create.MultipleDescriptor()
    source.descriptor=multi
    multi['SampleRate'].value=CLOCK
    multi.length=full
    for lane in TRACKS:
        desc=f.create.PCMDescriptor()
        for key,value in {'LinkedSlotID':lane,'Channels':1,'BlockAlign':2,'SampleRate':CLOCK,
                          'AverageBPS':CLOCK*2,'QuantizationBits':16,'AudioSamplingRate':CLOCK}.items():
            desc[key].value=value
        desc.length=full
        multi['FileDescriptors'].append(desc)
        ss=source.create_timeline_slot(CLOCK,lane)
        ss['PhysicalTrackNumber'].value=lane
        ss.segment=f.create.Filler('sound',full)
        ms=master.create_timeline_slot(CLOCK,lane)
        ms['PhysicalTrackNumber'].value=lane
        ms.segment=source.create_source_clip(lane,start=0,length=full)
        record=comp.create_empty_sequence_slot(CLOCK,media_kind='sound')
        record['PhysicalTrackNumber'].value=lane
        sequence=record.segment
        cursor=0
        for at,start,length,_ in spec['cuts']:
            if at>cursor:sequence.components.append(f.create.Filler('sound',at-cursor))
            sequence.components.append(master.create_source_clip(lane,start=start,length=length))
            cursor=at+length
        sequence.length=cursor
    return cursor


def inspect(lanes,fps,seen,check,rate,bounded,uid):
    """Require matched left/right structure and no unsupported channel remapping."""
    from aaf2 import components as c, essence as e, mobs as m, mobslots as slots
    unit=CLOCK//fps
    common=None
    def timeline(s,lane):
        check(type(s) is slots.TimelineMobSlot and s.origin==0 and rate(s.edit_rate)==[CLOCK,1] and
              s.getvalue('PhysicalTrackNumber')==lane)
    def clean_link(link):
        check(type(link) is c.SourceClip and link.media_kind=='Sound' and
              all(link.get(k,allkeys=False) is None for k in CHANNEL_FIELDS))
    def no_locator(o):
        prop=o.get(LOCATOR,allkeys=False)
        check(prop is None or len(prop)==0)
    for lane,slot in zip(TRACKS,lanes,strict=True):
        timeline(slot,lane)
        seq=slot.segment
        check(type(seq) is c.Sequence and seq.media_kind=='Sound' and 1<=len(seq.components)<=4)
        cuts=[];gap=False;cursor=0;master_id=None;source_id=None;full=None
        for item in seq.components:
            check(item.media_kind=='Sound')
            span=bounded(item.length,1)
            check(span%unit==0)
            if type(item) is c.Filler:
                check(not gap);gap=True;cursor+=span
                continue
            clean_link(item)
            check(len(cuts)<2 and item.slot_id==lane)
            master=item.mob
            check(type(master) is m.MasterMob and len(master.slots)==2)
            refs=[x.slot_id for x in master.slots]
            check(refs==list(TRACKS))
            ms=master.slots[lane-1]
            timeline(ms,lane)
            link=ms.segment
            clean_link(link)
            check(link.slot_id==lane and link.start==0)
            source=link.mob
            check(type(source) is m.SourceMob and len(source.slots)==2 and [s.slot_id for s in source.slots]==list(TRACKS))
            ss=source.slots[lane-1]
            timeline(ss,lane)
            check(type(ss.segment) is c.Filler and ss.segment.media_kind=='Sound')
            length=bounded(ss.segment.length,1)
            check(link.length==length)
            multi=source.descriptor
            check(type(multi) is e.MultipleDescriptor and multi.length==length and rate(multi['SampleRate'].value)==[CLOCK,1] and
                  len(multi['FileDescriptors'])==2)
            no_locator(multi)
            for channel,descriptor in zip(TRACKS,multi['FileDescriptors'],strict=True):
                check(type(descriptor) is e.PCMDescriptor)
                no_locator(descriptor)
                for key,value in {'LinkedSlotID':channel,'Channels':1,'BlockAlign':2,'AverageBPS':CLOCK*2,'QuantizationBits':16}.items():
                    check(descriptor.getvalue(key)==value)
                check(descriptor.length==length and all(rate(descriptor[k].value)==[CLOCK,1] for k in ('SampleRate','AudioSamplingRate')))
                check(all(descriptor.get(k,allkeys=False) is None for k in ('ContainerFormat','CodecDefinition','Compression')))
            current=(uid(master.mob_id),uid(source.mob_id),length)
            if master_id is None:master_id,source_id,full=current
            else:check((master_id,source_id,full)==current)
            start=bounded(item.start)
            check(start%unit==0 and start+span<=length and (cursor//unit)*1000%fps==0)
            cuts.append({'offset':cursor,'length':span,'sourceStart':start})
            cursor+=span;gap=False
        check(cuts and not gap and cursor==seq.length)
        facts=(master_id,source_id,full,cuts)
        if common is None:common=facts
        else:check(common==facts)
    master,source,full,cuts=common
    check(master!=source and master not in seen and source not in seen)
    seen.update((master,source))
    return {'editRate':[CLOCK,1],'unit':unit,'sourceTotal':full,'sourceId':master,
            'pairedStereo':True,**(cuts[0] if len(cuts)==1 else {'cuts':cuts})}
