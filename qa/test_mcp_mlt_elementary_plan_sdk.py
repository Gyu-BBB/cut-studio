"""Held official SDK stdio proof for a separately authored synthetic MLT."""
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

ROOT=Path(__file__).resolve().parents[1]
TOKEN='d'*32
TOOL='get_approved_mlt_elementary_plan'
FLAG='--approve-mlt-elementary-plan'
SECRET='SYNTHETIC_MLT_PRIVATE'
CHILD='''import errno,platform,runpy,socket,sys
from pathlib import Path
assert sys.flags.isolated and sys.dont_write_bytecode and platform.system()=='Darwin' and platform.machine()=='arm64' and sys.version_info[:3]==(3,13,17)
with socket.socket() as s:
    try:s.bind(('127.0.0.1',0))
    except OSError as exc:assert exc.errno in (errno.EPERM,errno.EACCES)
    else:raise RuntimeError('child network isolation not demonstrated')
source=Path(sys.argv[1]);assert source.name=='cutstudio_mcp.py' and source.is_absolute() and source.is_file()
sys.argv=sys.argv[1:];sys.path.insert(0,str(source.parent));runpy.run_path(str(source),run_name='__main__')
'''


def sha(raw):return hashlib.sha256(raw).hexdigest()


def authored():
    # Distinct from product/unit fixture. Include leading blank, repeated
    # producer, nonzero in/out and different rate/declared capacities.
    return (f'''<mlt>
<profile width="1920" height="1080" progressive="1" sample_aspect_num="1" sample_aspect_den="1" display_aspect_num="16" display_aspect_den="9" frame_rate_num="25" frame_rate_den="1" colorspace="709"/>
<producer id="privateOne"><property name="resource">{SECRET}_one.mp4</property><property name="mlt_service">avformat</property><property name="length">9</property><property name="audio_index">-1</property><property name="video_index">0</property></producer>
<producer id="privateTwo"><property name="resource">{SECRET}_two.mov</property><property name="mlt_service">avformat</property><property name="length">14</property><property name="audio_index">-1</property><property name="video_index">0</property></producer>
<playlist id="privateTimeline"><blank length="2"/><entry producer="privateTwo" in="4" out="7"/><blank length="1"/><entry producer="privateOne" in="1" out="3"/><entry producer="privateTwo" in="10" out="11"/></playlist>
</mlt>''').encode('ascii')


def expected(raw):
    sources=[{'sourceOrdinal':1,'declaredFrames':9},{'sourceOrdinal':2,'declaredFrames':14}]
    cuts=[dict(zip(('sourceOrdinal','startFrame','endFrameExclusive','sourceInFrame','sourceOutFrameExclusive'),row))
          for row in ((2,2,6,4,8),(1,7,10,1,4),(2,10,12,10,12))]
    plan={'profile':'cut-studio-mlt-elementary-v1','projectSha256':sha(raw),'width':1920,'height':1080,'fps':25,
          'sources':sources,'cuts':cuts,'gapCount':2,'frames':12,'gapTimingOnly':True,'originalPathsUsed':False,
          'sourceIdentityVerified':False,'hostVerified':False,'renderParityVerified':False}
    return {'kind':'mlt_elementary_declared_clock_plan','profile':plan['profile'],
            'planSha256':sha(json.dumps(plan,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')),
            'width':1920,'height':1080,'fps':25,'sourceCount':2,'declaredSources':sources,'cutCount':3,'cutFrames':9,
            'gapCount':2,'gapFrames':3,'totalFrames':12,'declarationsOnly':True,'originalPathsUsed':False,
            'sourceIdentityVerified':False,'selectedSourceClockVerified':False,'hostVerified':False,
            'renderParityVerified':False,'projectWritten':False}


class MltProtocol(unittest.TestCase):
    def test_real_sdk_exclusive_plan_and_rejections(self):
        with tempfile.TemporaryDirectory(prefix='cut-sdk-mlt-elementary-') as td:
            root=Path(td).resolve();self.assertEqual(stat.S_IMODE(root.stat().st_mode),0o700)
            for name in ('projects','media','mcp-media-import','mcp-package-output'):(root/name).mkdir(mode=0o700)
            stage=root/'mcp-media-import'/(TOKEN+'.mlt')
            prior=root/'projects'/'prior-synthetic';prior.write_bytes(b'fixed synthetic non-project sentinel')
            prior.chmod(0o600)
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
                for private in (SECRET,'privateOne','privateTwo','privateTimeline',str(root),'sourceInFrame'):
                    self.assertNotIn(private,wire)
                return response
            async def refused(c,args,code):
                result=safe(await c.call_tool(TOOL,args));self.assertTrue(result.is_error);self.assertIn(code,result.model_dump_json())
            raw=authored();stage.write_bytes(raw);stage.chmod(0o600);original=inventory()
            async def run():
                async with stdio_client(params()) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        init=await c.initialize();self.assertEqual(init.protocol_version,'2025-11-25')
                        self.assertNotIn(TOOL,{t.name for t in (await c.list_tools()).tools})
                async with stdio_client(params(FLAG,TOKEN,sha(raw))) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        init=await c.initialize();self.assertEqual(init.protocol_version,'2025-11-25')
                        tools={t.name:t for t in (await c.list_tools()).tools};self.assertEqual(set(tools),{TOOL})
                        a=tools[TOOL].annotations;self.assertTrue(a.read_only_hint and a.idempotent_hint)
                        self.assertFalse(a.destructive_hint or a.open_world_hint)
                        await refused(c,{'approval_id':'b'*32},'MLT_ELEMENTARY_PLAN_NOT_APPROVED')
                        await refused(c,{'approval_id':TOKEN,'path':'private.mlt'},'INVALID_MLT_ELEMENTARY_PLAN_ARGUMENTS')
                        result=safe(await c.call_tool(TOOL,{'approval_id':TOKEN}));self.assertFalse(result.is_error)
                        self.assertEqual(result.structured_content,expected(raw));self.assertEqual(inventory(),original)
                        repeat=safe(await c.call_tool(TOOL,{'approval_id':TOKEN}));self.assertEqual(repeat.structured_content,result.structured_content)
                        stage.write_bytes(raw+b' ');stale=inventory()
                        await refused(c,{'approval_id':TOKEN},'MLT_ELEMENTARY_PLAN_DIGEST_MISMATCH');self.assertEqual(inventory(),stale)
                        stage.write_bytes(raw);self.assertEqual(inventory(),original)
                for malformed in (raw.replace(b'</playlist>',b'<filter/></playlist>'),raw.replace((SECRET+'_one.mp4').encode(),b'https://never-open.invalid/private.mp4')):
                    stage.write_bytes(malformed);before=inventory()
                    async with stdio_client(params(FLAG,TOKEN,sha(malformed))) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=8) as c:
                            await c.initialize();await refused(c,{'approval_id':TOKEN},'MLT_ELEMENTARY_PLAN_UNSUPPORTED')
                            self.assertEqual(inventory(),before)
                stage.write_bytes(raw);self.assertEqual(inventory(),original)
            asyncio.run(run())
            self.assertEqual(inventory(),original);self.assertEqual(stage.read_bytes(),raw)

if __name__=='__main__':unittest.main()
