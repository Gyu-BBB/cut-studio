"""Native hidden raster route: pure synthetic dispatch, no server/browser."""
import copy
import io
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import psd_hidden_export as native
import psd_export_layers
from psd_io import PSD_MIME
from test_mcp_hidden_layer_psd import fixture as mcp_fixture,independent,pixel,W,H
from native_tone import encode


def fixture(root):
    p,original=mcp_fixture(root)
    # Deliberately leave existing MCP fixture unchanged. Only this separate
    # native opt-in candidate requires fully opaque visible layers.
    p["clips"][1]["opacity"]=1
    return p,original


def canonical_capture():
    # Independent exact synthetic frame (not the hidden composer).
    rgba=bytearray(b'\0\0\0\xff'*(W*H))
    for y in range(315,405):
        off=y*W*4
        rgba[off+600*4:off+640*4]=b'\xff\0\0\xff'*40
        rgba[off+640*4:off+760*4]=b'\0\xff\0\xff'*120
        rgba[off+760*4:off+800*4]=b'\0\xff\0\xff'*40
    return bytes(rgba)


class Handler:
    def __init__(self,body,capture=None):
        if isinstance(body,bytes):self.body=body
        else:
            document=json.dumps(body).encode()
            self.body=struct.pack('>I',len(document))+document+(canonical_capture() if capture is None else capture)
        self.events=[];self.wfile=io.BytesIO()
    def data(self,cap):
        assert len(self.body)<=cap
        return self.body
    def send_response(self,status):self.events.append(status)
    def send_header(self,key,value):self.events.append((key,value))
    def end_headers(self):self.events.append('end')


