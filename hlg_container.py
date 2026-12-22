"""Conservative ISO base media sample-entry check for plain HLG or in-band PQ.

Read atom headers and seek over media data. This is not a QuickTime
demuxer and it never decodes/opens nested or linked content.
"""
import struct


class UnsupportedHLGContainer(ValueError):
    pass


def plain_visual_entry(path):
    maximum_boxes=4096
    remaining=maximum_boxes
    rejected={b'amve',b'dvcC',b'dvvC',b'dvwC',b'dvlC',b'clli',b'mdcv'}
    visual={b'hvc1',b'hev1',b'avc1',b'avc3'}
    failure='HLG: Dolby Vision, ambient viewing, HDR metadata, or an unsupported container sample entry.'
    with path.open('rb') as stream:
        end=stream.seek(0,2)

        def exact(at,n):
            stream.seek(at)
            value=stream.read(n)
            if len(value)!=n:raise UnsupportedHLGContainer(failure)
            return value

        def boxes(start,last,allow_end=False):
            nonlocal remaining
            while start<last:
                remaining-=1
                if remaining<0 or last-start<8:raise UnsupportedHLGContainer(failure)
                size,kind=struct.unpack('>I4s',exact(start,8))
                head=8
                if size==1:
                    if last-start<16:raise UnsupportedHLGContainer(failure)
                    size=struct.unpack('>Q',exact(start+8,8))[0]
                    head=16
                elif size==0 and allow_end:size=last-start
                if size<head or start+size>last:raise UnsupportedHLGContainer(failure)
                yield kind,start+head,start+size
                start+=size

        visual_count=0
        movie_count=0
        def walk(start,last,index):
            nonlocal visual_count,movie_count
            steps=(b'moov',b'trak',b'mdia',b'minf',b'stbl',b'stsd')
            for kind,first,end_ in boxes(start,last,index==0):
                if kind in rejected:raise UnsupportedHLGContainer(failure)
                if kind!=steps[index]:continue
                if index==0:movie_count+=1
                if index+1<len(steps):
                    walk(first,end_,index+1);continue
                if end_-first<8:raise UnsupportedHLGContainer(failure)
                count=struct.unpack('>I',exact(first+4,4))[0]
                if not 1<=count<=8:raise UnsupportedHLGContainer(failure)
                observed=0
                for item,lo,hi in boxes(first+8,end_):
                    observed+=1
                    if item in rejected:raise UnsupportedHLGContainer(failure)
                    if item not in visual:continue
                    visual_count+=1
                    if hi-lo<78:raise UnsupportedHLGContainer(failure)
                    for atom,_,_ in boxes(lo+78,hi):
                        if atom in rejected:raise UnsupportedHLGContainer(failure)
                if observed!=count:raise UnsupportedHLGContainer(failure)
        walk(0,end,0)
        if movie_count!=1 or visual_count!=1:raise UnsupportedHLGContainer(failure)
