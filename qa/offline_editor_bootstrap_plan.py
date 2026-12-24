"""Metadata-only fixed private interactive bootstrap plan (no execution)."""
from __future__ import annotations

import argparse
import ast
import copy
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import zipfile

import offline_editor_smoke_plan as plan
from offline_runtime_manifest import need, unique_fields
from qa import offline_editor_execution as ordinary

FORMAT='cut-studio.private-interactive-bootstrap-plan-v1'
HOST='127.0.0.1'
PORT=18879
MAX_DIRECT=100
PIN=re.compile(r'[a-f0-9]{64}\Z')
DIRECT=re.compile(r'/[A-Za-z0-9_][A-Za-z0-9_.-]*\.(?:js|css)\Z')
PROJECT_ID='offline-bootstrap'
PROJECT={'id':PROJECT_ID,'version':1,'name':'Offline bootstrap',
         'width':1280,'height':720,'fps':30,
         'tracks':[{'id':'visual','type':'visual','name':'Visual','muted':False}],
         'assets':[],'clips':[],'markers':[{'id':'bootstrap-mark','time':.1,'name':'Bootstrap marker'}]}
EMPTY_DIRS=('home','tmp','data','data/media','data/projects','data/exports')
BLOCKERS=('private-bootstrap-worker-not-executed',
          'exact-loopback-kernel-policy-and-owned-native-http-session-not-implemented',
          'future-server-write-scope-and-owned-group-resource-guard-not-executed',
          'browser-interactive-launch-and-clean-Mac-install-not-verified')


def exact(value,expected):
    return type(value) is type(expected) and value==expected


def valid_pin(value):
    return type(value) is str and PIN.fullmatch(value) is not None


def ordinary_report(raw,kind,values,combined_pin):
    """Separate exact schemas for the three already observed fixed successes.

    The operator must separately approve the exact report bytes; this is
    consistency validation, not attestation of their producer or execution.
    """
    ordinary.fixed_proof(kind)
    need(type(raw) is bytes and 0<len(raw)<=plan.REPORT_LIMIT,'ordinary report bounds')
    result=json.loads(raw,object_pairs_hook=unique_fields)
    expected={
        'format':ordinary.FORMAT,'status':'private_copied_ordinary_render_verified',
        'sourceRevision':values['revision'],'sourceArchiveSha256':values['source_pin'],
        'combinedPlanSha256':combined_pin,'pythonReportSha256':values['python_report_pin'],
        'ffmpegReportSha256':values['ffmpeg_report_pin'],
        'staticSignaturesRechecked':True,'sourcePinsUnchanged':True,'runtimePinsUnchanged':True,
        'ordinaryRendererVerified':True,'ordinaryPythonEntry':'embedded',
        'frames':6,'width':1280,'height':720,'fps':30,
        'declaredAudioSamplesPerChannel':9600,'decodedAudioSamplesPerChannel':10240,
        'aacPrimingAndPresentationPacketClockVerified':True,'silenceIncludingPaddingVerified':True,
        'allPixelsWithinDeclaredColorBounds':True,'privateOutputRemovedOnSuccess':True,
        'ownedCleanupVerified':True,'httpStarted':False,'networkAllowedByPolicy':False,
        'networkAttempted':False,'privateFixtureOnly':True,**{k:False for k in plan.FLAGS}}
    if kind==ordinary.COMPOSITE_PROOF:
        expected.update(projectProof=kind,transparentMirrorCompositeVerified=True,boundedChromaSeamWidthPixels=8)
    if kind==ordinary.MOTION_PROOF:
        expected.update(projectProof=kind,linearMotionAndHalfScaleVerified=True,motionStartXPixels=0,
                        motionStepPixels=80,motionRectWidthPixels=640,motionRectHeightPixels=360,
                        boundedMotionSeamWidthPixels=8)
    need(type(result) is dict and result.keys()==expected.keys()
         and all(exact(result[k],v) for k,v in expected.items()),'ordinary report identity or evidence differs')
    return {'projectProof':kind,'frames':6,'presentationSamples':9600,'decodedSamples':10240}


