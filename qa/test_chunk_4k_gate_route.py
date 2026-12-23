"""Real loopback route flags; no media rendering or disk access outside temp store."""
import contextlib
import http.client
import json
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import sys
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]
@contextlib.contextmanager
def server(mode,qa,old):
    with tempfile.TemporaryDirectory(prefix="cut-4k-route-test-") as directory,tempfile.TemporaryFile() as err:
        env={**os.environ,"CUT_STUDIO_DATA":directory,"CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT_4K":str(mode),
             "CUT_STUDIO_QA_LOOPBACK_ONLY":str(qa),"CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT":str(old),"PYTHONDONTWRITEBYTECODE":"1"}
        proc=subprocess.Popen([sys.executable,"-B",str(ROOT/"server.py"),"--port","0"],
            cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=err,stdin=subprocess.DEVNULL,start_new_session=True)
        try:
            with selectors.DefaultSelector() as reader:
                reader.register(proc.stdout,selectors.EVENT_READ);output=b"";end=time.monotonic()+15
                while time.monotonic()<end and proc.poll() is None:
                    if reader.select(.2):
                        output+=os.read(proc.stdout.fileno(),4096)
                        match=re.search(rb"http://127[.]0[.]0[.]1:([0-9]+)/",output)
                        if match:break
                else:raise AssertionError("isolated native server did not start")
            port=int(match[1])
            def request(path,body=None,authority=True):
                c=http.client.HTTPConnection("127.0.0.1",port,timeout=10)
                headers={"Content-Type":"application/json"}
                if authority:headers["X-Cut-Studio"]="local"
                try:
                    c.request("GET" if body is None else "POST",path,body,headers)
                    r=c.getresponse();return r.status,json.loads(r.read())
                finally:c.close()
            yield request
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid,signal.SIGINT)
                try:proc.wait(5)
                except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
            proc.stdout.close()

@unittest.skipUnless(sys.platform=="darwin","Mac 4K checkpoint QA only")
class RouteGate(unittest.TestCase):
    def test_default_no_qa_and_conflicting_flags(self):
        for flags in ((0,0,0),(1,0,0),(1,1,1),(0,1,1)):
            with self.subTest(flags=flags),server(*flags) as req:
                self.assertEqual(req("/api/chunk-export-4k-capability"),(200,{"enabled":False}))
                self.assertEqual(req("/api/chunk-export-4k/preflight",b"{}"),(404,{"error":"CHUNK_EXPORT_DISABLED"}))
                self.assertEqual(req("/api/chunk-export-capability"),(200,{"enabled":bool(flags[2])}))
    def test_explicit_qa_route_checks_authority_and_schema(self):
        with server(1,1,0) as req:
            self.assertEqual(req("/api/chunk-export-4k-capability"),(200,{"enabled":True}))
            self.assertEqual(req("/api/chunk-export-capability"),(200,{"enabled":False}))
            self.assertEqual(req("/api/chunk-export-4k/preflight",b"{}",False)[0],403)
            self.assertEqual(req("/api/chunk-export-4k/preflight",b"{}"),(400,{"error":"CHUNK_EXPORT_REFUSED"}))
            self.assertEqual(req("/api/chunk-export/preflight",b"{}"),(404,{"error":"CHUNK_EXPORT_DISABLED"}))
