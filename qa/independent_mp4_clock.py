"""Read bounded ISO BMFF timing tables independently of the editor/FFmpeg."""
import os,struct,json,collections,sys
from fractions import Fraction
def read_clock(src):
    with open(src,'rb') as f:
        return _clock(f)
def _clock(f):
    size=os.fstat(f.fileno()).st_size
    def read(off,n):
        if not 0<=off<=size or not 0<=n<=8*1024*1024 or off+n>size:raise ValueError('bounds')
        f.seek(off); b=f.read(n); assert len(b)==n;return b
    def u(b,i):return struct.unpack_from('>I',b,i)[0]
    def q(b,i):return struct.unpack_from('>Q',b,i)[0]
    def boxes(start,end):
        off=start
        while off<end:
            h=read(off,8);n,t=u(h,0),h[4:]; skip=8
            if n==1:n=q(read(off+8,8),0);skip=16
            if n==0:n=end-off
            assert skip<=n<=end-off
            yield t,off+skip,off+n
            off+=n
        assert off==end
    def find(region,t):
        v=[(a,b) for tag,a,b in boxes(*region) if tag==t]
        assert len(v)==1,(t,v)
        return v[0]
    def optional(region,t):
        v=[(a,b) for tag,a,b in boxes(*region) if tag==t]
        assert len(v)<=1
        return v[0] if v else None
    def data(region):return read(region[0],region[1]-region[0])
    def timescale(piece):
        b=data(piece);return (u(b,20),q(b,24)) if b[0] else (u(b,12),u(b,16))
    moov=find((0,size),b'moov');movie_timescale,movie_duration=timescale(find(moov,b'mvhd'))
    out=[]
    for tag,a,b in boxes(*moov):
        if tag!=b'trak':continue
        tr=(a,b);mdia=find(tr,b'mdia');handler=data(find(mdia,b'hdlr'))[8:12].decode('ascii')
        if handler not in ('vide','soun'):continue
        ts,md=timescale(find(mdia,b'mdhd'))
        stbl=find(find(mdia,b'minf'),b'stbl')
        stts=data(find(stbl,b'stts'));counts=u(stts,4);assert len(stts)==8+8*counts
        ds=[]
        for i in range(counts):
            n,dt=struct.unpack_from('>II',stts,8+i*8);assert len(ds)+n<500000
            ds.extend([dt]*n)
        cr=optional(stbl,b'ctts')
        offs=[0]*len(ds)
        if cr:
            c=data(cr);counts=u(c,4);assert len(c)==8+8*counts
            offs=[]
            for i in range(counts):
                n,dt=struct.unpack_from('>Ii' if c[0]==1 else '>II',c,8+i*8);assert len(offs)+n<=len(ds)
                offs.extend([dt]*n)
            assert len(offs)==len(ds)
        edit=[]
        edts=optional(tr,b'edts')
        if edts:
            e=data(find(edts,b'elst'));n=u(e,4);step=20 if e[0] else 12;assert len(e)==8+n*step
            for i in range(n):
                d,m,integer,fraction=struct.unpack_from('>Qqhh' if e[0] else '>Iihh',e,8+i*step)
                assert integer==1 and fraction==0
                edit.append((d,m))
        pts=[];pos=0
        for d,offset in zip(ds,offs):
            pts.append(pos+offset);pos+=d
        pts.sort()
        clock=[];clockpos=0
        if edit:
            for dur,mt in edit:
                if mt>=0:
                    # Track edits align media presentation to movie clock.
                    end=mt+Fraction(dur*ts,movie_timescale)
                    clock.extend(Fraction(clockpos,movie_timescale)+Fraction(p-mt,ts) for p in pts if mt<=p<end)
                clockpos+=dur
        else:clock=[Fraction(p,ts) for p in pts]
        delta=collections.Counter(round((b-a)*ts) for a,b in zip(clock,clock[1:]))
        out.append(dict(handler=handler,mediaTimescale=ts,mediaDuration=md,edits=edit,
                        decodeSamples=len(ds),presentationSamples=len(clock),decodePeriods=dict(collections.Counter(ds)),
                        compositionOffsets=dict(collections.Counter(offs)),intervalTicks=dict(delta),
                        first=float(clock[0]) if clock else None,last=float(clock[-1]) if clock else None,
                        gapTimes=[(float(a),float(b),float(b-a)) for a,b in zip(clock,clock[1:]) if b-a>Fraction(3,50)][:60],
                        pts=list(map(float,clock))))
    return dict(movieTimescale=movie_timescale,movieDuration=movie_duration,tracks=out)

if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Supply exactly one local MP4 filename')
    print(json.dumps(read_clock(sys.argv[1])))
