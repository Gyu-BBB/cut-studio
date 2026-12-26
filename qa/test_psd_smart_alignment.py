"""Pure byte framing, old reader compatibility and exact corrected output."""
import struct
import zlib
import unittest
import psd_smart_exact as native
import psd_smart_raster as legacy
from qa.test_psd_smart_exact import make,W,H
from qa.psd_smart_exact_http_fixture import extracted,exact_export
class Alignment(unittest.TestCase):
    def test_legacy_and_canonical_descriptor_alignment(self):
        # Existing independently authored fixture remains unchanged: its odd
        # PlLd length places the external zero before the next 8BIM signature.
        for binary in (False,True):
            old,rgba,png=make(binary_alpha=binary)
            old_header=old.index(b'8BIMPlLd');old_length=struct.unpack_from('>I',old,old_header+8)[0]
            self.assertEqual(old_length,479)
            self.assertEqual(old[old_header+12+old_length:old_header+16+old_length],b'\0' + b'8BI')
            exported=native.write(W,H,'Proof smart',png,rgba)
            start=exported.index(b'8BIMPlLd');new_length=struct.unpack_from('>I',exported,start+8)[0]
            self.assertEqual(new_length,480)
            sold=start+12+new_length;self.assertEqual(exported[sold:sold+8],b'8BIMSoLd')
            self.assertEqual(struct.unpack_from('>I',exported,sold+8)[0],1248)
            self.assertEqual(exact_export(exported,old,rgba,png,w=W,h=H,binary_alpha=binary),len(exported))
            expected=(W,H,'Proof smart',(0,0,W,H))
            for body in (old,exported):
                doc=legacy.read(body,exact=True,allow_binary_alpha=binary)
                self.assertEqual(doc[:4],expected);self.assertEqual(doc[5],png)
                self.assertEqual(doc[4],{c:rgba[i::4] for i,c in enumerate((0,1,2,-1))})
                self.assertEqual(doc[7],b''.join(rgba[i::4] for i in range(4 if binary else 3)))
            # Canonical-only witness must not accidentally accept the old
            # broken framing as newly exported format.
            with self.assertRaises(AssertionError):extracted(old,W,H,canonical=True,binary_alpha=binary)
            # A nonzero pad is not semantic padding and must be refused by
            # the unchanged strict parser and independent canonical oracle.
            bad=bytearray(exported);bad[sold-1]=1
            with self.assertRaises(ValueError):legacy.read(bytes(bad),exact=True,allow_binary_alpha=binary)
            with self.assertRaises(AssertionError):exact_export(bytes(bad),old,rgba,png,w=W,h=H,binary_alpha=binary)
    def test_all_inner_link_padding_cases_and_exact_png(self):
        # Valid independent ancillary PNG text chunks vary the encoded size
        # without changing pixels, covering all four inner alignment cases.
        old,rgba,png=make();expected=set()
        for extra in range(4):
            payload=b'Proof\0'+b'x'*extra;key=b'tEXt'
            chunk=struct.pack('>I',len(payload))+key+payload+struct.pack('>I',zlib.crc32(key+payload))
            data=png[:-12]+chunk+png[-12:]
            body=native.write(W,H,'Proof smart',data,rgba)
            at=body.index(b'8BIMlnk2');outer=struct.unpack_from('>I',body,at+8)[0];rawlen=struct.unpack_from('>Q',body,at+12)[0]
            pad=(-rawlen)%4;expected.add(pad)
            self.assertEqual(outer,8+rawlen+pad)
            self.assertEqual(body[at+20+rawlen:at+20+rawlen+pad],bytes(pad))
            self.assertEqual(extracted(body,W,H,canonical=True)[5],data)
            if pad:
                bad=bytearray(body);bad[at+20+rawlen]=1
                with self.assertRaises(ValueError):legacy.read(bytes(bad),exact=True)
                with self.assertRaises(AssertionError):extracted(bytes(bad),W,H,canonical=True)
        self.assertEqual(expected,{0,1,2,3})
    def test_existing_malformed_wire_refusals(self):
        for variant in ('external','alias','transform','id','descriptorNameNul','textIdNul','instanceNul','warpValueLong','warpOrderDouble','timeNumeratorDouble','frameCountDouble','transformLong','binaryPositiveCount','binaryHeaderThree','binaryShortMerge'):
            with self.subTest(variant=variant):
                bad,_,_=make(binary_alpha=True,invalid=variant)
                with self.assertRaises(ValueError):legacy.read(bad,exact=True,allow_binary_alpha=True)
if __name__=='__main__':unittest.main()
