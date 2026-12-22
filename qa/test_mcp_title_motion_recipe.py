"""Official SDK validation for exact GFX-19 built-in motion replacements."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_title_motion_recipe import _native_recipes,recipe_copy
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,stdio_client,write

PREVIEW='preview_title_motion_recipe'
APPLY='apply_approved_title_motion_recipe_copy'


def request(doc,clip='target'):
    return dict(project_id=doc['id'],clip_id=clip,track_id='v1',recipe='lower',duration_frames=36,
                expected_revision=snapshot_revision(doc))


def flags(r):
    return '--approve-title-motion-recipe-copy',r['project_id'],r['clip_id'],r['track_id'],r['recipe'],str(r['duration_frames']),r['expected_revision']


class TitleMotionRecipeQA(unittest.TestCase):
    def test_sdk_and_exact_builtin_timing_scope(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        folder=root/'projects';folder.mkdir(mode=0o700)
        title={'id':'target','trackId':'v1','kind':'text','text':SECRET+' Bilingual title','fontFamily':'Apple SD Gothic Neo',
               'sourceIn':0,'start':0,'duration':1,'color':'#ff4400',**_native_recipes()['title']}
        doc={'id':'fixture','version':1,'name':PRIVATE_PATH,'width':1280,'height':720,'fps':24,
             'assets':[],'tracks':[{'id':'v1','type':'visual'}],'clips':[title]}
        f=write(folder,doc['id'],doc);original=f.read_bytes()
        async def run():
            r=request(doc)
            async with stdio_client(parameters(root,'--enable-title-motion-recipe-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    result=await client.call_tool(PREVIEW,r)
                    self.assertFalse(result.is_error,result)
                    self.assertEqual((result.structured_content['beforeRecipe'],result.structured_content['targetRecipe']),('title','lower'))
                    for secret in (SECRET,PRIVATE_PATH,str(root)):
                        self.assertNotIn(secret,result.model_dump_json())
                    for extra,code in (({'recipe':'user-defined'},'INVALID_TITLE_MOTION_PREVIEW_ARGUMENTS'),
                        ({'duration_frames':14},'TITLE_MOTION_DURATION_UNSUPPORTED'),
                        ({'duration_frames':True},'INVALID_TITLE_MOTION_PREVIEW_ARGUMENTS'),
                        ({'text':PRIVATE_PATH},'INVALID_TITLE_MOTION_PREVIEW_ARGUMENTS')):
                        result=await client.call_tool(PREVIEW,r|extra)
                        self.assertTrue(result.is_error,result)
                        self.assertIn(code,result.model_dump_json())
                    self.assertEqual(list(folder.iterdir()),[f])
            async with stdio_client(parameters(root,*flags(r))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(extra,code):
                        reply=await client.call_tool(APPLY,r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                    await reject({'recipe':'intro'},'TITLE_MOTION_NOT_APPROVED')
                    await reject({'duration_frames':30},'TITLE_MOTION_NOT_APPROVED')
                    stale=doc|{'name':'changed'};f.write_text(json.dumps(stale));await reject({},'REVISION_MISMATCH')
                    f.write_bytes(original)
                    reply=await client.call_tool(APPLY,r)
                    self.assertFalse(reply.is_error,reply)
                    for secret in (SECRET,PRIVATE_PATH,str(root)):
                        self.assertNotIn(secret,reply.model_dump_json())
                    result=reply.structured_content
                    dest=folder/(result['projectId']+SUFFIX)
                    expected=json.loads(original);expected['id']=result['projectId']
                    expected['clips'][0].update(_native_recipes()['lower']|{'duration':1.5})
                    self.assertEqual(json.loads(dest.read_bytes()),expected)
                    await reject({},'APPROVAL_ALREADY_USED')
                    self.assertCountEqual(folder.iterdir(),[f,dest])
        asyncio.run(run())
        self.assertEqual(f.read_bytes(),original)
        for case,code in [('custom','TITLE_MOTION_NOT_BUILTIN'),('overlap','TITLE_MOTION_COMPOSITE_UNSUPPORTED')]:
            p=json.loads(original)
            if case=='custom':p['clips'][0]['y']=.43
            if case=='overlap':p['clips'].append({**p['clips'][0],'id':'next','start':1.25,'duration':1})
            result=recipe_copy(p,dict(projectId=p['id'],clipId='target',trackId='v1',recipe='lower',
                                       durationFrames=36,expectedRevision=snapshot_revision(p)),new_project_id='new')
            self.assertEqual(result['error']['code'],code)


if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--browser-copy':
        root=Path(sys.argv[2])
        src=json.loads((root/'projects'/'motion-source.cutstudio.json').read_bytes())
        r=request(src,src['clips'][0]['id'])
        async def publish():
            async with stdio_client(parameters(root,*flags(r))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    reply=await client.call_tool(APPLY,r)
                    assert not reply.is_error,reply
                    print(json.dumps(reply.structured_content))
        asyncio.run(publish())
    else:
        unittest.main()
