"""Held actual official SDK stdio proof: fixed synthetic private PSD pair only."""
import asyncio
import base64
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import stat
import struct
import sys
import tempfile
import unittest
import zlib

try:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters,stdio_client
except ModuleNotFoundError as exc:
    if exc.name!='mcp':raise
    raise unittest.SkipTest('Opt-in actual official SDK required') from None

ROOT=Path(__file__).resolve().parents[1]
W,H=8,6
TOKEN='a'*32
PREVIEW='preview_approved_psd_bottom_first_pair'
EXPORT='export_approved_psd_bottom_first_pair'
PROFILE='bottom-first-pair-v1'
SECRET='SYNTHETIC_PSD_PAIR_PRIVATE'
BASE=bytes((12,45,78,255))*(W*H)
OPAQUE=bytes((209,33,101,255))*(W*H)
BINARY=bytes(v for i in range(W*H) for v in ((0,0,0,0) if i%4==0 else (209,33,101,255)))
CHILD='''import errno,os,platform,runpy,socket,sys
from pathlib import Path
assert sys.flags.isolated and sys.dont_write_bytecode and platform.system()=='Darwin' and platform.machine()=='arm64' and sys.version_info[:3]==(3,13,17)
with socket.socket() as s:
    try:s.bind(('127.0.0.1',0))
    except OSError as exc:assert exc.errno in (errno.EPERM,errno.EACCES)
    else:raise RuntimeError('child network isolation not demonstrated')
source=Path(sys.argv[1]);assert source.name=='cutstudio_mcp.py' and source.is_absolute() and source.is_file()
sys.argv=sys.argv[1:];sys.path.insert(0,str(source.parent));runpy.run_path(str(source),run_name='__main__')
'''


def sha(raw):return hashlib.sha256(raw).hexdigest()


def png(raw,profile):
    def chunk(k,v):return struct.pack('>I',len(v))+k+v+struct.pack('>I',zlib.crc32(k+v))
    scan=b''.join(b'\0'+raw[4*y*W:4*(y+1)*W] for y in range(H))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',W,H,8,6,0,0,0))+chunk(b'iCCP',b'sRGB IEC61966-2.1\0\0'+zlib.compress(profile,3))+chunk(b'IDAT',zlib.compress(scan))+chunk(b'IEND',b'')


def independent_wire(data,top,smart,source,profile):
    # Independent direct struct offsets: not the product reader or cached
    # preview as the source-over oracle. Native readback separately admits
    # only the known smart descriptor/embedded source profile.
    assert 32<len(data)<=8*1024**2
    assert struct.unpack_from('>4sH6sHIIHH',data,0)==(b'8BPS',1,bytes(6),3,H,W,8,3)
    p=26;assert struct.unpack_from('>I',data,p)[0]==0;p+=4
    n=struct.unpack_from('>I',data,p)[0];p+=4
    expected=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    assert data[p:p+n]==expected;p+=n
    size,info_len,count=struct.unpack_from('>IIh',data,p);merged=p+4+size;end=p+8+info_len;p+=10
    assert count==2
    for i,name in enumerate((SECRET+' base',SECRET+' top')):
        assert struct.unpack_from('>iiiiH',data,p)==(0,0,H,W,4);p+=18
        for k in (0,1,2,-1):assert struct.unpack_from('>hI',data,p)==(k,W*H+2);p+=6
        assert data[p:p+12]==b'8BIMnorm'+bytes((255,0,8 if i==1 and smart else 0,0));p+=12
        extra=struct.unpack_from('>I',data,p)[0];p+=4;assert 8<extra<=4096
        assert data[p:p+8]==bytes(8);nn=data[p+8];assert data[p+9:p+9+nn]==name.encode('ascii');p+=extra
    for raw in (BASE,top):
        for k in range(4):
            assert data[p:p+2]==bytes(2);p+=2
            assert data[p:p+W*H]==raw[k::4];p+=W*H
    assert end-p in (0,1) and not any(data[p:end]);assert data[end:end+4]==bytes(4)
    assert (end+4<merged)==smart and data[merged:merged+2]==bytes(2)
    if smart:assert data[end+4: end+12]==b'8BIMlnk2' and source in data[end+4:merged]
    reference=b''.join(top[i:i+4] if top[i+3] else BASE[i:i+4] for i in range(0,len(BASE),4))
    assert data[merged+2:]==b''.join(reference[k::4] for k in range(3))


