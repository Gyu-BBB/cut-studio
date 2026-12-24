"""Metadata-only proof recipe fixtures: no renderer or runtime child launched."""
from contextlib import ExitStack,redirect_stdout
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

import offline_editor_smoke_plan as s


def digest(b):return hashlib.sha256(b).hexdigest()


class MetadataPlan(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.py=self.root/'python';self.ff=self.root/'ffmpeg';self.deny=self.root/'installed'
        for p in (self.py,self.ff,self.deny):p.mkdir(mode=0o700)
        self.archive=self.root/'app.zip';self.revision='a'*40
        files={name:b'fixture' for name in s.source.required_sources(s.source.FORMAT,{})}
        for name in ('launcher_preflight.py','native_export_limits.py','png_sequence.py','bounded_cut_mix.py',
                     'track_matte.py','layer_style_output.py','chunk_export_resource_guard.py'): files[name]=b'fixture'
        files['VERSION']=b'0.160.0\n';files[s.source.LAUNCHER]=s.source.GUARD
        self.files=files;self.write_archive(files)
        self.pins=['1'*64,'2'*64,'3'*64,'4'*64]
        self.pyr=self.root/'python-report.json';self.ffr=self.root/'ffmpeg-report.json'
        self.py_binding=s.media.evidence_binding(*self.pins[:2],[self.deny],self.py)
        self.ff_binding=s.media.evidence_binding(*self.pins[2:],[self.deny],self.ff)
        self.py_report={'format':s.python.FORMAT,'status':'private_copied_cpython_framework_smoke_verified',
                        'evidenceBinding':self.py_binding,'pythonVersion':[3,13,3],
                        'stub':{'version':[3,13,3],'executable':s.python.framework.STUB,'baseExecutable':s.python.framework.STUB,'origins':{}},
                        'embedded':{'version':[3,13,3],'executable':s.python.framework.APP,'baseExecutable':s.python.framework.APP,'origins':{}},
                        'nativeImportsVerified':len(s.python.NATIVE_MODULES),'pinnedFilesUnchanged':True,
                        'legacyRootsDenyPolicy':True,'runtimeExecuted':True,'frameworkPathRuntimeVerified':True,
                        'completeFrameworkBundleSignatureVerified':False,**{k:False for k in s.FLAGS}}
        self.ff_report={'format':s.media.FORMAT,'status':'private_copied_ffmpeg_pair_smoke_verified',
                        'evidenceBinding':self.ff_binding,'ffmpegVersion':'fixture','privateGplBuild':True,'version3Build':True,
                        'silentVideo':{'frames':3,'width':32,'height':32,'codec':'h264','audioStreams':0,'fps':'30/1'},
                        'redPixelDecodeVerified':True,'legacyRootsDenyPolicy':True,'unrelatedReadDenied':True,
                        'ownedLoopbackNetworkDenied':True,'noFileWriteAllowedPolicy':True,'relocatedPinsUnchanged':True,
                        'copiedRuntimeExecuted':True,'independentPythonVerified':False,**{k:False for k in s.FLAGS}}
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        def p(obj,name,**kwargs):return self.stack.enter_context(patch.object(obj,name,**kwargs))
        self.py_load=p(s.python,'load_pins',return_value=({}, {}, {}))
        self.ff_load=p(s.media,'plan_receipt',return_value=({}, {}, {}))
        p(s.python,'legacy_roots',return_value=[self.deny])
        p(s.media,'deny_roots',return_value=[self.deny])
        self.py_bytes=p(s.python,'verify_bytes');self.ff_bytes=p(s.media,'verify_bytes')
        p(s.python,'verify_report',side_effect=lambda raw,*args:json.loads(raw))
        p(s.python.subprocess,'Popen',side_effect=AssertionError('no process execution'))
        p(s.python.subprocess,'run',side_effect=AssertionError('no process execution'))
        p(s.python.socket,'socket',side_effect=AssertionError('no network'))

    def write_archive(self,files):
        meta={'format':s.source.FORMAT,'revision':self.revision,'files':{n:digest(b) for n,b in files.items()}}
        with zipfile.ZipFile(self.archive,'w') as z:
            for n,b in {**files,s.source.MANIFEST:json.dumps(meta).encode()}.items():
                info=zipfile.ZipInfo(n);info.create_system=3;info.external_attr=(stat.S_IFREG|0o600)<<16;z.writestr(info,b)
        self.archive.chmod(0o600)

    def run_plan(self,approve=True):
        for path,value in ((self.pyr,self.py_report),(self.ffr,self.ff_report)):
            path.write_text(json.dumps(value));path.chmod(0o600)
        return s.plan(self.archive,digest(self.archive.read_bytes()),self.revision,
                      self.py,self.root/'py-plan',*self.pins[:2],self.pyr,digest(self.pyr.read_bytes()),
                      self.ff,self.root/'ff-plan',*self.pins[2:],self.ffr,digest(self.ffr.read_bytes()),[self.deny],approve=approve)

    def test_exact_report_pins_and_metadata_preflight_never_ready_to_execute(self):
        out=self.run_plan()
        self.assertEqual(out['status'],'bound_metadata_preflight_only')
        self.assertEqual(out['sourceArchive']['archiveSha256'],digest(self.archive.read_bytes()))
        self.assertEqual(out['fixtureRecipe']['frames'],6)
        self.assertTrue(out['exactRuntimeBytesChecked']);self.assertFalse(out['staticSignatureRechecked'])
        self.assertTrue(all(out[k] is False for k in (*s.FLAGS,'editorExecuted','runtimeExecuted','executionReady')))
        self.py_bytes.assert_called_once_with(self.py,{})
        self.ff_bytes.assert_called_once_with(self.ff,{})
        self.assertNotIn(str(self.root),json.dumps(out))

    def test_unapproved_refused_before_any_runtime_metadata(self):
        with self.assertRaises(ValueError):self.run_plan(False)
        self.py_load.assert_not_called();self.ff_load.assert_not_called()

    def test_old_unbound_python_and_resource_blocked_ffmpeg_refused(self):
        py=copy.deepcopy(self.py_report);self.py_report.pop('evidenceBinding')
        with self.assertRaises(ValueError):self.run_plan()
        self.py_report=py
        self.ff_report={'format':s.media.FORMAT,'status':'blocked','reason':'CHUNK_4K_RESOURCE_UNAVAILABLE',
                        'resourceGuard':{'stage':'version-primary','phase':'child-active','sample':{'outsideCPU':201}},
                        **{k:False for k in s.FLAGS}}
        with self.assertRaises(ValueError):self.run_plan()
        self.py_bytes.assert_not_called();self.ff_bytes.assert_not_called()

    def test_wrong_plan_receipt_root_or_deny_pin_refused(self):
        valid=copy.deepcopy(self.ff_report)
        for key in valid['evidenceBinding']:
            with self.subTest(key=key):
                self.ff_report=copy.deepcopy(valid);self.ff_report['evidenceBinding'][key]='0'*64
                with self.assertRaises(ValueError):self.run_plan()
        self.py_bytes.assert_not_called()

    def test_no_mixed_launcher_or_fabricated_certification(self):
        self.py_report['stub']['executable']=s.python.framework.APP
        with self.assertRaises(ValueError):self.run_plan()
        self.py_report['stub']['executable']=s.python.framework.STUB
        self.py_report['independentEditorRuntimeVerified']=True
        with self.assertRaises(ValueError):self.run_plan()
        self.py_bytes.assert_not_called()

    def test_exact_archive_bytes_revision_and_route_closure(self):
        before=self.archive.read_bytes()
        with self.assertRaises(ValueError):s.pinned(self.archive,'0'*64,s.SOURCE_LIMIT)
        with self.assertRaises(ValueError):s.source_identity(before,'b'*40)
        self.write_archive({k:v for k,v in self.files.items() if k!='chunk_export_resource_guard.py'})
        with self.assertRaises(ValueError):self.run_plan()
        self.py_load.assert_not_called()

    def test_report_duplicate_keys_and_wrong_type(self):
        body=json.dumps(self.ff_report)
        bad=body[:-1]+',"status":"private_copied_ffmpeg_pair_smoke_verified"}'
        with self.assertRaises(ValueError):s.report(bad,'ffmpeg',self.ff_binding)
        with self.assertRaises(ValueError):s.report('[]','ffmpeg',self.ff_binding)


if __name__=='__main__':unittest.main()
