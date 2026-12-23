"""Targeted official SDK and differential native JS/Python snap geometry."""
import asyncio
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_snap_placement import native_snap_geometry,snap_placement
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='inspect_approved_snap_placement'
FLAG='--approve-snap-placement'
NAME='PRIVATE_SYNTHETIC_SNAP_PLAN'


def fixture():
    return {'id':'snap-mcp','version':1,'name':NAME,'width':1280,'height':720,'fps':30,
            'tracks':[{'id':'v1','type':'visual','name':'Media'},{'id':'v2','type':'visual','name':'Boundary'}],
            'assets':[],'clips':[{'id':i,'kind':'text','text':NAME,'trackId':t,'start':s,'duration':1}
                                  for i,t,s in (('cursor','v1',2),('anchor','v2',5),('following','v1',7))]}


def request(doc):
    return dict(projectId=doc['id'],clipId='cursor',trackId='v1',expectedRevision=snapshot_revision(doc),
                candidateMilliFrame=149000,playheadMilliFrame=0,zoomPixelsPerSecond=72,snapEnabled=True,shiftBypass=False)


async def sdk(root,doc,zoom,negative=False):
    rev=snapshot_revision(doc)
    args=dict(project_id=doc['id'],clip_id='cursor',track_id='v1',expected_revision=rev,
              candidate_milli_frame=149000,playhead_milli_frame=0,zoom_pixels_per_second=zoom,
              snap_enabled=True,shift_bypass=False)
    if negative:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=8) as client:
                await client.initialize()
                assert TOOL not in {t.name for t in (await client.list_tools()).tools}
    async with stdio_client(parameters(root,FLAG,doc['id'],'cursor','v1',rev)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as client:
            await client.initialize()
            listed={t.name:t for t in (await client.list_tools()).tools}
            assert listed[TOOL].annotations.read_only_hint
            assert not listed[TOOL].annotations.open_world_hint
            async def call(req,code=None):
                result=await client.call_tool(TOOL,req)
                raw=result.model_dump_json()
                assert NAME not in raw and str(root) not in raw and '/private/noecho' not in raw
                if code:assert result.is_error and code in raw,result
                else:assert not result.is_error,result
                return result.structured_content
            if negative:
                await call(args|{'clip_id':'anchor'},'SNAP_PLACEMENT_NOT_APPROVED')
                await call(args|{'expected_revision':'sha256:'+'1'*64},'SNAP_PLACEMENT_NOT_APPROVED')
                await call(args|{'shift_bypass':1},'INVALID_SNAP_PLACEMENT_ARGUMENTS')
                await call(args|{'file':'/private/noecho'},'INVALID_SNAP_PLACEMENT_ARGUMENTS')
            return [await call(args),await call(args|{'snap_enabled':False}),await call(args|{'shift_bypass':True})]


class SnapQA(unittest.TestCase):
    def test_project_boundary_and_off(self):
        doc=fixture();args=request(doc)
        snapped=snap_placement(doc,args)
        self.assertEqual(snapped['match'],{'kind':'clip_start','clipId':'anchor','frame':150})
        self.assertEqual(snapped['plannedStartFrame'],150)
        self.assertEqual(snapped['boundaryCount'],6)
        self.assertEqual(snap_placement(doc,args|{'snapEnabled':False})['plannedStartFrame'],149)
        self.assertEqual(snap_placement(doc,args|{'shiftBypass':True})['plannedStartFrame'],149)
        no_snap=snap_placement(doc,args|{'candidateMilliFrame':60000,'playheadMilliFrame':61000})
        self.assertEqual(no_snap['match']['kind'],'playhead')
        clamp=snap_placement(doc,args|{'candidateMilliFrame':54000000,'snapEnabled':False})
        self.assertEqual(clamp['plannedStartFrame'],53970)

    def test_differential_actual_browser_helper(self):
        r=random.Random(722)
        cases=[]
        for _ in range(160):
            fps=r.choice((24,25,30,50,60))
            anchor=r.randint(0,1500)/fps
            rows=[{'position':0,'kind':'origin'},{'position':anchor,'kind':'playhead'}]
            for i in range(14):
                rows.append({'position':anchor+r.randint(-4,4)/fps,'kind':'clip_start','clipId':f'id{i}'})
            cases.append([anchor+r.randint(-6000,6000)/1000/fps,fps,r.randint(25,200),bool(r.getrandbits(1)),bool(r.getrandbits(1)),rows])
        cases.extend([[.17,30,25,True,False,[{'position':0,'kind':'origin'}]],
                      [1.5,30,25,True,False,[{'position':1.5625,'kind':'playhead'},{'position':1.4375,'kind':'clip_end'}]]])
        root=Path(__file__).resolve().parent.parent
        actual=json.loads(subprocess.run(['node','-e',
            "const fs=require('fs');const s=require('./static/timeline-snap.js');console.log(JSON.stringify(JSON.parse(fs.readFileSync(0,'utf8')).map(row=>s.plan(...row))));"],
            cwd=root,input=json.dumps(cases),text=True,stdout=subprocess.PIPE,check=True,timeout=5).stdout)
        self.assertEqual(actual,[native_snap_geometry(*case) for case in cases])

    def test_official_sdk_exact_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);d=root/'projects';d.mkdir(mode=0o700)
            project=fixture();f=d/(project['id']+SUFFIX)
            f.write_text(json.dumps(project));original=f.read_bytes()
            replies=asyncio.run(sdk(root,project,72,True))
            self.assertEqual([r['plannedStartFrame'] for r in replies],[150,149,149])
            self.assertEqual(f.read_bytes(),original)
            self.assertEqual(list(d.iterdir()),[f]);self.assertFalse((root/'media').exists())


if __name__=='__main__':
    if len(sys.argv)==3:
        root=Path(sys.argv[1]);doc=json.loads((root/'projects'/('snap-mcp'+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(sdk(root,doc,int(sys.argv[2])))))
    else:unittest.main()
