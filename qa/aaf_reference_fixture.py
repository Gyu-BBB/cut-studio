"""Build a standard AAF composition via pinned pyaaf2, with no essence data."""
import sys
import aaf2

with aaf2.open(sys.argv[1],'w') as f:
    def references(kind,clock,with_locator):
        source=f.create.SourceMob()
        source.descriptor=f.create.ImportDescriptor()
        if with_locator:
            locator=f.create.NetworkLocator()
            locator['URLString'].value=sys.argv[2]
            source.descriptor['Locator'].append(locator)
        source_slot=source.create_timeline_slot(clock,11)
        source_slot.segment=f.create.Filler(kind,100_000)
        f.content.mobs.append(source)
        master=f.create.MasterMob()
        master_slot=master.create_timeline_slot(clock,7)
        master_slot.segment=source.create_source_clip(11,start=0,length=100_000)
        f.content.mobs.append(master)
        return master
    v=references('picture','30000/1001',True)
    a=references('sound','48000/1',False)
    comp=f.create.CompositionMob('Test composition')
    f.content.mobs.append(comp)
    picture=comp.create_picture_slot('30000/1001')
    picture.origin=100
    picture.segment.components.extend([
        v.create_source_clip(7,start=1001,length=4),
        f.create.Filler('picture',3),
        v.create_source_clip(7,start=1020,length=8),
    ])
    picture.segment.length=15
    sound=comp.create_sound_slot('48000/1')
    sound.segment.components.extend([
        f.create.Filler('sound',1602),
        a.create_source_clip(7,start=4801,length=3203),
    ])
    sound.segment.length=4805
    t=comp.create_timeline_slot('30000/1001',9)
    t.segment=f.create.Timecode(30,True,15)
    t.segment.start=107892