class NativeHiddenPSDQA(unittest.TestCase):
    def test_exact_native_snapshot_and_visible_only_default(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p,original=fixture(root)
            handler=Handler(dict(project=p,frame=0,includeHidden=True))
            native.dispatch(handler,root/'media')
            raw=handler.wfile.getvalue()
            self.assertEqual(handler.events[0],200)
            self.assertIn(('Content-Type',PSD_MIME),handler.events)
            self.assertIn(('Cache-Control','no-store'),handler.events)
            self.assertIn(('Content-Length',str(len(raw))),handler.events)
            self.assertIn(('Content-Disposition','attachment; filename="cut-studio-includes-hidden-layers.psd"'),handler.events)
            rows,preview=independent(raw)
            self.assertEqual([(r['flag'],r['opacity'],r['bounds']) for r in rows],[
                (2,191,(680,315,160,90)),(0,255,(640,315,160,90)),(0,255,(600,315,160,90))])
            n=160*90
            self.assertEqual(rows[0]['planes'],{0:b'\0'*n,1:b'\0'*n,2:b'\xff'*n,-1:b'\xff'*n})
            visible_expected=[bytearray(W*H) for _ in range(3)]
            for y in range(315,405):
                off=y*W
                visible_expected[0][off+600:off+640]=b'\xff'*40
                visible_expected[1][off+640:off+800]=b'\xff'*160
            self.assertEqual(preview,b''.join(visible_expected))
            self.assertEqual(pixel(preview,820,350),(0,0,0))
            self.assertFalse(any((root/'mcp-render-output').iterdir()))
            for path,data in original.items():self.assertEqual(path.read_bytes(),data)
        # The snapshot API deliberately has no visibility support: an
        # unrecognized visibility key cannot mark or add hidden pixels.
        manifest=json.dumps({'width':1,'height':1,'names':['visible'],'visibilities':[False]}).encode()
        packet=struct.pack('>I',len(manifest))+manifest+b'\xff\0\0\xff'*2
        args=psd_export_layers.snapshot(packet)
        buf=io.BytesIO();psd_export_layers.encode(buf,*args)
        plain=buf.getvalue()
        # Locate first layer record flag directly after its four channels.
        pos=26
        for _ in range(2):pos+=4+struct.unpack_from('>I',plain,pos)[0]
        record=pos+4+4+2
        self.assertEqual(plain[record+18+24+10],0)

    def test_reopened_normalized_native_project_payload(self):
        # Exercise the real ordinary saved-project normalization against
        # explicit synthetic registrations, without starting the server.
        from server import validate
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p,_=fixture(root)
            registered={a['id']:(a,root/'media'/(a['id']+'.png')) for a in p['assets']}
            normalized=validate(p,isolated_assets=registered)
            handler=Handler(dict(project=normalized,frame=0,includeHidden=True))
            native.dispatch(handler,root/'media')
            rows,preview=independent(handler.wfile.getvalue())
            self.assertEqual([r['flag'] for r in rows],[2,0,0])
            self.assertEqual(pixel(preview,820,350),(0,0,0))

    def test_explicit_acknowledgement_and_scope_before_any_registered_read(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p,_=fixture(root)
            invalid=[dict(project=p,frame=0),dict(project=p,frame=0,includeHidden=False),
                     dict(project=p,frame=0,includeHidden=1),dict(project=p,frame=0,includeHidden='true'),
                     dict(project=p,frame=0,includeHidden=True,path='/never')]
            for mutate in (lambda d:d.update(width=1920),
                    lambda d:d.update(trackAdjustment={}),
                    lambda d:d.update(stillWorkingColor='srgb-linear-16'),
                    lambda d:d['clips'][2].update(privacyMosaic={'enabled':True}),
                    lambda d:d['clips'][2].update(effects=[{'kind':'blur'}]),
                    lambda d:d['clips'][2].update(blendMode='multiply'),
                    lambda d:d['clips'][2].update(opacity=True),
                    lambda d:d['clips'][0].update(opacity=.75),
                    lambda d:d['clips'][1].update(opacity=.5),
                    lambda d:d['clips'][1].update(scale=.25),
                    lambda d:d['clips'][1].update(x=.50001),
                    lambda d:d['assets'][1].update(colorConversion={}),
                    lambda d:d['tracks'][2].update(muted='true'),
                    lambda d:d['tracks'][2].update(muted=False),
                    lambda d:d['tracks'][1].update(muted=True),
                    lambda d:d['clips'][2].update(start=2),
                    lambda d:d['assets'][2].update(url='file:///never'),
                    lambda d:d['assets'][2].update(hasAudio=True)):
                trial=copy.deepcopy(p);mutate(trial)
                invalid.append(dict(project=trial,frame=0,includeHidden=True))
            with patch.object(native,'_source_metadata',side_effect=AssertionError('must not read any registered file')):
                for req in invalid:
                    h=Handler(req)
                    with self.assertRaisesRegex(ValueError,'Hidden layer PSD'):native.dispatch(h,root/'media')
                    self.assertEqual(h.events,[]);self.assertEqual(h.wfile.getvalue(),b'')

    def test_registered_metadata_png_and_symlink_refusal(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p,_=fixture(root)
            req=dict(project=p,frame=0,includeHidden=True)
            side=root/'media'/'image2.json';before=side.read_bytes()
            side.write_text(json.dumps(json.loads(before)|{'width':161}))
            h=Handler(req)
            with self.assertRaisesRegex(ValueError,'Hidden layer PSD'):native.dispatch(h,root/'media')
            self.assertEqual(h.events,[])
            side.write_bytes(before)
            img=root/'media'/'image2.png';pixels=img.read_bytes()
            img.write_bytes(encode(160,90,None,b'\x01\x00\xff\xff'*(160*90)))
            h=Handler(req)
            with self.assertRaisesRegex(ValueError,'Hidden layer PSD'):native.dispatch(h,root/'media')
            self.assertEqual(h.events,[])
            img.unlink();external=root/'not-approved.png';external.write_bytes(pixels)
            img.symlink_to(external)
            h=Handler(req)
            with self.assertRaisesRegex(ValueError,'Hidden layer PSD'):native.dispatch(h,root/'media')
            self.assertEqual(h.events,[])
            self.assertEqual(external.read_bytes(),pixels)

    def test_untrusted_capture_mismatch_refuses_without_response(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p,_=fixture(root);req=dict(project=p,frame=0,includeHidden=True)
            capture=canonical_capture()
            for index in ((350*W+660)*4,(350*W+820)*4+2,3):
                changed=bytearray(capture);changed[index]^=1
                h=Handler(req,bytes(changed))
                with self.assertRaisesRegex(ValueError,'Visible Canvas composite differs'):native.dispatch(h,root/'media')
                self.assertEqual(h.events,[]);self.assertEqual(h.wfile.getvalue(),b'')
            for raw in (json.dumps(req).encode(),b'\0\0\0\0',b'\x00\x00\x00\x01'+b'x'):
                h=Handler(raw)
                with self.assertRaisesRegex(ValueError,'Hidden layer PSD'):native.dispatch(h,root/'media')
                self.assertEqual(h.events,[])

    def test_visible_alpha_must_be_opaque_and_hidden_can_be_binary(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p,_=fixture(root);req=dict(project=p,frame=0,includeHidden=True)
            img=root/'media'/'image1.png';before=img.read_bytes()
            for transparent_pixel in (b'\0\0\0\0',b'\0\xff\0\x80'):
                img.write_bytes(encode(160,90,None,transparent_pixel+b'\0\xff\0\xff'*(160*90-1)))
                h=Handler(req)
                with self.assertRaisesRegex(ValueError,'Hidden layer PSD'):native.dispatch(h,root/'media')
                self.assertEqual(h.events,[]);self.assertEqual(h.wfile.getvalue(),b'')
            img.write_bytes(before)
            # Binary-alpha hidden interior is recoverable with exact zero
            # RGBA at that pixel and its own independent .75 opacity.
            hidden=root/'media'/'image2.png'
            n=160*90;i=160*40+80
            hidden.write_bytes(encode(160,90,None,b'\0\0\xff\xff'*i+b'\0'*4+b'\0\0\xff\xff'*(n-i-1)))
            h=Handler(req);native.dispatch(h,root/'media')
            rows,preview=independent(h.wfile.getvalue())
            self.assertEqual(rows[0]['opacity'],191);self.assertEqual(rows[0]['flag'],2)
            for band in (2,-1):self.assertEqual(rows[0]['planes'][band],b'\xff'*i+b'\0'+b'\xff'*(n-i-1))
            self.assertEqual(pixel(preview,720,350),(0,255,0))
            self.assertEqual(pixel(preview,820,350),(0,0,0))

    def test_input_change_refuses_before_download(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p,_=fixture(root)
            req=dict(project=p,frame=0,includeHidden=True)
            original_encoder=psd_export_layers.encode
            pixel_path=root/'media'/'image2.png';before=pixel_path.read_bytes()
            def change(*args,**kwargs):
                original_encoder(*args,**kwargs)
                pixel_path.write_bytes(before+b' ')
            handler=Handler(req)
            with patch.object(psd_export_layers,'encode',side_effect=change):
                with self.assertRaisesRegex(ValueError,'Hidden layer PSD'):native.dispatch(handler,root/'media')
            self.assertEqual(handler.events,[]);self.assertEqual(handler.wfile.getvalue(),b'')

if __name__=='__main__':unittest.main()
