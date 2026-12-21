from __future__ import annotations

import io
import json
import struct
import subprocess
import tempfile
from pathlib import Path

from psd_export_layers import snapshot, encode
from psd_layers import rasterize

WIDTH, HEIGHT = 8, 8


def tile(x0,y0,x1,y1,color):
    return bytes(c for y in range(HEIGHT) for x in range(WIDTH) for c in (color if x0<=x<x1 and y0<=y<y1 else (0,0,0,0)))


def packet():
    base=tile(1,1,6,7,(255,0,0,255))
    top=tile(3,3,8,8,(0,255,0,128))
    preview=tile(0,0,WIDTH,HEIGHT,(19,23,27,255))
    meta=json.dumps({'width':WIDTH,'height':HEIGHT,'names':['Red card','초록 𝄞']}).encode('utf-8')
    return struct.pack('>I',len(meta))+meta+preview+base+top


def run():
    data=packet()
    f=io.BytesIO()
    encode(f,*snapshot(data))
    psd=f.getvalue()
    f.close()
    for invalid in (b'', b'\x12'*4+data, data[:-1], data+b'0'):
        try:snapshot(invalid)
        except ValueError:pass
        else:raise AssertionError('Malformed PSD packet accepted')
    with tempfile.TemporaryDirectory(prefix='cut-psd-layer-export-qa-') as place:
        root=Path(place)
        path=root/'layers.psd';path.write_bytes(psd)
        info=subprocess.check_output(['/usr/bin/sips','-g','format','-g','pixelWidth','-g','pixelHeight',str(path)],text=True)
        assert 'format: psd' in info and 'pixelWidth: 8' in info and 'pixelHeight: 8' in info
        layers=rasterize(psd,root,2)
        assert [l['name'] for l in layers]==['Red card','초록 𝄞']
        assert [l['bounds'] for l in layers]==[(1,1,5,6),(3,3,5,5)]
        assert all(l['visible'] for l in layers)
        def ff(input_path):
            return subprocess.check_output(['/opt/homebrew/bin/ffmpeg','-v','error','-i',str(input_path),'-f','rawvideo','-pix_fmt','rgba','-'])
        assert ff(path)==tile(0,0,WIDTH,HEIGHT,(19,23,27,255))
        assert ff(layers[0]['path'])==tile(1,1,6,7,(255,0,0,255))
        assert ff(layers[1]['path'])==tile(3,3,8,8,(0,255,0,128))
    print('PASS: valid PSD file; independent FFmpeg and macOS composite decoding; two correctly cropped and placed raster layers, Unicode, alpha; malformed packets rejected')


if __name__=='__main__':
    run()
