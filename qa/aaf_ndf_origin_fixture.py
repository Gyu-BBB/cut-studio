"""Standalone reference fixture: valid pyaaf2 NDF cuts + nonzero composition start."""
import sys

import aaf2

with aaf2.open(sys.argv[1], "w") as f:
    comp = f.create.CompositionMob("NDF reference")
    f.content.mobs.append(comp)
    for kind, rate, full, offset, start, length in (
        ("picture", 25, 25, 2, 4, 11),
        ("sound", 48000, 48000, 5760, 9600, 17280),
    ):
        src = f.create.SourceMob(kind)
        src.descriptor = f.create.ImportDescriptor()
        src.create_timeline_slot(rate, 11).segment = f.create.Filler(kind, full)
        f.content.mobs.append(src)
        master = f.create.MasterMob(kind)
        master.create_timeline_slot(rate, 7).segment = src.create_source_clip(11, start=0, length=full)
        f.content.mobs.append(master)
        lane = comp.create_timeline_slot(rate)
        seq = f.create.Sequence(kind)
        seq.components.extend([f.create.Filler(kind, offset), master.create_source_clip(7, start=start, length=length)])
        seq.length = offset + length
        lane.segment = seq
    time = comp.create_timeline_slot(25, 9)
    time.segment = f.create.Timecode(25, False, 13)
    time.segment.start = 93103  # 01:02:04:03 @ 25 NDF
