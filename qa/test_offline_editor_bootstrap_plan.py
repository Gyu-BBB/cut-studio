"""Pure/mocked metadata bootstrap and contract refusals: no runtime execution."""
import ast
import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from qa import offline_editor_bootstrap_plan as p


def sha(b):
    return hashlib.sha256(b).hexdigest()


SERVER=b"""UI_ASSETS={'index.html','styles.css','editor.js'}
class Handler:
    def do_GET(self):
        if route=='/api/health':return self.payload(200,{'ok':True,'app':'cut-studio-unified','version':APP_VERSION,'build':'editor-tools-167'})
"""
INDEX=b'<!doctype html><link rel="stylesheet" href="/styles.css"><script defer src="/editor.js"></script>'
LAUNCH=b"def start():\n    return tempfile.mkdtemp(prefix='cut-studio-parallel-',dir='/tmp')\n"


def source_files():
    files={name:b'fixture' for name in p.plan.source.required_sources(p.plan.source.FORMAT,{})}
    for name in ('launcher_preflight.py','native_export_limits.py','png_sequence.py','bounded_cut_mix.py',
                 'track_matte.py','layer_style_output.py','chunk_export_resource_guard.py'):
        files[name]=b'fixture'
    files.update({'VERSION':b'0.162.0\n','server.py':SERVER,'parallel_launcher.py':LAUNCH,
                  'static/index.html':INDEX,'static/editor.js':b'const a=1;','static/styles.css':b'body{color:red}'})
    files[p.plan.source.LAUNCHER]=p.plan.source.GUARD
    return files


def success_report(kind,values,combined_pin):
    result={'format':p.ordinary.FORMAT,'status':'private_copied_ordinary_render_verified',
            'sourceRevision':values['revision'],'sourceArchiveSha256':values['source_pin'],
            'combinedPlanSha256':combined_pin,'pythonReportSha256':values['python_report_pin'],
            'ffmpegReportSha256':values['ffmpeg_report_pin'],'ordinaryPythonEntry':'embedded',
            'frames':6,'width':1280,'height':720,'fps':30,
            'declaredAudioSamplesPerChannel':9600,'decodedAudioSamplesPerChannel':10240}
    true=('staticSignaturesRechecked','sourcePinsUnchanged','runtimePinsUnchanged','ordinaryRendererVerified',
          'aacPrimingAndPresentationPacketClockVerified','silenceIncludingPaddingVerified',
          'allPixelsWithinDeclaredColorBounds','privateOutputRemovedOnSuccess','ownedCleanupVerified','privateFixtureOnly')
    false=('httpStarted','networkAllowedByPolicy','networkAttempted','independentEditorRuntimeVerified',
           'cleanMacVerified','redistributionRightsVerified','publishingPermitted')
    result.update({key:True for key in true});result.update({key:False for key in false})
    if kind=='mirror-composite':
        result.update(projectProof=kind,transparentMirrorCompositeVerified=True,boundedChromaSeamWidthPixels=8)
    elif kind=='linear-motion':
        result.update(projectProof=kind,linearMotionAndHalfScaleVerified=True,motionStartXPixels=0,
                      motionStepPixels=80,motionRectWidthPixels=640,motionRectHeightPixels=360,
                      boundedMotionSeamWidthPixels=8)
    return result


class BootstrapPlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.archive=self.root/'source.zip'
        self.combined=self.file('combined.json',b'combined pinned fixture')
        self.values={'source_zip':self.archive,'revision':'a'*40,
                     'python_root':self.root/'python','ffmpeg_root':self.root/'media',
                     'python_receipt_pin':'1'*64,'ffmpeg_receipt_pin':'2'*64,
                     'deny_original_roots':[self.root/'original']}
        for name in ('python_plan','python_report','ffmpeg_plan','ffmpeg_report'):
            key=self.file(name+'.json',name.encode('ascii'))
            self.values[name]=key;self.values[name+'_pin']=sha(key.read_bytes())
        self.write_archive(source_files())
        self.combined_pin=sha(self.combined.read_bytes())
        self.reports=[success_report(k,self.values,self.combined_pin) for k in p.ordinary.PROOF_KINDS]
        self.observations=self.write_reports()

    def file(self,name,data):
        out=self.root/name
        out.write_bytes(data);out.chmod(0o600)
        return out

    def write_archive(self,files):
        manifest={'format':p.plan.source.FORMAT,'revision':self.values['revision'],
                  'files':{n:sha(v) for n,v in files.items()}}
        with zipfile.ZipFile(self.archive,'w') as z:
            for n,b in {**files,p.plan.source.MANIFEST:json.dumps(manifest).encode()}.items():
                info=zipfile.ZipInfo(n);info.create_system=3
                info.external_attr=(stat.S_IFREG|0o600)<<16
                z.writestr(info,b)
        self.archive.chmod(0o600);self.values['source_pin']=sha(self.archive.read_bytes())

    def write_reports(self):
        result=[]
        for role,value in zip(p.ordinary.PROOF_KINDS,self.reports):
            path=self.file(role+'.json',json.dumps(value).encode())
            result.append((path,sha(path.read_bytes())))
        return result

    def metadata(self):
        return {'sourceArchive':p.plan.source_identity(self.archive.read_bytes(),self.values['revision']),
                'legacyDenyRootsSha256':'f'*64}

    def prepare(self,approve=True,reports=None,metadata=None):
        # All runtime loading/rechecking in this pure fixture is mocked.
        with patch.object(p.ordinary,'eligible',return_value=metadata or self.metadata()) as eligible,\
             patch.object(p.plan.media.subprocess,'Popen',side_effect=AssertionError('no process')) as launch,\
             patch.object(p.plan.media.subprocess,'run',side_effect=AssertionError('no process')) as run,\
             patch.object(p.plan.media.socket,'socket',side_effect=AssertionError('no network')) as sock:
            out=p.prepare(self.values,self.combined,self.combined_pin,
                          self.observations if reports is None else reports,approve=approve)
        launch.assert_not_called();run.assert_not_called();sock.assert_not_called()
        eligible.assert_called_once_with(self.values,self.combined,self.combined_pin)
        return out

    def test_distinct_reports_exact_source_plan_contract_and_prebind_hash(self):
        out=self.prepare()
        self.assertEqual(out['status'],'bound_metadata_bootstrap_plan_only')
        self.assertEqual(out['sourceArchiveSha256'],self.values['source_pin'])
        self.assertEqual([r['projectProof'] for r in out['ordinaryReports']],list(p.ordinary.PROOF_KINDS))
        self.assertEqual([r['reportSha256'] for r in out['ordinaryReports']],[o[1] for o in self.observations])
        self.assertTrue(out['exactRuntimeBytesChecked'])
        for flag in ('sourceExtractionPerformed','runtimeExecuted','prebindWorkerExecuted','listenerStarted',
                     'networkPolicyCreated','httpVerified','browserVerified','editorExecuted','executionReady',*p.plan.FLAGS):
            self.assertIs(out[flag],False)
        contract=out['bootstrapContract']
        self.assertEqual((contract['host'],contract['port']),('127.0.0.1',18879))
        self.assertEqual(contract['healthExpected'],{'ok':True,'app':'cut-studio-unified','version':'0.162.0','build':'editor-tools-167'})
        self.assertEqual([r['route'] for r in contract['directStatic']],['/','/styles.css','/editor.js'])
        self.assertEqual(out['directStaticCount'],3)
        self.assertEqual(out['bootstrapContractSha256'],sha(p.ordinary.encode_json(contract)))
        worker=p.worker_source(contract)
        self.assertEqual(out['prebindWorkerSha256'],sha(worker.encode()))
        parsed=ast.parse(worker)
        compile(parsed,'<prebind only>','exec')
        forbidden={'render','LocalServer','Handler','socket','connect','bind','serve_forever','Popen','run','seed','write_json'}
        self.assertFalse(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in forbidden
                             for n in ast.walk(parsed)))
        self.assertNotIn(str(self.root),json.dumps(out))

    def test_no_approval_or_mixed_duplicate_reports_before_runtime_checks(self):
        bad=[self.observations[:2],
             self.observations[::-1],
             [self.observations[0],self.observations[0],self.observations[2]],
             [self.observations[0],(self.combined,self.combined_pin),self.observations[2]],
             [self.observations[0],(self.observations[1][0],self.observations[0][1]),self.observations[2]]]
        for obs in bad:
            with self.subTest(obs=obs),patch.object(p.ordinary,'eligible') as runtime:
                with self.assertRaises(ValueError):
                    p.prepare(self.values,self.combined,self.combined_pin,obs,approve=True)
                runtime.assert_not_called()
        with patch.object(p.ordinary,'eligible') as runtime,patch.object(p.plan,'pinned') as read:
            with self.assertRaises(ValueError):
                p.prepare(self.values,self.combined,self.combined_pin,self.observations,approve=False)
            runtime.assert_not_called();read.assert_not_called()

    def test_changed_report_pin_or_reapproved_wrong_metadata_refuses(self):
        old=copy.deepcopy(self.reports)
        cases=((0,'sourceArchiveSha256','b'*64),(0,'ordinaryRendererVerified',1),(0,'cleanMacVerified',True),
               (0,'projectProof','two-cuts'),(1,'projectProof','linear-motion'),
               (1,'transparentMirrorCompositeVerified',False),(1,'boundedChromaSeamWidthPixels',9),
               (2,'motionStepPixels',79),(2,'decodedAudioSamplesPerChannel',9600),
               (2,'networkAllowedByPolicy',True),(2,'arbitraryExtra',True))
        for index,key,value in cases:
            self.reports=copy.deepcopy(old)
            self.reports[index][key]=value
            obs=self.write_reports()
            with self.subTest(key=key),patch.object(p.ordinary,'eligible') as runtime,self.assertRaises(ValueError):
                p.prepare(self.values,self.combined,self.combined_pin,obs,approve=True)
            runtime.assert_not_called()
        self.reports=old;obs=self.write_reports()
        obs[0][0].write_bytes(obs[0][0].read_bytes()+b' ')
        with self.assertRaises(ValueError):p.report_pins(self.values,self.combined,self.combined_pin,obs)

    def test_duplicate_json_fields_refused_even_with_new_pin(self):
        obs=self.write_reports()
        original=obs[0][0].read_bytes()
        body=original[:-1]+b', "frames": 6}'
        obs[0][0].write_bytes(body)
        obs[0]=(obs[0][0],sha(body))
        with self.assertRaises(ValueError):p.report_pins(self.values,self.combined,self.combined_pin,obs)

    def test_source_identity_or_direct_resource_tamper_fail_closed(self):
        badmeta=self.metadata();badmeta['sourceArchive']['revision']='d'*40
        with self.assertRaises(ValueError):self.prepare(metadata=badmeta)
        for index in (b'<script>alert(1)</script>',b'<script src="https://example.invalid/test.js"></script>',
                      b'<script src="/editor.js"></script><script src="/editor.js"></script>',
                      b'<script src="/../editor.js"></script>',b'<script src="/no.js"></script>',
                      b'<script src="/editor.js" src="/editor.js"></script>',
                      b'<script src="/editor.js">alert(1)</script>'):
            files=source_files();files['static/index.html']=index
            with self.subTest(index=index),self.assertRaises(ValueError):
                p.static_native_contract(files,'0.162.0')
        files=source_files();files['server.py']=SERVER.replace(b"'editor.js'}",b"'missing.js'}")
        with self.assertRaises(ValueError):p.static_native_contract(files,'0.162.0')
        files=source_files();files['server.py']=SERVER.replace(b"'version':APP_VERSION",b"'version':'forged'")
        with self.assertRaises(ValueError):p.static_native_contract(files,'0.162.0')

    def test_worker_contract_tampering_and_unapproved_paths_refused(self):
        health,rows=p.static_native_contract(source_files(),'0.162.0')
        original=p.fixed_http_contract(health,rows)
        variants=[]
        for key,value in (('host','localhost'),('port',8768),('exclusiveBind',1),
                          ('portFallback',True),('futureWritePaths',['/tmp']),
                          ('networkPolicyCandidate','allow default')):
            variants.append(original|{key:value})
        for new in (rows[1]|{'source':'../../private'},rows[1]|{'route':'https://example.invalid'},
                    rows[1]|{'bytes':True},rows[1]|{'sha256':'bad'}):
            bad=copy.deepcopy(original);bad['directStatic'][1]=new;variants.append(bad)
        for bad in variants:
            with self.assertRaises(ValueError):p.worker_source(bad)

    def test_native_empty_marker_metadata_validates_without_media_or_render(self):
        import server
        with patch.object(server,'read_asset',side_effect=AssertionError('no assets')) as asset,\
             patch.object(server,'render',side_effect=AssertionError('no render')) as render:
            result=server.validate(copy.deepcopy(p.PROJECT))
        asset.assert_not_called();render.assert_not_called()
        self.assertEqual(result['id'],p.PROJECT_ID)
        self.assertEqual(result['name'],p.PROJECT['name'])
        self.assertEqual(result['markers'],p.PROJECT['markers'])
        self.assertEqual(result['assets'],[])
        self.assertEqual(result['clips'],[])
        self.assertEqual([t['id'] for t in result['tracks']],['visual'])

    def test_cli_refusal_contains_no_caller_paths_or_claims(self):
        args=['/private/placeholder']*23+['--deny-original-root','/opt/homebrew']
        out=io.StringIO()
        with contextlib.redirect_stdout(out),patch.object(p.ordinary,'eligible') as runtime:
            self.assertEqual(p.main(args),1)
        runtime.assert_not_called()
        report=json.loads(out.getvalue())
        self.assertFalse(report['executionReady'])
        self.assertFalse(report['listenerStarted'])
        self.assertFalse(report['networkPolicyCreated'])
        self.assertNotIn('/private/placeholder',out.getvalue())


if __name__=='__main__':unittest.main()
