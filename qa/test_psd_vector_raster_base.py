"""Independent visible-exterior patterned raster base, no hidden details."""
import hashlib
from pathlib import Path
import struct
import tempfile
import unittest

import psd_vector_rectangle as native
from psd_io import HEADER
from qa.test_psd_vector_pair import Handler,fake_store,png_rows,section
from qa.test_psd_vector_tight_bounds import W,H,P,L,T,R,B,BASE,crop_plane,full_plane


def base_plane(k,*,detail=False,unrelated=False,bad_boundary=False):
    if k==3:return b'\xff'*P
    # Independent pattern covers much of the visible exterior. The
    # fully occluded rectangle and available one-pixel perimeter match
    # exactly, with obvious exterior variation outside that patch.
    a=bytes((x+7*k)%251 for x in range(W))
    b=a[::-1]
    plane=bytearray((a+b)*(H//2))
    x0,x1=L-1,R+1;y0,y1=T-1,B+1
    for y in range(y0,y1):
        plane[y*W+x0:y*W+x1]=bytes([BASE[k]])*(x1-x0)
    if detail and k==0:plane[T*W+L]^=1
    if unrelated and k==0:
        for y in range(T,B):plane[y*W+L:y*W+R]=bytes([BASE[k]^1])*(R-L)
    if bad_boundary and k==0:plane[(T-1)*W+L]^=1
    return bytes(plane)


def fixture(*,tight=True,detail=False,unrelated=False,bad_boundary=False,bad_alpha=False,bad_merge=False,variant=False):
    unit=1<<24
    path=struct.pack('>IIH24sHH22sHH22s',3,0,6,bytes(24),8,0,bytes(22),0,4,bytes(22))
    for y,x in ((T,L),(T,R),(B,R),(B,L)):
        yy=y*unit//H;xx=x*unit//W
        path+=struct.pack('>H6i',2,yy,xx,yy,xx,yy,xx)
    top=list(map(crop_plane,range(4)))
    if variant:top[0]=bytes([top[0][0]^1])+top[0][1:]
    base=[base_plane(k,detail=detail,unrelated=unrelated,bad_boundary=bad_boundary) for k in range(4)]
    if bad_alpha:base[3]=b'\xfe'+base[3][1:]
    planes=top if tight else list(map(full_plane,top))
    def record(bounds,channels,tagged=b''):
        extra=bytes(8)+b'\x03row'+tagged
        out=struct.pack('>iiiiH',*bounds,4)
        out+=b''.join(struct.pack('>hI',k,len(p)+2) for k,p in zip((0,1,2,-1),channels))
        out+=b'8BIMnorm\xff\0\0\0'+section(extra)
        return out,b''.join(bytes(2)+c for c in channels)
    rows=[record((T,L,B,R) if tight else (0,0,H,W),planes,b'8BIMvmsk'+section(path)),
          record((0,0,H,W),base)]
    info=struct.pack('>h',2)+b''.join(r for r,_ in rows)+b''.join(p for _,p in rows)
    info+=bytes(len(info)%2)
    merged=[]
    # Independent exact source-replacement result; hidden detail does not
    # change merged bytes, so hidden-detail negative tests are meaningful.
    for k in range(3):
        plane=bytearray(base[k])
        for y in range(T,B):
            off=(y-T)*(R-L);plane[y*W+L:y*W+R]=top[k][off:off+R-L]
        merged.append(bytes(plane))
    merged=b''.join(merged)
    if bad_merge:merged=bytes([merged[0]^1])+merged[1:]
    return HEADER.pack(b'8BPS',1,bytes(6),3,H,W,8,3)+bytes(8)+section(section(info)+bytes(4))+bytes(2)+merged


class NativeRasterBase(unittest.TestCase):
    def test_full_or_tight_exact_visible_raster_base_and_mask(self):
        for tight in (True,False):
            with self.subTest(tight=tight):
                raw=fixture(tight=tight);rows=native.read_native(raw,native.DIMS)
                self.assertEqual([r['name'] for r in rows],['Raster background','Vector rectangle'])
                self.assertNotIn('nativeMask',rows[0])
                self.assertEqual(rows[1]['nativeMask'],dict(maskShape='rectangle',maskX=(L+R)/2/W,
                    maskY=(T+B)/2/H,maskWidth=(R-L)/W,maskHeight=(B-T)/H,maskFeather=0,maskInvert=False))
                for c,k in enumerate((0,1,2,-1)):
                    self.assertEqual(rows[0]['planes'][k],base_plane(c))
                    self.assertEqual(rows[1]['planes'][k],full_plane(crop_plane(c)))
                self.assertGreater(len(set(rows[0]['planes'][0][:W])),100)
                window=rows[0]['planes'][0]
                self.assertEqual(window[(T-1)*W+L-1:(T-1)*W+R+1],bytes([BASE[0]])*(R-L+2))
                with self.assertRaises(ValueError):native.read(raw,native.DIMS)
    def test_hidden_detail_unrelated_flat_patch_disagreeing_boundary_or_alpha_refused(self):
        good=fixture()
        for key in ('detail','unrelated','bad_boundary','bad_alpha','bad_merge'):
            with self.subTest(key=key):
                bad=fixture(**{key:True})
                if key in ('detail','unrelated'):
                    self.assertEqual(good[-3*P:],bad[-3*P:])
                with self.assertRaises(ValueError):native.read_native(bad,native.DIMS)
    def test_native_consent_digest_and_original_png_bytes(self):
        raw=fixture()
        with tempfile.TemporaryDirectory() as temp:
            media=Path(temp)/'media';media.mkdir();prior=media/'prior';prior.write_bytes(b'prior')
            before=set(media.iterdir())
            status,result=native.dispatch(Handler(raw),fake_store,media)
            self.assertEqual((status,result['report']['issues']), (409,[{'code':'vector_rectangle_raster_base_ready','level':'notice'}]))
            approved=result['digest'];self.assertEqual(approved,hashlib.sha256(raw).hexdigest())
            changed=fixture(variant=True)
            self.assertEqual(len(native.read_native(changed,native.DIMS)),2)
            self.assertEqual(native.dispatch(Handler(changed,confirm=True,digest=approved),fake_store,media)[0],422)
            self.assertEqual(native.dispatch(Handler(fixture(detail=True),confirm=True),fake_store,media)[0],422)
            self.assertEqual(set(media.iterdir()),before)
            status,result=native.dispatch(Handler(raw,confirm=True,digest=approved),fake_store,media)
            self.assertEqual(status,201)
            png=[png_rows(media/(layer['asset']['id']+'.png')) for layer in result['layers']]
            for c in range(4):
                self.assertEqual(png[0][c::4],base_plane(c))
                self.assertEqual(png[1][c::4],full_plane(crop_plane(c)))
            self.assertEqual(prior.read_bytes(),b'prior')
            self.assertEqual(len(set(media.iterdir())-before),4)
            # Independent composed RGB from registered PNG bytes.
            composed=bytearray(png[0])
            for y in range(T,B):
                start=(y*W+L)*4;end=(y*W+R)*4;composed[start:end]=png[1][start:end]
            self.assertEqual(raw[-3*P:],b''.join(composed[c::4] for c in range(3)))


if __name__=='__main__':unittest.main()
