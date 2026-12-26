"""Synthetic owner-private filesystem tests, no native plugin/HTTP execution."""
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import vst3_copy_publish as p

AID='a'*32
TOKEN='b'*32
WAV=b'fixed synthetic wav body'
META=p.metadata_bytes({'id':AID,'filename':AID+'.wav','type':'audio','fixedVst3Gain':{'schema':'synthetic'}},AID)


class PublicationQA(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name).resolve(strict=True)
        self.wav=self.root/(AID+'.wav');self.meta=self.root/(AID+'.json');self.ledger=p.ApprovalLedger()
    def publish(self,check=lambda:None):
        with self.ledger.reserve(TOKEN) as consume,p.open_directory(self.root,private=True) as (fd,verify):
            p.publish_pair(fd,AID,WAV,META,check_inputs=check,consume=consume,verify_dir=verify)
    def consumed(self):
        with self.assertRaises(p.PublishError):
            with self.ledger.reserve(TOKEN):self.fail('already used')
    def test_exact_pair_marker_last_and_no_link_unlink(self):
        observed=[]
        def check():observed.append((self.wav.exists(),self.meta.exists()))
        with patch.object(p.os,'link',side_effect=AssertionError('no link')),patch.object(p.os,'unlink',side_effect=AssertionError('no unlink')):
            self.publish(check)
        self.assertEqual(observed,[(False,False),(True,False),(True,True)])
        self.assertEqual(self.wav.read_bytes(),WAV);self.assertEqual(self.meta.read_bytes(),META)
        self.assertEqual(stat.S_IMODE(self.wav.stat().st_mode),0o600);self.assertEqual(stat.S_IMODE(self.meta.stat().st_mode),0o600)
        self.consumed()
    def test_collision_before_first_creation_does_not_consume(self):
        sentinel=self.root/'sentinel';sentinel.write_bytes(b'preserve')
        self.meta.symlink_to(sentinel)
        with self.assertRaises(p.PublishError):self.publish()
        self.assertFalse(self.wav.exists());self.assertTrue(self.meta.is_symlink());self.assertEqual(sentinel.read_bytes(),b'preserve')
        self.assertFalse(self.ledger.used)
        self.meta.unlink();self.publish();self.consumed()
    def test_late_marker_collision_keeps_both_and_consumes(self):
        def check():
            if self.wav.exists() and not self.meta.exists():self.meta.write_bytes(b'existing marker')
        with patch.object(p.os,'unlink',side_effect=AssertionError('no unlink')):
            with self.assertRaisesRegex(p.PublishUncertain,p.UNCERTAIN):self.publish(check)
        self.assertEqual(self.wav.read_bytes(),WAV);self.assertEqual(self.meta.read_bytes(),b'existing marker')
        self.consumed()
    def test_replaced_wav_or_marker_is_never_unlinked(self):
        for which in ('wav','meta'):
            with self.subTest(which=which):
                self.ledger=p.ApprovalLedger()
                target=self.wav if which=='wav' else self.meta;moved=self.root/(which+'-moved')
                def check():
                    if target.exists() and not moved.exists():
                        target.rename(moved);target.write_bytes(b'replacement')
                with patch.object(p.os,'unlink',side_effect=AssertionError('no unlink')):
                    with self.assertRaises(p.PublishUncertain):self.publish(check)
                self.assertEqual(target.read_bytes(),b'replacement')
                self.assertEqual(moved.read_bytes(),WAV if which=='wav' else META)
                self.consumed()
                self.wav.unlink(missing_ok=True);self.meta.unlink(missing_ok=True)
    def test_partial_write_consumes_and_retains_without_marker(self):
        real=os.write;calls=0
        def partial(fd,raw):
            nonlocal calls
            calls+=1
            if calls==1:return real(fd,raw[:3])
            raise OSError('synthetic partial failure')
        with patch.object(p.os,'write',side_effect=partial),patch.object(p.os,'unlink',side_effect=AssertionError('no unlink')):
            with self.assertRaises(p.PublishUncertain):self.publish()
        self.assertEqual(self.wav.read_bytes(),WAV[:3]);self.assertFalse(self.meta.exists());self.consumed()
    def test_stage_replacement_and_deadline_never_delete_replacement(self):
        target=self.root/'derived.wav';moved=self.root/'moved-stage.wav'
        def check():
            if target.exists():
                target.rename(moved);target.write_bytes(b'replacement')
        with patch.object(p.os,'unlink',side_effect=AssertionError('no unlink')):
            with self.assertRaises(p.StageUncertain):p.stage_write(target,WAV,check)
        self.assertEqual(moved.read_bytes(),WAV);self.assertEqual(target.read_bytes(),b'replacement')
    def test_private_stage_retained_on_detected_replacement(self):
        stage=None
        with self.assertRaises(p.StageUncertain):
            with self.ledger.reserve(TOKEN),p.private_stage(self.root,{'derived.wav'}) as retained:
                stage=retained.path
                target=stage/'derived.wav';moved=stage/'moved.wav'
                def check():
                    if target.exists():target.rename(moved);target.write_bytes(b'replacement')
                p.stage_write(target,WAV,check)
        self.assertIsNotNone(stage);self.assertTrue(stage.is_dir())
        self.assertEqual((stage/'derived.wav').read_bytes(),b'replacement')
        self.assertEqual((stage/'moved.wav').read_bytes(),WAV);self.consumed()
    def test_retention_normal_count_bytes_lock_and_no_removal(self):
        self.assertEqual(p.retention_status(self.root),p.retention_report('ready',0,0))
        with patch.object(p.os,'unlink',side_effect=AssertionError('no unlink')),patch.object(p.os,'rmdir',side_effect=AssertionError('no rmdir')):
            with p.private_stage(self.root,{'derived.wav'}) as retained:
                p.stage_write(retained.path/'derived.wav',WAV,lambda:None)
                self.assertEqual(p.retention_status(self.root)['status'],'busy')
                with self.assertRaisesRegex(p.RetentionBlocked,p.RETENTION_BUSY):
                    with p.private_stage(self.root,{'derived.wav'}):self.fail('parallel stage')
            self.assertEqual(retained.report['status'],'retained');self.assertEqual(retained.report['count'],1)
            report=p.retention_status(self.root)
            self.assertEqual(report['count'],1);self.assertEqual(report['bytes'],retained.report['bytes'])
            self.assertGreater(report['bytes'],len(WAV))
        self.assertEqual((retained.path/'derived.wav').read_bytes(),WAV)
        self.assertTrue((retained.path/p.RETENTION_RECEIPT).is_file())

    def test_replacement_directory_never_recursively_removed(self):
        moved=None;replacement=None
        with patch.object(p.os,'unlink',side_effect=AssertionError('no unlink')),patch.object(p.os,'rmdir',side_effect=AssertionError('no rmdir')):
            with self.assertRaises(p.StageUncertain):
                with p.private_stage(self.root,{'derived.wav'}) as retained:
                    p.stage_write(retained.path/'derived.wav',WAV,lambda:None)
                    replacement=retained.path;moved=replacement.with_name('foreign-moved')
                    replacement.rename(moved);replacement.mkdir(mode=0o700)
                    (replacement/'unrelated').write_bytes(b'leave untouched')
        self.assertEqual((moved/'derived.wav').read_bytes(),WAV)
        self.assertEqual((replacement/'unrelated').read_bytes(),b'leave untouched')
        self.assertEqual(p.retention_status(self.root)['status'],'uncertain')
        with self.assertRaisesRegex(p.RetentionBlocked,p.RETENTION_UNCERTAIN):
            with p.private_stage(self.root,{'derived.wav'}):self.fail('must not allocate')

    def test_unexpected_extra_or_changed_sealed_file_blocks_retention(self):
        with p.private_stage(self.root,{'derived.wav'}) as first:
            p.stage_write(first.path/'derived.wav',WAV,lambda:None)
        target=first.path/'derived.wav';moved=first.path/'moved'
        target.rename(moved);target.write_bytes(WAV)
        self.assertEqual(p.retention_status(self.root)['status'],'uncertain')
        self.assertEqual(target.read_bytes(),WAV);self.assertEqual(moved.read_bytes(),WAV)
        with self.assertRaisesRegex(p.RetentionBlocked,p.RETENTION_UNCERTAIN):
            with p.private_stage(self.root,{'derived.wav'}):self.fail('must not allocate')

    def test_valid_shaped_but_unexpected_name_and_no_recursive_api(self):
        import ast
        tree=ast.parse(Path(p.__file__).read_text())
        disallowed={'unlink','rmdir','rmtree'}
        self.assertFalse(any(isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and (node.func.attr in disallowed or node.func.attr=='remove' and isinstance(node.func.value,ast.Name) and node.func.value.id in ('os','shutil')) for node in ast.walk(tree)))
        with self.assertRaises(p.StageUncertain):
            with p.private_stage(self.root,{'derived.wav'}) as retained:
                p.stage_write(retained.path/'derived.wav',WAV,lambda:None)
                extra=retained.path/(AID+'.wav');extra.write_bytes(b'unexpected')
        self.assertEqual(extra.read_bytes(),b'unexpected')
        self.assertEqual(p.retention_status(self.root)['status'],'uncertain')
    def test_retention_count_cap_and_owner_review_only(self):
        for i in range(p.RETENTION_COUNT):
            with p.private_stage(self.root,{'derived.wav'}) as retained:
                p.stage_write(retained.path/'derived.wav',b'x',lambda:None)
            self.assertEqual(retained.report['count'],i+1)
        status=p.retention_status(self.root);self.assertEqual(status['status'],'limit')
        self.assertEqual(status['count'],12);self.assertLessEqual(status['bytes'],p.RETENTION_BYTES)
        with self.assertRaisesRegex(p.RetentionBlocked,p.RETENTION_LIMIT):
            with p.private_stage(self.root,{'derived.wav'}):self.fail('cap must refuse')
        self.assertEqual(len(list((self.root/p.RETENTION_ROOT).iterdir())),12)

    def test_stage_budget_overflow_retains_and_blocks(self):
        with patch.object(p,'STAGE_BUDGET',64):
            with self.assertRaises(p.StageUncertain):
                with p.private_stage(self.root,{'derived.wav'}) as retained:p.stage_write(retained.path/'derived.wav',WAV,lambda:None)
        self.assertEqual((retained.path/'derived.wav').read_bytes(),WAV)
        self.assertEqual(p.retention_status(self.root)['status'],'uncertain')

    def test_approval_reserved_during_preparation_and_released_only_before_creation(self):
        with self.ledger.reserve(TOKEN):
            with self.assertRaises(p.PublishError):
                with self.ledger.reserve(TOKEN):self.fail('parallel duplicate')
        with self.ledger.reserve(TOKEN) as consume:consume()
        self.consumed()


if __name__=='__main__':unittest.main()
