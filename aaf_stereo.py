"""Matched dual-mono stereo offline subset (AMWA AS-01 §7.8)."""

CLOCK=48_000
TRACKS=(1,2)
MAX_SOURCES=2
MAX_CUTS=4
LOCATOR='Locator'
SLOT_EDIT_FIELDS=('MarkIn','MarkOut','UserPos')
CHANNEL_FIELDS=('ChannelIDs','MonoSourceSlotIDs','FadeInLength','FadeInType','FadeOutLength','FadeOutType')
# AAF FileDescriptor/SoundDescriptor/PCMDescriptor optional declarations
# not represented by the bounded dual-mono native project or its writer.
MULTIPLE_UNREPRESENTED=('ContainerFormat','CodecDefinition','LinkedSlotID')
PCM_UNREPRESENTED=('ContainerFormat','CodecDefinition','Compression','Locked','AudioRefLevel','ElectroSpatial',
                   'DialNorm','SequenceOffset','ChannelAssignment','PeakEnvelopeVersion','PeakEnvelopeFormat',
                   'PointsPerPeakValue','PeakEnvelopeBlockSize','PeakChannels','PeakFrames','PeakOfPeaksPosition',
                   'PeakEnvelopeTimestamp','PeakEnvelopeData')



def check_slot_state(slot,check,*,physical_track=None):
    # TimelineMobSlot marks/playhead and MobSlot physical routing are
    # authored AAF properties, not arbitrary descriptive labels. Native
    # offline cut relink does not preserve per-slot selection or routing.
    # Canonical ordinary slots omit these properties; matched stereo is
    # the one supported explicit physical channel mapping.
    check(all(slot.get(k,allkeys=False) is None for k in SLOT_EDIT_FIELDS))
    if physical_track is None:
        check(slot.get('PhysicalTrackNumber',allkeys=False) is None)
    else:
        value=slot.getvalue('PhysicalTrackNumber')
        check(type(value) is int and value==physical_track)


def check_offline_descriptor(descriptor,check):
    # ImportDescriptor/PCMDescriptor/MultipleDescriptor can carry
    # additional essence descriptors even when no Locator or essence
    # bytes are present. The native offline writer does not serialize
    # those nested declarations, including possible channel labeling.
    # Empty optional vectors have the same offline meaning as absence.
    for field in (LOCATOR,'SubDescriptors'):
        prop=descriptor.get(field,allkeys=False)
        check(prop is None or len(prop)==0)


def check_paired_descriptor_state(descriptor,check,*,multiple):
    check_offline_descriptor(descriptor,check)
    # Do not open PeakEnvelopeData, resolve codec/container identities, or
    # infer a neutral default from an explicit level/assignment/routing
    # declaration. The native writer does not serialize any of them.
    # PCM LinkedSlotID is intentionally NOT in this refusal set: it has an
    # exact existing left/right mapping, validated below.
    fields=MULTIPLE_UNREPRESENTED if multiple else PCM_UNREPRESENTED
    check(all(descriptor.get(k,allkeys=False) is None for k in fields))


def write(f,comp,spec,wrap_gain,write_dissolve):
    masters=[]
    for index,full in enumerate(spec['sourceTotals'],1):
        bits=spec.get('sourceBits',[16]*len(spec['sourceTotals']))[index-1]
        width=bits//8
        source=f.create.SourceMob(f'Stereo PCM original {index} offline')
        master=f.create.MasterMob(f'Stereo PCM pair {index}')
        f.content.mobs.append(source)
        f.content.mobs.append(master)
        multi=f.create.MultipleDescriptor()
        source.descriptor=multi
        multi['SampleRate'].value=CLOCK
        multi.length=full
        for lane in TRACKS:
            desc=f.create.PCMDescriptor()
            for key,value in {'LinkedSlotID':lane,'Channels':1,'BlockAlign':width,'SampleRate':CLOCK,
                              'AverageBPS':CLOCK*width,'QuantizationBits':bits,'AudioSamplingRate':CLOCK}.items():
                desc[key].value=value
            desc.length=full
            multi['FileDescriptors'].append(desc)
            ss=source.create_timeline_slot(CLOCK,lane)
            ss['PhysicalTrackNumber'].value=lane
            ss.segment=f.create.Filler('sound',full)
            ms=master.create_timeline_slot(CLOCK,lane)
            ms['PhysicalTrackNumber'].value=lane
            ms.segment=source.create_source_clip(lane,start=0,length=full)
        masters.append(master)
    for lane in TRACKS:
        record=comp.create_timeline_slot(CLOCK)
        record['PhysicalTrackNumber'].value=lane
        sequence=f.create.Sequence(media_kind='sound')
        sequence['Components'].value=[]
        cursor=0
        for at,start,length,source_index,*clip_gain in spec['cuts']:
            if at>cursor:sequence.components.append(f.create.Filler('sound',at-cursor))
            if at<cursor:sequence.components.append(write_dissolve(f,spec['linearDissolveSamples']))
            clip=masters[source_index].create_source_clip(lane,start=start,length=length)
            sequence.components.append(wrap_gain(f,clip,clip_gain[0]) if clip_gain else clip)
            cursor=at+length
        sequence.length=cursor
        gain=spec.get('trackGainPpm')
        record.segment=sequence if gain is None else wrap_gain(f,sequence,gain)
    return cursor


