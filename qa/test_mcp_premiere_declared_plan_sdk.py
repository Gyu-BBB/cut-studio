"""Held exact official SDK wire test; fixed synthetic declared-clock metadata only."""
import asyncio,base64,gzip,hashlib,json,stat,sys,tempfile,unittest
from pathlib import Path
try:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters,stdio_client
except ModuleNotFoundError as exc:
    if exc.name!='mcp':raise
    raise unittest.SkipTest('Opt-in actual official SDK required') from None

ROOT=Path(__file__).resolve().parents[1]
TOKEN='e'*32
TOOL='get_approved_premiere_declared_plan'
FLAG='--approve-premiere-declared-plan'
PRIVATE='private-synthetic-sentinel-project'
PROFILE='cut-studio-premiere-declared-clock-plan-v1'
FPS=30
STEP=8467200000
ORIGINS=(987654*STEP,234567*STEP+13)
CUTS=((1,2,6,3,7),(2,9,12,11,14),(1,12,17,8,13))
SECRET='/private/never-use/SYNTHETIC_DECLARED.mov'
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
def uid(n):return f'00000000-0000-4000-8000-{n:012x}'
def graph(version=38):
    # Independent minimal synthetic author. No real Adobe project.
    r=['<?xml version="1.0" encoding="UTF-8"?>','<PremiereData Version="3">',
       '<Project ObjectRef="1"/>',f'<Project ObjectID="1" ClassID="62ad66dd-0dcd-42da-a660-6d8fbde94876" Version="{version}"/>',
       f'<Sequence ObjectUID="{uid(1)}"><Name>PRIVATE SEQUENCE</Name><TrackGroups><TrackGroup Index="0"><Second ObjectRef="2"/></TrackGroup></TrackGroups></Sequence>',
       f'<VideoTrackGroup ObjectID="2"><TrackGroup><FrameRate>{STEP}</FrameRate><Tracks><Track Index="0" ObjectURef="{uid(2)}"/></Tracks></TrackGroup></VideoTrackGroup>',
       f'<VideoClipTrack ObjectUID="{uid(2)}"><ClipTrack><Track><Index>0</Index></Track><ClipItems><TrackItems>'+''.join(f'<TrackItem Index="{i}" ObjectRef="{10+i}"/>' for i in range(3))+'</TrackItems></ClipItems></ClipTrack></VideoClipTrack>']
    for i,(oid,a,b,c,d) in enumerate(CUTS):
        origin=ORIGINS[oid-1]
        r.extend([f'<VideoClipTrackItem ObjectID="{10+i}"><ClipTrackItem Version="8"><TrackItem Version="{4 if version==45 else 3}"><Start>{a*STEP}</Start><End>{b*STEP}</End></TrackItem><SubClip ObjectRef="{20+i}"/></ClipTrackItem></VideoClipTrackItem>',
                  f'<SubClip ObjectID="{20+i}"><Clip ObjectRef="{30+i}"/><MasterClip ObjectURef="{uid(10+oid)}"/><Name>PRIVATE TITLE</Name></SubClip>',
                  f'<VideoClip ObjectID="{30+i}"><Clip Version="18"><Source ObjectRef="{40+oid}"/><InPoint>{origin+c*STEP}</InPoint><OutPoint>{origin+d*STEP}</OutPoint><PlaybackSpeed>1</PlaybackSpeed></Clip><AdjustmentLayer>false</AdjustmentLayer></VideoClip>'])
    for oid in (1,2):
        r.extend([f'<MasterClip ObjectUID="{uid(10+oid)}"><IsAdjustmentLayer>false</IsAdjustmentLayer></MasterClip>',
                  f'<VideoMediaSource ObjectID="{40+oid}"><MediaSource><Media ObjectURef="{uid(20+oid)}"/></MediaSource></VideoMediaSource>',
                  f'<Media ObjectUID="{uid(20+oid)}"><FilePath>{SECRET}</FilePath></Media>'])
    return ''.join(r+['</PremiereData>']).encode()
def clocks(rebind=False):
    return [{'mediaObjectOrdinal':i,'originTicks':str(o+(STEP if rebind and i==1 else 0)),'frameCount':40,
             'rateNumerator':FPS,'rateDenominator':1} for i,o in enumerate(ORIGINS,1)]
def pack(raw,rows):
    return json.dumps({'profile':PROFILE,'projectBase64':base64.b64encode(raw).decode(),
                       'projectSha256':sha(raw),'sourceClocks':rows},separators=(',',':')).encode()