def report_pins(values,combined_report,combined_pin,observations):
    need(type(observations) in (list,tuple) and len(observations)==3,'three separately pinned ordinary reports required')
    paths=[];pins=[]
    # These are only explicitly named pinned inputs, never discovered files.
    prior_paths=[plan.reloc.canonical(values[k]) for k in
                 ('source_zip','python_plan','python_report','ffmpeg_plan','ffmpeg_report')]
    prior_paths.append(plan.reloc.canonical(combined_report))
    prior_pins=[values[k] for k in ('source_pin','python_plan_pin','python_receipt_pin','python_report_pin',
                                    'ffmpeg_plan_pin','ffmpeg_receipt_pin','ffmpeg_report_pin')]+[combined_pin]
    need(all(valid_pin(pin) for pin in prior_pins),'invalid existing input pin')
    for item in observations:
        need(type(item) in (tuple,list) and len(item)==2 and valid_pin(item[1]),'invalid ordinary report pin')
        paths.append(plan.reloc.canonical(item[0]));pins.append(item[1])
    need(len(set(paths))==len(set(pins))==3 and not set(paths)&set(prior_paths)
         and not set(pins)&set(prior_pins),'ordinary observations must be distinct from each other and prior inputs')
    results=[]
    for kind,path,pin in zip(ordinary.PROOF_KINDS,paths,pins):
        raw=plan.pinned(path,pin,plan.REPORT_LIMIT)
        results.append(ordinary_report(raw,kind,values,combined_pin)|{'reportSha256':pin})
    return results