def inspect(lanes,fps,seen,check,rate,bounded,uid,unwrap_gain,exact_stack,check_dissolve):
    """Require matched left/right structure and no unsupported channel remapping."""
    from aaf2 import components as c, essence as e, mobs as m, mobslots as slots
    unit=CLOCK//fps
    common=None
    def timeline(s,lane):
        check(type(s) is slots.TimelineMobSlot and s.origin==0 and rate(s.edit_rate)==[CLOCK,1])
        check_slot_state(s,check,physical_track=lane)
    def clean_link(link):
        check(type(link) is c.SourceClip and link.media_kind=='Sound' and
              all(link.get(k,allkeys=False) is None for k in CHANNEL_FIELDS))
    for lane,slot in zip(TRACKS,lanes,strict=True):
        timeline(slot,lane)
        seq=slot.segment
        gain=None
        if type(seq) is c.OperationGroup:
            check(seq.media_kind=='Sound')
            seq,gain=unwrap_gain(seq,check,track=True)
        check(type(seq) is c.Sequence and seq.media_kind=='Sound' and 1<=len(seq.components)<=2*MAX_CUTS)
        cuts=[];gap=False;cursor=0;sources={};seen_sources=set();dissolve=None
        for item in seq.components:
            check(item.media_kind=='Sound')
            span=bounded(item.length,1)
            check(span%unit==0)
            if type(item) is c.Filler:
                check(not gap and dissolve is None);gap=True;cursor+=span
                continue
            if type(item) is c.Transition:
                check(gain is None and dissolve is None and len(cuts)==1 and not gap and
                      'linearGainPpm' not in cuts[0] and 768<=span<=120*CLOCK and span<cuts[0]['length'])
                check_dissolve(item,check)
                dissolve=span;cursor-=span
                continue
            clip_gain=None
            if type(item) is c.OperationGroup:
                check(dissolve is None)
                item,clip_gain=unwrap_gain(item,check)
                check(gain is None or exact_stack(gain,clip_gain))
            clean_link(item)
            check(len(cuts)<MAX_CUTS and item.slot_id==lane)
            if dissolve is not None:check(len(cuts)==1 and span>dissolve)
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
            check_paired_descriptor_state(multi,check,multiple=True)
            bits=None
            for channel,descriptor in zip(TRACKS,multi['FileDescriptors'],strict=True):
                check(type(descriptor) is e.PCMDescriptor)
                check_paired_descriptor_state(descriptor,check,multiple=False)
                channel_bits=descriptor.getvalue('QuantizationBits')
                check(type(channel_bits) is int and channel_bits in (16,24) and bits in (None,channel_bits))
                bits=channel_bits
                width=bits//8
                for key,value in {'LinkedSlotID':channel,'Channels':1,'BlockAlign':width,'AverageBPS':CLOCK*width}.items():
                    check(descriptor.getvalue(key)==value)
                check(descriptor.length==length and all(rate(descriptor[k].value)==[CLOCK,1] for k in ('SampleRate','AudioSamplingRate')))
            master_id,source_id=uid(master.mob_id),uid(source.mob_id)
            if master_id not in sources:
                check(len(sources)<MAX_SOURCES and source_id not in seen_sources)
                seen_sources.add(source_id)
                sources[master_id]={'key':f'audio-{len(sources)+1}','sourceTotal':length,'sourceId':source_id,'sourceBits':bits}
            spec=sources[master_id]
            check((spec['sourceId'],spec['sourceTotal'],spec['sourceBits'])==(source_id,length,bits))
            start=bounded(item.start)
            check(start%unit==0 and start+span<=length and (cursor//unit)*1000%fps==0)
            cuts.append({'offset':cursor,'length':span,'sourceStart':start,'sourceKey':spec['key']})
            if clip_gain is not None:cuts[-1]['linearGainPpm']=clip_gain
            cursor+=span;gap=False
        check(cuts and not gap and cursor==seq.length)
        if dissolve is not None:check(len(cuts)==2)
        facts=(list(sources.items()),cuts,gain,dissolve)
        if common is None:common=facts
        else:check(common==facts)
    pairs,cuts,gain,dissolve=common
    for master,spec in pairs:
        source=spec['sourceId']
        check(master!=source and master not in seen and source not in seen)
        seen.update((master,source))
    base={'editRate':[CLOCK,1],'unit':unit,'pairedStereo':True}
    if dissolve is not None:base['linearDissolveSamples']=dissolve
    if gain is not None:base['trackGainPpm']=gain
    if len(pairs)==1:
        master,one=pairs[0]
        plain=[{k:v for k,v in cut.items() if k!='sourceKey'} for cut in cuts]
        return {**base,'sourceTotal':one['sourceTotal'],'sourceId':master,'sourceBits':one['sourceBits'],
                **(plain[0] if len(plain)==1 else {'cuts':plain})}
    return {**base,'sources':[{k:v for k,v in spec.items() if k!='sourceId'} for _,spec in pairs],'cuts':cuts}
