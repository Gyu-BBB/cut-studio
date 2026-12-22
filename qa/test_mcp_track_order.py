"""Exact native empty track reorder over official stdio MCP actions."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX, snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, project, stdio_client, write

PRE='preview_track_order'
APPLY='apply_approved_track_order_copy'


def cli(root,req):
    args=[req[key] for key in ('project_id','track_id','neighbor_id','direction','expected_revision')]
    return parameters(root,'--approve-track-order-copy',*args)


async def approved(root,req):
    async with stdio_client(cli(root,req)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as c:
            await c.initialize()
            prev=await c.call_tool(PRE,req)
            out=await c.call_tool(APPLY,req)
            if prev.is_error or out.is_error:raise RuntimeError(f'{prev} {out}')
            rows=prev.structured_content,out.structured_content
            for key in ('trackId','neighborId','direction','fromIndex','toIndex','trackCount'):
                assert rows[0][key]==rows[1][key]
            return rows[1]


def request(doc):
    return {'project_id':doc['id'],'track_id':'empty','neighbor_id':'v1','direction':'up',
            'expected_revision':snapshot_revision(doc)}


class TrackOrderQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects'
        self.projects.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][0]['locked']=False
        self.doc['tracks'].insert(0,{'id':'empty','name':'PRIVATE_TRACK_LABEL','type':'visual','muted':True})
        self.doc['tracks'].insert(1,{'id':'extra-audio','type':'audio'})
        self.file=write(self.projects,'fixture',self.doc)
        self.before=self.file.read_bytes()

    def test_exact_unguessed_approval_and_copy(self):
        async def run():
            req=request(self.doc)
            async with stdio_client(cli(self.root,req)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(body,code):
                        r=await c.call_tool(APPLY,req|body)
                        self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json())
                    await reject({'direction':'down'},'TRACK_ORDER_NOT_APPROVED')
                    await reject({'neighbor_id':'extra-audio'},'TRACK_ORDER_NOT_APPROVED')
                    await reject({'path':'local-out'},'INVALID_TRACK_ORDER_ARGUMENTS')
                    self.file.write_text(json.dumps(self.doc|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.before)
                    prev=await c.call_tool(PRE,req)
                    self.assertFalse(prev.is_error,prev)
                    self.assertEqual((prev.structured_content['fromIndex'],prev.structured_content['toIndex']),(0,2))
                    out=await c.call_tool(APPLY,req)
                    self.assertFalse(out.is_error,out)
                    self.assertNotIn('PRIVATE_TRACK_LABEL',prev.model_dump_json()+out.model_dump_json())
                    b=out.structured_content
                    expected=json.loads(self.before)
                    expected['id']=b['projectId']
                    expected['tracks'][0],expected['tracks'][2]=expected['tracks'][2],expected['tracks'][0]
                    saved=json.loads((self.projects/(b['projectId']+SUFFIX)).read_bytes())
                    self.assertEqual(saved,expected)
                    await reject({},'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.before)
        self.assertEqual(len(list(self.projects.iterdir())),2)

    def test_preflight_lock_occupied_cap_and_minimum(self):
        async def run():
            async with stdio_client(parameters(self.root,'--enable-track-order-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    self.assertNotIn(APPLY,{t.name for t in (await c.list_tools()).tools})
                    async def probe(doc,expect=None,**kwargs):
                        self.file.write_text(json.dumps(doc))
                        r=await c.call_tool(PRE,request(doc)|kwargs)
                        if expect:
                            self.assertTrue(r.is_error,r)
                            self.assertIn(expect,r.model_dump_json())
                        else:
                            self.assertFalse(r.is_error,r)
                            return r.structured_content
                    original=json.loads(self.before)
                    await probe(original,'TRACK_ORDER_BOUNDARY',direction='down')
                    await probe(original,'TRACK_ORDER_NEIGHBOR_MISMATCH',neighbor_id='extra-audio')
                    await probe(original,'TRACK_NOT_EMPTY',track_id='v1',neighbor_id='empty',direction='down')
                    for field,val,error in [('locked',True,'TRACK_LOCKED'),('role','caption','TRACK_ORDER_SPECIAL_ROLE')]:
                        data=json.loads(self.before)
                        data['tracks'][2][field]=val
                        await probe(data,error)
                    data=json.loads(self.before)
                    data['clips'][0]['trackMatte']={'track':'empty'}
                    await probe(data,'TRACK_ORDER_MATTE_DEPENDENCY')
                    one=original|{'tracks':[original['tracks'][0]],'clips':[]}
                    await probe(one,'TRACK_ORDER_BOUNDARY')
                    more=[{'id':f'extra-audio-{i}','type':'audio'} for i in range(12)]
                    full=original|{'tracks':original['tracks']+more}
                    self.assertEqual((await probe(full))['trackCount'],16)
                    await probe(full|{'tracks':full['tracks']+[{'id':'too-many','type':'audio'}]},'INVALID_PROJECT')
        asyncio.run(run())
        self.assertEqual(list(self.projects.iterdir()),[self.file])


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        root,ident=Path(sys.argv[2]),sys.argv[3]
        doc=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(approved(root,request(doc)))))
    else:
        unittest.main()