class DirectResources(HTMLParser):
    """Only direct script and stylesheet dependencies; no JS/CSS execution."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.routes=[];self.in_script=False

    def handle_starttag(self,tag,attrs):
        if tag not in ('script','link'):return
        row=dict(attrs)
        need(len(row)==len(attrs),'duplicate direct resource attribute')
        if tag=='script':
            need(not self.in_script and isinstance(row.get('src'),str),'inline or nested script refused')
            route=row['src'];suffix='.js';self.in_script=True
        else:
            need(row.get('rel')=='stylesheet' and isinstance(row.get('href'),str),'unsupported direct link')
            route=row['href'];suffix='.css'
        need(DIRECT.fullmatch(route) and route.endswith(suffix) and route not in self.routes
             and len(self.routes)<MAX_DIRECT,'unsafe or duplicate direct static resource')
        self.routes.append(route)

    def handle_startendtag(self,tag,attrs):
        need(tag!='script','self-closed script refused')
        self.handle_starttag(tag,attrs)

    def handle_endtag(self,tag):
        if tag=='script':
            need(self.in_script,'unexpected script close');self.in_script=False

    def handle_data(self,data):
        if self.in_script:need(not data.strip(),'inline script body refused')

    def handle_comment(self,data):
        need(not self.in_script,'inline script comment refused')

    def finish(self,raw):
        need(type(raw) is bytes and 0<len(raw)<=plan.source.MAX_FILE,'index bounds')
        self.feed(raw.decode('utf-8'));self.close()
        need(not self.in_script and bool(self.routes),'incomplete direct resource list')
        return self.routes


def static_native_contract(files,version):
    """Derive direct static allowlist and exact health shape from pinned code."""
    tree=ast.parse(files['server.py'])
    assignments=[n.value for n in tree.body if isinstance(n,ast.Assign) and
                 any(isinstance(t,ast.Name) and t.id=='UI_ASSETS' for t in n.targets)]
    need(len(assignments)==1 and isinstance(assignments[0],ast.Set),'nonliteral static allowlist')
    texts=[ast.literal_eval(n) for n in assignments[0].elts]
    need(len(set(texts))==len(texts) and all(type(n) is str and plan.source.safe_name('static/'+n) for n in texts)
         and 'index.html' in texts,'invalid static allowlist')
    allowed=set(texts)
    routes=DirectResources().finish(files['static/index.html'])
    rows=[]
    for route in ['/']+routes:
        name='index.html' if route=='/' else route[1:]
        rel='static/'+name
        need(name in allowed and rel in files,'direct static source missing')
        data=files[rel]
        need(type(data) is bytes and 0<len(data)<=plan.source.MAX_FILE,'direct static source bounds')
        rows.append({'route':route,'source':rel,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)})
    need(sum(r['bytes'] for r in rows)<=plan.source.MAX_TOTAL,'direct static total cap')
    handlers=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Handler']
    need(len(handlers)==1,'native Handler missing')
    methods=[n for n in handlers[0].body if isinstance(n,ast.FunctionDef) and n.name=='do_GET']
    need(len(methods)==1,'native GET missing')
    matches=[n for n in ast.walk(methods[0]) if isinstance(n,ast.If) and
             isinstance(n.test,ast.Compare) and isinstance(n.test.left,ast.Name) and n.test.left.id=='route'
             and len(n.test.ops)==1 and isinstance(n.test.ops[0],ast.Eq) and
             len(n.test.comparators)==1 and isinstance(n.test.comparators[0],ast.Constant)
             and n.test.comparators[0].value=='/api/health']
    need(len(matches)==1 and len(matches[0].body)==1 and isinstance(matches[0].body[0],ast.Return),'health route differs')
    call=matches[0].body[0].value
    need(isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr=='payload'
         and isinstance(call.func.value,ast.Name) and call.func.value.id=='self'
         and len(call.args)==2 and not call.keywords and ast.literal_eval(call.args[0])==200
         and isinstance(call.args[1],ast.Dict),'health response differs')
    pairs=list(zip(call.args[1].keys,call.args[1].values))
    keys=[ast.literal_eval(k) for k,v in pairs]
    need(len(keys)==len(set(keys))==4 and set(keys)=={'ok','app','version','build'},'health response fields differ')
    health={}
    for key,(_,node) in zip(keys,pairs):
        if key=='version':
            need(isinstance(node,ast.Name) and node.id=='APP_VERSION','health version source differs')
            health[key]=version
        else:health[key]=ast.literal_eval(node)
    need(health['ok'] is True and health['app']=='cut-studio-unified' and
         type(health['build']) is str and re.fullmatch(r'editor-tools-[0-9]+',health['build']),'health response mismatched')
    return health,rows


def checked_http_inputs(health,rows):
    need(type(health) is dict and health.keys()=={'ok','app','version','build'}
         and health['ok'] is True and health['app']=='cut-studio-unified'
         and type(health['version']) is str and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',health['version'])
         and type(health['build']) is str and re.fullmatch(r'editor-tools-[0-9]+',health['build']),
         'invalid fixed health contract')
    need(type(rows) is list and 2<=len(rows)<=MAX_DIRECT+1,'invalid direct static rows')
    seen=set();total=0
    for n,row in enumerate(rows):
        need(type(row) is dict and row.keys()=={'route','source','sha256','bytes'}
             and type(row['route']) is str and valid_pin(row['sha256']) and type(row['bytes']) is int
             and 0<row['bytes']<=plan.source.MAX_FILE,'invalid direct static row')
        route=row['route']
        need((n==0 and route=='/' and row['source']=='static/index.html' or
              n>0 and DIRECT.fullmatch(route) and row['source']=='static/'+route[1:])
             and route not in seen,'invalid direct static identity')
        seen.add(route);total+=row['bytes']
    need(total<=plan.source.MAX_TOTAL,'direct static total cap')


def fixed_http_contract(health,rows):
    checked_http_inputs(health,rows)
    # Fixed future request sequence only. No current endpoint is contacted and
    # no server binding or policy rule is generated by this metadata planner.
    return {'host':HOST,'port':PORT,'exclusiveBind':True,'portFallback':False,
            'healthExpected':copy.deepcopy(health),'directStatic':copy.deepcopy(rows),
            'futureRequests':[
                {'method':'GET','route':'/api/health','expected':200,'check':'exact-health'},
                *[{'method':'GET','route':row['route'],'expected':200,'check':'exact-static-bytes'} for row in rows],
                {'method':'GET','route':'/api/projects','expected':200,'check':'empty-project-list'},
                {'method':'GET','route':'/api/health','expected':403,'check':'wrong-host-refusal'},
                {'method':'POST','route':'/api/save','expected':403,'check':'missing-local-header-refusal'},
                {'method':'POST','route':'/api/save','expected':403,'check':'wrong-origin-refusal'},
                {'method':'GET','route':'/api/projects','expected':200,'check':'still-empty-after-refusals'},
                {'method':'POST','route':'/api/save','expected':200,'check':'fixed-synthetic-project-save'},
                {'method':'GET','route':'/api/project/'+PROJECT_ID,'expected':200,'check':'exact-normalized-reopen'},
                {'method':'GET','route':'/api/projects','expected':200,'check':'only-fixed-project'}],
            'fixture':copy.deepcopy(PROJECT),'privateScratchDirectories':list(EMPTY_DIRS),
            'futureWritePaths':['tmp','data/projects'],
            'networkPolicyCandidate':'exact-owned-loopback-only-required-not-generated',
            'futureBrowserExecution':False,'futureMediaExecution':False}


# A future pre-bind-only worker candidate. No socket, HTTP server, renderer,
# writes, or process execution even in this source string. It verifies the
# exact initialized private store and direct UI bytes before a separate,
# explicitly approved, guarded HTTP lane may be designed.
PREBIND=r"""
import sys
from pathlib import Path
import hashlib,json,os,stat
def private_dir(p):
    st=p.lstat()
    assert p==p.resolve(strict=True) and stat.S_ISDIR(st.st_mode)
    assert st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o700
