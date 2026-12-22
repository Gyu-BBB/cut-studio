"""Build a small synthetic Adobe v1 Lr16 chart with independent color values."""
from pathlib import Path
import struct
import sys

W,H=1280,720
TOP=(65535,2570,53249,32768)
BOTTOM=(128,386,32767,65535)
HIDDEN=(65535,65535,0,65535)
TOP_BOX=(40,80,104,144)  # top,left,bottom,right
P=open('/System/Library/ColorSync/Profiles/sRGB Profile.icc','rb').read()
s=lambda data:struct.pack('>I',len(data))+data


def make(path, profile=P):
    rows=[];pixels=[]
    for name,bounds,samples,opacity,flags,rle in (
        ('Hidden',TOP_BOX,HIDDEN,255,2,False),('Gradient checkpoint',TOP_BOX,TOP,191,0,True),
        ('Background',(0,0,H,W),BOTTOM,255,0,False)):
        t,l,b,r=bounds;w,h=r-l,b-t
        planes=[]
        for sample in samples:
            pair=struct.pack('>H',sample)
            if rle:  # 128 bytes in a literal row, testing full 16-bit pairs.
                row=bytes([2*w-1])+pair*w
                plane=bytes([0,1])+struct.pack('>H',len(row))*h+row*h
            else:
                plane=bytes(2)+pair*(w*h)
            planes.append(plane)
        ids=[0,1,2,-1]
        row=struct.pack('>iiiiH',*bounds,4)+b''.join(struct.pack('>hI',k,len(p)) for k,p in zip(ids,planes))
        row+=struct.pack('>4s4sBBBB',b'8BIM',b'norm',opacity,0,flags,0)
        pascal=bytes([len(name)])+name.encode()
        row+=s(bytes(8)+pascal+bytes(-len(pascal)%4))
        rows.append(row);pixels.extend(planes)
    info=b'\x00\x03'+b''.join(rows+pixels)
    info+=bytes(-len(info)%4)
    resources=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    layer_mask=bytes(8)+b'8BIMLr16'+s(info)
    comp=bytearray(bytes(2))
    # Independent floor/round on linear interpolation of encoded values;
    # use the expected full original 16-bit samples, not the importer.
    weight=TOP[3]/65535*191/255
    for c in range(3):
        lo=struct.pack('>H',BOTTOM[c])
        hi=struct.pack('>H',round(TOP[c]*weight+BOTTOM[c]*(1-weight)))
        for y in range(H):
            comp+=lo*W if not TOP_BOX[0]<=y<TOP_BOX[2] else lo*TOP_BOX[1]+hi*(TOP_BOX[3]-TOP_BOX[1])+lo*(W-TOP_BOX[3])
    header=struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,H,W,16,3)
    Path(path).write_bytes(header+bytes(4)+s(resources)+s(layer_mask)+comp)


if __name__=='__main__':
    make(sys.argv[1], b'not an sRGB profile' if len(sys.argv)>2 else P)
