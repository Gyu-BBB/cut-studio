"""Pure independent PNG/metric/closed-evidence checks; no HTTP or renderer."""
import json,struct,unittest,zlib,sys,os
from pathlib import Path
from unittest.mock import patch

from qa import guarded_psd_styled_title_http as guard
from qa import psd_styled_title_http_fixture as witness

def packet(w,h,scan):
    def chunk(k,p):return struct.pack('>I',len(p))+k+p+struct.pack('>I',zlib.crc32(k+p))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(scan))+chunk(b'IEND',b'')

class GuardedStyledTitle(unittest.TestCase):
    def test_closed_guard_evidence_separate_from_host(self):
        self.assertEqual(guard.EXPECTED,witness.EXPECTED);self.assertEqual(guard.STAGES,witness.STAGES)
        stages='\n'.join(guard.PREFIX+x for x in guard.STAGES)
        def log(proof):return stages+'\n'+guard.PROOF+json.dumps(proof)
        self.assertEqual(guard.diagnostic(log(guard.EXPECTED))['proof'],guard.EXPECTED)
        for key in ('adobeHostVerified','adobeLiteralParityVerified','browserVerified','mcpVerified'):
            self.assertIsNone(guard.diagnostic(log(dict(guard.EXPECTED,**{key:True})))['proof'])
        self.assertIsNone(guard.diagnostic(log(dict(guard.EXPECTED,fourNativePngFrames=3)))['proof'])
        self.assertIsNone(guard.diagnostic(log(guard.EXPECTED).replace(guard.PREFIX+'renderEdited\n',''))['proof'])
        self.assertIsNone(guard.diagnostic(log(guard.EXPECTED)+'\n'+guard.MATCH+json.dumps(dict(route='export',expected=202,actual=400)))['proof'])
        owned=Path('/private/tmp/psd-styled-title-http-owned-mock')
        with patch.object(guard,'FILTER','exact-fixture-filter'),patch.object(sys,'_cut_psd_bootstrap_code','exact-bootstrap',create=True):
            self.assertEqual(guard.command(owned),[guard.MAC,'-p','exact-fixture-filter',guard.PY,'-I','-S','-B','-c','exact-bootstrap','fixture',str(owned)])
        with patch.dict(os.environ,{'CUT_PSD_EXACT_HEAD':'a'*40,'CUT_PSD_BOOTSTRAP_PIN':'b'*64}):env=guard.environment(owned)
        self.assertEqual(env['CUT_PSD_FAMILY'],'styled')
        for k in ('CUT_STUDIO_QA_LOOPBACK_ONLY','CUT_STUDIO_QA_OWNED_GROUP',guard.OPT):self.assertEqual(env[k],'1')
        for k in ('CUT_STUDIO_DATA','PYTHONPATH','HTTP_PROXY','DYLD_LIBRARY_PATH'):self.assertNotIn(k,env)
        for p in (8768,18768,0,65536):
            with self.assertRaises(AssertionError):witness.Api(p)

    def test_independent_png_filters_and_refusals(self):
        w,h=3,5;stride=w*4;rows=[bytes((19*i+47*y+9)%256 for i in range(stride)) for y in range(h)]
        prev=bytes(stride);scan=bytearray()
        for kind,row in enumerate(rows):
            scan.append(kind)
            for i,x in enumerate(row):
                left=row[i-4] if i>=4 else 0;up=prev[i];diag=prev[i-4] if i>=4 else 0
                if kind==0:v=0
                elif kind==1:v=left
                elif kind==2:v=up
                elif kind==3:v=(left+up)//2
                else:
                    criterion=left+up-diag
                    v=min((left,up,diag),key=lambda value:abs(criterion-value))
                scan.append((x-v)&255)
            prev=row
        raw=packet(w,h,bytes(scan))
        self.assertEqual(witness.png_rgba(raw,w,h),b''.join(rows))
        for bad in (raw+b'x',raw[:-1],raw[:-1]+bytes([raw[-1]^1]),packet(w,h,bytes(scan)+b'x')):
            with self.assertRaises((AssertionError,zlib.error)):witness.png_rgba(bad,w,h)

    def test_independent_font_geometry_and_color_oracle(self):
        # Read only the allowlisted fixed local font metrics, without
        # calling any font renderer or using the product title filters.
        x,y=.25,284/720
        for text,size,color in (('HIT',50,(255,51,0)),('EDIT',64,(34,85,136))):
            box=witness.font_box(text,size,x*witness.W,y*witness.H+size*.32)
            l,t,r,b=map(round,box)
            self.assertTrue(315<=l<=340 and 220<=t<b<=310 and r<530)
            rgba=bytearray(witness.W*witness.H*4)
            for yy in range(t,b):
                offset=(yy*witness.W+l)*4
                rgba[offset:offset+(r-l)*4]=bytes((*color,255))*(r-l)
            # This rectangle is only a pure positive control for the
            # quantitative oracle; it is not claimed to be rendered text.
            self.assertEqual(witness.title_pixels(bytes(rgba),text=text,size=size,color=color,x=x,y=y),(l,t,r,b))
            wrong=bytearray(rgba);start=(t*witness.W+l)*4;wrong[start]^=1
            with self.assertRaises(AssertionError):witness.title_pixels(bytes(wrong),text=text,size=size,color=color,x=x,y=y)
            outside=bytearray(rgba);outside[:4]=bytes((*color,255))
            with self.assertRaises(AssertionError):witness.title_pixels(bytes(outside),text=text,size=size,color=color,x=x,y=y)

if __name__=='__main__':unittest.main()