def inventory(scratch):
    private_dir(scratch)
    seen=[]
    for directory,dirs,files in os.walk(scratch,followlinks=False):
        assert not files
        for name in dirs:
            p=Path(directory)/name
            private_dir(p)
            rel=p.relative_to(scratch).as_posix()
            assert rel in contract['privateScratchDirectories'] and rel not in seen
            assert len(seen)<len(contract['privateScratchDirectories'])
            seen.append(rel)
    assert set(seen)==set(contract['privateScratchDirectories'])
def main():
    assert len(sys.argv)==5 and os.environ.get('CUT_STUDIO_QA_PRIVATE_BOOTSTRAP_PREBIND')=='1'
    app,scratch,pr,fr=map(Path,sys.argv[1:5])
    assert all(p.is_absolute() and p==p.resolve(strict=True) for p in (app,scratch,pr,fr))
    assert all(not a.is_relative_to(b) and not b.is_relative_to(a) for i,a in enumerate((app,scratch,pr,fr)) for b in (app,scratch,pr,fr)[i+1:])
    owned=scratch.parent
    assert app==owned/'app' and scratch==owned/'scratch'
    assert owned.parent==Path('/private/tmp') and owned.name.startswith('cut-private-editor-bootstrap-')
    private_dir(owned);private_dir(app)
    embedded=pr/'Resources/Python.app/Contents/MacOS/Python'
    assert sys.implementation.name=='cpython'
    assert sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode and sys.flags.ignore_environment
    assert 'site' not in sys.modules and Path(sys.executable)==embedded and Path(sys._base_executable)==embedded
    assert all(Path(p)==pr for p in (sys.prefix,sys.base_prefix,sys.exec_prefix,sys.base_exec_prefix))
    assert len(sys.path)==3 and {Path(p) for p in sys.path}=={pr/'lib/python313.zip',pr/'lib/python3.13',pr/'lib/python3.13/lib-dynload'}
    inventory(scratch)
    assert os.environ['CUT_STUDIO_DATA']==str(scratch/'data')
    assert os.environ['CUT_STUDIO_MEDIA_BIN']==str(fr/'bin')
    assert os.environ['HOME']==str(scratch/'home') and os.environ['TMPDIR']==str(scratch/'tmp')
    assert not os.environ.get('CUT_STUDIO_EXPERIMENTAL_FRACTIONAL')
    sys.path.insert(0,str(app))
    import server
    assert Path(server.__file__)==app/'server.py' and server.ROOT==app and server.STATIC==app/'static'
    assert server.DATA==scratch/'data' and server.MEDIA==scratch/'data/media'
    assert server.PROJECTS==scratch/'data/projects' and server.EXPORTS==scratch/'data/exports'
    assert server.FFMPEG==str(fr/'bin/ffmpeg') and server.FFPROBE==str(fr/'bin/ffprobe')
    assert server.APP_VERSION==contract['healthExpected']['version']
    assert not server.TASKS and not server.ACTIVE_RENDER
    for row in contract['directStatic']:
        name=row['source'];p=app/name
        assert p.is_relative_to(app/'static') and p==p.resolve(strict=True)
        st=p.lstat()
        assert stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.geteuid()
        assert stat.S_IMODE(st.st_mode)==0o600 and st.st_size==row['bytes']
        with p.open('rb') as f:data=f.read(row['bytes']+1)
        assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256']
        if name!='static/index.html':assert p.name in server.UI_ASSETS
    normalized=server.validate(contract['fixture'])
    assert normalized['id']==contract['fixture']['id'] and normalized['name']==contract['fixture']['name']
    assert not normalized['assets'] and not normalized['clips']
    assert normalized['markers']==contract['fixture']['markers']
    assert [t['id'] for t in normalized['tracks']]==['visual']
    inventory(scratch)
    assert not server.TASKS and not server.ACTIVE_RENDER
    print(json.dumps({'prebindOnly':True,'privateEmptyStoreVerified':True,'directStaticVerified':len(contract['directStatic']),
        'fixedMetadataValidated':True,'listenerStarted':False,'networkAttempted':False,'renderStarted':False}),flush=True)
