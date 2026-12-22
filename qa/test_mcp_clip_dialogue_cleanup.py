"""Genuine official SDK stdio test; no source file required for dialogue cleanup approvals."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

import audio_fx
from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,project,stdio_client,write

PRE='preview_clip_dialogue_cleanup'
APPLY='apply_approved_clip_dialogue_cleanup_copy'
FLAG='--enable-clip-dialogue-cleanup-preview'
SETTING={'dehum':{'enabled':True,'frequency':60},
         'deesser':{'enabled':True,'frequency':6500,'threshold':-20,'depth':8}}



def cli(root,req):
    return parameters(root,'--approve-clip-dialogue-cleanup-copy',req['project_id'],req['clip_id'],req['track_id'],
                      req['expected_revision'],json.dumps(req['setting']))


async def approved(root,req):
    async with stdio_client(cli(root,req)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as c:
            await c.initialize()
            before=await c.call_tool(PRE,req)
            after=await c.call_tool(APPLY,req)
            if before.is_error or after.is_error:raise ValueError(f'{before} {after}')
            for k in ('savedDialogueCleanup','plannedDialogueCleanup','clipId','trackId','filesVerified'):
                assert before.structured_content[k]==after.structured_content[k]
            return after.structured_content


class DialogueCleanupQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects'
        self.projects.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['assets'].append({'id':'owned-audio','type':'audio','duration':3.0,
                                   'name':SECRET,'path':PRIVATE_PATH,'filename':PRIVATE_PATH})
        self.fx=audio_fx.normalize({'eq':{'enabled':True,'bands':[{'frequency':1000,'gain':2}]},'limiter':{'enabled':True}})
        self.doc['clips'][2].update(assetId='owned-audio',audioFX=self.fx)
        self.file=write(self.projects,'fixture',self.doc)
        self.before=self.file.read_bytes()
        self.request={'project_id':'fixture','clip_id':'clip-audio','track_id':'a1',
                      'expected_revision':snapshot_revision(self.doc),'setting':SETTING}

    def test_official_sdk_approval_copy_and_exact_filters(self):
        async def run():
            async with stdio_client(parameters(self.root,FLAG)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertIn(PRE,tools)
                    self.assertTrue(tools[PRE].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    for group,k,v in [('dehum','frequency',59),('dehum','frequency',50.0),('dehum','enabled',1),
                                      ('deesser','threshold',-37),('deesser','depth',8.000001),('deesser','depth','4'),('deesser','depth',16)]:
                        edit=copy.deepcopy(SETTING)
                        edit[group][k]=v
                        r=await c.call_tool(PRE,self.request|{'setting':edit})
                        self.assertTrue(r.is_error,r)
                        self.assertIn('INVALID_CLIP_DIALOGUE_CLEANUP_ARGUMENTS',r.model_dump_json())
                    q=await c.call_tool(PRE,self.request|{'setting':{key:self.fx[key] for key in SETTING}})
                    self.assertIn('CLIP_DIALOGUE_CLEANUP_NO_CHANGE',q.model_dump_json())
                    self.assertEqual(list(self.projects.iterdir()),[self.file])
            async with stdio_client(cli(self.root,self.request)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    mutated=copy.deepcopy(SETTING)
                    mutated['dehum']['frequency']=50
                    reject=await c.call_tool(APPLY,self.request|{'setting':mutated})
                    self.assertIn('CLIP_DIALOGUE_CLEANUP_NOT_APPROVED',reject.model_dump_json())
                    self.file.write_text(json.dumps(self.doc|{'name':'changed saved document'}))
                    stale=await c.call_tool(APPLY,self.request)
                    self.assertIn('REVISION_MISMATCH',stale.model_dump_json())
                    self.file.write_bytes(self.before)
                    good=await c.call_tool(APPLY,self.request)
                    self.assertFalse(good.is_error,good)
                    for private in (PRIVATE_PATH,SECRET,'owned-audio',str(self.root)):
                        self.assertNotIn(private,good.model_dump_json())
                    data=good.structured_content
                    self.assertEqual(data['savedDialogueCleanup'],{key:self.fx[key] for key in SETTING})
                    self.assertEqual(data['plannedDialogueCleanup'],SETTING)
                    saved=json.loads((self.projects/(data['projectId']+SUFFIX)).read_bytes())
                    expected=json.loads(self.before)
                    expected['id']=data['projectId']
                    expected['clips'][2]['audioFX'].update(SETTING)
                    self.assertEqual(saved,expected)
                    self.assertEqual(self.file.read_bytes(),self.before)
                    again=await c.call_tool(APPLY,self.request)
                    self.assertIn('APPROVAL_ALREADY_USED',again.model_dump_json())
        asyncio.run(run())

    def test_locked_linked_or_malformed_project(self):
        async def run():
            async with stdio_client(parameters(self.root,FLAG)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    for part,k,value,code in [
                        ('tracks','locked',True,'TRACK_LOCKED'),
                        ('clips','avPeerId','other','LINKED_MEDIA'),
                        ('clips','reverseAudio',True,'CLIP_DIALOGUE_CLEANUP_COMPOSITE_UNSUPPORTED'),
                        ('clips','audioFX',{'eq':{}},'BAD_SNAPSHOT'),
                    ]:
                        edited=copy.deepcopy(self.doc)
                        edited[part][-1][k]=value
                        self.file.write_text(json.dumps(edited))
                        result=await c.call_tool(PRE,self.request|{'expected_revision':snapshot_revision(edited)})
                        self.assertIn(code,result.model_dump_json())
        asyncio.run(run())
        self.assertEqual(list(self.projects.iterdir()),[self.file])


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        root,ident=Path(sys.argv[2]),sys.argv[3]
        p=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        req={'project_id':ident,'clip_id':'audio','track_id':'a1','setting':SETTING,'expected_revision':snapshot_revision(p)}
        print(json.dumps(asyncio.run(approved(root,req))))
    else:unittest.main()
