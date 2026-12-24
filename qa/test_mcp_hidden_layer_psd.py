"""No external render: independent raw PSD flag/plane/composite + MCP policy."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import stat
import struct
import tempfile
import unittest

from native_tone import encode,decode
from mcp_read_store import SUFFIX
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,stdio_client,write
from test_mcp_still_psd_export import request
import psd_layers
import psd_export_layers

W,H=1280,720
FLAG='--approve-hidden-layer-psd'
PREVIEW='preview_approved_hidden_layer_psd'
TOOL='export_approved_hidden_layer_psd'
DEFAULT_FLAG='--approve-three-layer-psd'
DEFAULT_TOOL='export_approved_three_layer_psd'


def independent(raw):
    """Own minimal raw v1 reader, no application PSD parser for flag/payload."""
    assert struct.unpack_from('>4sH6xHIIHH',raw)==(b'8BPS',1,3,H,W,8,3)
    pos=26
    for _ in range(2):
        length=struct.unpack_from('>I',raw,pos)[0];pos+=4+length
    section=struct.unpack_from('>I',raw,pos)[0]
    composite_offset=pos+4+section
    pos+=4
    length=struct.unpack_from('>I',raw,pos)[0];pos+=4
    layer_end=pos+length
    count=struct.unpack_from('>h',raw,pos)[0];pos+=2
    rows=[]
    for _ in range(count):
        t,l,b,r,n=struct.unpack_from('>iiiiH',raw,pos);pos+=18
        channels=[struct.unpack_from('>hI',raw,pos+6*i) for i in range(n)]
        pos+=6*n
        sig,mode,opacity,clipping,flag,pad=struct.unpack_from('>4s4sBBBB',raw,pos);pos+=12
        assert (sig,mode,clipping,pad)==(b'8BIM',b'norm',0,0)
        extra=struct.unpack_from('>I',raw,pos)[0];pos+=4+extra
        rows.append({'bounds':(l,t,r-l,b-t),'opacity':opacity,'flag':flag,'channels':channels})
    for row in rows:
        planes={}
        for channel,n in row.pop('channels'):
            assert raw[pos:pos+2]==b'\0\0'
            planes[channel]=raw[pos+2:pos+n];pos+=n
        row['planes']=planes
    assert raw[pos:layer_end] in (b'',b'\0')
    assert raw[composite_offset:composite_offset+2]==b'\0\0'
    composite=raw[composite_offset+2:]
    assert len(composite)==W*H*3
    return rows,composite


def pixel(composite,x,y):
    return tuple(composite[k*W*H+y*W+x] for k in range(3))


def fixture(root,muted=True):
    for d in ('projects','media','mcp-render-output'):(root/d).mkdir(mode=0o700,exist_ok=True)
    assets=[];clips=[];tracks=[];original={}
    # At native-size x=600/640/680 origins: visible red and green overlap,
    # muted blue above both extends farther right. Hidden must remain
    # recoverable from its own channels but never enter the embedded preview.
    for i,(left,rgb) in enumerate(((600,b'\xff\0\0'),(640,b'\0\xff\0'),(680,b'\0\0\xff'))):
        w,h=160,90
        aid=f'image{i}';t=f'v{i}'
        a=dict(id=aid,name=PRIVATE_PATH+'.png',type='image',width=w,height=h,duration=5,hasAudio=False,url='/media/'+aid)
        assets.append(a);tracks.append(dict(id=t,type='visual',name=t,muted=(i==2 and muted)))
        clips.append(dict(id=f'c{i}',assetId=aid,trackId=t,kind='image',start=0,duration=1,
                          x=(left+w/2)/W,y=.5,opacity=(1,.5,.75)[i],scale=.125))
        source=(rgb+b'\xff')*(w*h)
        raw=encode(w,h,None,source)
        path=root/'media'/(aid+'.png');path.write_bytes(raw);original[path]=raw
        side=root/'media'/(aid+'.json');side.write_text(json.dumps(a|{'filename':path.name}));original[side]=side.read_bytes()
    doc=dict(id='fixture',version=1,name='private test',width=W,height=H,fps=30,tracks=tracks,clips=clips,assets=assets)
    p=write(root/'projects','fixture',doc);original[p]=p.read_bytes()
    return doc,original


async def sdk(root,doc,default=False,negative=False,refuse=False,refusal_code="HIDDEN_PSD_REQUIRES_ONE_MUTED_RASTER"):
    a=request(doc,root/'media')
    flag,tool=(DEFAULT_FLAG,DEFAULT_TOOL) if default else (FLAG,TOOL)
    args=(a['project_id'],str(a['frame']),json.dumps(a['source_sha256']),a['expected_revision'])
    async with stdio_client(parameters(root,flag,*args)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize();tools={t.name:t for t in (await c.list_tools()).tools}
            assert (TOOL in tools) is not default
            assert (DEFAULT_TOOL in tools) is default
            assert not tools[tool].annotations.read_only_hint
            if not default:
                pre=await c.call_tool(PREVIEW,a)
                if refuse:
                    assert pre.is_error and refusal_code in pre.model_dump_json(),pre
                    bad=await c.call_tool(tool,a);assert bad.is_error
                    return None
                assert not pre.is_error and pre.structured_content['hiddenPixelsRemainInFile'] is True
                assert pre.structured_content['hiddenIncluded']==1 and pre.structured_content['layerCount']==3
                assert tools[PREVIEW].annotations.read_only_hint
            if negative:
                for req in (a|{'frame':1},a|{'path':PRIVATE_PATH},a|{'source_sha256':a['source_sha256'][:2]}):
                    bad=await c.call_tool(tool,req);assert bad.is_error
                p=root/'media'/'image2.png';original=p.read_bytes()
                p.write_bytes(original+b' ')
                bad=await c.call_tool(tool,a);assert bad.is_error and 'DIGEST_MISMATCH' in bad.model_dump_json()
                p.write_bytes(original)
                project=root/'projects'/('fixture'+SUFFIX);raw=project.read_bytes()
                project.write_text(json.dumps(doc|{'name':'stale'}))
                bad=await c.call_tool(tool,a);assert bad.is_error and 'REVISION_MISMATCH' in bad.model_dump_json()
                project.write_bytes(raw)
                assert not any((root/'mcp-render-output').iterdir())
            got=await c.call_tool(tool,a);assert not got.is_error,got
            assert PRIVATE_PATH not in got.model_dump_json() and all(d not in got.model_dump_json() for d in a['source_sha256'])
            if negative:
                retry=await c.call_tool(tool,a);assert retry.is_error and 'APPROVAL_ALREADY_USED' in retry.model_dump_json()
            return got.structured_content


class HiddenLayerPSDQA(unittest.TestCase):
    def test_exact_synthetic_sdk_visibility_composite_payload(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);doc,original=fixture(root)
            result=asyncio.run(sdk(root,doc,negative=True))
            self.assertEqual(result['hiddenIncluded'],1)
            self.assertIs(result['hiddenPixelsRemainInFile'],True)
            path=root/'mcp-render-output'/(result['exportId']+'.psd')
            self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
            raw=path.read_bytes();records,preview=independent(raw)
            self.assertEqual([(r['bounds'],r['flag'],r['opacity']) for r in records],
                 [((680,315,160,90),2,191),((640,315,160,90),0,128),((600,315,160,90),0,255)])
            n=160*90
            self.assertEqual(records[0]['planes'],{0:b'\0'*n,1:b'\0'*n,2:b'\xff'*n,-1:b'\xff'*n})
            self.assertEqual(records[1]['planes'][-1],b'\xff'*n)
            for pos,expected in (((620,350),(255,0,0)),((660,350),(127,128,0)),((700,350),(127,128,0)),
                                 ((780,350),(0,128,0)),((820,350),(0,0,0))):
                self.assertEqual(pixel(preview,*pos),expected)
            # Independently verify every embedded RGB pixel against the two
            # visible rectangles, not merely the sample points.
            planes=[bytearray(W*H) for _ in range(3)]
            for y in range(315,405):
                off=y*W
                planes[0][off+600:off+640]=b'\xff'*40
                planes[0][off+640:off+760]=b'\x7f'*120
                planes[1][off+640:off+800]=b'\x80'*160
            self.assertEqual(preview,b''.join(planes))
            reimport=root/'reimport';reimport.mkdir()
            parsed=psd_layers.rasterize(raw,reimport,3,preserve_opacity=True)
            self.assertEqual([(p['name'],p['visible'],p['opacity']) for p in parsed],[('v0',True,255),('v1',True,128),('v2',False,191)])
            _,_,_,pixels=decode(Path(parsed[2]['path']).read_bytes(),max_edge=W,max_pixels=W*H)
            self.assertEqual(pixels[(350*W+820)*4:(350*W+820)*4+4],b'\0\0\xff\xff')
            ordinary=asyncio.run(sdk(root,doc,default=True))
            self.assertEqual(ordinary['hiddenOmitted'],1)
            default_rows,default_preview=independent((root/'mcp-render-output'/(ordinary['exportId']+'.psd')).read_bytes())
            self.assertEqual(len(default_rows),2);self.assertTrue(all(r['flag']==0 for r in default_rows))
            self.assertEqual(default_preview,preview)
            self.assertEqual(path.read_bytes(),raw)
            for p,b in original.items():self.assertEqual(p.read_bytes(),b)

    def test_no_hidden_export_without_one_explicit_muted_layer(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);doc,_=fixture(root,muted=False)
            self.assertIsNone(asyncio.run(sdk(root,doc,refuse=True)))
            self.assertFalse(any((root/'mcp-render-output').iterdir()))
            # Malformed truthy value must not silently authorize retained
            # hidden pixels; explicit boolean only.
            doc['tracks'][2]['muted']='false'
            write(root/'projects','fixture',doc)
            self.assertIsNone(asyncio.run(sdk(root,doc,refuse=True,refusal_code='INVALID_PROJECT')))
            self.assertFalse(any((root/'mcp-render-output').iterdir()))

    def test_writer_rejects_ambiguous_visibility(self):
        import io
        rgba=memoryview(b'\xff\0\0\xff')
        for bad in ([False,True],[0],(False,)):
            with self.assertRaisesRegex(ValueError,'visibility'):
                psd_export_layers.encode(io.BytesIO(),1,1,rgba,[('x',rgba)],visibilities=bad)

if __name__=='__main__':unittest.main()