try:
    main()
except BaseException:
    # Never expose private data, exception text, path or stack from the worker.
    print('PRIVATE_BOOTSTRAP_PREBIND_REFUSED',flush=True)
    raise SystemExit(1)
"""


def worker_source(contract):
    # Manifest is generated by this exact planner from the pinned source
    # archive, not a caller-controlled source string. No interpolation of
    # arbitrary code: JSON is an escaped Python literal and parsed as data.
    need(type(contract) is dict and contract.get('host')==HOST and contract.get('port')==PORT
         and contract.get('fixture')==PROJECT and contract.get('privateScratchDirectories')==list(EMPTY_DIRS),
         'fixed bootstrap contract differs')
    health=contract['healthExpected'];rows=contract['directStatic']
    need(ordinary.encode_json(contract)==ordinary.encode_json(fixed_http_contract(health,rows)),'bootstrap request contract differs')
    encoded=ordinary.encode_json(contract).decode('utf-8')
    need(len(encoded.encode('utf-8'))<=plan.REPORT_LIMIT,'bootstrap contract cap')
    # Place imports before the contract assignment but leave the worker's
    # remaining body static. Nothing executes in this metadata-only planner.
    return 'import json\ncontract=json.loads('+repr(encoded)+')\n'+PREBIND


def prepare(values,combined_report,combined_pin,observations,*,approve=False):
    need(approve is True,'explicit private bootstrap plan approval required')
    reports=report_pins(values,combined_report,combined_pin,observations)
    metadata=ordinary.eligible(values,combined_report,combined_pin)
    archive=plan.pinned(values['source_zip'],values['source_pin'],plan.SOURCE_LIMIT)
    identity=plan.source_identity(archive,values['revision'])
    need(identity==metadata['sourceArchive'],'source identity changed')
    _,files=plan.source.checked_bytes(archive)
    health,rows=static_native_contract(files,identity['version'])
    # Record the concrete existing launcher mismatch without executing it.
    launch=ast.parse(files['parallel_launcher.py'])
    alloc=[n for n in ast.walk(launch) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
           and isinstance(n.func.value,ast.Name) and n.func.value.id=='tempfile' and n.func.attr=='mkdtemp'
           and any(k.arg=='dir' and isinstance(k.value,ast.Constant) and k.value.value=='/tmp' for k in n.keywords)]
    need(len(alloc)==1,'existing launcher allocation contract changed')
    contract=fixed_http_contract(health,rows)
    source=worker_source(contract)
    compile(source,'<fixed-private-bootstrap-prebind>','exec')
    return {'format':FORMAT,'status':'bound_metadata_bootstrap_plan_only',
            'sourceRevision':identity['revision'],'sourceArchiveSha256':identity['archiveSha256'],
            'combinedPlanSha256':combined_pin,'pythonReportSha256':values['python_report_pin'],
            'ffmpegReportSha256':values['ffmpeg_report_pin'],
            'legacyDenyRootsSha256':metadata['legacyDenyRootsSha256'],
            'ordinaryReports':reports,'exactRuntimeBytesChecked':True,
            'directStaticCount':len(rows),'bootstrapContract':contract,
            'bootstrapContractSha256':ordinary.digest(ordinary.encode_json(contract)),
            'prebindWorkerSha256':ordinary.digest(source.encode('utf-8')),
            'existingLauncherBlocker':'absolute-/tmp-allocation-outside-exact-private-scratch',
            'requiredFutureChecks':list(BLOCKERS),'separatelyOperatorApprovedReportsNotSignatures':True,
            'sourceExtractionPerformed':False,'runtimeExecuted':False,'prebindWorkerExecuted':False,
            'listenerStarted':False,'networkPolicyCreated':False,'httpVerified':False,'browserVerified':False,
            'editorExecuted':False,'executionReady':False,**{k:False for k in plan.FLAGS}}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('source_zip','source_pin','revision','python_root','python_plan','python_plan_pin','python_receipt_pin',
                'python_report','python_report_pin','ffmpeg_root','ffmpeg_plan','ffmpeg_plan_pin','ffmpeg_receipt_pin',
                'ffmpeg_report','ffmpeg_report_pin','combined_report','combined_pin',
                'cuts_report','cuts_pin','composite_report','composite_pin','motion_report','motion_pin'):
        parser.add_argument(key)
    parser.add_argument('--deny-original-root',action='append',required=True)
    parser.add_argument('--approve-private-bootstrap-plan',action='store_true')
    args=vars(parser.parse_args(argv))
    approve=args.pop('approve_private_bootstrap_plan');combined=args.pop('combined_report');pin=args.pop('combined_pin')
    reports=[(args.pop(kind+'_report'),args.pop(kind+'_pin')) for kind in ('cuts','composite','motion')]
    args['deny_original_roots']=args.pop('deny_original_root')
    try:
        result=prepare(args,combined,pin,reports,approve=approve)
    except (ValueError,OSError,TypeError,KeyError,RuntimeError,SyntaxError,zipfile.BadZipFile,RecursionError,ArithmeticError):
        print(json.dumps({'format':FORMAT,'status':'blocked','reason':'private bootstrap metadata not eligible',
                          'runtimeExecuted':False,'prebindWorkerExecuted':False,'listenerStarted':False,
                          'networkPolicyCreated':False,'editorExecuted':False,'executionReady':False,
                          **{k:False for k in plan.FLAGS}}));return 1
    print(json.dumps(result));return 0


if __name__=='__main__':raise SystemExit(main())
