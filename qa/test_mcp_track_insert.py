"""Exact empty track insertion over real official stdio MCP."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX, snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, project, stdio_client, write

PRE = 'preview_track_insert'
APPLY = 'apply_approved_track_insert_copy'
PRE_FLAG = '--enable-track-insert-preview'
WRITE_FLAG = '--approve-track-insert-copy'


def cli(root, req):
    return parameters(root, WRITE_FLAG, req['project_id'], req['track_type'], req['expected_revision'])


async def approved(root, req):
    async with stdio_client(cli(root, req)) as (recv, send):
        async with ClientSession(recv, send, read_timeout_seconds=10) as c:
            await c.initialize()
            preview = await c.call_tool(PRE, req)
            after = await c.call_tool(APPLY, req)
            if preview.is_error or after.is_error:
                raise RuntimeError(f'{preview} {after}')
            return preview.structured_content, after.structured_content


class TrackInsertQA(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects = self.root/'projects'
        self.projects.mkdir(mode=0o700)
        self.doc = project('fixture')
        self.doc['tracks'][0]['name'] = 'PRIVATE_EXISTING_LABEL'
        self.file = write(self.projects, 'fixture', self.doc)
        self.before = self.file.read_bytes()

    def req(self, kind='audio'):
        return {'project_id': 'fixture', 'track_type': kind, 'expected_revision': snapshot_revision(self.doc)}

    def test_copy_scope_original_and_both_native_positions(self):
        async def run():
            for kind, idx, label in [('audio', 0, '오디오 2'), ('visual', 2, '영상 2')]:
                req = self.req(kind)
                async with stdio_client(cli(self.root, req)) as (recv, send):
                    async with ClientSession(recv, send, read_timeout_seconds=10) as c:
                        await c.initialize()
                        tools = {t.name:t for t in (await c.list_tools()).tools}
                        self.assertTrue(tools[PRE].annotations.read_only_hint)
                        self.assertFalse(tools[APPLY].annotations.read_only_hint)
                        for edit, code in (
                            ({'track_type': 'visual' if kind == 'audio' else 'audio'}, 'TRACK_INSERT_NOT_APPROVED'),
                            ({'destination': '/tmp/do-not-write'}, 'INVALID_TRACK_INSERT_ARGUMENTS'),
                            ({'expected_revision': snapshot_revision(self.doc|{'name':'off-scope'})}, 'TRACK_INSERT_NOT_APPROVED'),
                        ):
                            r = await c.call_tool(APPLY, req|edit)
                            self.assertTrue(r.is_error, r)
                            self.assertIn(code, r.model_dump_json())
                        # An exact approval must still fail if the saved revision has changed.
                        self.file.write_text(json.dumps(self.doc | {'name': 'changed'}))
                        stale = await c.call_tool(APPLY, req)
                        self.assertTrue(stale.is_error, stale)
                        self.assertIn('REVISION_MISMATCH', stale.model_dump_json())
                        self.file.write_bytes(self.before)
                        prev = await c.call_tool(PRE, req)
                        out = await c.call_tool(APPLY, req)
                        self.assertFalse(prev.is_error, prev)
                        self.assertFalse(out.is_error, out)
                        self.assertNotIn('PRIVATE_EXISTING_LABEL',out.model_dump_json()+prev.model_dump_json())
                        a,b=prev.structured_content,out.structured_content
                        for k in ['trackType','insertIndex','trackOrdinal','trackCountBefore','trackCountAfter']:
                            self.assertEqual(a[k], b[k])
                        self.assertEqual(a['insertIndex'],idx)
                        saved=json.loads((self.projects/(b['projectId']+SUFFIX)).read_bytes())
                        expected=json.loads(self.before)
                        expected['id']=b['projectId']
                        expected['tracks'].insert(idx,{'id':b['trackId'],'type':kind,'name':label,'muted':False})
                        self.assertEqual(saved,expected)
                        reused=await c.call_tool(APPLY,req)
                        self.assertTrue(reused.is_error,reused)
                        self.assertIn('APPROVAL_ALREADY_USED',reused.model_dump_json())
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.before)
        self.assertEqual(len(list(self.projects.iterdir())),3)

    def test_read_only_full_limit_and_audio_only_fallback(self):
        async def run():
            async with stdio_client(parameters(self.root, PRE_FLAG)) as (recv, send):
                async with ClientSession(recv, send, read_timeout_seconds=10) as c:
                    await c.initialize()
                    self.assertNotIn(APPLY,{t.name for t in (await c.list_tools()).tools})
                    self.doc.update(tracks=[{'id':f'a{i}','type':'audio'} for i in range(15)],clips=[])
                    self.file.write_text(json.dumps(self.doc))
                    r=await c.call_tool(PRE,self.req())
                    self.assertFalse(r.is_error,r)
                    self.assertEqual((r.structured_content['insertIndex'],r.structured_content['trackCountAfter']),(0,16))
                    self.doc['tracks'].append({'id':'a15','type':'audio'})
                    self.file.write_text(json.dumps(self.doc))
                    r=await c.call_tool(PRE,self.req())
                    self.assertTrue(r.is_error,r)
                    self.assertIn('TRACK_LIMIT_REACHED',r.model_dump_json())
        asyncio.run(run())
        self.assertEqual(list(self.projects.iterdir()),[self.file])


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--browser-bridge':
        root,ident,kind=Path(sys.argv[2]),sys.argv[3],sys.argv[4]
        raw=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        req={'project_id':ident,'track_type':kind,'expected_revision':snapshot_revision(raw)}
        print(json.dumps(asyncio.run(approved(root,req))[1]))
    else:
        unittest.main()
