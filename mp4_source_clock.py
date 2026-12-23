"""Read bounded ISO BMFF timing tables independently of the editor/FFmpeg."""
import os,struct,json,collections,sys
from fractions import Fraction
def read_clock(src, *, exact=False, max_samples=500000):
    with open(src,'rb') as f:
        return _clock(f,exact,max_samples)
def _clock(f,exact,max_samples):
    size=os.fstat(f.fileno()).st_size
    def read(off,n):
        if not 0<=off<=size or not 0<=n<=8*1024*1024 or off+n>size:raise ValueError('bounds')
        f.seek(off); b=f.read(n)
        if len(b)!=n:raise ValueError('truncated')
        return b
    def u(b,i):return struct.unpack_from('>I',b,i)[0]
    def q(b,i):return struct.unpack_from('>Q',b,i)[0]
    def boxes(start,end):
        off=start;count=0
        while off<end:
            count+=1
            if count>4096:raise ValueError('box count')
            h=read(off,8);n,t=u(h,0),h[4:]; skip=8
            if n==1:n=q(read(off+8,8),0);skip=16
            if n==0:n=end-off
            if not skip<=n<=end-off:raise ValueError('box size')
            yield t,off+skip,off+n
            off+=n
        if off!=end:raise ValueError('box boundary')
    def find(region,t):
        v=[(a,b) for tag,a,b in boxes(*region) if tag==t]
        if len(v)!=1:raise ValueError('required box')
        return v[0]
    def optional(region,t):
        v=[(a,b) for tag,a,b in boxes(*region) if tag==t]
        if len(v)>1:raise ValueError('duplicate box')
        return v[0] if v else None
    def data(region):return read(region[0],region[1]-region[0])
    def timescale(piece):
        b=data(piece)
        if b[0] not in (0,1):raise ValueError('box version')
        ts,dt=(u(b,20),q(b,24)) if b[0] else (u(b,12),u(b,16))
        if not 0<ts<=10000000 or not 0<dt:raise ValueError('clock bounds')
        return ts,dt
    moov=find((0,size),b'moov');movie_timescale,movie_duration=timescale(find(moov,b'mvhd'))
    out=[];track_count=0
    for tag,a,b in boxes(*moov):
        if tag!=b'trak':continue
        track_count+=1
        if track_count>8:raise ValueError('track limit')
        tr=(a,b);mdia=find(tr,b'mdia');handler=data(find(mdia,b'hdlr'))[8:12].decode('ascii')
        if handler not in ('vide','soun'):continue
        ts,md=timescale(find(mdia,b'mdhd'))
        stbl=find(find(mdia,b'minf'),b'stbl')
        stts=data(find(stbl,b'stts'));counts=u(stts,4)
        if stts[0]!=0 or len(stts)!=8+8*counts or not 0<counts<=max_samples:raise ValueError('stts')
        ds=[]
        for i in range(counts):
            n,dt=struct.unpack_from('>II',stts,8+i*8)
            if not 0<n or not 0<dt or len(ds)+n>max_samples:raise ValueError('sample limit')
            ds.extend([dt]*n)
        cr=optional(stbl,b'ctts')
        offs=[0]*len(ds)
        if cr:
            c=data(cr);counts=u(c,4)
            if c[0] not in (0,1) or len(c)!=8+8*counts or not 0<counts<=max_samples:raise ValueError('ctts')
            offs=[]
            for i in range(counts):
                n,dt=struct.unpack_from('>Ii' if c[0]==1 else '>II',c,8+i*8)
                if not 0<n or len(offs)+n>len(ds):raise ValueError('ctts samples')
                offs.extend([dt]*n)
            if len(offs)!=len(ds):raise ValueError('ctts count')
        edit=[]
        edts=optional(tr,b'edts')
        if edts:
            e=data(find(edts,b'elst'));n=u(e,4);step=20 if e[0] else 12
            if e[0] not in (0,1) or len(e)!=8+n*step or not 0<n<=8:raise ValueError('elst')
            for i in range(n):
                d,m,integer,fraction=struct.unpack_from('>Qqhh' if e[0] else '>Iihh',e,8+i*step)
                if integer!=1 or fraction!=0 or m< -1 or not d:raise ValueError('edit type')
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
                        pts=clock if exact else list(map(float,clock))))
    return dict(movieTimescale=movie_timescale,movieDuration=movie_duration,trackCount=track_count,tracks=out)

if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Supply exactly one local MP4 filename')
    print(json.dumps(read_clock(sys.argv[1])))
