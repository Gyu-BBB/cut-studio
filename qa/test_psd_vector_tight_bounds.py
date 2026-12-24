"""Independent tight vector layer record and exact full canvas oracle."""
import hashlib
from pathlib import Path
import struct
import tempfile
import unittest

import psd_vector_rectangle as native
from psd_io import HEADER
from qa.test_psd_vector_pair import Handler,fake_store,png_rows,section

W,H=native.DIMS
P=W*H
L,T,R,B=165,45,965,495
BASE=(47,88,132,255)


def crop_plane(channel):
    if channel==3:return b'\xff'*((R-L)*(B-T))
    first=bytes((x+11*channel)%251 for x in range(R-L))
    second=first[::-1]
    return (first+second)*((B-T)//2)


def full_plane(samples,background=0):
    result=bytearray(bytes([background])*P)
    for y in range(T,B):
        off=(y-T)*(R-L)
        result[y*W+L:y*W+R]=samples[off:off+R-L]
    return bytes(result)


def fixture(*,pair=False,bound_delta=0,bad_alpha=False,bad_merge=False,
            bad_channel=False,bad_compression=False,shift_mask=False,variant=False):
    # Formal PSD raster bounds are tighter than the document, all vector
    # coordinates remain document-relative. Independent source byte fixture.
    unit=1<<24
    mask=struct.pack('>IIH24sHH22sHH22s',3,0,6,bytes(24),8,0,bytes(22),0,4,bytes(22))
    for y,x in ((T,L),(T,R),(B,R),(B,L)):
        yy=y*unit//H;xx=(x+(5 if shift_mask else 0))*unit//W
        mask+=struct.pack('>H6i',2,yy,xx,yy,xx,yy,xx)
    def layer(bounds,planes,tagged=b'',bad=False):
        ids=(0,1,2,-1);extra=bytes(8)+b'\x03row'+tagged
        record=struct.pack('>iiiiH',*bounds,4)
        record+=b''.join(struct.pack('>hI',k,len(p)+2-(1 if bad and bad_channel and k==0 else 0)) for k,p in zip(ids,planes))
        record+=b'8BIMnorm\xff\0\0\0'+section(extra)
        return record,b''.join(bytes((0,1 if bad and bad_compression and k==0 else 0))+p for k,p in zip(ids,planes))
    top=list(map(crop_plane,range(4)))
    if variant:top[0]=bytes([top[0][0]^1])+top[0][1:]
    if bad_alpha:top[3]=b'\xfe'+top[3][1:]
    # A changed raster bounds field may have matching payload lengths but
    # must never be silently shifted, cropped, or aligned by rounding.
    top_record=layer((T,L+bound_delta,B,R+bound_delta),top,b'8BIMvmsk'+section(mask),True)
    records=[top_record]
    if pair:records.append(layer((0,0,H,W),[bytes([a])*P for a in BASE]))
    info=struct.pack('>h',len(records))+b''.join(r for r,_ in records)+b''.join(p for _,p in records)
    info+=bytes(len(info)%2)
    merged=b''.join(full_plane(top[k],BASE[k] if pair else 0) for k in range(3))
    if bad_merge:merged=bytes([merged[0]^1])+merged[1:]
    return HEADER.pack(b'8BPS',1,bytes(6),3,H,W,8,3)+bytes(8)+section(section(info)+bytes(4))+bytes(2)+merged


class TightVectorNative(unittest.TestCase):
    def test_one_or_two_layers_exact_source_geometry_and_merge(self):
        for pair in (False,True):
            with self.subTest(pair=pair):
                raw=fixture(pair=pair);rows=native.read_native(raw,native.DIMS)
                self.assertEqual(len(rows),2 if pair else 1)
                self.assertEqual(rows[-1]['nativeMask'],dict(maskShape='rectangle',maskX=(L+R)/2/W,maskY=(T+B)/2/H,
                    maskWidth=(R-L)/W,maskHeight=(B-T)/H,maskFeather=0,maskInvert=False))
                for c,key in enumerate((0,1,2,-1)):
                    self.assertEqual(rows[-1]['planes'][key],full_plane(crop_plane(c)))
                    if pair:self.assertEqual(rows[0]['planes'][key],bytes([BASE[c]])*P)
                # Even the small one-layer file falls inside the old byte
                # budget; reject tight bounds regardless of size on exact MCP.
                if not pair:self.assertLess(len(raw),native.LIMIT)
                with self.assertRaises(ValueError):native.read(raw,native.DIMS)

    def test_explicit_mismatch_or_hidden_alpha_or_merged_difference_refused(self):
        for param in ('bound_delta','bad_alpha','bad_merge','bad_channel','bad_compression','shift_mask'):
            value=1 if param=='bound_delta' else True
            with self.subTest(param=param),self.assertRaises(ValueError):
                native.read_native(fixture(pair=True,**{param:value}),native.DIMS)

    def test_native_confirmation_digest_and_exact_png(self):
        body=fixture(pair=True)
        with tempfile.TemporaryDirectory() as temp:
            media=Path(temp)/'media';media.mkdir()
            previous=media/'prior';previous.write_bytes(b'owned prior')
            before=set(media.iterdir())
            status,result=native.dispatch(Handler(body),fake_store,media)
            self.assertEqual(status,409);self.assertEqual(result['digest'],hashlib.sha256(body).hexdigest())
            self.assertEqual(set(media.iterdir()),before)
            changed=fixture(pair=True,variant=True)
            self.assertEqual(len(native.read_native(changed,native.DIMS)),2)
            self.assertEqual(native.dispatch(Handler(changed,confirm=True,
                digest=result['digest']),fake_store,media)[0],422)
            self.assertEqual(native.dispatch(Handler(fixture(pair=True,bad_merge=True),confirm=True,
                digest=result['digest']),fake_store,media)[0],422)
            self.assertEqual(set(media.iterdir()),before)
            status,result=native.dispatch(Handler(body,confirm=True,digest=result['digest']),fake_store,media)
            self.assertEqual(status,201)
            images=[png_rows(media/(layer['asset']['id']+'.png')) for layer in result['layers']]
            self.assertEqual(images[0],bytes(BASE)*P)
            for c in range(4):self.assertEqual(images[1][c::4],full_plane(crop_plane(c)))
            self.assertEqual(previous.read_bytes(),b'owned prior')
            self.assertEqual(len(set(media.iterdir())-before),4)


if __name__=='__main__':unittest.main()
