"""Independent literal authored fixtures; no file/plugin/host execution."""
import hashlib
import io
import json
import struct
import unittest

import authored_vstpreset as p

# Construct fixtures from the documented byte layout and app-authored C
# state contract, independently of production struct definitions/writer.
PREFIX=bytes.fromhex('5653543301000000')+b'91D09C91CA16480CBBA784211956D903'+bytes.fromhex('4000000000000000')
SUFFIX=bytes.fromhex('4c69737402000000436f6d7030000000000000000800000000000000436f6e7438000000000000000800000000000000')
FIXTURES=tuple(PREFIX+b'CSG1'+bytes((n,0,0,0))+b'CSE1'+bytes((n,0,0,0))+SUFFIX for n in (1,2,3,4))


def replace(data,start,new):return data[:start]+new+data[start+len(new):]


class Preset(unittest.TestCase):
    def test_literal_documented_layout_and_all_four_exact_state_pairs(self):
        for i,fixture in enumerate(FIXTURES):
            self.assertEqual(len(fixture),112)
            self.assertEqual(p.write(i),fixture)
            d=p.read(fixture);self.assertEqual(d.step_index,i)
            self.assertEqual(d.component_state,fixture[48:56]);self.assertEqual(d.controller_state,fixture[56:64])
            self.assertEqual(p.write(d.step_index),fixture)
            r=p.inspect(fixture,hashlib.sha256(fixture).hexdigest())
            self.assertEqual(r['linearGainNumerator'],i+1);self.assertEqual(r['linearGainDenominator'],4)
            for k in ('externalPresetCompatibilityVerified','pluginLoaded','controllerMutated','projectWritten','grantsApproval'):
                self.assertIs(r[k],False)

    def test_malformed_and_unsupported_containers_refuse(self):
        f=FIXTURES[1];bad=[f[:-1],f+b'\0',f*2,bytearray(f),None,
          replace(f,0,b'XXXX'),replace(f,4,struct.pack('<i',2)),replace(f,8,b'91D09C91CA16480CBBA784211956D904'),
          replace(f,8,b'91D09C91CA16480CBBA784211956D901'),replace(f,8,b'91D09C91CA16480CBBA784211956D902'),
          replace(f,8,b'0'*32),replace(f,8,b'91d09c91ca16480cbba784211956d903'),
          replace(f,40,struct.pack('<q',-1)),replace(f,40,struct.pack('<q',65)),replace(f,40,struct.pack('<q',2**63-1)),
          replace(f,64,b'xxxx'),replace(f,68,struct.pack('<i',-1)),replace(f,68,struct.pack('<i',1)),
          replace(f,68,struct.pack('<i',2**31-1)),replace(f,72,b'Info'),replace(f,72,b'Prog'),replace(f,92,b'Comp'),
          replace(f,76,struct.pack('<q',47)),replace(f,76,struct.pack('<q',56)),replace(f,96,struct.pack('<q',48)),
          replace(f,84,struct.pack('<q',-8)),replace(f,104,struct.pack('<q',9)),replace(f,104,struct.pack('<q',2**63-1)),
          replace(f,48,b'XXXX'),replace(f,56,b'CSG1'),replace(f,52,b'\x00'),replace(f,52,b'\x05'),
          replace(f,53,b'\x01'),replace(f,60,b'\x03'),replace(f,63,b'\x01')]
        for fixture in bad:
            with self.subTest(fixture_type=type(fixture)),self.assertRaisesRegex(ValueError,p.ERROR):p.read(fixture)

    def test_exact_step_and_digest(self):
        for bad in (True,False,-1,4,1.0,'1',None):
            with self.assertRaisesRegex(ValueError,p.ERROR):p.write(bad)
        for pin in ('0'*64,'A'*64,'missing',None):
            with self.assertRaisesRegex(ValueError,p.ERROR):p.inspect(FIXTURES[0],pin)

    def test_explicit_cli_bytes_boundary(self):
        fixture=FIXTURES[3];pin=hashlib.sha256(fixture).hexdigest()
        out=io.BytesIO();err=io.StringIO()
        self.assertEqual(p.main(['write','3','--approve-authored-preset-write'],output_bytes=out,error=err),0)
        self.assertEqual(out.getvalue(),fixture);self.assertEqual(err.getvalue(),'')
        out=io.BytesIO();err=io.StringIO()
        self.assertEqual(p.main(['inspect',pin,'--approve-authored-preset-inspect'],input_bytes=io.BytesIO(fixture),output_bytes=out,error=err),0)
        self.assertEqual(json.loads(out.getvalue())['stepIndex'],3)
        class NoRead:
            def read(self,*a):raise AssertionError('unapproved input read')
        for args,source in ((['inspect',pin],NoRead()),(['inspect','bad','--approve-authored-preset-inspect'],NoRead()),
                            (['write','3'],NoRead()),(['inspect',pin,'--approve-authored-preset-inspect'],io.BytesIO(fixture+b'x'))):
            out=io.BytesIO();err=io.StringIO()
            self.assertEqual(p.main(args,input_bytes=source,output_bytes=out,error=err),1)
            self.assertEqual(out.getvalue(),b'');self.assertEqual(err.getvalue(),p.ERROR+'\n')

if __name__=='__main__':unittest.main()
