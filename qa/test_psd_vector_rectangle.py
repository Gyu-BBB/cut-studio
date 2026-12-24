"""Independently authored public-format fixture; no Photoshop host."""
import hashlib
from pathlib import Path
import struct
import sys
import unittest

import psd_vector_rectangle as native
from psd_io import HEADER

W,H=1280,720
RGBA=(17,121,233,255)
FIX=1<<24

def section(b):return struct.pack('>I',len(b))+b

def fixture(*,hidden=False,bad_merged=False,flags=0,open_shape=False,curved=False,mixed=False,bounds=None,subpixel=False):
    # Four integer-grid points: top-left to top-right to bottom-right to bottom-left.
    l,t,r,b=bounds or (W//4,H//4,3*W//4,3*H//4)
    x0,y0,x1,y1=l*FIX//W,t*FIX//H,r*FIX//W,b*FIX//H
    if subpixel:x0+=1
    points=((y0,x0),(y0,x1),(y1,x1),(y1,x0))
    path=struct.pack('>IIH24sHH22sHH22s',3,flags,6,bytes(24),8,0,bytes(22),3 if open_shape else 0,4,bytes(22))
    for i,(y,x) in enumerate(points):
        path+=struct.pack('>H6i',2,y,x+(1 if curved and i==0 else 0),y,x,y,x)
    # Source deliberately has no samples outside the original rectangle.
    raw=[]
    for k in range(4):
        plane=bytearray(bytes(W)*t+(bytes(l)+bytes([RGBA[k]])*(r-l)+bytes(W-r))*(b-t)+bytes(W)*(H-b))
        if hidden and k==0:plane[0]=1
        raw.append(bytes(plane))
    raster=section(struct.pack('>iiiiBBH',0,0,H,W,0,0,0)) if mixed else bytes(4)
    extra=raster+bytes(4)+b'\x09rectangle\0\0'+b'8BIMvmsk'+section(path)
    channels=list(zip((0,1,2,-1),raw))
    if mixed:channels.append((-2,bytes(W*H)))
    record=struct.pack('>iiiiH',0,0,H,W,len(channels))+b''.join(struct.pack('>hI',k,len(p)+2) for k,p in channels)
    info=struct.pack('>h',1)+record+b'8BIMnorm\xff\0\0\0'+section(extra)+b''.join(bytes(2)+p for _,p in channels)
    info+=bytes(len(info)%2)
    merged=b''.join(raw[:3])
    if bad_merged:merged=merged[:-1]+b'\x01'
    return HEADER.pack(b'8BPS',1,bytes(6),3,H,W,8,3)+bytes(8)+section(section(info)+bytes(4))+bytes(2)+merged


class VectorRectangleQA(unittest.TestCase):
    def test_geometry_visible_pixels_and_conflicting_native_modes(self):
        from psd_report import inspect,blocked
        raw=fixture();mask,planes=native.read(raw,(W,H))
        self.assertEqual(mask,dict(maskShape='rectangle',maskX=.5,maskY=.5,maskWidth=.5,maskHeight=.5,maskFeather=0,maskInvert=False))
        self.assertTrue(blocked(inspect(raw,1))) # generic pixel parser still refuses
        self.assertTrue(blocked(inspect(raw,2,allow_mask=True))) # not a raster matte
        for k,v in zip((0,1,2,-1),RGBA):
            self.assertEqual(planes[k][H//2*W+W//2],v);self.assertEqual(planes[k][0],0)
        self.assertEqual(sum(planes[-1]),W*H//4*255)
    def test_nonquarter_integer_pixel_edges_and_exterior(self):
        # x has 5-pixel precision, y has 45-pixel precision on this PSD canvas.
        # Independent pixel oracle is deliberately asymmetric and off-center.
        for l,t,r,b in ((165,45,965,495),(0,135,325,720),(955,0,1280,180)):
            with self.subTest(bounds=(l,t,r,b)):
                mask,planes=native.read(fixture(bounds=(l,t,r,b)),(W,H))
                self.assertEqual(mask,dict(maskShape='rectangle',maskX=(l+r)/(2*W),maskY=(t+b)/(2*H),
                    maskWidth=(r-l)/W,maskHeight=(b-t)/H,maskFeather=0,maskInvert=False))
                for y in range(H):
                    expected=bytes(l)+bytes([255])*(r-l)+bytes(W-r) if t<=y<b else bytes(W)
                    self.assertEqual(planes[-1][y*W:(y+1)*W],expected)
                # Native FFmpeg rounds normalized center and half-extents to six
                # decimal places. Verify every full-canvas source pixel center
                # is still classified correctly, independently of the renderer.
                for n,mid,half,low,high in ((W,mask['maskX'],mask['maskWidth']/2,l,r),(H,mask['maskY'],mask['maskHeight']/2,t,b)):
                    m=float(f'{mid:.6f}');d=float(f'{half:.6f}')
                    self.assertEqual([i for i in range(n) if abs(((i+.5)/n-m)/d)<=1],list(range(low,high)))
        for kw in ({'subpixel':True},{'bounds':(164,45,965,495)},{'bounds':(165,44,965,495)},
                   {'bounds':(165,45,480,495)},{'bounds':(165,45,965,180)}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):native.read(fixture(**kw),(W,H))

    def test_hidden_data_warp_and_wrong_composite_refused(self):
        for kw in ({'hidden':True},{'bad_merged':True},{'flags':1},{'open_shape':True},{'curved':True},{'mixed':True}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):native.read(fixture(**kw),(W,H))
        with self.assertRaises(ValueError):native.read(fixture(),(720,1280))
    def test_existing_licensed_mixed_mask_negative(self):
        import os
        path=os.environ.get('CUT_STUDIO_PSD_VECTOR_NEGATIVE')
        if not path:self.skipTest('Optional already pinned rights-cleared mixed fixture')
        data=Path(path).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),'52e1273b413ac43eab48581e8c1da0bd9c1d4e44eb8dce78be15325aefadb0d3')
        with self.assertRaises(ValueError):native.read(data,(W,H))

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1] in ('--fixture','--extended-fixture'):
        Path(sys.argv[2]).write_bytes(fixture(bounds=(165,45,965,495) if sys.argv[1]=='--extended-fixture' else None))
    else:unittest.main()
