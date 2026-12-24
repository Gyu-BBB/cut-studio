from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import offline_bootstrap_index as bootstrap


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def verify(root,index,digest):
    # Host has no Python PATH, no bundled program is ever launched.
    script=Path(__file__).resolve().parents[1]/'offline_bootstrap_verify.sh'
    return subprocess.run(['/bin/zsh','-f',str(script),str(root),str(index),digest],
                          env={'PATH':'/usr/bin:/bin','HOME':str(index.parent),'LC_ALL':'C'},
                          capture_output=True,text=True,timeout=60)


@unittest.skipUnless(sys.platform=='darwin','stock zsh/macOS stat')
class StandaloneIndex(unittest.TestCase):
    def test_shell_positive_and_refusals(self):
        with tempfile.TemporaryDirectory(prefix='cut-boot-index-') as tmp:
            p=Path(tmp).resolve();root=p/'조립본 test';root.mkdir(mode=0o700)
            a=root/'A';a.write_bytes(b'abc');a.chmod(0o600)
            d=root/'empty dir';d.mkdir(mode=0o700)
            q=root/'bin';q.mkdir(mode=0o700)
            b=q/'tool';b.write_text('#!/bin/sh\ntouch SHOULD_NOT_RUN\n');b.chmod(0o700)
            rows={'A':('f',sha(a),600,a.stat().st_size),'empty dir':('d','-',700,0),
                  'bin':('d','-',700,0),'bin/tool':('f',sha(b),700,b.stat().st_size)}
            index=p/'evidence.tsv'
            with patch.object(bootstrap,'verified_inventory',return_value=rows):
                receipt=bootstrap.write_index(root,'0'*64,index)
                with self.assertRaises(FileExistsError):bootstrap.write_index(root,'0'*64,index)
                with self.assertRaises(ValueError):bootstrap.write_index(root,'0'*64,root/'bad.tsv')
            exact=receipt['index_sha256'];self.assertEqual(sha(index),exact)
            c=verify(root,index,exact);self.assertEqual(c.returncode,0,c.stderr)
            self.assertEqual(json.loads(c.stdout)['files'],2)
            self.assertFalse(json.loads(c.stdout)['runtimeExecuted'])
            self.assertFalse((Path(__file__).resolve().parents[1]/'SHOULD_NOT_RUN').exists())
            def reject(digest=exact):
                self.assertNotEqual(verify(root,index,digest).returncode,0)
            reject('0'*64)
            index.chmod(0o644);reject();index.chmod(0o600)
            x=d/'extra';x.write_bytes(b'x');x.chmod(0o600);reject();x.unlink()
            a.write_bytes(b'abd');reject();a.write_bytes(b'abc')
            b.chmod(0o600);reject();b.chmod(0o700)
            link=p/'hardlink';os.link(a,link);reject();link.unlink()
            a.unlink();a.symlink_to(b);reject();a.unlink();a.write_bytes(b'abc');a.chmod(0o600)
            p_out=p/'outside';p_out.mkdir(mode=0o700)
            d.rmdir();d.symlink_to(p_out);reject();d.unlink();d.mkdir(mode=0o700)
            old=index.read_bytes()
            for bad in (old+b'f\t'+b'0'*64+b'\t600\t3\t../x\n',old+b'd\t-\t700\t0\tempty dir\n',old[:-1]):
                index.write_bytes(bad);reject(sha(index))
            index.write_bytes(old)
            self.assertEqual(verify(root,index,exact).returncode,0)

if __name__=='__main__':unittest.main()
