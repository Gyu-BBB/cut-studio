"""Official SDK and differential J/K/L geometry; no external media."""
import asyncio
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX, ReadFault, snapshot_revision
from mcp_shuttle_plan import plan_saved, shuttle_geometry
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

FLAG='--approve-shuttle-plan'
TOOL='inspect_approved_shuttle_plan'
NAME='PRIVATE_SHUTTLE_CLOCK_TITLE'

def fixture():
    return {'id':'shuttle-plan','version':1,'name':NAME,'width':1280,'height':720,'fps':30,
            'tracks':[{'id':'v1','type':'visual','name':'Media'}],'assets':[],
            'clips':[{'id':'title','kind':'text','text':NAME,'trackId':'v1','start':0,'duration':10}]}

# Exact sequential actions matching the frozen clock native Chrome fixture.
CASES=[(30,0,'l',500),(45,1,'l',500),(75,2,'l',500),(135,4,'l',250),
       (195,8,'l',0),(195,8,'j',500),(180,-1,'j',500),(150,-2,'j',500),
       (90,-4,'j',250),(30,-8,'j',200),(0,0,'j',0),(300,0,'l',0),
       (300,0,'j',0),(299,-1,'l',1000),(300,0,'k',1000),
       (30,0,'l',100),(33,1,'k',500),(33,0,'l',300)]
EXPECTED=[(1,45,1),(2,75,2),(4,135,4),(8,195,8),(8,195,8),(-1,180,-1),
          (-2,150,-2),(-4,90,-4),(-8,30,-8),(-8,0,0),(0,0,0),(0,300,0),
          (-1,299,-1),(1,300,0),(0,300,0),(1,33,1),(0,33,0),(1,42,1)]

async def sdk(root,doc,negative=False):
    rev=snapshot_revision(doc)
    args=dict(project_id=doc['id'],expected_revision=rev,current_frame=30,previous_rate=0,key='l',elapsed_millis=500)
    if negative:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=8) as client:
                await client.initialize()
                assert TOOL not in {t.name for t in (await client.list_tools()).tools}
    async with stdio_client(parameters(root,FLAG,doc['id'],rev)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as client:
            await client.initialize()
            listed={t.name:t for t in (await client.list_tools()).tools}
            assert listed[TOOL].annotations.read_only_hint and not listed[TOOL].annotations.open_world_hint
            async def call(req,code=None):
                result=await client.call_tool(TOOL,req);raw=result.model_dump_json()
                assert NAME not in raw and str(root) not in raw and '/private/noecho' not in raw
                if code:assert result.is_error and code in raw,result
                else:assert not result.is_error,result
                return result.structured_content
            if negative:
                for changes in ({'project_id':'other'},{'expected_revision':'sha256:'+'1'*64}):
                    await call(args|changes,'SHUTTLE_PLAN_NOT_APPROVED')
                for changes in ({'previous_rate':True},{'previous_rate':3},{'current_frame':True},{'elapsed_millis':0.5},
                                {'file':'/private/noecho'}):
                    await call(args|changes,'INVALID_SHUTTLE_PLAN_ARGUMENTS')
                await call(args|{'current_frame':301},'SHUTTLE_PLAN_INVALID_CLOCK')
            return [await call(args|dict(current_frame=f,previous_rate=r,key=k,elapsed_millis=e))
                    for f,r,k,e in CASES]

class ShuttleQA(unittest.TestCase):
    def test_clock_and_unsupported(self):
        doc=fixture()
        for args,want in zip(CASES,EXPECTED):
            got=plan_saved(doc,*args)
            self.assertEqual((got['keyRate'],got['projectedFrame'],got['projectedRate']),want)
        for changes in ({'trackMatte':{'track':'matte'}},{'duration':10.001}):
            cust=fixture();cust['clips'][0].update(changes)
            with self.assertRaisesRegex(ReadFault,'SHUTTLE_PLAN_UNSUPPORTED_TIMELINE'):
                plan_saved(cust,30,0,'l',500)

    def test_native_helper_differential(self):
        r=random.Random(723)
        rows=[]
        for _ in range(240):
            fps=r.choice((24,25,30,50,60));end=r.randrange(1,fps*240)
            f=r.choice((0,end,r.randrange(end)))
            rows.append([f,end,fps,r.choice((-8,-4,-2,-1,0,1,2,4,8)),r.choice(('j','k','l')),r.randrange(300001)])
            left=r.randrange(end); rows.append([f,end,fps,1,'l',round((end-f)*1000/fps),left/fps+(end-left)/fps])
        rows.extend([[f,300,30,*args] for f,*args in CASES])
        native=json.loads(subprocess.run(['node','-e',
            "const fs=require('fs');const s=require('./static/timeline-shuttle.js');console.log(JSON.stringify(JSON.parse(fs.readFileSync(0,'utf8')).map(r=>s.plan(...r))));"],
            cwd=Path(__file__).resolve().parent.parent,input=json.dumps(rows),text=True,stdout=subprocess.PIPE,check=True,timeout=5).stdout)
        self.assertEqual(native,[shuttle_geometry(*x) for x in rows])

    def test_official_sdk_exact_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);d=root/'projects';d.mkdir(mode=0o700)
            project=fixture();f=d/(project['id']+SUFFIX)
            f.write_text(json.dumps(project));original=f.read_bytes()
            got=asyncio.run(sdk(root,project,True))
            self.assertEqual([(r['keyRate'],r['projectedFrame'],r['projectedRate']) for r in got],EXPECTED)
            self.assertEqual(f.read_bytes(),original)
            self.assertEqual(list(d.iterdir()),[f]);self.assertFalse((root/'media').exists())

if __name__=='__main__':
    if len(sys.argv)==2:
        root=Path(sys.argv[1]);doc=json.loads((root/'projects'/('shuttle-plan'+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(sdk(root,doc))))
    else:unittest.main()
