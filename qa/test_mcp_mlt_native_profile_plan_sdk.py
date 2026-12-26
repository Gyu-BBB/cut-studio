"""Held official SDK wire witness for distinct native-profile declaration-only scopes."""
import asyncio
import hashlib
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest

try:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters,stdio_client
except ModuleNotFoundError as exc:
    if exc.name!='mcp':raise
    raise unittest.SkipTest('Opt-in actual official SDK required') from None

from test_mcp_mlt_elementary_plan_sdk import CHILD

ROOT=Path(__file__).resolve().parents[1]
TOKEN='e'*32
TOOL='get_approved_mlt_native_profile_plan'
FLAG='--approve-mlt-native-profile-plan'
OLD_TOOL='get_approved_mlt_elementary_plan'
OLD_FLAG='--approve-mlt-elementary-plan'
FORM='cut-studio-mlt-elementary-native-profiles-v2'
OLD='cut-studio-mlt-elementary-v1'
SECRET='SYNTHETIC_V2_PRIVATE'
CASES=((720,1280,50,9,16),(720,720,60,1,1),(1920,1080,25,16,9))

def sha(raw):return hashlib.sha256(raw).hexdigest()

def authored(index):
    # New independent two-source cut sequence: distinct capacities and
    # two disjoint gaps, first producer reused; same clock within each graph.
    w,h,fps,n,d=CASES[index]
    return (f'<mlt><profile width="{w}" height="{h}" progressive="1" sample_aspect_num="1" sample_aspect_den="1" display_aspect_num="{n}" display_aspect_den="{d}" frame_rate_num="{fps}" frame_rate_den="1" colorspace="709"/>'
            f'<producer id="hiddenOne"><property name="resource">{SECRET}_one.mp4</property><property name="mlt_service">avformat</property><property name="length">8</property><property name="audio_index">-1</property><property name="video_index">0</property></producer>'
            f'<producer id="hiddenTwo"><property name="resource">{SECRET}_two.mov</property><property name="mlt_service">avformat</property><property name="length">11</property><property name="audio_index">-1</property><property name="video_index">0</property></producer>'
            '<playlist id="hiddenTimeline"><blank length="1"/><entry producer="hiddenOne" in="2" out="4"/><blank length="2"/><entry producer="hiddenTwo" in="5" out="6"/><entry producer="hiddenOne" in="7" out="7"/></playlist></mlt>').encode('ascii')

