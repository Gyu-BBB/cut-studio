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
