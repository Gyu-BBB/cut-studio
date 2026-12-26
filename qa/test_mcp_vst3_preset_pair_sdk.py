"""Held exact official SDK wire test; fixed synthetic nonvendor inert preset pair only."""
import asyncio,hashlib,stat,sys,tempfile,unittest
from pathlib import Path
try:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters,stdio_client
except ModuleNotFoundError as exc:
    if exc.name!='mcp':raise
    raise unittest.SkipTest('Opt-in actual official SDK required') from None

ROOT=Path(__file__).resolve().parents[1]
TOKEN='e'*32
TOOL='get_approved_vst3_preset_pair_preflight'
FLAG='--approve-vst3-preset-pair'
PRIVATE='private-synthetic-sentinel-project'
A='0123456789ABCDEF'*2
B='FEDCBA9876543210'*2
STATE=b'OPAQUE_SYNTHETIC_STATE never-opened'
INFO=b'OPAQUE_SYNTHETIC_METADATA'
DEFAULT=('list_projects','get_timeline','get_timeline_guides','get_track_states','get_track_gaps',
    'get_caption_export_diagnostics','get_clip_details','preview_split','preview_split_batch',
    'preview_trim','preview_trim_batch','preview_reduce_edit_batch','preview_delete_clip',
    'preview_move_clip','preview_duplicate_clip','preview_duplicate_clip_batch')
# Exact previous ff2f430 child network-denial proof, unchanged.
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
def preset(cid,rows):
    # Independent declared VST3 v1 author; opaque bytes are arbitrary and
    # do not represent music, a real processor, plugin state or vendor data.
    body=b''.join(data for _,data in rows);offset=48+len(body);cursor=48;table=[]
    for kind,data in rows:
        table.append(kind+cursor.to_bytes(8,'little',signed=True)+len(data).to_bytes(8,'little',signed=True));cursor+=len(data)
    return (b'VST3'+(1).to_bytes(4,'little',signed=True)+cid.encode('ascii')+offset.to_bytes(8,'little',signed=True)
            +body+b'List'+len(rows).to_bytes(4,'little',signed=True)+b''.join(table))
def pair(a,b=b''):
    return b'V3P1'+len(a).to_bytes(4,'little')+len(b).to_bytes(4,'little')+a+b

def want(same,samefile,opaque,an,bn,statuses):
    return {'kind':'approved_vst3_preset_pair_preflight','sameProcessorClassDeclaration':same,
            'sameFileBytes':samefile,'opaqueStateBytesMatch':opaque,'aChunkCount':an,'bChunkCount':bn,
            'chunkComparisons':[{'kind':k,'status':v} for k,v in zip(('Comp','Cont','Info'),statuses,strict=True)],
            'stateDecoded':False,'processorIdentityVerified':False,'pluginLoaded':False,'hostCompatibilityVerified':False,
            'effectApplied':False,'projectWritten':False,'pathsReturned':False,'classIdsReturned':False,
            'rawStateReturned':False,'grantsApproval':False}
def scenarios():
    a=preset(A,[(b'Comp',STATE),(b'Cont',b''),(b'Info',INFO)])
    return ((pair(a,a),want(True,True,True,3,3,['identical']*3)),
            (pair(a,preset(A,[(b'Comp',STATE),(b'Cont',b''),(b'Info',b'new metadata')])),want(True,False,True,3,3,['identical','identical','different'])),
            (pair(a,preset(A,[(b'Comp',b'changed synthetic state')])),want(True,False,False,3,1,['different','only-a','only-a'])),
            (pair(a,preset(B,[(b'Comp',STATE),(b'Cont',b''),(b'Info',INFO)])),want(False,False,None,3,3,['different-processor']*3)))
def malformed():
    a=preset(A,[(b'Comp',STATE),(b'Cont',b''),(b'Info',INFO)])
    return (pair(a),pair(a,a)[:-1],pair(a,preset('0'*32,[(b'Comp',STATE)])),
            pair(a,preset(A,[(b'Cont',b'no-component')])),pair(a,a)+b'x')