class PairProtocol(unittest.TestCase):
    def test_real_sdk_preview_separate_export_and_rejections(self):
        sys.path.insert(0,str(ROOT))
        import psd_icc,psd_bottom_first_pair as native
        local=psd_icc.srgb();self.assertIsNotNone(local,'exact system sRGB required')
        with tempfile.TemporaryDirectory(prefix='cut-sdk-psd-pair-') as td:
            root=Path(td).resolve();self.assertEqual(stat.S_IMODE(root.stat().st_mode),0o700)
            for name in ('projects','media','mcp-media-import','mcp-package-output'):(root/name).mkdir(mode=0o700)
            staged=root/'mcp-media-import'/(TOKEN+'.psd-pair.json');output=root/'mcp-package-output'
            sentinel=output/'prior.psd';sentinel.write_bytes(b'fixed synthetic prior');sentinel.chmod(0o600)
            def inventory():return {p.name:sha(p.read_bytes()) for p in output.iterdir() if p.is_file()}
            prior=inventory()
            def params(*args):return StdioServerParameters(command=sys.executable,args=['-I','-B','-c',CHILD,str(ROOT/'cutstudio_mcp.py'),'--data-root',str(root),*args],env={'PYTHONDONTWRITEBYTECODE':'1'})
            def safe(response):
                summary=response.model_dump_json();self.assertNotIn(SECRET,summary);self.assertNotIn(str(root),summary);self.assertNotIn('pngBase64',summary)
                return response
            async def error(c,tool,args,code):
                result=safe(await c.call_tool(tool,args));self.assertTrue(result.is_error);self.assertIn(code,result.model_dump_json())
            async def run():
                async with stdio_client(params()) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        init=await c.initialize();self.assertEqual(init.protocol_version,'2025-11-25')
                        names={t.name for t in (await c.list_tools()).tools};self.assertNotIn(PREVIEW,names);self.assertNotIn(EXPORT,names)
                for top,smart in ((OPAQUE,False),(BINARY,True)):
                    value={'schema':'cut-studio-staged-bottom-first-pair-v1','width':W,'height':H,'smartTop':smart,
                           'base':{'name':SECRET+' base','pngBase64':base64.b64encode(png(BASE,local)).decode()},
                           'top':{'name':SECRET+' top','pngBase64':base64.b64encode(png(top,local)).decode()}}
                    raw=json.dumps(value,separators=(',',':')).encode();staged.write_bytes(raw);staged.chmod(0o600);pair_sha=sha(raw);before=inventory()
                    async with stdio_client(params('--approve-psd-bottom-first-preview',TOKEN,pair_sha)) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=8) as c:
                            await c.initialize();tools={t.name:t for t in (await c.list_tools()).tools};self.assertEqual(set(tools),{PREVIEW})
                            self.assertTrue(tools[PREVIEW].annotations.read_only_hint);self.assertFalse(tools[PREVIEW].annotations.open_world_hint)
                            await error(c,PREVIEW,{'approval_id':'b'*32},'PSD_BOTTOM_FIRST_PAIR_NOT_APPROVED')
                            await error(c,PREVIEW,{'approval_id':TOKEN,'path':'private'},'INVALID_PSD_BOTTOM_FIRST_PAIR_PREVIEW_ARGUMENTS')
                            result=safe(await c.call_tool(PREVIEW,{'approval_id':TOKEN}));self.assertFalse(result.is_error)
                            p=result.structured_content;self.assertEqual(set(p),{'kind','profile','width','height','layerCount','smartTop','confirmationDigest','sourceNamesReturned','sourceBytesReturned','projectMutated','published'})
                            self.assertEqual((p['kind'],p['profile'],p['width'],p['height'],p['layerCount'],p['smartTop']),('approved_psd_bottom_first_pair_preview',PROFILE,W,H,2,smart));self.assertFalse(any(p[k] for k in ('sourceNamesReturned','sourceBytesReturned','projectMutated','published')))
                            digest=p['confirmationDigest'];self.assertRegex(digest,r'^[0-9a-f]{64}$')
                            repeat=safe(await c.call_tool(PREVIEW,{'approval_id':TOKEN}));self.assertEqual(repeat.structured_content,p)
                            self.assertEqual(inventory(),before)
                    async with stdio_client(params('--approve-psd-bottom-first-export',TOKEN,pair_sha,digest)) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=8) as c:
                            await c.initialize();tools={t.name:t for t in (await c.list_tools()).tools};self.assertEqual(set(tools),{EXPORT});self.assertFalse(tools[EXPORT].annotations.read_only_hint or tools[EXPORT].annotations.destructive_hint or tools[EXPORT].annotations.open_world_hint)
                            args={'approval_id':TOKEN,'confirmation_digest':digest}
                            await error(c,EXPORT,args|{'confirmation_digest':'0'*64},'PSD_BOTTOM_FIRST_PAIR_NOT_APPROVED')
                            await error(c,EXPORT,args|{'approval_id':'b'*32},'PSD_BOTTOM_FIRST_PAIR_NOT_APPROVED')
                            await error(c,EXPORT,args|{'filename':'private'},'INVALID_PSD_BOTTOM_FIRST_PAIR_EXPORT_ARGUMENTS')
                            staged.write_bytes(raw+b' ')
                            await error(c,EXPORT,args,'PSD_BOTTOM_FIRST_PAIR_DIGEST_MISMATCH');self.assertEqual(inventory(),before)
                            staged.write_bytes(raw)
                            result=safe(await c.call_tool(EXPORT,args));self.assertFalse(result.is_error);out=result.structured_content
                            self.assertEqual(set(out),{'kind','profile','width','height','layerCount','smartTop','artifactId','sha256','byteSize','sourceNamesReturned','sourceBytesReturned','projectMutated','published'})
                            self.assertEqual((out['kind'],out['profile'],out['width'],out['height'],out['layerCount'],out['smartTop']),('approved_psd_bottom_first_pair_export',PROFILE,W,H,2,smart));self.assertTrue(out['published']);self.assertFalse(any(out[k] for k in ('sourceNamesReturned','sourceBytesReturned','projectMutated')))
                            self.assertRegex(out['artifactId'],r'^[0-9a-f]{32}$');artifact=output/(out['artifactId']+'.psd');by=artifact.read_bytes();self.assertEqual((sha(by),len(by)),(out['sha256'],out['byteSize']));self.assertEqual(stat.S_IMODE(artifact.stat().st_mode),0o600);self.assertEqual(artifact.stat().st_nlink,1)
                            source=base64.b64decode(value['top']['pngBase64'])
                            independent_wire(by,top,smart,source,local)
                            self.assertEqual(native.read(by),(W,H,SECRET+' base',BASE,SECRET+' top',top,source if smart else None))
                            self.assertEqual({k:inventory()[k] for k in before},before);self.assertEqual(len(inventory()),len(before)+1)
                            await error(c,EXPORT,args,'APPROVAL_ALREADY_USED');self.assertEqual(len(inventory()),len(before)+1)
                    self.assertEqual(staged.read_bytes(),raw);self.assertEqual(list((root/'projects').iterdir()),[]);self.assertEqual(list((root/'media').iterdir()),[])
                self.assertEqual({k:inventory()[k] for k in prior},prior);self.assertEqual(len(inventory()),3)
            asyncio.run(run())

if __name__=='__main__':unittest.main()
