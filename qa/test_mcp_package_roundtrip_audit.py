"""Exact private v1 package audit with no archive extraction or media decoding."""
import asyncio
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from mcp_package_roundtrip_audit import audit
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,PRIVATE_PATH
from mcp_read_store import ReadFault

TOOL='get_approved_package_roundtrip_audit'
FLAG='--approve-package-roundtrip-audit'
TOKEN='c'*32
SUFFIXES=('.zip','.original.cutstudio.json','.reopened.cutstudio.json')


def fixture():
    # Deliberate data-only archive fixture: payload is not video; the structural
    # audit must never misrepresent this as a media decode or CRC proof.
    asset={'id':'original-a','name':'Synthetic owned.mp4','type':'video','width':1280,'height':720,'duration':.2,'hasAudio':True}
    original={'version':1,'id':'original-p','name':'Private synthetic project','width':1280,'height':720,'fps':30,
              'tracks':[{'id':'v','name':'Private synthetic track','type':'visual'}],'assets':[asset],
              'clips':[{'id':'v1','kind':'video','assetId':asset['id'],'trackId':'v','start':0,'duration':.2,'sourceIn':0}],
              'markers':[],'exportRange':{}}
    reopened={**original,'id':'reopened-p','assets':[asset|{'id':'new-a'}],
              'clips':[original['clips'][0]|{'assetId':'new-a'}]}
    bio=io.BytesIO()
    with zipfile.ZipFile(bio,'w',compression=zipfile.ZIP_STORED) as z:
        z.writestr('manifest.json',json.dumps({'kind':'cut-studio-project-package','version':1,
                  'project':original|{'assets':[{'id':asset['id']}]},
                  'media':[{'id':asset['id'],'name':asset['name'],'file':'media/000.mp4'}]}))
        z.writestr('media/000.mp4',b'synthetic structural payload only')
    return (bio.getvalue(),json.dumps(original).encode(),json.dumps(reopened).encode())


def seed(root,raws):
    for folder in ('projects','mcp-media-import'):(root/folder).mkdir(mode=0o700,exist_ok=True)
    files=[]
    for suffix,raw in zip(SUFFIXES,raws):
        f=root/'mcp-media-import'/(TOKEN+suffix);f.write_bytes(raw);f.chmod(0o600);files.append(f)
    return files


async def sdk(root,raws,negatives=False):
    files=seed(root,raws);hashes=[hashlib.sha256(x).hexdigest() for x in raws]
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=8) as c:
            await c.initialize();assert TOOL not in {t.name for t in (await c.list_tools()).tools}
    async with stdio_client(parameters(root,FLAG,TOKEN,*hashes)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            tools={t.name:t for t in (await c.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            reply=await c.call_tool(TOOL,{'approval_id':TOKEN})
            assert not reply.is_error,reply
            data=reply.structured_content
            assert not data['archiveMediaExtracted'] and not data['archiveMediaCrcChecked'] and not data['decodedOutputVerified']
            for value in ('Synthetic owned','Private synthetic','original-a','reopened-p',str(root),*hashes):
                assert value not in reply.model_dump_json()
            if negatives:
                for args in ({'approval_id':'f'*32},{'approval_id':TOKEN,'path':PRIVATE_PATH}):
                    bad=await c.call_tool(TOOL,args)
                    assert bad.is_error and PRIVATE_PATH not in bad.model_dump_json()
                files[2].write_bytes(raws[2]+b' ')
                bad=await c.call_tool(TOOL,{'approval_id':TOKEN})
                assert bad.is_error and 'PACKAGE_AUDIT_REOPENED_DIGEST_MISMATCH' in bad.model_dump_json()
                files[2].write_bytes(raws[2])
    for f,raw in zip(files,raws):assert f.read_bytes()==raw
    return data


class PackageRoundtripAuditQA(unittest.TestCase):
    def test_structure_only_never_opens_archive_media(self):
        raw,origin,copy=fixture()
        real=zipfile.ZipFile.open
        def guarded(z,name,*a,**kw):
            assert name=='manifest.json',name
            return real(z,name,*a,**kw)
        with patch.object(zipfile.ZipFile,'open',guarded):
            good=audit(raw,origin,copy)
            self.assertTrue(good['allStructuralChecksPassed'])
            self.assertFalse(good['decodedOutputVerified'])
            reopened=json.loads(copy);reopened['clips'][0]['start']=0.033333333
            bad=audit(raw,origin,json.dumps(reopened).encode())
            self.assertFalse(bad['allStructuralChecksPassed'])
            self.assertFalse(bad['authoredCopyMatches'])
            with self.assertRaises(ReadFault):audit(raw[:-2],origin,copy)

    def test_actual_sdk(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);raws=fixture()
            result=asyncio.run(sdk(root,raws,True))
            self.assertEqual(result,audit(*raws))
            reopened=json.loads(raws[2]);reopened['clips'][0]['start']=0.03333333
            self.assertFalse(asyncio.run(sdk(root,(raws[0],raws[1],json.dumps(reopened).encode())))['allStructuralChecksPassed'])
            self.assertEqual(list((root/'projects').iterdir()),[])
            self.assertEqual({x.name for x in root.iterdir()},{'projects','mcp-media-import'})


if __name__=='__main__':
    if len(sys.argv)==5:
        print(json.dumps(asyncio.run(sdk(Path(sys.argv[1]),tuple(Path(x).read_bytes() for x in sys.argv[2:]),True))))
    else:unittest.main()