def expected(raw,index,form=FORM):
    w,h,fps,n,d=CASES[index]
    sources=[{'sourceOrdinal':1,'declaredFrames':8},{'sourceOrdinal':2,'declaredFrames':11}]
    cuts=[dict(zip(('sourceOrdinal','startFrame','endFrameExclusive','sourceInFrame','sourceOutFrameExclusive'),row))
          for row in ((1,1,4,2,5),(2,6,8,5,7),(1,8,9,7,8))]
    plan={'profile':form,'projectSha256':sha(raw),'width':w,'height':h,'fps':fps,
          'sources':sources,'cuts':cuts,'gapCount':2,'frames':9,'gapTimingOnly':True,'originalPathsUsed':False,
          'sourceIdentityVerified':False,'hostVerified':False,'renderParityVerified':False}
    result={'kind':'mlt_native_profile_declared_clock_plan' if form==FORM else 'mlt_elementary_declared_clock_plan','profile':form,
            'planSha256':sha(json.dumps(plan,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')),
            'width':w,'height':h,'fps':fps,'sourceCount':2,'declaredSources':sources,'cutCount':3,'cutFrames':6,
            'gapCount':2,'gapFrames':3,'totalFrames':9,'declarationsOnly':True,
            'originalPathsUsed':False,'sourceIdentityVerified':False,'selectedSourceClockVerified':False,'hostVerified':False,
            'renderParityVerified':False,'projectWritten':False}
    if form==FORM:result.update(declaredDisplayAspectNumerator=n,declaredDisplayAspectDenominator=d,declaredSquarePixels=True,declaredProgressive=True)
    return result

class NativeProfileProtocol(unittest.TestCase):
    def test_real_sdk_native_profile_scope_and_cross_preview(self):
        with tempfile.TemporaryDirectory(prefix='cut-sdk-mlt-profiles-') as td:
            root=Path(td).resolve();self.assertEqual(stat.S_IMODE(root.stat().st_mode),0o700)
            for name in ('projects','media','mcp-media-import','mcp-package-output'):(root/name).mkdir(mode=0o700)
            stage=root/'mcp-media-import'/(TOKEN+'.mlt')
            prior=root/'projects'/'prior-synthetic';prior.write_bytes(b'fixed synthetic non-project sentinel');prior.chmod(0o600)
            def inventory():
                result={}
                for path in root.rglob('*'):
                    s=path.lstat();key=str(path.relative_to(root));self.assertFalse(s.st_mode&0o077)
                    if stat.S_ISDIR(s.st_mode):result[key]=('dir',stat.S_IMODE(s.st_mode))
                    else:
                        self.assertTrue(stat.S_ISREG(s.st_mode));self.assertEqual(s.st_nlink,1)
                        self.assertLessEqual(s.st_size,128*1024);result[key]=('file',stat.S_IMODE(s.st_mode),sha(path.read_bytes()))
                return result
            def params(*args):return StdioServerParameters(command=sys.executable,args=['-I','-B','-c',CHILD,str(ROOT/'cutstudio_mcp.py'),'--data-root',str(root),*args],env={'PYTHONDONTWRITEBYTECODE':'1'})
            def safe(response):
                wire=response.model_dump_json()
                for private in (SECRET,'hiddenOne','hiddenTwo','hiddenTimeline',str(root),'sourceInFrame','sourceOutFrameExclusive'):
                    self.assertNotIn(private,wire)
                return response
            async def refused(c,tool,args,code):
                result=safe(await c.call_tool(tool,args));self.assertTrue(result.is_error);self.assertIn(code,result.model_dump_json())
            def stage_raw(raw):
                stage.write_bytes(raw);stage.chmod(0o600);return inventory()
            async def initialized(c):
                init=await c.initialize();self.assertEqual(init.protocol_version,'2025-11-25')
            async def check_tool(c,tool,want):
                tools={t.name:t for t in (await c.list_tools()).tools};self.assertEqual(set(tools),{tool})
                t=tools[tool];a=t.annotations;self.assertTrue(a.read_only_hint and a.idempotent_hint);self.assertFalse(a.destructive_hint or a.open_world_hint)
                self.assertEqual(set(t.input_schema['properties']),{'approval_id'});self.assertEqual(set(t.input_schema['required']),{'approval_id'})
                self.assertEqual(t.input_schema['properties']['approval_id']['pattern'],'^[0-9a-f]{32}$')
                schema=t.output_schema
                self.assertIsInstance(schema,dict)
                # Resolve only the SDK's local schema definition if wrapped.
                if '$ref' in schema:
                    ref=schema['$ref'];self.assertRegex(ref,r'^#/\$defs/[A-Za-z0-9_]+$')
                    schema=schema['$defs'][ref.rsplit('/',1)[-1]]
                self.assertEqual(set(schema['properties']),set(want));self.assertEqual(set(schema['required']),set(want))
                self.assertEqual(schema['properties']['kind']['const'],want['kind']);self.assertEqual(schema['properties']['profile']['const'],want['profile'])
            async def run():
                async with stdio_client(params()) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        await initialized(c);self.assertFalse({TOOL,OLD_TOOL}&{t.name for t in (await c.list_tools()).tools})
                for i in range(3):
                    raw=authored(i);original=stage_raw(raw);want=expected(raw,i)
                    async with stdio_client(params(FLAG,TOKEN,sha(raw))) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=8) as c:
                            await initialized(c);await check_tool(c,TOOL,want)
                            await refused(c,TOOL,{'approval_id':'b'*32},'MLT_NATIVE_PROFILE_PLAN_NOT_APPROVED')
                            await refused(c,TOOL,{'approval_id':TOKEN,'profile':OLD},'INVALID_MLT_NATIVE_PROFILE_PLAN_ARGUMENTS')
                            await refused(c,TOOL,{'approval_id':TOKEN,'path':'private.mlt'},'INVALID_MLT_NATIVE_PROFILE_PLAN_ARGUMENTS')
                            result=safe(await c.call_tool(TOOL,{'approval_id':TOKEN}));self.assertFalse(result.is_error);self.assertEqual(result.structured_content,want)
                            self.assertEqual(safe(await c.call_tool(TOOL,{'approval_id':TOKEN})).structured_content,want)
                            self.assertEqual(inventory(),original)
                            stale=stage_raw(raw+b' ');await refused(c,TOOL,{'approval_id':TOKEN},'MLT_NATIVE_PROFILE_PLAN_DIGEST_MISMATCH');self.assertEqual(inventory(),stale)
                            stage_raw(raw);self.assertEqual(inventory(),original)
                    async with stdio_client(params(OLD_FLAG,TOKEN,sha(raw))) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=8) as c:
                            await initialized(c);await check_tool(c,OLD_TOOL,expected(raw,i,OLD))
                            if i<2:await refused(c,OLD_TOOL,{'approval_id':TOKEN},'MLT_ELEMENTARY_PLAN_UNSUPPORTED')
                            else:
                                old=safe(await c.call_tool(OLD_TOOL,{'approval_id':TOKEN}));self.assertFalse(old.is_error)
                                self.assertEqual(old.structured_content,expected(raw,i,OLD));self.assertNotEqual(old.structured_content['planSha256'],want['planSha256'])
                            self.assertEqual(inventory(),original)
                raw=authored(0)
                for malformed in (raw.replace(b'display_aspect_num="9"',b'display_aspect_num="16"'),raw.replace(b'frame_rate_den="1"',b'frame_rate_den="1001"'),
                                  raw.replace(b'</playlist>',b'<filter/></playlist>'),raw.replace((SECRET+'_one.mp4').encode(),b'https://never-open.invalid/private.mp4')):
                    before=stage_raw(malformed)
                    async with stdio_client(params(FLAG,TOKEN,sha(malformed))) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=8) as c:
                            await initialized(c);await refused(c,TOOL,{'approval_id':TOKEN},'MLT_NATIVE_PROFILE_PLAN_UNSUPPORTED');self.assertEqual(inventory(),before)
            asyncio.run(run())
            self.assertEqual(prior.read_bytes(),b'fixed synthetic non-project sentinel')
            self.assertEqual(set(inventory()),{'projects','projects/prior-synthetic','media','mcp-package-output','mcp-media-import','mcp-media-import/'+TOKEN+'.mlt'})
if __name__=='__main__':unittest.main()
