"""Optional verification of the integer transform against published PSD + rendered PNG."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys

from psd_layers import Reader, decode_channel
from psd_invert_import import values


def prove(src,render,ffmpeg):
    pin=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    assert pin(src)=='7e97af29a928e43e0c16baeb3b60483574774e2d7f23667ab07a3affeb83048a'
    assert pin(render)=='3dbb85215ca8667a1b19aa6dbba4497bcbfd2c59989af028b9fd223b869fa51f'
    reader=Reader(src.read_bytes())
    assert struct.unpack('>II',reader.d[14:22])==(200,200)
    reader.take(26);reader.section();reader.section()
    info=reader.section().section()
    count=info.n('h')
    top,left,bottom,right,n=info.unpack('iiiiH')
    channels=[info.unpack('hI') for _ in range(n)]
    info.take(12);info.section()
    for _ in range(count-1):
        _,_,_,_,n=info.unpack('iiiiH')
        info.take(6*n+12);info.section()
    w=right-left;h=bottom-top
    raw={k:decode_channel(info.take(size),w,h) for k,size in channels}
    output=subprocess.check_output([ffmpeg,'-v','error','-threads','1','-i',str(render),'-frames:v','1',
          '-pix_fmt','rgb24','-threads','1','-f','rawvideo','-'],timeout=10)
    assert len(output)==200*200*3
    tested=0
    for x0,levels in [(0,3),(50,7),(100,13),(150,21)]:
        lut=values(True,levels)
        # Avoid adjustment-mask edges and palette rectangles in lower rows.
        for y in range(2,160):
            for x in range(x0+2,x0+47):
                index=(y-top)*w+x-left
                assert raw[-1][index]==255
                for k in range(3):
                    assert output[(y*200+x)*3+k]==lut[raw[k][index]]
                    tested+=1
    assert tested==85320
    print(f'{tested} matching channels against published Photoshop pixels at 3, 7, 13 and 21 levels.')


if __name__=='__main__':
    prove(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
