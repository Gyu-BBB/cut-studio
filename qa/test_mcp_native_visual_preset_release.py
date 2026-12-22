"""Official SDK release-bound native Gaussian and Posterize preset export."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_native_visual_preset import NAME,SUFFIX
from mcp_read_store import SUFFIX as PROJECT_SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,stdio_client,write

PREVIEW='preview_native_visual_preset'
APPLY='apply_approved_native_visual_preset'
EFFECTS=[dict(type='posterize',enabled=True,levels=4),dict(type='gaussianBlur',enabled=True,x=2.5,y=5.25)]


def request(doc):
    c=doc['clips'][0]
    return dict(project_id=doc['id'],clip_id=c['id'],track_id=c['trackId'],expected_revision=snapshot_revision(doc),release=7)


def flags(a):
    return ('--approve-native-visual-preset-release',a['project_id'],a['clip_id'],a['track_id'],a['expected_revision'],str(a['release']))


class NativeVisualPresetReleaseQA(unittest.TestCase):
    def test_exact_release_and_new_fractional_native_effect(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        projects=root/'projects';out=root/'mcp-render-output'
        for d in (projects,out):d.mkdir(mode=0o700)
        doc=dict(id='preset-release-source',version=1,width=1280,height=720,fps=30,name=PRIVATE_PATH,
          tracks=[dict(id='v1',type='visual')],assets=[dict(id='asset1',type='image',width=320,height=180,duration=5,hasAudio=False)],
          clips=[dict(id='clip',kind='image',assetId='asset1',trackId='v1',start=0,duration=1,effects=EFFECTS)])
        f=write(projects,doc['id'],doc);original=f.read_bytes();args=request(doc)
        async def run():
            async with stdio_client(parameters(root,*flags(args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    r=await c.call_tool(PREVIEW,args);self.assertFalse(r.is_error,r);self.assertEqual(r.structured_content['release'],7)
                    self.assertFalse(list(out.iterdir()))
                    for submitted,code in ((args|{'release':8},'VISUAL_PRESET_EXPORT_NOT_APPROVED'),
                                           ({k:v for k,v in args.items() if k!='release'},'VISUAL_PRESET_EXPORT_NOT_APPROVED'),
                                           (args|{'release':True},'INVALID_VISUAL_PRESET_EXPORT_ARGUMENTS'),
                                           (args|{'path':PRIVATE_PATH},'INVALID_VISUAL_PRESET_EXPORT_ARGUMENTS')):
                        r=await c.call_tool(APPLY,submitted);self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json());self.assertNotIn(PRIVATE_PATH,r.model_dump_json())
                    f.write_text(json.dumps(doc|{'name':'stale'}))
                    r=await c.call_tool(APPLY,args);self.assertIn('REVISION_MISMATCH',r.model_dump_json());f.write_bytes(original)
                    r=await c.call_tool(APPLY,args);self.assertFalse(r.is_error,r)
                    receipt=r.structured_content;self.assertEqual(receipt['release'],7)
                    self.assertNotIn('gaussianBlur',r.model_dump_json());self.assertNotIn(PRIVATE_PATH,r.model_dump_json())
                    p=out/(receipt['exportId']+SUFFIX);self.assertEqual(p.stat().st_mode&0o777,0o600)
                    preset=json.loads(p.read_bytes())
                    self.assertEqual((preset['name'],preset['release'],preset['settings']['effects']),(NAME,7,EFFECTS))
                    r=await c.call_tool(APPLY,args);self.assertIn('APPROVAL_ALREADY_USED',r.model_dump_json())
        asyncio.run(run())
        self.assertEqual(f.read_bytes(),original);self.assertFalse((root/'media').exists())


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser-export':
        root=Path(sys.argv[2]);doc=json.loads((root/'projects'/('preset-release-source'+PROJECT_SUFFIX)).read_bytes());args=request(doc)
        async def render():
            async with stdio_client(parameters(root,*flags(args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize();r=await c.call_tool(APPLY,args);assert not r.is_error,r
                    print(json.dumps(r.structured_content))
        asyncio.run(render())
    else:unittest.main()
