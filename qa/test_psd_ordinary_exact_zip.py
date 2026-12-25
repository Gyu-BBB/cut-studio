"""Independent synthetic RGB8 exact-layer ZIP/ZIP-prediction wire fixtures."""
import hashlib
import io
import struct
import unittest
from unittest.mock import Mock, patch
import zlib

import psd_icc
import psd_ordinary_exact as native
from psd_layers import Reader
from qa.test_psd_ordinary_exact import W, H, source_rows, section, pack, request, merged


def packed(scanlines, code, invalid=None):
    if code==0:return b'\0\0'+b''.join(scanlines)
    if code==1:
        packets=[pack(r) for r in scanlines]
        return b'\0\1'+struct.pack('>'+str(len(packets))+'H',*[len(x) for x in packets])+b''.join(packets)
    if code==3:
        # Author predictor independently: the first sample remains plain and
        # each difference is calculated from the original, not decoded, row.
        payload=b''.join(bytes([r[0]])+bytes((b-a)%256 for a,b in zip(r,r[1:])) for r in scanlines)
    else:payload=b''.join(scanlines)
    if invalid=='shortDecoded':payload=payload[:-1]
    if invalid=='extraDecoded':payload+=b'\0'
    if invalid=='bomb':payload=b'\0'*10000
    wire=zlib.compress(payload)
    if invalid=='trailing':wire+=b'\0'
    if invalid=='concatenated':wire+=zlib.compress(b'')
    if invalid=='truncated':wire=wire[:-1]
    if invalid=='checksum':wire=wire[:-1]+bytes([wire[-1]^1])
    if invalid=='rawDeflate':wire=wire[2:-4]
    if invalid=='wrongPrediction':code=2 if code==3 else 3
    return struct.pack('>H',code)+wire


def fixture(*,mode=2,merged_mode=3,implicit_base=False,invalid=None,location='layer'):
    """Standard top-down plane records, each channel's zlib member distinct."""
    rows=source_rows(W,H);preview=merged(rows,W,H);records=[]
    if invalid=='badMerged':preview=bytes([preview[0]^1])+preview[1:]
    for i,row in reversed(list(enumerate(rows))):
        l,t,w,h=row['bounds'];planes=[]
        keys=(0,1,2) if implicit_base and i==0 else (0,1,2,-1)
        for j,key in enumerate(keys):
            plane=row['rgba'][j::4]
            scanlines=[plane[y*w:(y+1)*w] for y in range(h)]
            code=mode if isinstance(mode,int) else (i+j)%4
            corruption=invalid if i==2 and j==0 and location=='layer' and invalid!='badMerged' else None
            if corruption:code=3
            planes.append((key,packed(scanlines,code,corruption)))
        name=row['name'].encode('ascii');extra=bytes(8)+bytes([len(name)])+name+bytes((-(len(name)+1))%4)
        record=(struct.pack('>iiiiH',t,l,t+h,l+w,len(keys))+
                b''.join(struct.pack('>hI',k,len(p)) for k,p in planes)+b'8BIMnorm'+
                bytes((row['opacity'],0,0,0))+section(extra))
        records.append((record,b''.join(p for _,p in planes)))
    info=struct.pack('>h',len(records))+b''.join(r for r,_ in records)+b''.join(p for _,p in records)
    info+=bytes(len(info)%2)
    profile=psd_icc.srgb()
    icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    scanlines=[preview[k::4][y*W:(y+1)*W] for k in range(3) for y in range(H)]
    composite=packed(scanlines,merged_mode,invalid if location=='merged' and invalid!='badMerged' else None)
    return (struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,H,W,8,3)+bytes(4)+
            section(icc)+section(section(info)+bytes(4))+composite)


@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class ExactZip(unittest.TestCase):
    def test_layer_and_composite_compression_are_independent(self):
        expected=source_rows(W,H);rgb=merged(expected,W,H)
        for mode in (2,3,'mixed'):
            for merged_mode in (0,1,2,3):
                for implicit in (False,True):
                    with self.subTest(mode=mode,merged=merged_mode,implicit=implicit):
                        w,h,rows=native.read(fixture(mode=mode,merged_mode=merged_mode,implicit_base=implicit),5,(str(W),str(H)))
                        for got,want in zip(rows,expected,strict=True):
                            self.assertEqual((got['name'],got['bounds'],got['opacity']),(want['name'],want['bounds'],want['opacity']))
                            self.assertEqual([got['channels'][k] for k in (0,1,2,-1)],[want['rgba'][i::4] for i in range(4)])
                        out=io.BytesIO();native.write(out,w,h,rows)
                        self.assertEqual(out.getvalue()[-3*w*h:],b''.join(rgb[k::4] for k in range(3)))
                        again=native.read(out.getvalue(),5,(str(w),str(h)))[2]
                        self.assertEqual([r['channels'] for r in rows],[r['channels'] for r in again])
                        self.assertEqual([r['bounds'] for r in rows],[r['bounds'] for r in again])

    def test_predictor_restarts_at_each_scanline_and_plane(self):
        rows=[bytes([250,1,254]),bytes([7,0,255]),bytes([17,220,8])]*3
        for code in (2,3):
            self.assertEqual(list(native.rasters(Reader(packed(rows,code)),3,3,3)),rows)

    def test_invalid_wire_does_not_reach_registration(self):
        store=Mock()
        with patch.object(native,'registration') as registration:
            for kind in ('shortDecoded','extraDecoded','bomb','trailing','concatenated','truncated','checksum','rawDeflate','wrongPrediction'):
                for location in ('layer','merged'):
                    with self.subTest(kind=kind,location=location):
                        raw=fixture(invalid=kind,location=location)
                        with self.assertRaises(ValueError):native.read(raw,5,(str(W),str(H)))
                        self.assertEqual(native.dispatch_import(request(raw),store,None)[0],422)
                        self.assertEqual(native.dispatch_import(request(raw,True,hashlib.sha256(raw).hexdigest()),store,None)[0],422)
            registration.assert_not_called();store.assert_not_called()

    def test_exact_merged_bytes_and_digest_required(self):
        store=Mock()
        with patch.object(native,'registration') as registration:
            raw=fixture(invalid='badMerged')
            self.assertEqual(native.dispatch_import(request(raw),store,None)[0],422)
            raw=fixture(mode='mixed',merged_mode=3)
            code,report=native.dispatch_import(request(raw),store,None)
            self.assertEqual(code,409)
            self.assertEqual(report['digest'],hashlib.sha256(raw).hexdigest())
            self.assertEqual(native.dispatch_import(request(raw,True,'0'*64),store,None)[0],422)
            registration.assert_not_called();store.assert_not_called()


if __name__=='__main__':
    unittest.main()
