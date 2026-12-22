"""Two bounded closed cubic contours and binary alpha scan-conversion."""
import math
import struct
import zlib

OPS={"union","subtract","intersect"}
STEPS=8
MAX_PIXELS=20_000_000
BUDGET="결합 마스크 렌더 크기 한도를 넘었어요."
INTERCHANGE="결합 마스크는 교환 형식으로 보존할 수 없어요. 합성 출력 형식을 사용하세요."

def normalize(value):
    if not isinstance(value,dict):
        return None
    op=value.get("op")
    paths=value.get("paths")
    if not isinstance(op,str) or op not in OPS or type(paths) is not list or len(paths)!=2:
        return None
    out=[]
    for path in paths:
        if type(path) is not list or not 3<=len(path)<=6:
            return None
        rows=[]
        for point in path:
            if type(point) is not list or len(point)!=6 or any(type(v) not in (int,float) or not 0<=v<=1 for v in point):
                return None
            rows.append([round(v,6) for v in point])
        if len({(row[0],row[1]) for row in rows})!=len(rows):
            return None
        out.append(rows)
    return {"op":op,"paths":out}

def poly(path):
    out=[]
    for a,b in zip(path,path[1:]+path[:1]):
        for i in range(STEPS):
            t=i/STEPS;u=1-t
            out.append([u**3*a[j]+3*u*u*t*a[j+4]+3*u*t*t*b[j+2]+t**3*b[j] for j in (0,1)])
    return out

def _chunk(kind,payload):
    return struct.pack(">I",len(payload))+kind+payload+struct.pack(">I",zlib.crc32(kind+payload))

def write_png(dest,shape,width,height):
    if width*height>MAX_PIXELS:
        raise ValueError(BUDGET)
    polys=[poly(p) for p in shape["paths"]]
    edges=[[(a[0]*width,a[1]*height,b[0]*width,b[1]*height) for a,b in zip(p,p[1:]+p[:1])] for p in polys]
    rows=[]
    op=shape["op"]
    for yi in range(height):
        y=yi+.5
        line=[]
        for path in edges:
            cuts=sorted(max(0,min(width,math.ceil(x0+(y-y0)*(x1-x0)/(y1-y0)-.5))) for x0,y0,x1,y1 in path if min(y0,y1)<=y<max(y0,y1))
            line.append([(a,b) for a,b in zip(cuts[::2],cuts[1::2]) if a<b])
        left,right=line
        row=bytearray(width)
        if op=="union":
            for a,b in (*left,*right):row[a:b]=b"\xff"*(b-a)
        elif op=="subtract":
            for a,b in left:row[a:b]=b"\xff"*(b-a)
            for a,b in right:row[a:b]=b"\x00"*(b-a)
        else:
            for a,b in left:
                for c,d in right:
                    lo,hi=max(a,c),min(b,d)
                    if lo<hi:row[lo:hi]=b"\xff"*(hi-lo)
        rows.append(b"\x00"+row)
    head=struct.pack(">IIBBBBB",width,height,8,0,0,0,0)
    dest.write_bytes(b"\x89PNG\r\n\x1a\n"+_chunk(b"IHDR",head)+_chunk(b"IDAT",zlib.compress(b"".join(rows),3))+_chunk(b"IEND",b""))
