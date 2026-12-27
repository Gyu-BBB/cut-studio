"""Prepared data-only regression fixtures; not executed in source-only wake."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import approved_private_project_copy as m

SOURCE='a'*32; COPY='b'*32; REV='sha256:'+'c'*64
RAW=m.canonical({'version':1,'id':COPY,'notes':[]})
APP=(SOURCE,REV,COPY,m.sha(RAW))

class PrivateCopy(unittest.TestCase):
    def test_exact_private_envelope_and_one_shot(self):
        with tempfile.TemporaryDirectory() as root:
            out=Path(root)/m.DIRECTORY;out.mkdir(mode=0o700)
            fd=os.open(root,m.DIR)
            try:p=m.PrivateCopyPublisher(fd,APP)
            finally:os.close(fd)
            try:
                with self.assertRaises(m.CopyFault):p.publish(APP,RAW+b' ',lambda:REV)
                self.assertEqual(list(out.iterdir()),[])
                result=p.publish(APP,RAW,lambda:REV)
                path=out/(result['artifactId']+m.SUFFIX)
                self.assertEqual(path.read_bytes(),m.body(RAW,SOURCE,COPY))
                self.assertFalse(result['nativeProjectRegistered'])
                with self.assertRaisesRegex(m.CopyFault,'ALREADY_USED'):p.publish(APP,RAW,lambda:REV)
            finally:p.close()
    def test_post_create_refusal_consumes_without_unlink(self):
        with tempfile.TemporaryDirectory() as root:
            out=Path(root)/m.DIRECTORY;out.mkdir(mode=0o700)
            fd=os.open(root,m.DIR)
            try:p=m.PrivateCopyPublisher(fd,APP)
            finally:os.close(fd)
            revisions=iter((REV,'sha256:'+'d'*64))
            try:
                with self.assertRaisesRegex(m.CopyFault,'UNCERTAIN'):p.publish(APP,RAW,lambda:next(revisions))
                self.assertEqual(len(list(out.iterdir())),1)
                with self.assertRaisesRegex(m.CopyFault,'ALREADY_USED'):p.publish(APP,RAW,lambda:REV)
            finally:p.close()
    def test_refuse_wrong_graph_and_unapproved_payload(self):
        for bad in (b'{}',b'{"version":1,"version":1}',m.canonical({'version':2,'id':COPY}),m.canonical({'version':1,'id':COPY,'clipGroups':[]})):
            with self.assertRaises(m.CopyFault):m.body(bad,SOURCE,COPY)
    def test_callback_directory_replacement_precreate_refused(self):
        with tempfile.TemporaryDirectory() as root:
            out=Path(root)/m.DIRECTORY;out.mkdir(mode=0o700)
            fd=os.open(root,m.DIR)
            try:p=m.PrivateCopyPublisher(fd,APP)
            finally:os.close(fd)
            def swap():
                out.rename(Path(root)/'old-output');out.mkdir(mode=0o700);return REV
            try:
                with self.assertRaisesRegex(m.CopyFault,'SOURCE_OR_ROOT_UNAVAILABLE'):p.publish(APP,RAW,swap)
                self.assertEqual(list(out.iterdir()),[])
                self.assertEqual(list((Path(root)/'old-output').iterdir()),[])
            finally:p.close()
    def test_callback_file_replacement_after_create_refuses_before_write(self):
        with tempfile.TemporaryDirectory() as root:
            out=Path(root)/m.DIRECTORY;out.mkdir(mode=0o700)
            fd=os.open(root,m.DIR)
            try:p=m.PrivateCopyPublisher(fd,APP)
            finally:os.close(fd)
            calls=0
            def swap():
                nonlocal calls
                calls+=1
                if calls==2:
                    name=next(out.iterdir());name.rename(out/'original-held');name.write_bytes(b'Other owner file');name.chmod(0o600)
                return REV
            try:
                with self.assertRaisesRegex(m.CopyFault,'UNCERTAIN'):p.publish(APP,RAW,swap)
                self.assertEqual((out/'original-held').read_bytes(),b'')
                self.assertEqual(next(x for x in out.iterdir() if x.name!='original-held').read_bytes(),b'Other owner file')
                with self.assertRaisesRegex(m.CopyFault,'ALREADY_USED'):p.publish(APP,RAW,lambda:REV)
            finally:p.close()
    def test_close_failure_does_not_retry_descriptor(self):
        with tempfile.TemporaryDirectory() as root:
            out=Path(root)/m.DIRECTORY;out.mkdir(mode=0o700)
            fd=os.open(root,m.DIR)
            try:p=m.PrivateCopyPublisher(fd,APP)
            finally:os.close(fd)
            calls=[];real_close=os.close
            def fail_after_close(fd):
                calls.append(fd);real_close(fd);raise OSError('private error')
            try:
                with patch.object(m.os,'close',side_effect=fail_after_close):
                    with self.assertRaisesRegex(m.CopyFault,'PUBLICATION_UNCERTAIN'):p.publish(APP,RAW,lambda:REV)
                self.assertEqual(len(calls),1)
                with self.assertRaisesRegex(m.CopyFault,'ALREADY_USED'):p.publish(APP,RAW,lambda:REV)
            finally:p.close()
    def test_close_both_owned_refs_once_even_if_error(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root)/m.DIRECTORY).mkdir(mode=0o700)
            fd=os.open(root,m.DIR)
            try:p=m.PrivateCopyPublisher(fd,APP)
            finally:os.close(fd)
            refs=(p._out,p._root);real_close=os.close;calls=[]
            def fail_first(fd):
                calls.append(fd);real_close(fd)
                if len(calls)==1:raise OSError('private error')
            with patch.object(m.os,'close',side_effect=fail_first):
                with self.assertRaisesRegex(m.CopyFault,'CLOSE_UNCERTAIN'):p.close()
                p.close()
            self.assertEqual(tuple(calls),refs)
    def test_final_callback_replacement_and_exception_are_closed(self):
        for mode in ('replace','raise'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as root:
                out=Path(root)/m.DIRECTORY;out.mkdir(mode=0o700)
                fd=os.open(root,m.DIR)
                try:p=m.PrivateCopyPublisher(fd,APP)
                finally:os.close(fd)
                calls=0
                def callback():
                    nonlocal calls
                    calls+=1
                    if calls==3:
                        if mode=='raise':raise LookupError('private callback failure')
                        name=next(out.iterdir());name.rename(out/'original-held');name.write_bytes(b'Other owner file');name.chmod(0o600)
                    return REV
                try:
                    with self.assertRaisesRegex(m.CopyFault,'^COPY_PUBLICATION_UNCERTAIN$'):p.publish(APP,RAW,callback)
                    self.assertEqual(calls,3)
                    if mode=='replace':
                        self.assertEqual((out/'original-held').read_bytes(),m.body(RAW,SOURCE,COPY))
                        self.assertEqual(next(x for x in out.iterdir() if x.name!='original-held').read_bytes(),b'Other owner file')
                    with self.assertRaisesRegex(m.CopyFault,'ALREADY_USED'):p.publish(APP,RAW,lambda:REV)
                finally:p.close()
    def test_precreate_callback_exception_and_exact_revision_type(self):
        class Wrong:
            def __eq__(self,other):return True
        with tempfile.TemporaryDirectory() as root:
            out=Path(root)/m.DIRECTORY;out.mkdir(mode=0o700)
            fd=os.open(root,m.DIR)
            try:p=m.PrivateCopyPublisher(fd,APP)
            finally:os.close(fd)
            def fault():raise LookupError('private callback failure')
            try:
                for probe in (fault,lambda:Wrong()):
                    with self.assertRaisesRegex(m.CopyFault,'^COPY_SOURCE_OR_ROOT_UNAVAILABLE$'):p.publish(APP,RAW,probe)
                    self.assertEqual(list(out.iterdir()),[])
                self.assertTrue(p.publish(APP,RAW,lambda:REV)['published'])
            finally:p.close()
    def test_counterfeit_approval_never_compares_or_calls_source(self):
        calls=[]
        class Pretender:
            def __eq__(self,other):calls.append('eq');return True
        def callback():calls.append('source');return REV
        with tempfile.TemporaryDirectory() as root:
            out=Path(root)/m.DIRECTORY;out.mkdir(mode=0o700)
            fd=os.open(root,m.DIR)
            try:p=m.PrivateCopyPublisher(fd,APP)
            finally:os.close(fd)
            try:
                for i in range(4):
                    bad=list(APP);bad[i]=Pretender()
                    with self.assertRaisesRegex(m.CopyFault,'^COPY_NOT_APPROVED$'):p.publish(tuple(bad),RAW,callback)
                self.assertEqual(calls,[])
                self.assertEqual(list(out.iterdir()),[])
                self.assertTrue(p.publish(APP,RAW,lambda:REV)['published'])
            finally:p.close()
