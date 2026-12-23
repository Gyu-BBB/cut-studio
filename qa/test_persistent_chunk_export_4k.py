"""Cheap persistent QA control-flow and integrity tests: no media or server."""
import importlib.util
import pathlib
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('persistent',pathlib.Path(__file__).with_name('persistent_chunk_export_4k.py'))
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)


class Persistent(unittest.TestCase):
    def test_step_denial_never_retries_or_advances(self):
        before={'parts':[{'sha256':'one'}],'final':None}
        with patch.object(p,'ensure_project'),patch.object(p,'native_manifest',return_value=before) as manifest,patch.object(p,'quiet'),patch.object(p,'Native') as native,patch.object(p,'emit_state') as emit:
            client=native.return_value.__enter__.return_value
            client.action.side_effect=p.Deferred()
            with self.assertRaises(p.Deferred):p.one_step({'jobId':'a','binding':'b'})
            client.action.assert_called_once_with('step',{'jobId':'a','binding':'b','approve':True})
            self.assertEqual(manifest.call_count,2);emit.assert_called_once_with(before,deferred=True,retryScheduled=False)

    def test_step_once_only_and_verified_state_prefix(self):
        before={'parts':[{'sha256':'one'}],'final':None}
        after={'parts':before['parts']+[{'sha256':'two'}],'final':None}
        with patch.object(p,'ensure_project'),patch.object(p,'native_manifest',side_effect=[before,after]),patch.object(p,'quiet'),patch.object(p,'Native') as native,patch.object(p,'emit_state'):
            client=native.return_value.__enter__.return_value;client.action.return_value={'completedSegments':2}
            p.one_step({'jobId':'a','binding':'b'});client.action.assert_called_once()
        with patch.object(p,'ensure_project'),patch.object(p,'native_manifest',return_value=after),patch.object(p,'Native') as native:
            with self.assertRaisesRegex(ValueError,'QA_NOT_READY'):p.verify({},None)
            native.assert_not_called()

    def test_private_manifest_hash_rejects_changed_chunk(self):
        with tempfile.TemporaryDirectory() as temp:
            root=pathlib.Path(temp);job='a'*32;binding='b'*64
            parent=root/p.JOBROOT;parent.mkdir(mode=0o700);folder=parent/job;folder.mkdir(mode=0o700)
            fd=p._dir(folder,True)
            try:
                source=b'synthetic-only'
                p.workbench.write(fd,'part0.mp4',source)
                state={'jobId':job,'profile':p.PROFILE,'projectId':p.PROJECT,
                    'binding':binding,'revision':'c'*64,'parts':[{'sha256':p.sha(source),'size':len(source)}],'final':None}
                p.write(fd,'state.json',state)
                m={'jobId':job,'binding':binding,'revision':'c'*64}
                with patch.object(p,'ROOT',root):
                    self.assertEqual(p.native_manifest(m),state)
                    p.workbench.write(fd,'part0.mp4',source+b'x',replace=True)
                    with self.assertRaisesRegex(ValueError,'QA_CHUNK_CHANGED'):p.native_manifest(m)
            finally:p.os.close(fd)

if __name__=='__main__':unittest.main()
