"""Official SDK exact data-only native effect preset reapply."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_native_visual_preset_import import _preset_effect
from mcp_read_store import ReadFault,SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,stdio_client,write

TOKEN='b'*32
PREVIEW='preview_native_visual_preset_import'
APPLY='apply_approved_native_visual_preset_import_copy'
FX=dict(type='posterize',enabled=True,levels=4)


def fixture():
    return dict(schema='cut-studio.visual-preset',version=1,name='Private native preset name',settings={'effects':[FX]})


def request(doc):
    c=doc['clips'][0]
    return dict(approval_id=TOKEN,project_id=doc['id'],clip_id=c['id'],track_id=c['trackId'],expected_revision=snapshot_revision(doc))


def flags(args,raw):
    return ('--approve-native-visual-preset-import-copy',TOKEN,sha256(raw).hexdigest(),args['project_id'],
            args['clip_id'],args['track_id'],args['expected_revision'])


def stage(root,raw):
    f=root/'mcp-media-import'/(TOKEN+'.cutpreset.json')
    f.write_bytes(raw);f.chmod(0o600);return f


class NativePresetImportQA(unittest.TestCase):
    def test_no_external_resources_or_unapproved_changes(self):
        obj=fixture()
        for invalid in (obj|{'lut':None},obj|{'plugin':'bad'},obj|{'settings':{'effects':[FX],'x':.3}},
                        obj|{'settings':{'effects':[dict(type='posterize',enabled=True,levels=40)]}}):
            with self.assertRaisesRegex(ReadFault,'PLAIN_POSTERIZE_REQUIRED'):_preset_effect(json.dumps(invalid).encode())
        raw=json.dumps(obj).encode().replace(b'"version": 1',b'"version": 1, "version": 1')
        with self.assertRaisesRegex(ReadFault,'PLAIN_POSTERIZE_REQUIRED'):_preset_effect(raw)

    def test_exact_saved_private_copy_without_media(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        projects=root/'projects'
        for d in (projects,root/'mcp-media-import'):d.mkdir(mode=0o700)
        asset=dict(id='a1',name=PRIVATE_PATH,type='image',width=320,height=180,duration=5,hasAudio=False,url='/media/a1')
        clip=dict(id='clip',assetId='a1',kind='image',trackId='v1',start=0,duration=.5)
        doc=dict(id='preset-import-target',version=1,width=1280,height=720,fps=24,name=PRIVATE_PATH,assets=[asset],
                 tracks=[{'id':'v1','type':'visual'}],clips=[clip])
        f=write(projects,doc['id'],doc);original=f.read_bytes()
        args=request(doc);raw=json.dumps(fixture()).encode();staged=stage(root,raw)
        async def run():
            async with stdio_client(parameters(root,*flags(args,raw))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    r=await c.call_tool(PREVIEW,args);self.assertFalse(r.is_error,r)
                    self.assertEqual(r.structured_content['effectCount'],1)
                    self.assertEqual(list(projects.iterdir()),[f])
                    async def reject(extra,code,m=APPLY):
                        r=await c.call_tool(m,args|extra);self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json());self.assertNotIn(PRIVATE_PATH,r.model_dump_json())
                    await reject({'approval_id':'a'*32},'VISUAL_PRESET_IMPORT_NOT_APPROVED')
                    await reject({'path':PRIVATE_PATH},'INVALID_VISUAL_PRESET_IMPORT_ARGUMENTS',PREVIEW)
                    staged.write_bytes(raw+b'\n');await reject({},'VISUAL_PRESET_IMPORT_DIGEST_MISMATCH');staged.write_bytes(raw)
                    f.write_text(json.dumps(doc|{'name':'stale'}));await reject({},'REVISION_MISMATCH');f.write_bytes(original)
                    r=await c.call_tool(APPLY,args);self.assertFalse(r.is_error,r)
                    for private in (PRIVATE_PATH,'Private native preset name','posterize',TOKEN,sha256(raw).hexdigest(),str(root)):
                        self.assertNotIn(private,r.model_dump_json())
                    pid=r.structured_content['projectId'];copy=json.loads((projects/(pid+SUFFIX)).read_bytes())
                    self.assertEqual(copy,doc|{'id':pid,'clips':[clip|{'effects':[FX]}]})
                    await reject({},'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        self.assertEqual(staged.read_bytes(),raw);self.assertEqual(f.read_bytes(),original)
        self.assertFalse((root/'media').exists());self.assertFalse((root/'luts').exists())


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-copy':
        root=Path(sys.argv[2]);doc=json.loads((root/'projects'/('preset-import-target'+SUFFIX)).read_bytes())
        (root/'mcp-media-import').mkdir(mode=0o700)
        raw=Path(sys.argv[3]).read_bytes();stage(root,raw);args=request(doc)
        async def apply():
            async with stdio_client(parameters(root,*flags(args,raw))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize();r=await c.call_tool(APPLY,args);assert not r.is_error,r
                    print(json.dumps(r.structured_content))
        asyncio.run(apply())
    else:unittest.main()