class PresetPairProtocol(unittest.TestCase):
    def test_actual_sdk_default_unchanged_and_exact_preset_pair(self):
        with tempfile.TemporaryDirectory(prefix='cut-sdk-vst3-preset-pair-') as td:
            root=Path(td).resolve();self.assertEqual(stat.S_IMODE(root.stat().st_mode),0o700)
            for part in ('projects','media','mcp-media-import','mcp-package-output'):(root/part).mkdir(mode=0o700)
            stage=root/'mcp-media-import'/(TOKEN+'.v3p1')
            prior=root/'projects'/PRIVATE;prior.write_bytes(b'fixed synthetic non-project sentinel');prior.chmod(0o600)
            def inventory():
                out={}
                for p in root.rglob('*'):
                    st=p.lstat();self.assertFalse(st.st_mode&0o077);name=str(p.relative_to(root))
                    if stat.S_ISDIR(st.st_mode):out[name]=('dir',stat.S_IMODE(st.st_mode))
                    else:
                        self.assertTrue(stat.S_ISREG(st.st_mode));self.assertEqual(st.st_nlink,1);self.assertLessEqual(st.st_size,4*1024*1024+12)
                        out[name]=('file',stat.S_IMODE(st.st_mode),sha(p.read_bytes()))
                return out
            def stage_raw(raw):
                stage.write_bytes(raw);stage.chmod(0o600);return inventory()
            def params(*args):
                return StdioServerParameters(command=sys.executable,args=['-I','-B','-c',CHILD,str(ROOT/'cutstudio_mcp.py'),'--data-root',str(root),*args],env={'PYTHONDONTWRITEBYTECODE':'1'})
            def safe(response):
                raw=response.model_dump_json()
                for value in (PRIVATE,str(root),A,B,STATE.decode(),INFO.decode(),sha(STATE),sha(INFO),TOKEN):
                    self.assertNotIn(value,raw)
                return response
            async def initialized(c):
                result=await c.initialize();self.assertEqual(result.protocol_version,'2025-11-25')
            async def refused(c,tool,args,code):
                r=safe(await c.call_tool(tool,args));self.assertTrue(r.is_error);self.assertIn(code,r.model_dump_json())
            async def exact_tool(c,want):
                tools={t.name:t for t in (await c.list_tools()).tools};self.assertEqual(set(tools),{TOOL})
                t=tools[TOOL];a=t.annotations
                self.assertTrue(a.read_only_hint and a.idempotent_hint);self.assertFalse(a.destructive_hint or a.open_world_hint)
                self.assertEqual(set(t.input_schema['properties']),{'approval_id'})
                self.assertEqual(set(t.input_schema['required']),{'approval_id'})
                self.assertEqual(t.input_schema['properties']['approval_id']['pattern'],'^[0-9a-f]{32}$')
                schema=t.output_schema;self.assertIsInstance(schema,dict)
                if '$ref' in schema:
                    ref=schema['$ref'];self.assertRegex(ref,r'^#/\$defs/[A-Za-z0-9_]+$')
                    schema=schema['$defs'][ref.rsplit('/',1)[-1]]
                self.assertEqual(set(schema['properties']),set(want));self.assertEqual(set(schema['required']),set(want))
                self.assertEqual(schema['properties']['kind']['const'],want['kind'])
            async def run():
                baseline=inventory()
                async with stdio_client(params()) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        await initialized(c);self.assertEqual({t.name for t in (await c.list_tools()).tools},set(DEFAULT))
                self.assertEqual(inventory(),baseline)
                for i,(raw,want) in enumerate(scenarios()):
                    original=stage_raw(raw)
                    async with stdio_client(params(FLAG,TOKEN,sha(raw))) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=8) as c:
                            await initialized(c);await exact_tool(c,want)
                            response=safe(await c.call_tool(TOOL,{'approval_id':TOKEN}));self.assertFalse(response.is_error)
                            self.assertEqual(response.structured_content,want)
                            self.assertEqual(safe(await c.call_tool(TOOL,{'approval_id':TOKEN})).structured_content,want)
                            if i==0:
                                await refused(c,TOOL,{'approval_id':'b'*32},'VST3_PRESET_PAIR_NOT_APPROVED')
                                await refused(c,TOOL,{'approval_id':TOKEN,'path':'unapproved.json'},'INVALID_VST3_PRESET_PAIR_ARGUMENTS')
                                for t in ('list_projects','get_timeline'):
                                    result=safe(await c.call_tool(t,{}));self.assertTrue(result.is_error)
                                stale=stage_raw(raw+b' ')
                                await refused(c,TOOL,{'approval_id':TOKEN},'VST3_PRESET_PAIR_DIGEST_MISMATCH')
                                self.assertEqual(inventory(),stale);stage_raw(raw)
                            self.assertEqual(inventory(),original)
                for raw in malformed():
                    original=stage_raw(raw)
                    async with stdio_client(params(FLAG,TOKEN,sha(raw))) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=8) as c:
                            await initialized(c);await refused(c,TOOL,{'approval_id':TOKEN},'VST3_PRESET_PAIR_UNSUPPORTED')
                            self.assertEqual(inventory(),original)
            asyncio.run(run())
            self.assertEqual(prior.read_bytes(),b'fixed synthetic non-project sentinel')
            self.assertEqual(set(inventory()),{'projects','projects/'+PRIVATE,'media','mcp-package-output','mcp-media-import','mcp-media-import/'+TOKEN+'.v3p1'})
if __name__=='__main__':unittest.main()