def expected(raw,version,rebind=False):
    cuts=[dict(mediaObjectOrdinal=i,startFrame=a,endFrameExclusive=b,
              declaredSourceInFrame=c-(1 if rebind and i==1 else 0),
              declaredSourceOutFrameExclusive=d-(1 if rebind and i==1 else 0)) for i,a,b,c,d in CUTS]
    binding={'profile':PROFILE,'sourceSha256':sha(raw),'sourceClocks':clocks(rebind),'cuts':cuts}
    return {'kind':'premiere_declared_clock_plan','profile':PROFILE,'projectRevision':version,'fps':FPS,
        'mediaObjectCount':2,'cutCount':3,'cuts':cuts,'planDigest':sha(json.dumps(binding,sort_keys=True,separators=(',',':')).encode()),
        'originAndCapacityOperatorDeclared':True,'sourceOffsetArithmeticOnly':True,'sourcePathsIgnored':True,
        'sourceIdentityVerified':False,'mediaOpened':False,'effectsOrHostVerified':False,'nativeImportSupported':False,'projectModified':False}
def scenarios():
    raw=graph();gz=gzip.compress(graph(45),mtime=0)
    return ((pack(raw,clocks()),expected(raw,38)),(pack(gz,list(reversed(clocks()))),expected(gz,45)),
            (pack(raw,clocks(True)),expected(raw,38,True)))
def malformed():
    raw=graph();rows=clocks()
    return (pack(raw.replace(b'<PlaybackSpeed>1',b'<PlaybackSpeed>2',1),rows),
            pack(raw,[dict(rows[0],originTicks=str(ORIGINS[0]+1)),rows[1]]),
            pack(raw,[dict(rows[0],path=SECRET),rows[1]]),
            pack(gzip.compress(raw)+gzip.compress(raw),rows),b'{"profile":"x","profile":"y"}')

class DeclaredPlanProtocol(unittest.TestCase):
    def test_actual_sdk_default_unchanged_and_exact_declared_plan(self):
        with tempfile.TemporaryDirectory(prefix='cut-sdk-declared-plan-') as td:
            root=Path(td).resolve();self.assertEqual(stat.S_IMODE(root.stat().st_mode),0o700)
            for part in ('projects','media','mcp-media-import','mcp-package-output'):(root/part).mkdir(mode=0o700)
            stage=root/'mcp-media-import'/(TOKEN+'.json')
            prior=root/'projects'/PRIVATE;prior.write_bytes(b'fixed synthetic non-project sentinel');prior.chmod(0o600)
            def inventory():
                out={}
                for p in root.rglob('*'):
                    st=p.lstat();self.assertFalse(st.st_mode&0o077);name=str(p.relative_to(root))
                    if stat.S_ISDIR(st.st_mode):out[name]=('dir',stat.S_IMODE(st.st_mode))
                    else:
                        self.assertTrue(stat.S_ISREG(st.st_mode));self.assertEqual(st.st_nlink,1);self.assertLessEqual(st.st_size,3*1024*1024)
                        out[name]=('file',stat.S_IMODE(st.st_mode),sha(p.read_bytes()))
                return out
            def stage_raw(raw):
                stage.write_bytes(raw);stage.chmod(0o600);return inventory()
            def params(*args):
                return StdioServerParameters(command=sys.executable,args=['-I','-B','-c',CHILD,str(ROOT/'cutstudio_mcp.py'),'--data-root',str(root),*args],env={'PYTHONDONTWRITEBYTECODE':'1'})
            def safe(response):
                raw=response.model_dump_json()
                for value in (PRIVATE,str(root),SECRET,'SYNTHETIC_DECLARED','PRIVATE TITLE','PRIVATE SEQUENCE','00000000-0000-4000-8000-000000000001'):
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
                                await refused(c,TOOL,{'approval_id':'b'*32},'PREMIERE_DECLARED_PLAN_NOT_APPROVED')
                                await refused(c,TOOL,{'approval_id':TOKEN,'path':'unapproved.json'},'INVALID_PREMIERE_DECLARED_PLAN_ARGUMENTS')
                                for t in ('list_projects','get_timeline'):
                                    result=safe(await c.call_tool(t,{}));self.assertTrue(result.is_error)
                                stale=stage_raw(raw+b' ')
                                await refused(c,TOOL,{'approval_id':TOKEN},'PREMIERE_DECLARED_PLAN_DIGEST_MISMATCH')
                                self.assertEqual(inventory(),stale);stage_raw(raw)
                            self.assertEqual(inventory(),original)
                for raw in malformed():
                    original=stage_raw(raw)
                    async with stdio_client(params(FLAG,TOKEN,sha(raw))) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=8) as c:
                            await initialized(c);await refused(c,TOOL,{'approval_id':TOKEN},'PREMIERE_DECLARED_PLAN_UNSUPPORTED')
                            self.assertEqual(inventory(),original)
            asyncio.run(run())
            self.assertEqual(prior.read_bytes(),b'fixed synthetic non-project sentinel')
            self.assertEqual(set(inventory()),{'projects','projects/'+PRIVATE,'media','mcp-package-output','mcp-media-import','mcp-media-import/'+TOKEN+'.json'})
if __name__=='__main__':unittest.main()
