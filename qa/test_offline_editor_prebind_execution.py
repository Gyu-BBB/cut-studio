"""Pure tests for guarded pre-bind candidate; never launch the worker."""
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qa import offline_editor_prebind_execution as p
from qa.test_offline_editor_bootstrap_plan import source_files


class PrebindTests(unittest.TestCase):
    def test_exact_full_metadata_contract_worker_pin_and_tamper(self):
        h,rows=p.bootstrap.static_native_contract(source_files(),'0.162.0')
        c=p.bootstrap.fixed_http_contract(h,rows)
        worker=p.bootstrap.worker_source(c)
        result={'format':p.bootstrap.FORMAT,'status':'bound_metadata_bootstrap_plan_only',
                'exactRuntimeBytesChecked':True,'bootstrapContract':c,
                'bootstrapContractSha256':p.ordinary.digest(p.ordinary.encode_json(c)),
                'prebindWorkerSha256':p.ordinary.digest(worker.encode()),**{k:False for k in p.FALSE_FLAGS}}
        sha=lambda value:hashlib.sha256((json.dumps(value)+'\n').encode()).hexdigest()
        with patch.object(p,'PLAN_SHA',sha(result)),patch.object(p,'CONTRACT_SHA',result['bootstrapContractSha256']),             patch.object(p,'WORKER_SHA',result['prebindWorkerSha256']),             patch.object(p.bootstrap,'prepare',return_value=result):
            self.assertEqual(p.bind({},None,None,[]),(result,worker))
            changed=copy.deepcopy(result);changed['arbitrary']=0
            with patch.object(p.bootstrap,'prepare',return_value=changed),self.assertRaises(ValueError):
                p.bind({},None,None,[])
            changed=copy.deepcopy(result);changed['runtimeExecuted']=0
            with patch.object(p.bootstrap,'prepare',return_value=changed),self.assertRaises(ValueError):
                p.bind({},None,None,[])
            with patch.object(p,'WORKER_SHA','0'*64),self.assertRaises(ValueError):
                p.bind({},None,None,[])

    def test_exact_profile_single_embedded_exec_no_media_data_or_writes(self):
        r=Path('/private/tmp/cut-private-editor-bootstrap-test')
        app=r/'app';scratch=r/'scratch';pr=Path('/private/tmp/python');fr=Path('/private/tmp/media')
        role=p.bootstrap.plan.python.framework.APP
        py={'files':{role:'dummy','lib/python3.13/example.py':'dummy'},
            'directories':[str(d) for n in (role,'lib/python3.13/example.py')
                           for d in Path(n).parents if d!=Path('.')]}
        profile=p.profile(app,{'server.py':b'x','VERSION':b'x'},pr,py,fr,scratch,[Path('/opt/homebrew')]).decode()
        self.assertIn('(deny default)',profile)
        self.assertIn('(deny network*)',profile)
        self.assertIn('(deny file-write*)',profile)
        self.assertEqual([l for l in profile.splitlines() if l.startswith('(allow process-exec')],
                         ['(allow process-exec (literal "'+str(pr/role)+'"))'])
        self.assertNotIn('(allow process-fork',profile)
        self.assertNotIn('(allow file-write',profile)
        self.assertNotIn('(subpath "/private/tmp',profile)
        data=next(l for l in profile.splitlines() if l.startswith('(allow file-read-data'))
        metadata=next(l for l in profile.splitlines() if l.startswith('(allow file-read-metadata'))
        for path in p.bootstrap.plan.media.ROLE_PATHS.values():
            self.assertIn(str(fr/path),metadata)
            self.assertNotIn(str(fr/path),data)
        self.assertIn('(deny file-read* process-exec (subpath "/opt/homebrew"))',profile)
        self.assertIn(str(scratch/'data/projects'),data)
        with self.assertRaises(ValueError):
            p.profile(app,{'server.py':b'x'},pr,{'files':{},'directories':[]},fr,scratch,[])

    def test_inventory_refuses_extra_empty_dir_file_link_and_mode(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t).resolve();root.chmod(0o700)
            d=root/'approved';d.mkdir(mode=0o700)
            f=d/'x';f.write_bytes(b'x');f.chmod(0o600)
            p.exact_inventory(root,{'approved/x'},{'approved'})
            extra=d/'extra';extra.mkdir(mode=0o700)
            with self.assertRaises(ValueError):p.exact_inventory(root,{'approved/x'},{'approved'})
            extra.rmdir();extra.symlink_to(d)
            with self.assertRaises(ValueError):p.exact_inventory(root,{'approved/x'},{'approved'})
            extra.unlink();d.chmod(0o500)
            with self.assertRaises(ValueError):p.exact_inventory(root,{'approved/x'},{'approved'})
            d.chmod(0o700)

    def test_worker_and_approval_refuse_extra_duplicate_wrong_type(self):
        value={'prebindOnly':True,'privateEmptyStoreVerified':True,'directStaticVerified':77,
               'fixedMetadataValidated':True,'listenerStarted':False,'networkAttempted':False,'renderStarted':False}
        raw=json.dumps(value).encode()
        p.verify_worker(raw,77)
        for key,bad in [('renderStarted',True),('listenerStarted',0),('directStaticVerified',77.0),
                        ('networkAttempted',True),('extra',True)]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                p.verify_worker(json.dumps({**value,key:bad}).encode(),77)
        with self.assertRaises(ValueError):p.verify_worker(raw[:-1]+b',"directStaticVerified":77}',77)
        with patch.object(p,'bind') as bind,patch.object(p.subprocess,'Popen') as popen:
            with self.assertRaises(ValueError):p.execute({},None,None,[],approve=False)
            bind.assert_not_called();popen.assert_not_called()
        with self.assertRaises(ValueError):
            p.command(Path('/a'),Path('/b'),Path('/c'),Path('/d'),'malicious arbitrary worker')


if __name__=='__main__':unittest.main()
